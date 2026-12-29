import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from proxyforge import cli
from proxyforge.sources import FetchResult, SourceReport
from tests.fixture_servers import dead_address, http_proxy_server


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


class TestCliBasics(unittest.TestCase):
    def test_version(self):
        with self.assertRaises(SystemExit) as ctx:
            run_cli(["--version"])
        self.assertEqual(ctx.exception.code, 0)

    def test_help(self):
        with self.assertRaises(SystemExit) as ctx:
            run_cli(["--help"])
        self.assertEqual(ctx.exception.code, 0)

    def test_count_out_of_range_is_usage_error(self):
        with self.assertRaises(SystemExit) as ctx:
            run_cli(["--count", "0"])
        self.assertEqual(ctx.exception.code, 2)

    def test_workers_out_of_range_is_usage_error(self):
        with self.assertRaises(SystemExit) as ctx:
            run_cli(["fetch", "--workers", "9999"])
        self.assertEqual(ctx.exception.code, 2)

    def test_sources_lists_both_protocols(self):
        code, out, _ = run_cli(["sources"])
        self.assertEqual(code, 0)
        self.assertIn("http:", out)
        self.assertIn("socks5:", out)

    def test_sources_json(self):
        code, out, _ = run_cli(["sources", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertIn("http", data)
        self.assertIn("socks5", data)


class TestCheckCommand(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.output = os.path.join(self.tmp.name, "working.txt")

    def _write_input(self, lines):
        path = os.path.join(self.tmp.name, "in.txt")
        with open(path, "w") as fh:
            fh.write("\n".join(lines) + "\n")
        return path

    def test_saves_only_working_proxies(self):
        with http_proxy_server(200) as good, http_proxy_server(403) as bad:
            path = self._write_input([good.address, bad.address,
                                      dead_address(), "junk line"])
            code, out, _ = run_cli(["check", path, "-o", self.output,
                                    "--timeout", "3"])
        self.assertEqual(code, 0)
        with open(self.output) as fh:
            saved = fh.read().strip().splitlines()
        self.assertEqual(saved, [good.address])
        self.assertIn("working proxies    : 1", out)

    def test_with_latency_appends_ms(self):
        with http_proxy_server(200) as good:
            path = self._write_input([good.address])
            code, _, _ = run_cli(["check", path, "-o", self.output,
                                  "--timeout", "3", "--with-latency"])
        self.assertEqual(code, 0)
        with open(self.output) as fh:
            line = fh.read().strip()
        self.assertTrue(line.startswith(good.address))
        self.assertTrue(line.endswith("ms"))

    def test_json_summary(self):
        with http_proxy_server(200) as good:
            path = self._write_input([good.address, dead_address()])
            code, out, _ = run_cli(["check", path, "-o", self.output,
                                    "--timeout", "3", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["candidates_tested"], 2)
        self.assertEqual(data["working"], 1)
        self.assertEqual(data["proxies"][0]["proxy"], good.address)
        self.assertIsNotNone(data["fastest_ms"])

    def test_no_working_proxies_exit_1_and_empty_file(self):
        path = self._write_input([dead_address()])
        code, out, _ = run_cli(["check", path, "-o", self.output,
                                "--timeout", "2"])
        self.assertEqual(code, 1)
        with open(self.output) as fh:
            self.assertEqual(fh.read(), "")

    def test_missing_input_file_is_friendly_error(self):
        code, _, err = run_cli(["check", "/nonexistent/nope.txt"])
        self.assertEqual(code, 1)
        self.assertIn("cannot read", err)
        self.assertNotIn("Traceback", err)

    def test_input_without_candidates(self):
        path = self._write_input(["hello", "world"])
        code, _, err = run_cli(["check", path])
        self.assertEqual(code, 1)
        self.assertIn("no ip:port entries", err)


class TestFetchCommand(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.output = os.path.join(self.tmp.name, "proxies.txt")

    def _fake_collect(self, candidates):
        reports = [SourceReport("fake", "https://example.invalid", True,
                                len(candidates))]
        return FetchResult(candidates=sorted(candidates), reports=reports)

    def test_count_caps_candidates_tested(self):
        candidates = ["10.0.0.%d:8080" % i for i in range(50)]
        tested = {}

        def fake_validate(sample, **kwargs):
            tested["n"] = len(sample)
            return []

        with mock.patch.object(cli, "collect",
                               return_value=self._fake_collect(candidates)), \
                mock.patch.object(cli, "validate_many", fake_validate):
            code, _, err = run_cli(["fetch", "--count", "10",
                                    "-o", self.output])
        self.assertEqual(tested["n"], 10)
        self.assertEqual(code, 1)  # nothing working in the fake run
        self.assertIn("testing 10 random ones", err)

    def test_seed_makes_sampling_reproducible(self):
        candidates = ["10.0.0.%d:8080" % i for i in range(50)]
        samples = []

        def fake_validate(sample, **kwargs):
            samples.append(list(sample))
            return []

        for _ in range(2):
            with mock.patch.object(
                    cli, "collect",
                    return_value=self._fake_collect(candidates)), \
                    mock.patch.object(cli, "validate_many", fake_validate):
                run_cli(["fetch", "--count", "10", "--seed", "42",
                         "-o", self.output])
        self.assertEqual(samples[0], samples[1])

    def test_all_sources_failing_is_friendly_error(self):
        empty = FetchResult(candidates=[], reports=[
            SourceReport("fake", "https://example.invalid", False,
                         error="boom")])
        with mock.patch.object(cli, "collect", return_value=empty):
            code, _, err = run_cli(["fetch", "-o", self.output])
        self.assertEqual(code, 1)
        self.assertIn("no candidates fetched", err)

    def test_bare_invocation_means_fetch(self):
        candidates = ["10.0.0.1:8080"]
        with mock.patch.object(cli, "collect",
                               return_value=self._fake_collect(candidates)), \
                mock.patch.object(cli, "validate_many",
                                  return_value=[]):
            code, _, err = run_cli(["-o", self.output])
        self.assertIn("fetching http proxy candidates", err)
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
