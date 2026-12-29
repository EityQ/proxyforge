"""Local fixture servers standing in for proxies. No live internet."""

import socket
import struct
import threading


class _Server:
    def __init__(self, handler):
        self.handler = handler
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(50)
        self.port = self.sock.getsockname()[1]
        self.requests = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)

    @property
    def address(self):
        return "127.0.0.1:%d" % self.port

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self.sock.close()

    def _serve(self):
        self.sock.settimeout(0.2)
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except (socket.timeout, OSError):
                continue
            threading.Thread(target=self._handle, args=(conn,),
                             daemon=True).start()

    def _handle(self, conn):
        with conn:
            conn.settimeout(5)
            try:
                self.handler(conn, self.requests)
            except (OSError, ConnectionError):
                pass


def _read_request(conn):
    data = b""
    while b"\r\n\r\n" not in data and len(data) < 65536:
        chunk = conn.recv(4096)
        if not chunk:
            break
        data += chunk
    return data.decode("latin-1", errors="replace")


def http_proxy_server(status=200):
    """A fake HTTP proxy: records the request, replies with ``status``."""
    def handler(conn, requests):
        requests.append(_read_request(conn))
        body = b"ok"
        conn.sendall(b"HTTP/1.1 %d X\r\nContent-Length: %d\r\n"
                     b"Connection: close\r\n\r\n%s"
                     % (status, len(body), body))
    return _Server(handler)


def garbage_server():
    """Accepts TCP, then sends nonsense instead of an HTTP response."""
    def handler(conn, requests):
        _read_request(conn)
        conn.sendall(b"hello, I am not a proxy\r\n\r\n")
    return _Server(handler)


def socks5_proxy_server(status=200):
    """A fake SOCKS5 proxy: handshake, CONNECT ok, then HTTP response."""
    def handler(conn, requests):
        greeting = conn.recv(3)
        assert greeting[0] == 0x05
        conn.sendall(b"\x05\x00")
        header = conn.recv(4)
        assert header[1] == 0x01  # CONNECT
        atyp = header[3]
        if atyp == 0x01:
            conn.recv(4)
        elif atyp == 0x03:
            length = conn.recv(1)[0]
            conn.recv(length)
        conn.recv(2)  # port
        requests.append("socks5 connect atyp=%d" % atyp)
        # bound address 0.0.0.0:0
        conn.sendall(b"\x05\x00\x00\x01" + socket.inet_aton("0.0.0.0")
                     + struct.pack("!H", 0))
        requests.append(_read_request(conn))
        body = b"ok"
        conn.sendall(b"HTTP/1.1 %d X\r\nContent-Length: %d\r\n"
                     b"Connection: close\r\n\r\n%s"
                     % (status, len(body), body))
    return _Server(handler)


def dead_address():
    """An ip:port where nothing listens (bind, note port, close)."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return "127.0.0.1:%d" % port
