"""Kepler #2 review fix M1 (Dec 29 2026): unreadable transactions must be named in the audit."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from caudit import dexscreener as DX  # noqa: E402
from caudit import net  # noqa: E402
from caudit import solana_scan as SS  # noqa: E402

WALLET = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"


def buy_tx(sig):
    return {
        "slot": 2000, "blockTime": 1798027200,
        "transaction": {"message": {"accountKeys": [WALLET]}},
        "meta": {"err": None, "fee": 5000, "preBalances": [5_000_000_000], "postBalances": [3_000_000_000],
                 "preTokenBalances": [],
                 "postTokenBalances": [{"owner": WALLET, "mint": MINT, "uiTokenAmount": {"uiAmount": 1000}}]},
    }


class SkippedTransactions(unittest.TestCase):
    def setUp(self):
        self.orig = net.rpc_post_json
        self.orig_sleep = SS.SLEEP_IMPL
        self.orig_price = DX.fetch_sol_price_usd
        self.orig_markets = DX.fetch_token_markets
        SS.SLEEP_IMPL = lambda ms: None
        SS.RPC_IMPL = None
        DX.fetch_sol_price_usd = lambda *a, **k: 150.0
        DX.fetch_token_markets = lambda *a, **k: {}

    def tearDown(self):
        net.rpc_post_json = self.orig
        SS.SLEEP_IMPL = self.orig_sleep
        DX.fetch_sol_price_usd = self.orig_price
        DX.fetch_token_markets = self.orig_markets

    def scan(self, n_sigs, failing):
        def fake(url, payload):
            if payload["method"] == "getSignaturesForAddress":
                return net.HttpResult(200, {"result": [{"signature": "sig%d" % i, "slot": 1, "err": None,
                                                        "blockTime": 1798027200} for i in range(n_sigs)]})
            sig = payload["params"][0]
            if sig in failing:
                raise TimeoutError("timed out")
            return net.HttpResult(200, {"result": buy_tx(sig)})
        net.rpc_post_json = fake
        return SS.scan_wallet(WALLET)

    def test_skipped_transactions_are_named(self):
        res = self.scan(5, {"sig1", "sig3"})
        note = res["meta"]["windowNote"]
        self.assertIn("2 transactions could not be read", note)
        self.assertIn("may be missing trades", note)
        self.assertEqual(res["meta"]["txCount"], 3)
        self.assertIn("last 3 confirmed transactions", note)

    def test_nothing_skipped_note_unchanged(self):
        res = self.scan(5, set())
        self.assertNotIn("could not be read", res["meta"]["windowNote"])
        self.assertEqual(res["meta"]["txCount"], 5)


if __name__ == "__main__":
    unittest.main()
