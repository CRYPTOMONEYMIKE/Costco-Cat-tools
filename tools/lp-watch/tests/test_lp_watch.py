#!/usr/bin/env python3
"""Unit tests for Liquidity Drain Watch (offline; network replaced by fakes)."""
import base64
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lpwatch import check, demos, inputs, render, scan  # noqa: E402

ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58(b):
    n = int.from_bytes(b, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = ALPH[r] + s
    return s


def addr(tag):
    return b58(hashlib.sha256(("lp-" + tag).encode()).digest())


MINT, POOL, BV, QV = addr("mint"), addr("pool"), addr("bv"), addr("qv")
TRADER, DEV = addr("trader"), addr("dev")


def market(dex="PumpSwap", quote=scan.WSOL, locked=100.0):
    return {"pool": POOL, "market_type": "x", "dex": dex, "base_vault": BV, "quote_vault": QV,
            "quote_mint": quote, "lp_locked_pct": locked, "usd": 1000.0}


def tx(slot, qb, qa, bb, ba, names, signer=TRADER, failed=False, native=False, skip_base=False):
    keys = [signer, POOL, BV, QV]
    meta = {"err": {"e": 1} if failed else None, "preTokenBalances": [], "postTokenBalances": [],
            "logMessages": ["Program log: Instruction: " + n for n in names],
            "preBalances": [0, 0, 0, 0], "postBalances": [0, 0, 0, 0]}
    if native:
        meta["preBalances"][1] = int(round(qb * 1e9))
        meta["postBalances"][1] = int(round(qa * 1e9))
    else:
        meta["preTokenBalances"].append({"accountIndex": 3, "uiTokenAmount": {"uiAmountString": str(qb)}})
        meta["postTokenBalances"].append({"accountIndex": 3, "uiTokenAmount": {"uiAmountString": str(qa)}})
    if not skip_base:
        meta["preTokenBalances"].append({"accountIndex": 2, "uiTokenAmount": {"uiAmountString": str(bb)}})
        meta["postTokenBalances"].append({"accountIndex": 2, "uiTokenAmount": {"uiAmountString": str(ba)}})
    return {"slot": slot, "blockTime": 1798200000 + slot,
            "meta": meta,
            "transaction": {"message": {"accountKeys": [{"pubkey": k, "signer": k == signer} for k in keys],
                                        "instructions": []}}}


def events_from(txs, mk):
    hist = [({"signature": "s%d" % i, "blockTime": t["blockTime"], "slot": t["slot"]}, t) for i, t in enumerate(txs)]
    ev, _ = scan.analyze_history(mk, 0, 0, hist)
    return ev


class TestClassify(unittest.TestCase):
    def test_sell_and_buy(self):
        self.assertEqual(scan.classify(100, -1, ["Sell"], 1000, 10), "sell")
        self.assertEqual(scan.classify(-100, 1, ["Buy"], 1000, 10), "buy")

    def test_remove_and_add(self):
        self.assertEqual(scan.classify(-100, -5, ["Withdraw"], 1000, 10), "remove")
        self.assertEqual(scan.classify(100, 5, ["Deposit"], 1000, 10), "add")

    def test_withdrawv2_router_buy_is_buy(self):
        # Live CI pool, Dec 25 2026: PumpSwap WithdrawV2 log lines came from router buys (SOL in, coins out).
        self.assertEqual(scan.classify(-4362319.43, 0.12277, ["WithdrawV2", "SwapTob", "BuyExactQuoteInV2"],
                                       795925248.0, 4.5191), "buy")

    def test_fee_sweep_quote_only(self):
        self.assertEqual(scan.classify(0, -0.0055, ["SweepProtocolFee", "SweepCreatorFee"], 1000, 3.1), "fee")

    def test_one_side_remove_on_dlmm(self):
        self.assertEqual(scan.classify(0, -800.8, ["RemoveLiquidityByRange2", "ClaimFee2", "ClosePosition2"],
                                       1000, 16000), "remove_one_side")

    def test_fee_collect_both_sides_small(self):
        self.assertEqual(scan.classify(-0.01, -0.001, ["CollectFeesV2"], 1000, 40), "remove")


class TestJudge(unittest.TestCase):
    def judge(self, txs, mk=None, base_now=None, quote_now=None, jup=None):
        mk = mk or market()
        ev = events_from(txs, mk)
        last = [e for e in ev if e["quote_after"] is not None][-1]
        return scan.judge(mk, base_now if base_now is not None else last["base_after"],
                          quote_now if quote_now is not None else last["quote_after"], ev, jup or {}, 125.0)

    def test_steady(self):
        txs = [tx(1, 100, 101, 5000, 4950, ["Buy"]), tx(2, 101, 100.2, 4950, 4990, ["Sell"]),
               tx(3, 100.2, 100.5, 4990, 4975, ["Buy"])]
        self.assertEqual(self.judge(txs)["verdict"], "steady")

    def test_price_drop_from_sells(self):
        txs = [tx(1, 100, 90, 5000, 5555, ["Sell"]), tx(2, 90, 75, 5555, 6666, ["Sell"]),
               tx(3, 75, 60, 6666, 8333, ["SellV2"])]
        rep = self.judge(txs)
        self.assertEqual(rep["verdict"], "dropping")
        self.assertEqual(rep["cause"], "sells")
        self.assertIn("SELLING, not a pull", " ".join(render.verdict_lines(dict(rep, quote_kind="SOL"))))

    def test_real_pull(self):
        txs = [tx(1, 85, 90, 200000, 188900, ["Buy"]),
               tx(2, 90, 9, 193200, 19320, ["RemoveAllLiquidity"], DEV),
               tx(3, 9, 8.5, 19320, 20400, ["Sell"])]
        rep = self.judge(txs)
        self.assertEqual(rep["verdict"], "pulled")
        self.assertEqual(len(rep["removals"]), 1)
        self.assertAlmostEqual(rep["net_share"], 0.9, places=3)

    def test_small_fee_collections_not_pull(self):
        txs = [tx(1, 100, 99.99, 5000, 4999.5, ["CollectFeesV2"]),
               tx(2, 99.99, 99.95, 4999.5, 4999.5, ["SweepProtocolFee"]),
               tx(3, 99.95, 100.5, 4999.5, 4970, ["Buy"])]
        rep = self.judge(txs)
        self.assertEqual(rep["verdict"], "steady")
        self.assertEqual(rep["removals"], [])

    def test_removal_put_back_is_rebalance(self):
        txs = [tx(1, 100, 75, 5000, 3750, ["DecreaseLiquidityV2"]),
               tx(2, 75, 99, 3750, 4950, ["IncreaseLiquidityV2"]),
               tx(3, 99, 99.5, 4950, 4925, ["Buy"])]
        rep = self.judge(txs)
        self.assertNotEqual(rep["verdict"], "pulled")
        self.assertTrue(rep["recovered"])

    def test_fee_drain_big_share_is_dropping_not_pulled(self):
        txs = [tx(1, 1.0, 0.95, 5000, 5260, ["Sell"]),
               tx(2, 0.95, 0.6, 5260, 5260, ["SweepProtocolFee", "SweepCreatorFee"])]
        rep = self.judge(txs)
        self.assertNotEqual(rep["verdict"], "pulled")
        self.assertEqual(len(rep["fee_drains"]), 1)

    def test_dead_pool_after_sells(self):
        txs = [tx(1, 6.0, 3.0, 300, 600, ["Sell"]), tx(2, 3.0, 0.5, 600, 3600, ["Sell"]),
               tx(3, 0.5, 0.04, 3600, 45000, ["Sell"])]
        self.assertEqual(self.judge(txs)["verdict"], "dead")

    def test_jupiter_drop_earlier(self):
        txs = [tx(1, 100, 100.5, 5000, 4975, ["Buy"]), tx(2, 100.5, 100.2, 4975, 4990, ["Sell"])]
        jup = {"stats24h": {"liquidityChange": -60.0, "priceChange": -55.0}}
        rep = self.judge(txs, jup=jup)
        self.assertEqual(rep["verdict"], "dropping")
        self.assertEqual(rep["cause"], "earlier")

    def test_history_missing_is_unknown(self):
        rep = scan.judge(market(), 1, 1, [], {}, 125.0, history_ok=False)
        self.assertEqual(rep["verdict"], "unknown")

    def test_native_curve_lamports(self):
        mk = market(dex="pump.fun curve")
        mk["quote_native"] = True
        mk["quote_vault"] = POOL
        t = tx(1, 2.0 + scan.CURVE_RENT_SOL, 1.5 + scan.CURVE_RENT_SOL, 5000, 6600, ["Sell"], native=True)
        ev = events_from([t], mk)
        self.assertEqual(ev[0]["kind"], "sell")
        self.assertAlmostEqual(ev[0]["quote_before"], 2.0, places=6)

    def test_same_second_order_by_slot(self):
        a = tx(5, 10, 9, 100, 111, ["Sell"])
        b = tx(4, 11, 10, 90, 100, ["Sell"])
        a["blockTime"] = b["blockTime"] = 1798200000
        ev = events_from([a, b], market())
        self.assertEqual([e["slot"] for e in ev], [4, 5])

    def test_base_vault_missing_uses_names(self):
        mk = market(dex="pump.fun curve")
        t = tx(1, 2.0, 1.5, 0, 0, ["BondingCurveV3", "SellV2"], skip_base=True)
        ev = events_from([t], mk)
        self.assertEqual(ev[0]["kind"], "sell")


class TestInputs(unittest.TestCase):
    def test_mint(self):
        p = inputs.parse_input(MINT)
        self.assertEqual((p["kind"], p["address"]), ("address", MINT))

    def test_links(self):
        for link in ("https://dexscreener.com/solana/" + POOL, "https://solscan.io/token/" + MINT,
                     "https://pump.fun/coin/" + MINT, "solscan.io/token/" + MINT):
            self.assertEqual(inputs.parse_input(link)["kind"], "address", link)

    def test_demos(self):
        for d in demos.DEMO_ORDER:
            self.assertEqual(inputs.parse_input("demo " + d), {"kind": "demo", "demo": d})
            self.assertEqual(inputs.parse_input("demo-" + d), {"kind": "demo", "demo": d})
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("")["kind"], "empty")

    def test_invalid(self):
        self.assertEqual(inputs.parse_input("hello world")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("https://example.com/x")["kind"], "invalid")

    def test_seed_phrase_refused(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        self.assertEqual(inputs.parse_input(seed)["kind"], "secret")
        text, secret = check.run(seed)
        self.assertTrue(secret)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)

    def test_base64_keypair_with_plus_and_slash_in_link(self):
        raw = bytes(range(64))
        key = base64.b64encode(raw).decode()
        self.assertTrue("+" in key or "/" in key)
        for link in ("https://solscan.io/token/" + key, "https://solscan.io/account/" + key.replace("+", "%2B").replace("/", "%2F")):
            self.assertEqual(inputs.parse_input(link)["kind"], "secret", link)

    def test_hex_private_key_refused(self):
        self.assertEqual(inputs.parse_input("a" * 64 + "b" * 64)["kind"], "secret")


class TestRender(unittest.TestCase):
    def test_demo_verdicts(self):
        want = {"steady": "LIQUIDITY STEADY", "price-drop": "LIQUIDITY DROPPING", "pulled": "LIQUIDITY PULLED",
                "dead-pool": "DEAD POOL"}
        for d, w in want.items():
            text = render.render_report(demos.demo_report(d), demo=True)
            self.assertIn(w, text, d)
            self.assertIn("DEMO", text)
            self.assertIn("NFA", text)
            self.assertIn("Read-only", text)
            self.assertNotIn("@", text)
            self.assertNotIn("http", text)
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)

    def test_price_drop_explains_selling(self):
        text = render.render_report(demos.demo_report("price-drop"))
        self.assertIn("SELLING, not a pull", text)

    def test_pulled_names_removal(self):
        text = render.render_report(demos.demo_report("pulled"))
        self.assertIn("Liquidity removals", text)
        self.assertIn("rug warning", text)

    def test_usage_and_lists(self):
        self.assertIn("/pooldrain", render.usage())
        for d in demos.DEMO_ORDER:
            self.assertIn("demo " + d, render.demo_list())

    def test_usd_small(self):
        self.assertEqual(render.fmt_usd(0.18), "0.18")
        self.assertEqual(render.fmt_usd(150.0), "150")
        self.assertEqual(render.amt(100.0), "100")


class FakeNet:
    """Offline stand-in for the network layer used by scan_token."""

    def __init__(self, kind="mint", rug=None, txs=None, balances=None):
        self.kind, self.rug, self.txs = kind, rug, txs or []
        self.balances = balances or {}

    def rpc(self, method, params):
        if method == "getAccountInfo":
            if self.kind == "mint":
                return {"value": {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                                  "data": {"parsed": {"type": "mint", "info": {}}}}}
            if self.kind == "wallet":
                return {"value": {"owner": "11111111111111111111111111111111", "data": ["", "base64"]}}
            return {"value": None}
        if method == "getSignaturesForAddress":
            return [{"signature": "s%d" % i, "blockTime": t["blockTime"], "slot": t["slot"], "err": None}
                    for i, t in reversed(list(enumerate(self.txs)))]
        if method == "getTransaction":
            return self.txs[int(params[0][1:])]
        if method == "getMultipleAccounts":
            return {"value": [{"owner": "x", "data": {"parsed": {"type": "account", "info": {
                "tokenAmount": {"uiAmountString": str(self.balances.get(v, 0))}}}}} for v in params[0]]}
        raise AssertionError(method)

    def get(self, url):
        if "rugcheck" in url:
            return self.rug
        if "dexscreener.com/latest/dex/tokens" in url:
            return {"pairs": [{"pairAddress": POOL, "dexId": "pumpswap", "baseToken": {"address": MINT, "symbol": "TST"},
                               "quoteToken": {"address": scan.WSOL, "symbol": "SOL"},
                               "priceUsd": "0.001", "priceNative": "0.000008", "liquidity": {"usd": 1000}}]}
        if "jup.ag" in url:
            return [{"id": MINT, "symbol": "TST", "stats6h": {"liquidityChange": -5, "priceChange": -3}}]
        return None


def rug_report():
    return {"tokenMeta": {"symbol": "TST"}, "markets": [{
        "pubkey": POOL, "marketType": "pump_fun_amm", "mintA": MINT, "mintB": scan.WSOL,
        "liquidityA": BV, "liquidityB": QV, "lp": {"lpLockedPct": 100.0, "quoteUSD": 500, "baseUSD": 500}}]}


class TestScanToken(unittest.TestCase):
    def run_scan(self, fake, rest=MINT):
        orig_rpc, orig_get = scan.net.try_endpoints, scan.net.http_get_json
        scan.net.try_endpoints = lambda m, p, t=None: fake.rpc(m, p)
        scan.net.http_get_json = lambda u, t=None: fake.get(u)
        try:
            return check.run(rest, None, None)
        finally:
            scan.net.try_endpoints, scan.net.http_get_json = orig_rpc, orig_get

    def test_live_path_pull(self):
        txs = [tx(1, 85, 90, 200000, 188900, ["Buy"]), tx(2, 90, 9, 193200, 19320, ["RemoveAllLiquidity"], DEV)]
        text, secret = self.run_scan(FakeNet(rug=rug_report(), txs=txs, balances={BV: 19320, QV: 9}))
        self.assertFalse(secret)
        self.assertIn("LIQUIDITY PULLED", text)
        self.assertIn("TST", text)

    def test_live_path_steady(self):
        txs = [tx(1, 100, 101, 5000, 4950, ["Buy"]), tx(2, 101, 100.4, 4950, 4980, ["Sell"])]
        text, _ = self.run_scan(FakeNet(rug=rug_report(), txs=txs, balances={BV: 4980, QV: 100.4}))
        self.assertIn("LIQUIDITY STEADY", text)

    def test_wallet_rejected(self):
        text, _ = self.run_scan(FakeNet(kind="wallet"))
        self.assertIn("looks like a wallet", text)

    def test_no_pool(self):
        text, _ = self.run_scan(FakeNet(rug={"markets": []}))
        self.assertIn("COULD NOT CHECK", text)

    def test_secret_never_hits_network(self):
        def boom(*a, **k):
            raise AssertionError("network called for a secret")
        orig_rpc, orig_get = scan.net.try_endpoints, scan.net.http_get_json
        scan.net.try_endpoints, scan.net.http_get_json = boom, boom
        try:
            text, secret = check.run("abandon abandon abandon abandon abandon abandon abandon abandon abandon "
                                     "abandon abandon about")
        finally:
            scan.net.try_endpoints, scan.net.http_get_json = orig_rpc, orig_get
        self.assertTrue(secret)


class TestGuardCopies(unittest.TestCase):
    def test_secret_guard_identical_to_hijack_check(self):
        base = "/workspace/tools/hijack-check/hijackcheck/"
        here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lpwatch")
        for f in ("secret_guard.py", "web_secrets.py", "addresses.py", "base58.py"):
            with open(base + f, "rb") as a, open(os.path.join(here, f), "rb") as b:
                self.assertEqual(hashlib.sha256(a.read()).hexdigest(), hashlib.sha256(b.read()).hexdigest(), f)


if __name__ == "__main__":
    unittest.main()
