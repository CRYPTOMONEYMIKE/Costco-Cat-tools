"""Health fix regression tests (Dec 29 2026): short pool history from PublicNode/Pocket is not judged."""
import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from lpwatch import net, scan  # noqa: E402


class HistoryFix(unittest.TestCase):
    def setUp(self):
        self.orig_req = net.rpc_request
        self.orig_eps = net.rpc_endpoints

    def tearDown(self):
        net.rpc_request = self.orig_req
        net.rpc_endpoints = self.orig_eps

    def setup_net(self, plan):
        eps = [net.MAINNET_RPC, "https://solana-rpc.publicnode.com", net.POCKET_RPC]
        net.rpc_endpoints = lambda: eps

        def req(url, method, params, retries=2, sleep=time.sleep):
            for host, v in plan.items():
                if host in url:
                    if v == "down":
                        raise net.RpcError("down", True)
                    if method == "getSignaturesForAddress":
                        return [{"signature": "s%d" % i, "err": None} for i in range(v)]
                    return None
            raise net.RpcError("down", True)
        net.rpc_request = req

    def read(self):
        return scan.read_pool_history("pool", None, time.time() + 30)

    def test_mainnet_first(self):
        self.assertEqual(net.PUBLIC_RPCS[0], net.MAINNET_RPC)

    def test_mainnet_down_fallback_short_raises(self):
        self.setup_net({"mainnet-beta": "down", "publicnode": 4, "pocket": 14})
        with self.assertRaises(net.RpcError):
            self.read()

    def test_mainnet_short_is_real(self):
        self.setup_net({"mainnet-beta": 4})
        sigs, ok, span, hist = self.read()
        self.assertEqual(len(sigs), 4)

    def test_fallback_full_window_accepted(self):
        self.setup_net({"mainnet-beta": "down", "publicnode": scan.SIG_LIMIT})
        sigs, ok, span, hist = self.read()
        self.assertEqual(len(sigs), scan.SIG_LIMIT)


if __name__ == "__main__":
    unittest.main()
