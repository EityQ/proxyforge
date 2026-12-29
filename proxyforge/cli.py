"""proxyforge command line interface.

Default flow (``proxyforge`` or ``proxyforge fetch``): pull candidate
proxies from public lists, randomly sample up to --count of them (3000 by
default), validate each with a real request, and save only the working
ones - fastest first - to a text file.
"""

import argparse
import json
import random
import statistics
import sys

from . import __version__
from .sources import PROTOCOLS, SOURCES, collect, parse_candidates
from .validate import DEFAULT_TEST_URL, validate_many

MAX_COUNT = 20000
MAX_WORKERS = 500


def _bounded_int(low, high, name):
    def parse(value):
        try:
            number = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError("%s must be an integer" % name)
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(
                "%s must be between %d and %d" % (name, low, high))
        return number
    return parse


def _bounded_float(low, high, name):
    def parse(value):
        try:
            number = float(value)
        except ValueError:
            raise argparse.ArgumentTypeError("%s must be a number" % name)
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(
                "%s must be between %s and %s" % (name, low, high))
        return number
    return parse


def _add_validation_args(parser):
    parser.add_argument(
        "--protocol", choices=PROTOCOLS, default="http",
        help="proxy protocol to fetch/test (default: http)")
    parser.add_argument(
        "--workers", type=_bounded_int(1, MAX_WORKERS, "workers"),
        default=100, help="concurrent validation threads, 1-500 "
        "(default: 100)")
    parser.add_argument(
        "--timeout", type=_bounded_float(0.5, 30.0, "timeout"), default=5.0,
        help="per-proxy timeout in seconds, 0.5-30 (default: 5)")
    parser.add_argument(
        "--test-url", default=DEFAULT_TEST_URL,
        help="URL requested through each proxy to prove it works "
        "(default: %(default)s)")
    parser.add_argument(
        "--expect-status", type=_bounded_int(100, 599, "expect-status"),
        default=200, help="HTTP status that counts as working "
        "(default: 200)")
    parser.add_argument(
        "--output", "-o", default="proxies.txt",
        help="file to save working proxies to (default: proxies.txt)")
    parser.add_argument(
        "--with-latency", action="store_true",
        help="append each proxy's latency in ms in the output file")
    parser.add_argument(
        "--json", action="store_true",
        help="print the summary and working proxies as JSON")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="proxyforge",
        description="Fetch public proxies, validate up to --count random "
        "candidates with real requests, and save only the working ones "
        "sorted by latency.",
        epilog="examples:\n"
        "  proxyforge                     test up to 3000 random HTTP "
        "proxies, save working ones to proxies.txt\n"
        "  proxyforge --count 500 -o fast.txt\n"
        "  proxyforge --protocol socks5 --workers 200\n"
        "  proxyforge check mylist.txt    re-validate proxies from a file\n"
        "  proxyforge sources             list the public sources used",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version",
                        version="proxyforge %s" % __version__)
    sub = parser.add_subparsers(dest="command")

    fetch = sub.add_parser(
        "fetch", help="fetch candidates, validate, save working proxies "
        "(default command)",
        description="Fetch candidate proxies from public lists, randomly "
        "sample up to --count of them, validate each one, and save only "
        "the working proxies to the output file.")
    fetch.add_argument(
        "--count", type=_bounded_int(1, MAX_COUNT, "count"), default=3000,
        help="maximum number of random candidates to test "
        "(default: 3000); the output file holds only the valid ones "
        "found within those")
    fetch.add_argument(
        "--seed", type=int, default=None,
        help="random seed for reproducible sampling (default: random "
        "every run)")
    _add_validation_args(fetch)

    check = sub.add_parser(
        "check", help="validate proxies listed in a file, save working ones",
        description="Read ip:port lines from a file, validate each proxy, "
        "and save only the working ones.")
    check.add_argument("input", help="text file with one ip:port per line")
    _add_validation_args(check)

    sources = sub.add_parser(
        "sources", help="list the public proxy sources used")
    sources.add_argument("--json", action="store_true",
                         help="print sources as JSON")
    return parser


def _progress_printer(enabled):
    state = {"last": 0}

    def progress(done, total, working):
        if not enabled:
            return
        step = max(1, total // 20)
        if done == total or done - state["last"] >= step:
            state["last"] = done
            print("  tested %d/%d, working so far: %d" % (done, total,
                  working), file=sys.stderr)
    return progress


def _save(results, output, with_latency):
    lines = []
    for result in results:
        if with_latency and result.latency_ms is not None:
            lines.append("%s  %.0fms" % (result.proxy, result.latency_ms))
        else:
            lines.append(result.proxy)
    with open(output, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
        if lines:
            handle.write("\n")


def _report(args, fetched, tested, working, source_reports=None):
    latencies = [r.latency_ms for r in working if r.latency_ms is not None]
    summary = {
        "protocol": args.protocol,
        "candidates_fetched": fetched,
        "candidates_tested": tested,
        "working": len(working),
        "output": args.output,
        "fastest_ms": round(min(latencies), 1) if latencies else None,
        "median_ms": (round(statistics.median(latencies), 1)
                      if latencies else None),
    }
    if source_reports is not None:
        summary["sources"] = [
            {"name": r.name, "url": r.url, "ok": r.ok,
             "candidates": r.candidates, "error": r.error or None}
            for r in source_reports
        ]
    if args.json:
        summary["proxies"] = [r.to_dict() for r in working]
        print(json.dumps(summary, indent=2))
        return
    print("")
    print("candidates fetched : %d" % fetched)
    print("candidates tested  : %d" % tested)
    print("working proxies    : %d" % len(working))
    if latencies:
        print("fastest latency    : %.0f ms" % min(latencies))
        print("median latency     : %.0f ms" % statistics.median(latencies))
    print("saved to           : %s" % args.output)
    if working:
        print("")
        print("fastest working proxies:")
        for result in working[:10]:
            print("  %-21s %6.0f ms" % (result.proxy, result.latency_ms))


def _validate_and_save(args, candidates, fetched, source_reports=None):
    print("validating %d %s candidates (%d workers, %.1fs timeout)..."
          % (len(candidates), args.protocol, args.workers, args.timeout),
          file=sys.stderr)
    working = validate_many(
        candidates, protocol=args.protocol, test_url=args.test_url,
        timeout=args.timeout, expect_status=args.expect_status,
        workers=args.workers, progress=_progress_printer(True))
    try:
        _save(working, args.output, args.with_latency)
    except OSError as exc:
        print("error: cannot write %s: %s" % (args.output, exc),
              file=sys.stderr)
        return 1
    _report(args, fetched, len(candidates), working, source_reports)
    return 0 if working else 1


def cmd_fetch(args):
    print("fetching %s proxy candidates from %d public sources..."
          % (args.protocol, len(SOURCES[args.protocol])), file=sys.stderr)
    result = collect(args.protocol)
    for report in result.reports:
        if report.ok:
            print("  %-24s %5d candidates" % (report.name,
                  report.candidates), file=sys.stderr)
        else:
            print("  %-24s FAILED (%s)" % (report.name, report.error),
                  file=sys.stderr)
    if not result.candidates:
        print("error: no candidates fetched; every source failed or was "
              "empty", file=sys.stderr)
        return 1
    rng = random.Random(args.seed)
    sample = result.candidates
    if len(sample) > args.count:
        sample = rng.sample(sample, args.count)
    else:
        rng.shuffle(sample)
    print("%d unique candidates; testing %d random ones "
          "(only valid proxies are saved)"
          % (len(result.candidates), len(sample)), file=sys.stderr)
    return _validate_and_save(args, sample, len(result.candidates),
                              result.reports)


def cmd_check(args):
    try:
        with open(args.input, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError as exc:
        print("error: cannot read %s: %s" % (args.input, exc),
              file=sys.stderr)
        return 1
    candidates = sorted(parse_candidates(text))
    if not candidates:
        print("error: no ip:port entries found in %s" % args.input,
              file=sys.stderr)
        return 1
    print("found %d candidates in %s" % (len(candidates), args.input),
          file=sys.stderr)
    return _validate_and_save(args, candidates, len(candidates))


def cmd_sources(args):
    if args.json:
        print(json.dumps(
            {proto: [{"name": name, "url": url} for name, url in entries]
             for proto, entries in SOURCES.items()}, indent=2))
        return 0
    for protocol, entries in SOURCES.items():
        print("%s:" % protocol)
        for name, url in entries:
            print("  %-24s %s" % (name, url))
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # Bare `proxyforge` and `proxyforge --count 500` mean the fetch flow.
    if not argv or argv[0].startswith("-"):
        if argv and argv[0] in ("-h", "--help", "--version"):
            pass  # let the top-level parser handle these
        else:
            argv = ["fetch"] + argv
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "fetch":
        return cmd_fetch(args)
    if args.command == "check":
        return cmd_check(args)
    if args.command == "sources":
        return cmd_sources(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
