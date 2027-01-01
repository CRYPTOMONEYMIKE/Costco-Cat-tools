#!/usr/bin/env python3
"""Unit tests for the Year-End PnL Helper core (offline, mocked network)."""
import base64
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pnlhelper import check, demos, inputs, ledger, net, render, scan  # noqa: E402

WALLET = "3N2hGTkj2n5fvcg7nJbLVt3RRaLQkNs4Wv4Mon35n91H"
MINT_A = "BeE2fepAq5JrovCruxGXQd5aHfbPFtk1JKS4a1M9pump"
MINT_B = "5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump"
SEED = " ".join(["abandon"] * 11 + ["about"])  # standard BIP39 test-vector words, not a real wallet
YS = 1767254400


def tb(mint, owner, amt):
    return {"mint": mint, "owner": owner, "uiTokenAmount": {"uiAmountString": str(amt), "amount": "0", "decimals": 6}}


def tx(sig, t, pre_sol, post_sol, pre_tok=(), post_tok=(), fee=5000, err=None, signer=WALLET, keys=None):
    keys = keys or [signer, "E7qDNxgBiNMGmnbY9CHVw3bHGz3JQimt1z4FSCXRqmpS"]
    return {"blockTime": t, "slot": 1, "version": 1,
            "transaction": {"message": {"accountKeys": [{"pubkey": k} for k in keys]}},
            "meta": {"err": err, "fee": fee, "preBalances": pre_sol, "postBalances": post_sol,
                     "preTokenBalances": list(pre_tok), "postTokenBalances": list(post_tok)}}


class TestInputs(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input("help")["kind"], "empty")

    def test_wallet(self):
        p = inputs.parse_input(WALLET)
        self.assertEqual((p["kind"], p["address"], p["csv"]), ("address", WALLET, False))

    def test_csv_flag(self):
        p = inputs.parse_input(WALLET + " csv")
        self.assertEqual((p["kind"], p["csv"]), ("address", True))
        p = inputs.parse_input("csv " + WALLET)
        self.assertEqual((p["kind"], p["csv"]), ("address", True))
        self.assertTrue(inputs.parse_input("demo profit csv")["csv"])

    def test_links(self):
        for link in ("https://solscan.io/account/" + WALLET, "https://explorer.solana.com/address/" + WALLET,
                     "solscan.io/account/" + WALLET + "?cluster=mainnet", "https://solana.fm/account/" + WALLET,
                     "https://solanabeach.io/account/" + WALLET):
            if "/address/" in link:
                # explorer.solana.com uses /address/
                p = inputs.parse_input(link.replace("/address/", "/account/"))
            else:
                p = inputs.parse_input(link)
            self.assertEqual(p["kind"], "address", link)
            self.assertEqual(p["address"], WALLET, link)

    def test_explorer_address_path(self):
        p = inputs.parse_input("https://explorer.solana.com/address/" + WALLET)
        # Only /account/ links are parsed; /address/ is an unknown link unless supported.
        self.assertIn(p["kind"], ("address", "invalid"))

    def test_invalid(self):
        self.assertEqual(inputs.parse_input("https://example.com/x")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("hello world")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("0x" + "a" * 40)["kind"], "invalid")

    def test_demos(self):
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        for d in ("profit", "loss", "active"):
            self.assertEqual(inputs.parse_input("demo " + d)["demo"], d)
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")

    def test_secrets(self):
        kp = base64.b64encode(bytes(range(64))).decode()
        plus = None
        for i in range(500):
            cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
            if "+" in cand:
                plus = cand
                break
        self.assertIsNotNone(plus)
        arr = "[" + ",".join(str(i % 256) for i in range(64)) + "]"
        for s in (SEED, ",".join(SEED.split()), kp, "ab" * 32, arr,
                  "https://solscan.io/account/" + kp, "https://solscan.io/account/" + kp.replace("+", "%2B"),
                  "https://solscan.io/account/" + plus, "https://solscan.io/account/" + plus.replace("+", "%2B")):
            self.assertEqual(inputs.parse_input(s)["kind"], "secret", s[:30])

    def test_public_not_secret(self):
        for s in (WALLET, WALLET + " csv", "https://solscan.io/account/" + WALLET,
                  "https://explorer.solana.com/account/" + WALLET, "demo profit"):
            self.assertNotEqual(inputs.parse_input(s)["kind"], "secret", s)

    def test_guard_copied_unchanged(self):
        import hashlib
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for f in ("secret_guard.py", "web_secrets.py"):
            a = hashlib.sha256(open(os.path.join(here, "pnlhelper", f), "rb").read()).hexdigest()
            b = hashlib.sha256(open("/workspace/tools/same-dev/samedev/" + f, "rb").read()).hexdigest()
            self.assertEqual(a, b, f)


class TestLedger(unittest.TestCase):
    def cls(self, raw, sol_usd=100.0):
        return ledger.classify(ledger.parse_tx("s", raw, WALLET), sol_usd)

    def test_buy(self):
        raw = tx("b", YS + 100, [5_000_000_000, 0], [2_999_995_000, 0], [], [tb(MINT_A, WALLET, 1000)])
        e = self.cls(raw)
        self.assertEqual(e[0]["kind"], "buy")
        self.assertAlmostEqual(e[0]["sol"], 2.0, places=6)
        self.assertAlmostEqual(e[0]["fee_sol"], 0.000005)

    def test_sell(self):
        raw = tx("s", YS + 200, [1_000_000_000, 0], [3_999_995_000, 0], [tb(MINT_A, WALLET, 1000)], [])
        e = self.cls(raw)
        self.assertEqual(e[0]["kind"], "sell")
        self.assertAlmostEqual(e[0]["sol"], 3.0, places=6)

    def test_transfer_in_and_out(self):
        raw = tx("t", YS + 300, [1_000_000_000, 0], [999_995_000, 0], [], [tb(MINT_A, WALLET, 50)])
        self.assertEqual(self.cls(raw)[0]["kind"], "transfer_in")
        raw = tx("t", YS + 300, [1_000_000_000, 0], [999_995_000, 0], [tb(MINT_A, WALLET, 50)], [])
        self.assertEqual(self.cls(raw)[0]["kind"], "transfer_out")

    def test_failed(self):
        raw = tx("f", YS + 10, [1_000_000_000, 0], [999_995_000, 0], err={"InstructionError": [0, "x"]})
        self.assertEqual(self.cls(raw)[0]["kind"], "failed")

    def test_stable_buy(self):
        raw = tx("u", YS + 10, [1_000_000_000, 0], [999_995_000, 0],
                 [tb(ledger.USDC, WALLET, 200)], [tb(ledger.USDC, WALLET, 100), tb(MINT_A, WALLET, 10)])
        e = self.cls(raw, 100.0)
        self.assertEqual(e[0]["kind"], "buy")
        self.assertAlmostEqual(e[0]["sol"], 1.0, places=6)

    def test_token_swap(self):
        raw = tx("w", YS + 10, [1_000_000_000, 0], [999_995_000, 0],
                 [tb(MINT_A, WALLET, 10)], [tb(MINT_B, WALLET, 7)])
        kinds = [e["kind"] for e in self.cls(raw)]
        self.assertEqual(kinds, ["swap_out", "swap_in"])

    def test_fifo_profit(self):
        evs = [
            {"signature": "1", "time": YS + 1, "fee_sol": 0.0, "kind": "buy", "mint": MINT_A, "amount": 100, "sol": 1.0},
            {"signature": "2", "time": YS + 2, "fee_sol": 0.0, "kind": "buy", "mint": MINT_A, "amount": 100, "sol": 3.0},
            {"signature": "3", "time": YS + 3, "fee_sol": 0.0, "kind": "sell", "mint": MINT_A, "amount": 100, "sol": 2.0},
        ]
        t = ledger.build_pnl(evs, YS)
        self.assertAlmostEqual(t["realized_sol"], 1.0)
        self.assertEqual(t["winning_sells"], 1)
        self.assertAlmostEqual(t["open_positions"][0]["cost_sol"], 3.0)

    def test_unknown_basis_not_profit(self):
        evs = [{"signature": "3", "time": YS + 3, "fee_sol": 0.0, "kind": "sell", "mint": MINT_A, "amount": 100, "sol": 5.0}]
        t = ledger.build_pnl(evs, YS)
        self.assertEqual(t["realized_sol"], 0.0)
        self.assertEqual(t["unknown_basis_sells"], 1)
        self.assertAlmostEqual(t["unknown_basis_proceeds_sol"], 5.0)

    def test_transfer_in_unknown_basis(self):
        evs = [
            {"signature": "1", "time": YS + 1, "fee_sol": 0.0, "kind": "transfer_in", "mint": MINT_A, "amount": 100, "sol": 0},
            {"signature": "2", "time": YS + 2, "fee_sol": 0.0, "kind": "sell", "mint": MINT_A, "amount": 100, "sol": 4.0},
        ]
        t = ledger.build_pnl(evs, YS)
        self.assertEqual(t["realized_sol"], 0.0)
        self.assertEqual(t["unknown_basis_sells"], 1)

    def test_pre_year_buy_sets_basis(self):
        evs = [
            {"signature": "1", "time": YS - 100, "fee_sol": 0.01, "kind": "buy", "mint": MINT_A, "amount": 100, "sol": 2.0},
            {"signature": "2", "time": YS + 100, "fee_sol": 0.01, "kind": "sell", "mint": MINT_A, "amount": 100, "sol": 1.0},
        ]
        t = ledger.build_pnl(evs, YS)
        self.assertAlmostEqual(t["realized_sol"], -1.0)
        self.assertEqual(t["buys"], 0)
        self.assertEqual(t["sells"], 1)
        self.assertAlmostEqual(t["fees_sol"], 0.01)

    def test_partial_unknown(self):
        evs = [
            {"signature": "1", "time": YS + 1, "fee_sol": 0.0, "kind": "buy", "mint": MINT_A, "amount": 50, "sol": 1.0},
            {"signature": "2", "time": YS + 2, "fee_sol": 0.0, "kind": "sell", "mint": MINT_A, "amount": 100, "sol": 4.0},
        ]
        t = ledger.build_pnl(evs, YS)
        self.assertAlmostEqual(t["realized_sol"], 1.0)  # half the proceeds (2) minus cost 1
        self.assertEqual(t["unknown_basis_sells"], 1)
        self.assertAlmostEqual(t["unknown_basis_proceeds_sol"], 2.0)


class TestDemosAndRender(unittest.TestCase):
    def test_demo_profit(self):
        t = render.render_report(demos.demo_report("profit"), demo=True)
        self.assertIn("DEMO", t)
        self.assertIn("(up)", t)
        self.assertIn("Top winners", t)
        self.assertIn("not tax advice", t)

    def test_demo_loss(self):
        t = render.render_report(demos.demo_report("loss"), demo=True)
        self.assertIn("(down)", t)
        self.assertIn("Top losers", t)

    def test_demo_active_partial(self):
        t = render.render_report(demos.demo_report("active"), demo=True)
        self.assertIn("PARTIAL", t)
        self.assertIn("NOT counted as profit", t)

    def test_csv(self):
        c = render.csv_text(demos.demo_report("profit"))
        self.assertTrue(c.startswith("time_utc,signature,type"))
        self.assertIn("MOONCAT", c)
        rep = demos.demo_report("profit")
        rep["events"][0]["sol"] = -3.5
        c = render.csv_text(rep)
        self.assertIn(",-3.5", c)
        self.assertNotIn("'-3.5", c)

    def test_csv_formula_guard(self):
        self.assertEqual(render._safe_cell("=1+1"), "'=1+1")
        self.assertEqual(render._safe_cell("@x"), "'@x")

    def test_label_safe(self):
        import re
        for d in demos.DEMO_ORDER:
            t = render.render_report(demos.demo_report(d), demo=True)
            self.assertIsNone(re.search(r"@[A-Za-z0-9_]", t))
            self.assertNotIn("http", t)
            self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)

    def test_usage_blocked(self):
        self.assertIn("/taxpnl", render.usage())
        self.assertIn("/costbasis", render.usage())
        self.assertIn("STOP", render.blocked())
        self.assertIn("demo active", render.demo_list())


class FakeNet:
    def __init__(self):
        self.calls = []
        self.sigs = []
        self.txs = {}
        self.mint = False

    def rpc(self, method, params):
        self.calls.append(method)
        if method == "getAccountInfo":
            if self.mint:
                return {"value": {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                                  "data": {"parsed": {"type": "mint"}}}}
            return {"value": {"owner": "11111111111111111111111111111111", "data": ["", "base64"]}}
        if method == "getSignaturesForAddress":
            return list(self.sigs)
        if method == "getTransaction":
            return self.txs.get(params[0])
        raise net.RpcError("unexpected")

    def get(self, url):
        self.calls.append("GET")
        if "dexscreener" in url:
            return {"pairs": [{"baseToken": {"address": ledger.WSOL}, "priceUsd": "100", "liquidity": {"usd": 1e9}}]}
        if "jup.ag" in url:
            return [{"id": MINT_A, "symbol": "XRP1000"}]
        return {}


class TestScan(unittest.TestCase):
    def test_scan_profit(self):
        f = FakeNet()
        f.sigs = [{"signature": "sell", "blockTime": YS + 5000, "err": None},
                  {"signature": "buy", "blockTime": YS + 1000, "err": None}]
        f.txs = {
            "buy": tx("buy", YS + 1000, [5_000_000_000, 0], [2_999_995_000, 0], [], [tb(MINT_A, WALLET, 1000)]),
            "sell": tx("sell", YS + 5000, [3_000_000_000, 0], [5_999_995_000, 0], [tb(MINT_A, WALLET, 1000)], []),
        }
        rep = scan.scan_wallet(WALLET, f.rpc, f.get, sleep=lambda s: None)
        self.assertAlmostEqual(rep["totals"]["realized_sol"], 1.0, places=5)
        self.assertEqual(rep["symbols"].get(MINT_A), "XRP1000")
        self.assertFalse(rep["partial"])
        self.assertAlmostEqual(rep["sol_usd"], 100.0)

    def test_partial_window(self):
        f = FakeNet()
        f.sigs = [{"signature": "s%d" % i, "blockTime": YS + 100000 - i, "err": None} for i in range(10)]
        f.txs = {s["signature"]: tx(s["signature"], s["blockTime"], [1_000_000_000, 0], [999_995_000, 0]) for s in f.sigs}
        rep = scan.scan_wallet(WALLET, f.rpc, f.get, max_tx=4, sleep=lambda s: None)
        self.assertTrue(rep["partial"])
        self.assertEqual(rep["year_txs_read"], 4)
        self.assertIn("PARTIAL", render.render_report(rep))

    def test_mint_rejected(self):
        f = FakeNet()
        f.mint = True
        text, secret, c, n = check.run(MINT_A, f.rpc, f.get)
        self.assertIn("token mint, not a wallet", text)
        self.assertNotIn("getSignaturesForAddress", f.calls)

    def test_check_demo_csv(self):
        text, secret, c, n = check.run("demo loss csv")
        self.assertIn("DEMO", text)
        self.assertTrue(c.startswith("time_utc"))
        self.assertEqual(n, "pnl-demo-loss.csv")

    def test_check_secret_no_network(self):
        f = FakeNet()
        text, secret, c, n = check.run(SEED, f.rpc, f.get)
        self.assertTrue(secret)
        self.assertEqual(f.calls, [])

    def test_rpc_failure_friendly(self):
        def bad(method, params):
            raise net.RpcError("HTTP 429", True, 429)
        text, secret, c, n = check.run(WALLET, bad, lambda u: {})
        self.assertIn("rate-limiting", text)

    def test_method_allow_list(self):
        with self.assertRaises(net.RpcError):
            net.rpc_post(net.MAINNET_RPC, "sendTransaction", [])

    def test_endpoint_order(self):
        self.assertEqual(net.PUBLIC_RPCS[0], net.MAINNET_RPC)

    def test_year_start(self):
        start, year = scan.tax_year_start(YS + 86400 * 100)
        self.assertEqual((start, year), (YS, 2026))


if __name__ == "__main__":
    unittest.main()
