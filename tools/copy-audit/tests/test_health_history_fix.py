"""Health fix regression tests (Dec 29 2026): truncated public RPC history must not look like an empty wallet."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from caudit import net  # noqa: E402
from caudit import solana_scan as SS  # noqa: E402

WALLET = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


def sig(i):
    return {"signature": "sig%d" % i, "slot": 1000 + i, "err": None, "blockTime": 1798000000 + i}


class FakeRpc:
    """Stands in for net.rpc_post_json. plan maps a host substring to a signatures list or an HTTP status."""

    def __init__(self, plan):
        self.plan = plan
        self.calls = []

    def __call__(self, url, payload):
        self.calls.append((url, payload["method"]))
        ans = None
        for host, v in self.plan.items():
            if host in url:
                ans = v
        if isinstance(ans, int):
            return net.HttpResult(ans, {"error": "down"})
        if payload["method"] == "getSignaturesForAddress":
            return net.HttpResult(200, {"jsonrpc": "2.0", "id": 1, "result": list(ans or [])})
        return net.HttpResult(200, {"jsonrpc": "2.0", "id": 1, "result": None})


class HistoryFix(unittest.TestCase):
    def setUp(self):
        self.orig = net.rpc_post_json
        self.orig_sleep = SS.SLEEP_IMPL
        SS.SLEEP_IMPL = lambda ms: None
        SS.RPC_IMPL = None

    def tearDown(self):
        net.rpc_post_json = self.orig
        SS.SLEEP_IMPL = self.orig_sleep
        SS.RPC_IMPL = None

    def scan(self, plan):
        fake = FakeRpc(plan)
        net.rpc_post_json = fake
        try:
            SS.scan_wallet(WALLET)
            return None, fake
        except SS.ScanError as e:
            return e, fake

    def test_mainnet_is_tried_first(self):
        self.assertEqual(SS.RPCS[0], SS.MAINNET_RPC)
        _, fake = self.scan({"mainnet-beta": [sig(i) for i in range(60)]})
        self.assertIn("mainnet-beta", fake.calls[0][0])

    def test_mainnet_down_and_fallback_short_is_an_error_not_empty(self):
        err, fake = self.scan({"mainnet-beta": 503, "publicnode": [sig(0)]})
        self.assertIsNotNone(err)
        self.assertEqual(err.code, "rpc")
        self.assertIn("incomplete", str(err))

    def test_mainnet_down_and_fallback_empty_is_an_error_not_empty(self):
        err, _ = self.scan({"mainnet-beta": 503, "publicnode": []})
        self.assertIsNotNone(err)
        self.assertEqual(err.code, "rpc")

    def test_mainnet_short_answer_is_real_history(self):
        err, _ = self.scan({"mainnet-beta": []})
        self.assertIsNotNone(err)
        self.assertEqual(err.code, "empty")

    def test_fallback_full_window_is_accepted(self):
        err, fake = self.scan({"mainnet-beta": 503, "publicnode": [sig(i) for i in range(60)]})
        # Full window from the fallback is fine; the scan goes on (transactions come back null here).
        self.assertTrue(err is None or err.code != "rpc" or "incomplete" not in str(err))
        self.assertTrue(any(m == "getTransaction" for _, m in fake.calls))


if __name__ == "__main__":
    unittest.main()
