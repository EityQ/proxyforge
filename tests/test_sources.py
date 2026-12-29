import unittest

from proxyforge.sources import SOURCES, collect, parse_candidates


class TestParseCandidates(unittest.TestCase):
    def test_parses_ip_port_lines(self):
        text = "1.2.3.4:8080\n5.6.7.8:3128\n"
        self.assertEqual(parse_candidates(text),
                         {"1.2.3.4:8080", "5.6.7.8:3128"})

    def test_ignores_junk_blank_and_whitespace(self):
        text = "\n  1.2.3.4:8080  \nnot a proxy\n# comment\n1.2.3.4\n"
        self.assertEqual(parse_candidates(text), {"1.2.3.4:8080"})

    def test_rejects_bad_octets_and_ports(self):
        text = "999.1.1.1:8080\n1.2.3.4:0\n1.2.3.4:70000\n1.2.3.4:80\n"
        self.assertEqual(parse_candidates(text), {"1.2.3.4:80"})

    def test_dedupes(self):
        self.assertEqual(parse_candidates("1.1.1.1:80\n1.1.1.1:80\n"),
                         {"1.1.1.1:80"})

    def test_empty_text(self):
        self.assertEqual(parse_candidates(""), set())


class TestCollect(unittest.TestCase):
    def test_merges_and_dedupes_across_sources(self):
        lists = iter(["1.1.1.1:80\n2.2.2.2:80\n", "2.2.2.2:80\n3.3.3.3:80\n",
                      "4.4.4.4:80\n"])
        result = collect("http", fetcher=lambda url, timeout: next(lists))
        self.assertEqual(result.candidates,
                         ["1.1.1.1:80", "2.2.2.2:80", "3.3.3.3:80",
                          "4.4.4.4:80"])
        self.assertTrue(all(r.ok for r in result.reports))

    def test_failed_source_is_skipped_and_reported(self):
        calls = {"n": 0}

        def flaky(url, timeout):
            calls["n"] += 1
            if calls["n"] == 1:
                raise OSError("connection reset")
            return "9.9.9.9:8080\n"

        result = collect("http", fetcher=flaky)
        self.assertEqual(result.candidates, ["9.9.9.9:8080"])
        self.assertFalse(result.reports[0].ok)
        self.assertIn("connection reset", result.reports[0].error)
        self.assertTrue(result.reports[1].ok)

    def test_unknown_protocol_raises(self):
        with self.assertRaises(ValueError):
            collect("gopher", fetcher=lambda url, timeout: "")

    def test_sources_cover_http_and_socks5(self):
        self.assertIn("http", SOURCES)
        self.assertIn("socks5", SOURCES)
        for entries in SOURCES.values():
            self.assertGreaterEqual(len(entries), 2)
            for _name, url in entries:
                self.assertTrue(url.startswith("https://"))


if __name__ == "__main__":
    unittest.main()
