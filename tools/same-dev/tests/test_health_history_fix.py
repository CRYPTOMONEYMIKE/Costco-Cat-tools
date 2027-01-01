"""Health fix regression tests (Dec 29 2026): a short creator history from Pocket is not treated as complete."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from samedev import net, scan  # noqa: E402

DEV = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"


class HistoryFix(unittest.TestCase):
    def setUp(self):
        self.orig_req = net.rpc_request
        self.orig_eps = net.rpc_endpoints

    def tearDown(self):
        net.rpc_request = self.orig_req
        net.rpc_endpoints = self.orig_eps

    def setup_net(self, plan):
        net.rpc_endpoints = lambda: [net.MAINNET_RPC, net.POCKET_RPC]

        def req(url, method, params, *a, **k):
            for host, v in plan.items():
                if host in url:
                    if v == "down":
                        raise net.RpcError("down", True)
                    if method == "getSignaturesForAddress":
                        return [{"signature": "s%d" % i, "err": None} for i in range(v)]
                    return None
            raise net.RpcError("down", True)
        net.rpc_request = req

    def test_mainnet_first(self):
        self.assertEqual(net.PUBLIC_RPCS[0], net.MAINNET_RPC)

    def test_mainnet_down_pocket_short_not_complete(self):
        self.setup_net({"mainnet-beta": "down", "pocket": 34})
        f = scan.funding_wallet(DEV)
        self.assertFalse(f["complete"])
        self.assertFalse(f["checked"])
        self.assertIsNone(f["funder"])
        self.assertEqual(f["note"], "history lookup incomplete")

    def test_mainnet_short_is_real_history(self):
        self.setup_net({"mainnet-beta": 34})
        f = scan.funding_wallet(DEV)
        self.assertTrue(f["complete"])
        self.assertTrue(f["checked"])

    def test_pocket_full_page_then_mainnet_end(self):
        self.setup_net({"mainnet-beta": "down", "pocket": scan.SIG_PAGE})
        f = scan.funding_wallet(DEV)
        # full pages are fine; the loop ends after MAX_SIG_PAGES as incomplete by length, not by the guard
        self.assertTrue(f["checked"])
        self.assertFalse(f["complete"])


if __name__ == "__main__":
    unittest.main()
