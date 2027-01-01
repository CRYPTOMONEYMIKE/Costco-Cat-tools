#!/usr/bin/env python3
"""Unit tests for Same-Dev Bag Check core (offline, mocked network)."""
import base64
import os
import sys
import unittest
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from samedev import check, demos, inputs, net, render, scan  # noqa: E402

MINT = "E6LZCrWqJTCG9ap3hFe956PRNkMgZ2Jyx2Btx3fBpump"
DEV = "7v4m97iB6kmVejmSvL32kRE9bK19GGRA3deAKE6QjjDR"
SIB1 = "GNXCgQ9FZGFrzYd9TfiJCJJxxuk1Zk9uELvWp9rcpump"
WALLET = "4MUizXRtKDg2cNaLnVX4pfWaqhcMiYqh4BW7Gsggjzhe"
SEED = " ".join(["abandon"] * 11 + ["about"])  # standard BIP39 test-vector words, not a real wallet


class TestInputs(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input("help")["kind"], "empty")

    def test_mint(self):
        p = inputs.parse_input(MINT)
        self.assertEqual((p["kind"], p["address"], p["hint"]), ("address", MINT, None))

    def test_links(self):
        cases = {
            "https://solscan.io/token/" + MINT: "token",
            "https://explorer.solana.com/token/" + MINT: "token",
            "https://pump.fun/coin/" + MINT: "token",
            "pump.fun/" + MINT: "token",
            "https://birdeye.so/token/" + MINT + "?chain=solana": "token",
            "https://solscan.io/account/" + WALLET: "account",
            "https://dexscreener.com/solana/" + MINT: "dexpair",
        }
        for link, hint in cases.items():
            p = inputs.parse_input(link)
            self.assertEqual(p["kind"], "address", link)
            self.assertEqual(p["hint"], hint, link)

    def test_unknown_link_invalid(self):
        self.assertEqual(inputs.parse_input("https://example.com/x")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("hello world")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("0x" + "a" * 40)["kind"], "invalid")

    def test_demos(self):
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        for d in ("serialrug", "clean", "fresh", "wallet"):
            self.assertEqual(inputs.parse_input("demo " + d), {"kind": "demo", "demo": d})
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")

    def test_secrets(self):
        kp = base64.b64encode(bytes(range(64))).decode()
        for s in (SEED, kp, "ab" * 32, "[1,2,3]",
                  "https://solscan.io/account/" + kp, "https://solscan.io/account/" + kp.replace("+", "%2B")):
            if s == "[1,2,3]":
                continue
            self.assertEqual(inputs.parse_input(s)["kind"], "secret", s[:30])
        arr = "[" + ",".join(str(i % 256) for i in range(64)) + "]"
        self.assertEqual(inputs.parse_input(arr)["kind"], "secret")

    def test_public_not_secret(self):
        for s in (MINT, WALLET, "https://solscan.io/token/" + MINT, "https://pump.fun/coin/" + MINT,
                  "https://dexscreener.com/solana/" + MINT, "https://solscan.io/account/" + WALLET):
            self.assertNotEqual(inputs.parse_input(s)["kind"], "secret", s)


class TestStatus(unittest.TestCase):
    def test_status(self):
        self.assertEqual(scan.coin_status({"mcap": 50000, "liquidity": 9000}), "alive")
        self.assertEqual(scan.coin_status({"mcap": 50000, "liquidity": 500}), "low-liq")
        self.assertEqual(scan.coin_status({"mcap": 2000, "liquidity": 9000}), "rugged/dead")
        self.assertEqual(scan.coin_status({"mcap": 50000, "liquidity": 50}), "rugged/dead")
        self.assertEqual(scan.coin_status({"mcap": 50000, "liquidity": 9000, "rugged": True}), "rugged/dead")
        self.assertEqual(scan.coin_status({"mcap": None, "liquidity": None}), "unknown")

    def test_verdicts(self):
        dead = {"status": "rugged/dead"}
        alive = {"status": "alive"}
        self.assertEqual(scan.verdict_for_token([], 1, False, [])[1], "fresh")
        self.assertEqual(scan.verdict_for_token([alive, alive], 3, False, [])[1], "low")
        self.assertEqual(scan.verdict_for_token([dead] * 3, 4, False, [])[1], "medium")
        self.assertEqual(scan.verdict_for_token([dead] * 8 + [alive], 12, False, [])[1], "high")
        self.assertEqual(scan.verdict_for_token([], 119, False, [])[1], "high")
        self.assertEqual(scan.verdict_for_token([], 1, True, [])[1], "high")
        self.assertEqual(scan.verdict_for_token([], 1, False, [alive])[1], "medium")

    def test_labels_cleaned(self):
        self.assertNotIn("@", scan.clean_label("@evil <b>"))
        self.assertEqual(scan.clean_label(""), "?")


class TestDemos(unittest.TestCase):
    def test_demos_render(self):
        for d in demos.DEMO_ORDER:
            text, secret = check.run("demo " + d)
            self.assertFalse(secret)
            self.assertIn("DEMO", text)
            self.assertIn("Not financial advice", text)
            self.assertNotIn("http", text)
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)

    def test_demo_verdicts(self):
        self.assertIn("makes lots of coins", check.run("demo serialrug")[0])
        self.assertIn("launched 2 other coins", check.run("demo clean")[0])
        self.assertIn("No other coins found", check.run("demo fresh")[0])
        self.assertIn("share a dev", check.run("demo wallet")[0])

    def test_usage_and_blocked(self):
        self.assertIn("/samedev <token mint", check.run("")[0])
        text, secret = check.run(SEED)
        self.assertTrue(secret)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon abandon", text)


def rpc_factory(kind="mint", sig_pages=None, txs=None):
    def rpc(method, params):
        if method == "getAccountInfo":
            if kind == "mint":
                return {"value": {"owner": scan.TOKEN_2022_PROGRAM, "data": {"parsed": {"type": "mint"}}}}
            return {"value": {"owner": scan.SYSTEM_PROGRAM, "data": ["", "base64"]}}
        if method == "getSignaturesForAddress":
            return (sig_pages or [[]])[0]
        if method == "getTransaction":
            return (txs or {}).get(params[0])
        if method == "getTokenAccountsByOwner":
            return {"value": []}
        raise net.RpcError("unexpected")
    return rpc


class TestFunding(unittest.TestCase):
    def test_first_transfer(self):
        funder = "AYjX7q4qoAxF5UqpFW75RCVWAeZjvac4gqkEPuyhAYi4"
        sigs = [[{"signature": "new", "err": None}, {"signature": "old", "err": None}]]
        txs = {"old": {"transaction": {"message": {"accountKeys": [{"pubkey": funder}, {"pubkey": DEV}],
                                                   "instructions": [{"program": "system", "parsed": {
                                                       "type": "transfer", "info": {"source": funder,
                                                                                    "destination": DEV,
                                                                                    "lamports": 500}}}]}},
                       "meta": {}}}
        f = scan.funding_wallet(DEV, rpc_factory(sig_pages=sigs, txs=txs))
        self.assertEqual(f["funder"], funder)
        self.assertTrue(f["complete"])

    def test_long_history_not_complete(self):
        page = [{"signature": "s%d" % i, "err": None} for i in range(scan.SIG_PAGE)]

        def rpc(method, params):
            return page
        f = scan.funding_wallet(DEV, rpc)
        self.assertFalse(f["complete"])
        self.assertIsNone(f["funder"])
        self.assertIn("more than", f["note"])


class TestNetwork(unittest.TestCase):
    def test_method_allow_list(self):
        with self.assertRaises(net.RpcError):
            net.rpc_post(net.POCKET_RPC, "sendTransaction", [])

    def test_host_allow_list(self):
        with self.assertRaises(net.RpcError):
            net.rpc_post("https://evil.example/rpc", "getAccountInfo", [])
        with self.assertRaises(net.RpcError):
            net.http_get_json("https://evil.example/x")
        with self.assertRaises(net.RpcError):
            net.http_get_json("http://api.rugcheck.xyz/x")

    def test_render_usd(self):
        self.assertEqual(render.usd(None), "?")
        self.assertEqual(render.usd(1500), "$1.5K")
        self.assertEqual(render.usd(2_500_000), "$2.5M")


class TestMockedToken(unittest.TestCase):
    def test_token_report(self):
        def get(url):
            if "rugcheck" in url:
                return {"creator": DEV, "creatorTokens": [{"mint": MINT, "marketCap": 14000},
                                                          {"mint": SIB1, "marketCap": 1000}],
                        "risks": [], "tokenMeta": {"symbol": "ZC"}}
            if "jup.ag" in url:
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["query"][0].split(",")
                db = {MINT: {"id": MINT, "symbol": "ZC", "dev": DEV, "mcap": 14000, "liquidity": 7000,
                             "audit": {"devMints": 2}},
                      SIB1: {"id": SIB1, "symbol": "Alyra", "dev": DEV, "mcap": 1000, "liquidity": 10}}
                return [db[m] for m in q if m in db]
            return {"pairs": []}
        rep = scan.analyze_token(MINT, rpc_factory(), get, with_funding=False)
        self.assertEqual(rep["creator"], DEV)
        self.assertEqual([c["symbol"] for c in rep["others"]], ["Alyra"])
        self.assertEqual(rep["others"][0]["status"], "rugged/dead")
        text = render.render_token(rep)
        self.assertIn("Creator / dev wallet: " + DEV, text)
        self.assertIn(SIB1, text)


if __name__ == "__main__":
    unittest.main()
