"""Proxy validation: TCP latency ("ping") plus a real request.

A proxy only counts as working if an actual HTTP request through it to the
test URL returns the expected status. A bare open port proves nothing -
plenty of listed "proxies" are dead, misconfigured, or not proxies at all.
"""

import socket
import struct
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from urllib.parse import urlsplit

DEFAULT_TEST_URL = "http://example.com/"
MAX_RESPONSE_BYTES = 65536


@dataclass
class ProxyResult:
    proxy: str  # "ip:port"
    protocol: str
    ok: bool
    ping_ms: float = None  # TCP connect time
    latency_ms: float = None  # full request through the proxy
    status: int = None  # HTTP status returned via the proxy
    error: str = ""

    def to_dict(self):
        return {
            "proxy": self.proxy,
            "protocol": self.protocol,
            "ok": self.ok,
            "ping_ms": _round(self.ping_ms),
            "latency_ms": _round(self.latency_ms),
            "status": self.status,
            "error": self.error or None,
        }


def _round(value):
    return round(value, 1) if value is not None else None


def split_proxy(proxy):
    ip, _, port = proxy.rpartition(":")
    return ip, int(port)


def _read_status_line(sock):
    """Read until the end of the HTTP status line; return the status code."""
    data = b""
    while b"\r\n" not in data and len(data) < MAX_RESPONSE_BYTES:
        chunk = sock.recv(4096)
        if not chunk:
            break
        data += chunk
    first = data.split(b"\r\n", 1)[0].decode("latin-1", errors="replace")
    parts = first.split()
    if len(parts) >= 2 and parts[0].startswith("HTTP/") and parts[1].isdigit():
        return int(parts[1])
    raise ValueError("no HTTP status line in response: %r" % first[:60])


def _http_request(sock, request_target, host_header):
    request = (
        "GET %s HTTP/1.1\r\n"
        "Host: %s\r\n"
        "User-Agent: proxyforge/0.1.0\r\n"
        "Connection: close\r\n"
        "\r\n" % (request_target, host_header)
    )
    sock.sendall(request.encode("ascii"))
    return _read_status_line(sock)


def _socks5_connect(sock, host, port):
    """SOCKS5 no-auth handshake + CONNECT to host:port on an open socket."""
    sock.sendall(b"\x05\x01\x00")  # version, 1 method, no-auth
    reply = _recv_exact(sock, 2)
    if reply != b"\x05\x00":
        raise ValueError("SOCKS5 greeting rejected: %r" % reply)
    try:
        packed_ip = socket.inet_aton(host)
        address = b"\x01" + packed_ip
    except OSError:
        encoded = host.encode("idna")
        address = b"\x03" + bytes([len(encoded)]) + encoded
    sock.sendall(b"\x05\x01\x00" + address + struct.pack("!H", port))
    header = _recv_exact(sock, 4)
    if header[0] != 0x05 or header[1] != 0x00:
        raise ValueError("SOCKS5 connect failed, reply code %d" % header[1])
    atyp = header[3]
    if atyp == 0x01:
        _recv_exact(sock, 4 + 2)
    elif atyp == 0x03:
        length = _recv_exact(sock, 1)[0]
        _recv_exact(sock, length + 2)
    elif atyp == 0x04:
        _recv_exact(sock, 16 + 2)
    else:
        raise ValueError("SOCKS5 reply with unknown address type %d" % atyp)


def _recv_exact(sock, count):
    data = b""
    while len(data) < count:
        chunk = sock.recv(count - len(data))
        if not chunk:
            raise ConnectionError("connection closed early")
        data += chunk
    return data


def validate_one(proxy, protocol="http", test_url=DEFAULT_TEST_URL,
                 timeout=5.0, expect_status=200):
    """Test one proxy. Never raises for network problems; reports them."""
    result = ProxyResult(proxy=proxy, protocol=protocol, ok=False)
    try:
        ip, port = split_proxy(proxy)
        target = urlsplit(test_url)
        target_host = target.hostname or "example.com"
        target_port = target.port or (443 if target.scheme == "https" else 80)
        path = target.path or "/"
        if target.query:
            path += "?" + target.query

        start = time.monotonic()
        with socket.create_connection((ip, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            result.ping_ms = (time.monotonic() - start) * 1000.0
            if protocol == "socks5":
                _socks5_connect(sock, target_host, target_port)
                status = _http_request(sock, path, target_host)
            elif protocol == "http":
                # Absolute-form request target is how HTTP proxies are used.
                status = _http_request(sock, test_url, target_host)
            else:
                raise ValueError("unknown protocol: %s" % protocol)
        result.latency_ms = (time.monotonic() - start) * 1000.0
        result.status = status
        result.ok = status == expect_status
        if not result.ok:
            result.error = "unexpected status %d (wanted %d)" % (
                status, expect_status)
    except Exception as exc:
        result.error = "%s: %s" % (type(exc).__name__, exc)
    return result


def validate_many(proxies, protocol="http", test_url=DEFAULT_TEST_URL,
                  timeout=5.0, expect_status=200, workers=100,
                  progress=None, validator=None):
    """Validate candidates concurrently; return working ones, fastest first.

    ``progress(done, total, working)`` is called as results land.
    ``validator`` is injectable for tests.
    """
    check = validator or validate_one
    working = []
    done = 0
    total = len(proxies)
    if total == 0:
        return working
    with ThreadPoolExecutor(max_workers=max(1, min(workers, total))) as pool:
        futures = [
            pool.submit(check, proxy, protocol, test_url, timeout,
                        expect_status)
            for proxy in proxies
        ]
        for future in as_completed(futures):
            result = future.result()
            done += 1
            if result.ok:
                working.append(result)
            if progress:
                progress(done, total, len(working))
    working.sort(key=lambda r: r.latency_ms if r.latency_ms is not None
                 else float("inf"))
    return working
