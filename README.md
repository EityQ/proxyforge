<div align="center">

# proxyforge

**Fetch public proxies, test up to 3000 random candidates with real requests, save only the ones that actually work.**

![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/Dependencies-none-2EA44F?style=flat-square)
![Tests](https://img.shields.io/badge/Tests-39%2F39%20passing-2EA44F?style=flat-square)
![License](https://img.shields.io/badge/License-MIT-58A6FF?style=flat-square)

</div>

Public proxy lists are mostly dead entries. proxyforge pulls candidates
from several maintained public lists, randomly samples up to `--count`
of them (3000 by default), and validates every sampled candidate with a
real HTTP request through the proxy. Only proxies that return the
expected response are saved, fastest first, one `ip:port` per line.
Pure Python standard library, nothing to install.

## How it works

1. **Fetch** candidate `ip:port` entries from public lists
   (TheSpeedX/PROXY-List, monosans/proxy-list, ProxyScrape,
   hookzof/socks5_list). A source that fails is skipped and reported;
   the rest still produce candidates.
2. **Sample** up to `--count` candidates at random. `--count` is the
   maximum number *tested*, not the number saved. Sampling is random
   every run (`--seed` makes it reproducible).
3. **Validate** each candidate concurrently: TCP connect latency
   (the "ping") plus a real HTTP GET through the proxy to a test URL.
   A proxy counts as working only if that request returns the expected
   status. An open port alone proves nothing.
4. **Save** only the valid proxies to a text file, sorted by latency,
   and print a summary: fetched, tested, working, fastest and median
   latency.

Expect the output file to hold far fewer proxies than the number
tested. That is the point: the lists are full of dead entries, and
proxyforge keeps only the ones proven working at test time.

## Quick start

```bash
git clone https://github.com/EityQ/proxyforge
cd proxyforge

# Test up to 3000 random HTTP proxies, save working ones to proxies.txt
python3 -m proxyforge

# Smaller/faster run, custom output file
python3 -m proxyforge --count 500 -o fast.txt

# SOCKS5 instead of HTTP
python3 -m proxyforge --protocol socks5 --count 1000

# Re-validate a list you already have
python3 -m proxyforge check mylist.txt -o working.txt
```

## Example output

A real fetch run (candidate counts vary as the lists update):

```text
$ python3 -m proxyforge --count 300
fetching http proxy candidates from 3 public sources...
  TheSpeedX/PROXY-List      2347 candidates
  monosans/proxy-list       1011 candidates
  ProxyScrape API            619 candidates
3737 unique candidates; testing 300 random ones (only valid proxies are saved)
validating 300 http candidates (100 workers, 5.0s timeout)...
```

And a real validation summary, captured against local fixture proxies
(loopback addresses; on a normal connection these are the public
proxies that passed):

```text
$ python3 -m proxyforge check candidates.txt -o working.txt
found 4 candidates in candidates.txt
validating 4 http candidates (100 workers, 3.0s timeout)...
  tested 4/4, working so far: 2

candidates fetched : 4
candidates tested  : 4
working proxies    : 2
fastest latency    : 6 ms
median latency     : 6 ms
saved to           : working.txt

fastest working proxies:
  127.0.0.1:46281            6 ms
  127.0.0.1:43169            6 ms
```

The saved file is plain text, one working proxy per line, fastest
first.

## Commands and flags

| Command / flag | What it does |
| --- | --- |
| `proxyforge` / `proxyforge fetch` | Fetch, sample, validate, save (default) |
| `proxyforge check FILE` | Validate `ip:port` lines from a file, save working ones |
| `proxyforge sources` | List the public sources used |
| `--count N` | Max random candidates to test, 1-20000 (default 3000) |
| `--protocol http\|socks5` | Proxy protocol (default http) |
| `--workers N` | Concurrent validation threads, 1-500 (default 100) |
| `--timeout S` | Per-proxy timeout in seconds, 0.5-30 (default 5) |
| `-o, --output FILE` | Where working proxies are saved (default proxies.txt) |
| `--with-latency` | Append each proxy's latency in ms in the output file |
| `--test-url URL` | URL requested through each proxy (default http://example.com/) |
| `--expect-status N` | HTTP status that counts as working (default 200) |
| `--seed N` | Reproducible random sampling |
| `--json` | Summary and working proxies as JSON |
| `--version` | Print version |

Exit codes: `0` at least one working proxy saved, `1` runtime error or
none working, `2` usage error.

## Legitimate uses and honest limits

Good uses: testing how your own app behaves behind proxies, checking
proxy health, research, and learning how HTTP/SOCKS5 proxying works.

Read this before using the output:

- **Free public proxies are untrusted.** Whoever runs one can see and
  modify unencrypted traffic passing through it. Never send passwords,
  session cookies, banking, or anything sensitive through them.
- **Working now is not working later.** Public proxies die constantly.
  A proxy validated a minute ago may already be gone; re-run `check`
  before relying on a saved list.
- **Validation is one request.** proxyforge proves a proxy forwarded
  one HTTP GET to the test URL with the expected status. It does not
  check anonymity level, HTTPS CONNECT support, speed under load, or
  whether the proxy logs traffic.
- **Respect the sources.** Lists are fetched once per run with an
  identifying User-Agent. Do not hammer them in a tight loop, and
  follow each source's terms.
- **Your network may block this.** Some networks and sandboxes block
  direct TCP connections to arbitrary hosts, in which case every
  candidate fails validation even though fetching works.

## Tests

Full list of every test case: [TESTS.md](TESTS.md)

```bash
python3 -m unittest discover -s tests -t .
```

39/39 tests passing. Tests run fully offline against local fixture
servers that stand in for working, broken, and SOCKS5 proxies; no test
depends on the live internet.

## Project layout

```text
proxyforge/
  sources.py    public list sources, fetching, candidate parsing
  validate.py   TCP ping + real request validation, HTTP and SOCKS5
  cli.py        fetch / check / sources commands
tests/
  fixture_servers.py   local fake proxies for offline tests
  test_sources.py
  test_validate.py
  test_cli.py
```

## Roadmap

- HTTPS CONNECT validation for HTTP proxies
- Anonymity check (does the proxy leak your IP in headers?)
- Country/ASN enrichment for saved proxies
- `--min-working` early-stop once enough working proxies are found

Found a bug? DM `80qo` on Discord.

---

Built by EityQ. Discord: `80qo`
