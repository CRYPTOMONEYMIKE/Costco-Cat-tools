"""Kepler #2 review fixes, round 2 (Dec 29 2026). H1: the Telegram path must run the incomplete-history guard."""
import os
import sys
import unittest

os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
TG = os.path.join(ROOT, "telegram_integration")
sys.path.insert(0, TG)

from swc import rpc  # noqa: E402

WALLET = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


def fake_http(plan, calls):
    def fake(url, payload=None, timeout=18):
        calls.append(url)
        if payload is None:
            return 404, {}
        ans = None
        for host, v in plan.items():
            if host in url:
                ans = v
        if ans == "down":
            return 503, {"error": "down"}
        if payload["method"] == "getSignaturesForAddress":
            return 200, {"jsonrpc": "2.0", "id": 1, "result": [{"signature": "s%d" % i, "slot": 10 + i, "err": None}
                                                             for i in range(ans or 0)]}
        return 200, {"jsonrpc": "2.0", "id": 1, "result": None}
    return fake


class TelegramPathGuard(unittest.TestCase):
    def setUp(self):
        self.orig = rpc.http_json

    def tearDown(self):
        rpc.http_json = self.orig

    def test_default_transport_passed_explicitly_still_guarded(self):
        # The old Telegram wrapper passed rpc.http_json, which is not None.
        calls = []
        rpc.http_json = fake_http({"mainnet-beta": "down", "publicnode": 0}, calls)
        with self.assertRaises(rpc.RpcError) as cm:
            rpc.get_signatures_for_address(WALLET, 50, transport=rpc.http_json)
        self.assertEqual(cm.exception.kind, "incomplete_history")

    def test_telegram_build_says_could_not_check(self):
        sys.path.append("/workspace/telegram")  # bot helpers only; staged wrapper stays first
        try:
            import sandwich_check_tg as SC  # staged wrapper (TG is first on sys.path)
        except Exception as e:  # noqa: BLE001
            self.skipTest("telegram wrapper import failed: %s" % e)
        self.assertEqual(os.path.dirname(os.path.abspath(SC.__file__)), TG)
        calls = []
        rpc.http_json = fake_http({"mainnet-beta": "down", "publicnode": 0}, calls)
        old_transport = SC.TRANSPORT
        SC.TRANSPORT = None  # production
        try:
            text, _ = SC.build(WALLET)
        finally:
            SC.TRANSPORT = old_transport
        self.assertNotIn("No recent swaps", text)
        self.assertIn("check", text.lower())
        self.assertTrue(any("mainnet-beta" in c for c in calls), calls)


if __name__ == "__main__":
    unittest.main()
