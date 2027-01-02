"""Health fix regression tests (Dec 29 2026): a short signature list from a fallback endpoint is rejected."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from swc import rpc  # noqa: E402


class HistoryFix(unittest.TestCase):
    def call(self, plan, limit=50):
        calls = []

        def fake(url, payload=None, timeout=18):
            calls.append(url)
            ans = None
            for host, v in plan.items():
                if host in url:
                    ans = v
            if ans == "down":
                return 503, {"error": "down"}
            return 200, {"jsonrpc": "2.0", "id": 1, "result": [{"signature": "s%d" % i} for i in range(ans)]}

        orig = rpc.http_json
        rpc.http_json = fake
        try:
            return rpc.get_signatures_for_address("JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN", limit), calls, None
        except rpc.RpcError as e:
            return None, calls, e
        finally:
            rpc.http_json = orig

    def test_mainnet_first(self):
        res, calls, err = self.call({"mainnet-beta": 3})
        self.assertIsNone(err)
        self.assertIn("mainnet-beta", calls[0])
        self.assertEqual(len(res), 3)

    def test_fallback_short_is_could_not_check(self):
        res, calls, err = self.call({"mainnet-beta": "down", "publicnode": 2})
        self.assertIsNone(res)
        self.assertIsNotNone(err)
        self.assertEqual(err.kind, "incomplete_history")
        self.assertEqual(len(calls), 2)

    def test_fallback_full_window_accepted(self):
        res, calls, err = self.call({"mainnet-beta": "down", "publicnode": 50})
        self.assertIsNone(err)
        self.assertEqual(len(res), 50)


if __name__ == "__main__":
    unittest.main()
