"""Kepler #2 review fix L2 (Dec 29 2026): transactions that could not be read must not end in CLEAN."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from pradar import rpc  # noqa: E402

WALLET = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


class UnreadTransactions(unittest.TestCase):
    def setUp(self):
        self.orig = rpc.live_fetch

    def tearDown(self):
        rpc.live_fetch = self.orig

    def scan(self, n_sigs, fail_idx, batch_ok):
        def fake(url, body, timeout_ms):
            if isinstance(body, list):
                if not batch_ok:
                    return 400, {"error": {"message": "Maximum number of 'getTransaction' calls in a batch request is 1"}}, False
                return 200, [{"jsonrpc": "2.0", "id": b["id"],
                              "result": None if int(b["params"][0][3:]) in fail_idx else {"meta": {}}} for b in body], False
            if body["method"] == "getSignaturesForAddress":
                return 200, {"jsonrpc": "2.0", "id": 1,
                             "result": [{"signature": "sig%d" % i, "slot": 1, "err": None} for i in range(n_sigs)]}, False
            i = int(body["params"][0][3:])
            if i in fail_idx:
                raise TimeoutError("timed out")
            return 200, {"jsonrpc": "2.0", "id": 1, "result": {"meta": {}}}, False
        rpc.live_fetch = fake
        try:
            return rpc.scan_wallet_live(WALLET), None
        except rpc.RpcError as e:
            return None, e

    def test_single_call_failures_not_clean(self):
        rep, err = self.scan(5, {1, 3}, batch_ok=False)
        self.assertIsNone(rep)
        self.assertIsNotNone(err)
        self.assertEqual(err.code, "incomplete_history")

    def test_null_bodies_not_clean(self):
        rep, err = self.scan(5, {2}, batch_ok=True)
        self.assertIsNone(rep)
        self.assertEqual(err.code, "incomplete_history")

    def test_all_read_can_be_clean(self):
        rep, err = self.scan(5, set(), batch_ok=True)
        self.assertIsNone(err)
        self.assertEqual(rep["verdict"], "CLEAN")
        self.assertFalse(rep.get("partialHistory"))


if __name__ == "__main__":
    unittest.main()
