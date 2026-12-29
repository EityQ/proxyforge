import unittest

from proxyforge.validate import ProxyResult, validate_many, validate_one
from tests.fixture_servers import (dead_address, garbage_server,
                                   http_proxy_server, socks5_proxy_server)


class TestValidateOneHttp(unittest.TestCase):
    def test_working_http_proxy(self):
        with http_proxy_server(200) as server:
            result = validate_one(server.address, "http",
                                  "http://example.com/", timeout=3)
        self.assertTrue(result.ok)
        self.assertEqual(result.status, 200)
        self.assertIsNotNone(result.ping_ms)
        self.assertIsNotNone(result.latency_ms)
        self.assertGreaterEqual(result.latency_ms, result.ping_ms)

    def test_sends_absolute_form_request(self):
        with http_proxy_server(200) as server:
            validate_one(server.address, "http",
                         "http://example.com/page?x=1", timeout=3)
        self.assertTrue(server.requests)
        self.assertTrue(
            server.requests[0].startswith(
                "GET http://example.com/page?x=1 HTTP/1.1"))

    def test_wrong_status_is_not_working(self):
        with http_proxy_server(403) as server:
            result = validate_one(server.address, "http",
                                  "http://example.com/", timeout=3)
        self.assertFalse(result.ok)
        self.assertEqual(result.status, 403)
        self.assertIn("403", result.error)

    def test_expected_status_is_configurable(self):
        with http_proxy_server(204) as server:
            result = validate_one(server.address, "http",
                                  "http://example.com/", timeout=3,
                                  expect_status=204)
        self.assertTrue(result.ok)

    def test_garbage_response_is_not_working(self):
        with garbage_server() as server:
            result = validate_one(server.address, "http",
                                  "http://example.com/", timeout=3)
        self.assertFalse(result.ok)
        self.assertIn("status line", result.error)

    def test_dead_proxy_reports_error_not_exception(self):
        result = validate_one(dead_address(), "http",
                              "http://example.com/", timeout=2)
        self.assertFalse(result.ok)
        self.assertTrue(result.error)


class TestValidateOneSocks5(unittest.TestCase):
    def test_working_socks5_proxy(self):
        with socks5_proxy_server(200) as server:
            result = validate_one(server.address, "socks5",
                                  "http://example.com/", timeout=3)
        self.assertTrue(result.ok)
        self.assertEqual(result.status, 200)

    def test_socks5_sends_origin_form_request(self):
        with socks5_proxy_server(200) as server:
            validate_one(server.address, "socks5",
                         "http://example.com/path", timeout=3)
        http_requests = [r for r in server.requests if r.startswith("GET")]
        self.assertTrue(http_requests)
        self.assertTrue(http_requests[0].startswith("GET /path HTTP/1.1"))

    def test_http_server_is_not_a_socks5_proxy(self):
        with http_proxy_server(200) as server:
            result = validate_one(server.address, "socks5",
                                  "http://example.com/", timeout=3)
        self.assertFalse(result.ok)


class TestValidateMany(unittest.TestCase):
    def test_keeps_only_working_sorted_by_latency(self):
        def fake(proxy, protocol, test_url, timeout, expect_status):
            latency = {"a:1": 50.0, "b:2": 10.0, "c:3": None}[proxy]
            return ProxyResult(proxy=proxy, protocol=protocol,
                               ok=latency is not None, latency_ms=latency)

        working = validate_many(["a:1", "b:2", "c:3"], validator=fake)
        self.assertEqual([r.proxy for r in working], ["b:2", "a:1"])

    def test_progress_callback_counts(self):
        seen = []

        def fake(proxy, protocol, test_url, timeout, expect_status):
            return ProxyResult(proxy=proxy, protocol=protocol, ok=True,
                               latency_ms=1.0)

        validate_many(["a:1", "b:2"], validator=fake,
                      progress=lambda d, t, w: seen.append((d, t, w)))
        self.assertEqual(seen[-1], (2, 2, 2))

    def test_empty_input(self):
        self.assertEqual(validate_many([]), [])

    def test_real_fixtures_mixed(self):
        with http_proxy_server(200) as good, http_proxy_server(500) as bad:
            working = validate_many(
                [good.address, bad.address, dead_address()],
                "http", "http://example.com/", timeout=3, workers=3)
        self.assertEqual([r.proxy for r in working], [good.address])


class TestProxyResultDict(unittest.TestCase):
    def test_to_dict_rounds_and_nulls(self):
        result = ProxyResult(proxy="1.2.3.4:80", protocol="http", ok=True,
                             ping_ms=12.34, latency_ms=56.78, status=200)
        data = result.to_dict()
        self.assertEqual(data["ping_ms"], 12.3)
        self.assertEqual(data["latency_ms"], 56.8)
        self.assertIsNone(data["error"])


if __name__ == "__main__":
    unittest.main()
