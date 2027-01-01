"""Health fix regression tests (Dec 29 2026): truncated history must not be reported CLEAN."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from pradar import rpc  # noqa: E402

WALLET = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


def sigs(n):
    return [{"signature": "sig%d" % i, "slot": 100 + i, "err": None} for i in range(n)]


class HistoryFix(unittest.TestCase):
    def run_fetch(self, plan):
        calls = []

        def f(url, body, timeout_ms):
            calls.append(url)
            single = body[0] if isinstance(body, list) else body
            ans = None
            for host, v in plan.items():
                if host in url:
                    ans = v
            if ans == "down":
                return 503, {"error": "down"}, False
            if single["method"] == "getSignaturesForAddress":
                return 200, {"jsonrpc": "2.0", "id": 1, "result": sigs(ans)}, False
            if isinstance(body, list):
                return 200, [{"jsonrpc": "2.0", "id": b["id"], "result": None} for b in body], False
            return 200, {"jsonrpc": "2.0", "id": 1, "result": None}, False

        try:
            rpc.fetch_recent_transfers(WALLET, {"fetchImpl": f, "retries": 1, "sleep": lambda s: None})
            return None, calls
        except rpc.RpcError as e:
            return e, calls

    def test_mainnet_first(self):
        _, calls = self.run_fetch({"mainnet-beta": 3})
        self.assertIn("mainnet-beta", calls[0])

    def test_mainnet_down_fallback_short_is_incomplete(self):
        err, _ = self.run_fetch({"mainnet-beta": "down", "publicnode": 1})
        self.assertIsNotNone(err)
        self.assertEqual(err.code, "incomplete_history")

    def test_mainnet_down_fallback_empty_is_incomplete(self):
        err, _ = self.run_fetch({"mainnet-beta": "down", "publicnode": 0})
        self.assertIsNotNone(err)
        self.assertEqual(err.code, "incomplete_history")

    def test_mainnet_short_is_real(self):
        err, _ = self.run_fetch({"mainnet-beta": 2})
        self.assertTrue(err is None or err.code != "incomplete_history", err)

    def test_fallback_full_window_accepted(self):
        err, _ = self.run_fetch({"mainnet-beta": "down", "publicnode": rpc.SCAN_SIGNATURE_LIMIT})
        self.assertTrue(err is None or err.code != "incomplete_history", err)


if __name__ == "__main__":
    unittest.main()
