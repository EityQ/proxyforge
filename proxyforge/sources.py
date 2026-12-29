"""Public proxy list sources: fetching and parsing candidates.

Every source is a plain-text list of ``ip:port`` lines published by its
maintainers for public use. A source that fails (network error, bad status)
is skipped and reported, never fatal: the remaining sources still produce
candidates.
"""

import re
import urllib.request
from dataclasses import dataclass, field

USER_AGENT = "proxyforge/0.1.0 (+https://github.com/EityQ/proxyforge)"
MAX_SOURCE_BYTES = 5_000_000  # generous cap; real lists are far smaller

# Verified live on 2026-12-29. Lists are maintained by their respective
# projects; proxyforge only reads them.
SOURCES = {
    "http": [
        (
            "TheSpeedX/PROXY-List",
            "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt",
        ),
        (
            "monosans/proxy-list",
            "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
        ),
        (
            "ProxyScrape API",
            "https://api.proxyscrape.com/v2/?request=displayproxies"
            "&protocol=http&timeout=10000&country=all&ssl=all&anonymity=all",
        ),
    ],
    "socks5": [
        (
            "hookzof/socks5_list",
            "https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt",
        ),
        (
            "TheSpeedX/PROXY-List",
            "https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks5.txt",
        ),
        (
            "monosans/proxy-list",
            "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt",
        ),
    ],
}

PROTOCOLS = tuple(SOURCES)

_LINE_RE = re.compile(r"^(\d{1,3}(?:\.\d{1,3}){3}):(\d{1,5})$")


@dataclass
class SourceReport:
    name: str
    url: str
    ok: bool
    candidates: int = 0
    error: str = ""


@dataclass
class FetchResult:
    candidates: list = field(default_factory=list)  # sorted unique "ip:port"
    reports: list = field(default_factory=list)  # list[SourceReport]


def parse_candidates(text):
    """Extract valid ``ip:port`` entries from raw list text.

    Tolerates blank lines, surrounding whitespace, and junk lines. Octets
    must be 0-255 and the port 1-65535. Returns a set of strings.
    """
    found = set()
    for line in text.splitlines():
        match = _LINE_RE.match(line.strip())
        if not match:
            continue
        ip, port = match.group(1), int(match.group(2))
        if not 1 <= port <= 65535:
            continue
        if any(int(octet) > 255 for octet in ip.split(".")):
            continue
        found.add("%s:%d" % (ip, port))
    return found


def fetch_source(url, timeout=15.0, opener=None):
    """Download one source list and return its text. Raises on failure."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    open_fn = opener or urllib.request.urlopen
    with open_fn(request, timeout=timeout) as response:
        raw = response.read(MAX_SOURCE_BYTES + 1)
    if len(raw) > MAX_SOURCE_BYTES:
        raise ValueError("source response too large")
    return raw.decode("utf-8", errors="replace")


def collect(protocol, timeout=15.0, fetcher=None):
    """Fetch every source for ``protocol`` and merge unique candidates.

    ``fetcher(url, timeout) -> text`` is injectable for tests. Failed
    sources are recorded in the reports and skipped.
    """
    if protocol not in SOURCES:
        raise ValueError("unknown protocol: %s" % protocol)
    fetch = fetcher or fetch_source
    merged = set()
    reports = []
    for name, url in SOURCES[protocol]:
        try:
            text = fetch(url, timeout)
        except Exception as exc:  # network, HTTP, decode: skip this source
            reports.append(SourceReport(name, url, ok=False, error=str(exc)))
            continue
        found = parse_candidates(text)
        merged |= found
        reports.append(SourceReport(name, url, ok=True, candidates=len(found)))
    return FetchResult(candidates=sorted(merged), reports=reports)
