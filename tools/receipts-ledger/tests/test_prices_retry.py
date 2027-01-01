"""KEP-549: price lookup retries, skip-on-failure, and GeckoTerminal fallback."""
import os
import sys
import unittest
from unittest import mock

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from rledger import prices as P  # noqa: E402

MINT = "GgN3jfbg75SiW4qJKmak4VJrnWQvQdnUmN4NLHW5pump"
POOL = "H1QVnd87qcBnp2v9uTpR3qw43egVrwHxoSxXzNu7UJBL"


class Resp:
    def __init__(self, status=200, payload=None, headers=None):
        self.status_code = status
        self._payload = payload if payload is not None else {}
        self.headers = headers or {}

    def json(self):
        return self._payload


DS_OK = {"pairs": [{"chainId": "solana", "pairAddress": POOL, "baseToken": {"address": MINT},
                    "priceUsd": "0.5", "fdv": 1000, "liquidity": {"usd": 50}, "pairCreatedAt": 1794192041000}]}
GT_OK = {"data": [{"attributes": {"address": POOL, "reserve_in_usd": "10", "base_token_price_usd": "0.25",  # nosec B105 - price fixture
                                  "fdv_usd": "900", "pool_created_at": "2026-11-09T02:40:42Z"},
                   "relationships": {"base_token": {"data": {"id": "solana_" + MINT}}}}]}


_REAL = (P.dexscreener, P.gt_ohlcv)


class PriceRetryTests(unittest.TestCase):
    def setUp(self):
        # other test modules swap P.dexscreener for fakes; test the real functions here
        self._saved = (P.dexscreener, P.gt_ohlcv)
        P.dexscreener, P.gt_ohlcv = _REAL
        self.sleep = mock.patch.object(P.time, "sleep").start()
        P._host_fails.clear()
        self.addCleanup(mock.patch.stopall)

    def tearDown(self):
        P.dexscreener, P.gt_ohlcv = self._saved

    def test_ssl_eof_then_success_is_retried(self):
        err = requests.exceptions.SSLError("EOF occurred in violation of protocol")
        with mock.patch.object(P.requests, "get", side_effect=[err, Resp(200, {"ok": 1})]) as g:
            self.assertEqual(P._get("https://x"), {"ok": 1})
        self.assertEqual(g.call_count, 2)
        self.assertTrue(self.sleep.called)

    def test_persistent_network_error_returns_none_not_raise(self):
        err = requests.exceptions.ConnectionError("reset")
        with mock.patch.object(P.requests, "get", side_effect=err) as g:
            self.assertIsNone(P._get("https://x"))
        self.assertEqual(g.call_count, P.ATTEMPTS)

    def test_429_and_503_retried_then_ok(self):
        with mock.patch.object(P.requests, "get", side_effect=[Resp(429), Resp(503), Resp(200, {"a": 1})]) as g:
            self.assertEqual(P._get("https://x"), {"a": 1})
        self.assertEqual(g.call_count, 3)

    def test_404_not_retried(self):
        with mock.patch.object(P.requests, "get", return_value=Resp(404)) as g:
            self.assertIsNone(P._get("https://x"))
        self.assertEqual(g.call_count, 1)

    def test_dexscreener_down_falls_back_to_geckoterminal(self):
        err = requests.exceptions.SSLError("EOF")

        def fake(url, params=None, headers=None, timeout=None):
            if "dexscreener" in url:
                raise err
            return Resp(200, GT_OK)
        with mock.patch.object(P.requests, "get", side_effect=fake):
            d = P.dexscreener(MINT)
        self.assertEqual(d["pool"], POOL)
        self.assertEqual(d["price"], 0.25)
        self.assertEqual(d["fdv"], 900.0)

    def test_dexscreener_ok_does_not_call_fallback(self):
        with mock.patch.object(P.requests, "get", return_value=Resp(200, DS_OK)) as g:
            d = P.dexscreener(MINT)
        self.assertEqual(d["price"], 0.5)
        self.assertEqual(g.call_count, 1)

    def test_both_sources_down_returns_none(self):
        with mock.patch.object(P.requests, "get", side_effect=requests.exceptions.SSLError("EOF")):
            self.assertIsNone(P.dexscreener(MINT))


    def test_host_skipped_after_five_failures(self):
        err = requests.exceptions.SSLError("EOF")
        with mock.patch.object(P.requests, "get", side_effect=err) as g:
            for _ in range(P.HOST_MAX_FAILS + 3):
                self.assertIsNone(P._get("https://api.dexscreener.com/x"))
        self.assertEqual(g.call_count, P.HOST_MAX_FAILS * P.ATTEMPTS)
        # other hosts still work, so the GeckoTerminal fallback is used
        with mock.patch.object(P.requests, "get", return_value=Resp(200, GT_OK)):
            d = P.dexscreener(MINT)
        self.assertEqual(d["pool"], POOL)

    def test_success_resets_count(self):
        err = requests.exceptions.SSLError("EOF")
        with mock.patch.object(P.requests, "get", side_effect=[err] * 4 + [Resp(200, {"a": 1})]):
            self.assertIsNone(P._get("https://h.example/x"))
            self.assertEqual(P._get("https://h.example/x"), {"a": 1})
        self.assertEqual(P._host_fails["h.example"], 0)


if __name__ == "__main__":
    unittest.main()
