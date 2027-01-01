#!/usr/bin/env python3
"""Unit tests for Dev Cash-Out Trace (offline; network replaced by fakes)."""
import base64
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from devcashout import check, demos, inputs, render, scan  # noqa: E402
from devcashout.ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM, associated_token_address  # noqa: E402

ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58(b):
    n = int.from_bytes(b, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = ALPH[r] + s
    return s


def addr(tag):
    return b58(hashlib.sha256(("devcash-" + tag).encode()).digest())


MINT = addr("mint")
CREATOR = addr("creator")
OTHER = addr("other")
RECV = addr("receiver")
WSOL = scan.WSOL
SYS = scan.SYSTEM
PUMP = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
PUMPSWAP = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"
PFEE = "pfeeUxB6jkeY1Hxd7CsFCAjcbHA9rWtchMGdZ6VojVZ"
L = 1_000_000_000
DEC = 6


def raw(ui):
    return int(round(ui * 10 ** DEC))


def make_tx(signer, tok_pre, tok_post, sol_pre, sol_post, programs=(), transfers=(), logs=(), fee=5000,
            fee_payer=None, stable=None, wsol=None, time_=1797900000, err=None, tok_owner=None):
    """Build a jsonParsed transaction. tok_* are ui token amounts of MINT owned by tok_owner (default signer)."""
    fee_payer = fee_payer or signer
    keys = []
    for k in (fee_payer, signer, CREATOR, OTHER, RECV, MINT):
        if k not in keys:
            keys.append(k)
    account_keys = [{"pubkey": k, "signer": k in (fee_payer, signer)} for k in keys]
    pre = [10 * L] * len(keys)
    post = [10 * L] * len(keys)
    i = keys.index(signer)
    pre[i], post[i] = int(sol_pre * L), int(sol_post * L)
    owner = tok_owner or signer
    pre_tb, post_tb = [], []
    if tok_pre:
        pre_tb.append({"accountIndex": keys.index(MINT), "mint": MINT, "owner": owner,
                       "uiTokenAmount": {"amount": str(raw(tok_pre))}})
    if tok_post:
        post_tb.append({"accountIndex": keys.index(MINT), "mint": MINT, "owner": owner,
                        "uiTokenAmount": {"amount": str(raw(tok_post))}})
    if stable:
        pre_tb.append({"accountIndex": keys.index(OTHER), "mint": scan.USDC, "owner": signer,
                       "uiTokenAmount": {"amount": str(int(stable[0] * 10 ** 6))}})
        post_tb.append({"accountIndex": keys.index(OTHER), "mint": scan.USDC, "owner": signer,
                        "uiTokenAmount": {"amount": str(int(stable[1] * 10 ** 6))}})
    if wsol:
        pre_tb.append({"accountIndex": keys.index(OTHER), "mint": WSOL, "owner": signer,
                       "uiTokenAmount": {"amount": str(int(wsol[0] * L))}})
        post_tb.append({"accountIndex": keys.index(OTHER), "mint": WSOL, "owner": signer,
                        "uiTokenAmount": {"amount": str(int(wsol[1] * L))}})
    ins = [{"programId": p} for p in programs]
    for tr in transfers:
        ins.append(tr)
    return {"blockTime": time_, "meta": {"err": err, "fee": fee, "preBalances": pre, "postBalances": post,
                                         "preTokenBalances": pre_tb, "postTokenBalances": post_tb,
                                         "logMessages": list(logs), "innerInstructions": []},
            "transaction": {"message": {"accountKeys": account_keys, "instructions": ins}}}


def spl_transfer(src_owner_acct, dst, mint=MINT):
    return {"program": "spl-token", "programId": SPL_TOKEN_PROGRAM,
            "parsed": {"type": "transfer", "info": {"source": src_owner_acct, "destination": dst, "mint": mint}}}


def sys_transfer(src, dst, sol, create=False):
    return {"program": "system", "programId": SYS,
            "parsed": {"type": "createAccount" if create else "transfer",
                       "info": {"source": src, "destination": dst, "lamports": int(sol * L)}}}


def ev_of(tx, wallet=CREATOR):
    p = scan.parse_tx("sig", tx, wallet, MINT)
    return scan.classify_event(p, DEC)


class TestClassify(unittest.TestCase):
    def test_buy(self):
        e = ev_of(make_tx(CREATOR, 0, 1000, 5, 3.9, programs=[PUMP]))
        self.assertEqual(e["kind"], "bought")
        self.assertAlmostEqual(e["paid_sol"], 1.1, places=3)

    def test_sell_for_sol(self):
        e = ev_of(make_tx(CREATOR, 1000, 0, 1, 4.8, programs=[PUMP]))
        self.assertEqual(e["kind"], "sold")
        self.assertAlmostEqual(e["sol"], 3.8, places=3)

    def test_sell_for_usdc(self):
        e = ev_of(make_tx(CREATOR, 1000, 0, 1, 0.999995, stable=(0, 250.0)))
        self.assertEqual(e["kind"], "sold")
        self.assertAlmostEqual(e["stable"], 250.0, places=3)

    def test_sell_for_wsol(self):
        e = ev_of(make_tx(CREATOR, 1000, 0, 1, 0.999995, wsol=(0, 2.5)))
        self.assertEqual(e["kind"], "sold")
        self.assertAlmostEqual(e["sol"], 2.5, places=3)

    def test_transfer_out_is_moved_not_sold(self):
        # Tokens leave, SOL drops by the rent of a new token account: not a sale.
        e = ev_of(make_tx(CREATOR, 1000, 400, 1, 0.645))
        self.assertEqual(e["kind"], "moved_out")

    def test_swap_without_visible_payment(self):
        e = ev_of(make_tx(CREATOR, 1000, 0, 1, 0.999, programs=[PUMPSWAP]))
        self.assertEqual(e["kind"], "sold")
        self.assertTrue(e.get("proceeds_unseen"))

    def test_fee_income_not_a_sale(self):
        e = ev_of(make_tx(CREATOR, 500, 500, 1, 1.8, fee_payer=OTHER))
        self.assertEqual(e["kind"], "incoming_sol")
        self.assertAlmostEqual(e["sol"], 0.8, places=3)

    def test_received_tokens_free(self):
        e = ev_of(make_tx(CREATOR, 0, 700, 1, 1, fee_payer=OTHER))
        self.assertEqual(e["kind"], "received")

    def test_created(self):
        e = ev_of(make_tx(CREATOR, 0, 0, 1, 0.99, programs=[PUMP], logs=["Program log: Instruction: CreateV2"]))
        self.assertEqual(e["kind"], "created")

    def test_ata_create_log_is_not_coin_creation(self):
        e = ev_of(make_tx(CREATOR, 0, 0, 1, 0.99, logs=["Program log: Create", "Program log: Instruction: CreateIdempotent"]))
        self.assertEqual(e["kind"], "other")

    def test_failed_tx(self):
        e = ev_of(make_tx(CREATOR, 1000, 0, 1, 3, err={"InstructionError": [0, "x"]}))
        self.assertEqual(e["kind"], "failed")

    def test_burn(self):
        tx = make_tx(CREATOR, 1000, 0, 1, 0.999)
        tx["transaction"]["message"]["instructions"].append(
            {"program": "spl-token", "programId": SPL_TOKEN_PROGRAM,
             "parsed": {"type": "burn", "info": {"account": MINT, "mint": MINT, "authority": CREATOR}}})
        self.assertEqual(ev_of(tx)["kind"], "burned")


def E(kind, tokens=0.0, sol=0.0, t=0, stable=0.0, recipients=None):
    return {"kind": kind, "tokens": tokens, "sol": sol, "stable": stable, "time": 1797900000 + t,
            "signature": "s", "swap": [], "signed": True, "recipients": recipients or [], "paid_sol": 0.0}


class TestAnalyze(unittest.TestCase):
    def verdict(self, evs, bal, complete=True, supply=1e9):
        a = scan.analyze(evs, supply, bal, complete)
        return scan.decide_verdict(a), a

    def test_holding(self):
        v, a = self.verdict([E("bought", 40e6)], 40e6)
        self.assertEqual(v, "holding")

    def test_partial(self):
        v, a = self.verdict([E("bought", 60e6), E("sold", -18e6, 22.4, 10)], 42e6)
        self.assertEqual(v, "partial")
        self.assertAlmostEqual(a["proceeds_sol"], 22.4)

    def test_cashed_out(self):
        v, a = self.verdict([E("bought", 80e6), E("sold", -78e6, 86.5, 10)], 2e6)
        self.assertEqual(v, "cashed_out")

    def test_moved_not_sold(self):
        v, a = self.verdict([E("bought", 70e6), E("moved_out", -65e6, 0, 10, recipients=[RECV])], 5e6)
        self.assertEqual(v, "moved")
        self.assertEqual(a["proceeds_sol"], 0)

    def test_moved_small_still_holding(self):
        v, _ = self.verdict([E("bought", 70e6), E("moved_out", -10e6, 0, 10)], 60e6)
        self.assertEqual(v, "holding")

    def test_never_held(self):
        v, _ = self.verdict([E("created")], 0)
        self.assertEqual(v, "never_held")

    def test_fees_not_counted_as_proceeds(self):
        v, a = self.verdict([E("bought", 40e6), E("incoming_sol", 0, 3.0, 5)], 40e6)
        self.assertEqual(v, "holding")
        self.assertEqual(a["proceeds_sol"], 0)
        self.assertAlmostEqual(a["incoming_sol"], 3.0)

    def test_tiny_sale_is_not_profit_taking(self):
        v, _ = self.verdict([E("bought", 40e6), E("sold", -0.4e6, 0.1, 5)], 39.6e6)
        self.assertEqual(v, "holding")

    def test_incomplete_history_gap_counted_as_sold(self):
        # SANT-like: balance 0, only part of the sales read.
        v, a = self.verdict([E("bought", 793e6), E("sold", -139e6, 742, 5)], 0, complete=False)
        self.assertEqual(v, "cashed_out")
        self.assertEqual(a["inferred"], "sold")

    def test_incomplete_history_gap_counted_as_moved(self):
        v, a = self.verdict([E("bought", 1000e6), E("moved_out", -49e6, 0, 5)], 0, complete=False)
        self.assertEqual(v, "moved")
        self.assertEqual(a["inferred"], "moved")

    def test_incomplete_history_unknown_gap(self):
        v, a = self.verdict([E("bought", 1000e6)], 0, complete=False)
        self.assertEqual(v, "no_history")

    def test_complete_history_no_inference(self):
        _, a = self.verdict([E("bought", 1000e6)], 0, complete=True)
        self.assertIsNone(a["inferred"])


class TestCreatorChoice(unittest.TestCase):
    def test_fee_vault_dropped(self):
        vault = addr("vault")
        pick = scan.choose_creator([("RugCheck", vault), ("Jupiter", CREATOR), ("GeckoTerminal", CREATOR)],
                                   {vault: PFEE, CREATOR: SYS}, {CREATOR: 4})
        self.assertEqual(pick["creator"], CREATOR)
        self.assertEqual(pick["vault"], vault)
        self.assertFalse(pick["disagree"])

    def test_all_agree(self):
        pick = scan.choose_creator([("RugCheck", CREATOR), ("Jupiter", CREATOR)], {CREATOR: SYS}, {})
        self.assertEqual(pick["sources"], ["RugCheck", "Jupiter"])

    def test_disagree_prefers_majority_then_activity(self):
        pick = scan.choose_creator([("RugCheck", OTHER), ("Jupiter", CREATOR), ("GeckoTerminal", CREATOR)],
                                   {OTHER: SYS, CREATOR: None}, {OTHER: 50, CREATOR: 2})
        self.assertEqual(pick["creator"], CREATOR)
        self.assertTrue(pick["disagree"])
        self.assertEqual(pick["others"][0]["address"], OTHER)

    def test_only_vault(self):
        vault = addr("vault")
        pick = scan.choose_creator([("RugCheck", vault)], {vault: PFEE}, {})
        self.assertIsNone(pick["creator"])

    def test_no_candidates(self):
        self.assertIsNone(scan.choose_creator([], {}, {})["creator"])


class TestFlowAndPrice(unittest.TestCase):
    def test_sol_transfers_from(self):
        tx = make_tx(CREATOR, 0, 0, 5, 1, transfers=[sys_transfer(CREATOR, RECV, 3.0, create=True),
                                                    sys_transfer(OTHER, CREATOR, 1.0)])
        out = scan.sol_transfers_from(tx, CREATOR)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0][0], RECV)
        self.assertAlmostEqual(out[0][1], 3.0)
        self.assertTrue(out[0][2])

    def test_failed_tx_no_transfers(self):
        tx = make_tx(CREATOR, 0, 0, 5, 1, transfers=[sys_transfer(CREATOR, RECV, 3.0)], err={"x": 1})
        self.assertEqual(scan.sol_transfers_from(tx, CREATOR), [])

    def test_price_near_top(self):
        t0 = 1797900000
        c = [[t0 - 7200, 1, 1.2, 0.9, 1.1, 1], [t0 - 3600, 1.1, 2.0, 1.0, 1.9, 1], [t0, 1.9, 1.9, 1.7, 1.8, 1],
             [t0 + 3600, 1.8, 1.8, 0.5, 0.6, 1]]
        ctx = scan.price_context(c, t0 + 60)
        self.assertEqual(ctx["label"], "near the top")

    def test_price_after_drop(self):
        t0 = 1797900000
        c = [[t0 - 7200, 1, 10.0, 0.9, 9, 1], [t0, 2, 2.5, 1.7, 2.0, 1]]
        ctx = scan.price_context(c, t0 + 60)
        self.assertEqual(ctx["label"], "after the price had already dropped")

    def test_price_missing(self):
        self.assertIsNone(scan.price_context([], 1))
        self.assertIsNone(scan.price_context(None, 1))

    def test_pick_rows(self):
        rows = list(range(100))
        got, full = scan.pick_rows(rows, 10)
        self.assertFalse(full)
        self.assertEqual(len(got), 10)
        self.assertEqual(got[:5], [0, 1, 2, 3, 4])
        self.assertEqual(got[-1], 99)
        self.assertEqual(scan.pick_rows(rows[:5], 10), (rows[:5], True))


class TestInputs(unittest.TestCase):
    def test_mint(self):
        p = inputs.parse_input(MINT)
        self.assertEqual(p["kind"], "address")
        self.assertEqual(p["address"], MINT)

    def test_links(self):
        for link in ("https://solscan.io/token/" + MINT, "https://dexscreener.com/solana/" + MINT,
                     "https://pump.fun/coin/" + MINT, "https://birdeye.so/token/" + MINT):
            self.assertEqual(inputs.parse_input(link)["kind"], "address", link)

    def test_ticker(self):
        self.assertEqual(inputs.parse_input("$TAPP")["kind"], "ticker")

    def test_demos(self):
        for d in demos.DEMO_ORDER:
            p = inputs.parse_input("demo " + d)
            self.assertEqual((p["kind"], p["demo"]), ("demo", d))
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("demo zzz")["kind"], "demo_unknown")

    def test_secrets(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        self.assertEqual(inputs.parse_input(seed)["kind"], "secret")
        kp = base64.b64encode(bytes(range(64))).decode()
        self.assertEqual(inputs.parse_input(kp)["kind"], "secret")
        plus = None
        for i in range(3000):
            cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
            if "+" in cand and "/" in cand:
                plus = cand
                break
        self.assertIsNotNone(plus)
        self.assertEqual(inputs.parse_input("https://solscan.io/token/" + plus)["kind"], "secret")
        self.assertEqual(inputs.parse_input("https://solscan.io/account/" + kp.replace("+", "%2B"))["kind"], "secret")
        self.assertEqual(inputs.parse_input("a3" * 32)["kind"], "secret")

    def test_invalid(self):
        self.assertEqual(inputs.parse_input("hello world!")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("https://example.com/claim")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("")["kind"], "empty")


class TestRender(unittest.TestCase):
    def test_demos_render(self):
        want = {"holding": "DEV HASN'T CASHED OUT", "partial": "DEV TOOK SOME PROFIT",
                "cashed-exchange": "DEV CASHED OUT", "transferred-not-sold": "DEV MOVED COINS, NOT SOLD",
                "unknown-creator": "CREATOR UNKNOWN"}
        for d, w in want.items():
            text, secret = check.run("demo " + d)
            self.assertFalse(secret)
            self.assertIn("DEMO", text)
            self.assertIn(w, text, d)
            self.assertIn("Read-only", text)
            self.assertIn("NFA", text)
            self.assertNotIn("@", text)
            self.assertNotIn("http", text)
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)

    def test_usage_and_secret(self):
        text, _ = check.run("")
        self.assertIn("/devcashout", text)
        self.assertIn("/devcash", text)
        seed = " ".join(["abandon"] * 11 + ["about"])
        text, secret = check.run(seed)
        self.assertTrue(secret)
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)

    def test_demo_list(self):
        text, _ = check.run("demo")
        for d in demos.DEMO_ORDER:
            self.assertIn("demo " + d, text)

    def test_flow_wording_more_than_proceeds(self):
        flow = {"out_sol": 387.0, "moved_share": 1.0, "destinations": [
            {"address": OTHER, "label": "another wallet", "sol": 387.0, "n": 1}]}
        # moved_share is capped at 1.0 in the scanner; emulate out > proceeds by passing > 1 directly
        flow["moved_share"] = 2.0
        txt = render._where_text(flow)
        self.assertIn("more than the sale money", txt)


class FakeNet:
    """Offline stand-in for Solana RPC + HTTP sources."""

    def __init__(self, creator=CREATOR, rc_creator=None, token_txs=None, balance=0.0, wallet_txs=None,
                 owners=None, jup_dev=None, gt_dev=None, flow_txs=None, candles=None):
        self.creator = creator
        self.rc_creator = rc_creator or creator
        self.token_txs = token_txs or []
        self.balance = balance
        self.wallet_txs = wallet_txs or []
        self.owners = owners or {}
        self.jup_dev = jup_dev
        self.gt_dev = gt_dev
        self.flow_txs = flow_txs or []
        self.candles = candles
        self.ata = associated_token_address(creator, MINT, TOKEN_2022_PROGRAM)
        self.by_sig = {}

    def rpc(self, method, params):
        if method == "getAccountInfo":
            a = params[0]
            if a == MINT:
                return {"value": {"owner": TOKEN_2022_PROGRAM, "lamports": 1,
                                  "data": {"parsed": {"type": "mint", "info": {"decimals": 6, "supply": str(raw(1e9))}}}}}
            if a in self.owners:
                return {"value": {"owner": self.owners[a], "lamports": 1}}
            return {"value": {"owner": SYS, "lamports": 2 * L}}
        if method == "getTokenAccountsByOwner":
            owner = params[0]
            if owner == self.creator and self.balance:
                return {"value": [{"pubkey": self.ata, "account": {"data": {"parsed": {"info": {
                    "tokenAmount": {"uiAmountString": str(self.balance)}}}}}}]}
            return {"value": []}
        if method == "getSignaturesForAddress":
            a = params[0]
            if a == self.ata:
                rows = self.token_txs
            elif a == self.creator:
                rows = self.wallet_txs + self.flow_txs
            else:
                rows = []
            out = []
            for i, tx in enumerate(rows):
                sig = "sig-%s-%d" % (a[:6], i)
                self.by_sig[sig] = tx
                out.append({"signature": sig, "blockTime": tx.get("blockTime"), "err": tx["meta"].get("err")})
            out.sort(key=lambda r: -(r["blockTime"] or 0))
            return out
        if method == "getTransaction":
            return self.by_sig.get(params[0])
        raise AssertionError(method)

    def get(self, url):
        if "rugcheck" in url:
            return {"creator": self.rc_creator, "creatorBalance": raw(self.balance),
                    "token": {"supply": str(raw(1e9)), "decimals": 6}, "tokenMeta": {"symbol": "TEST"},
                    "launchpad": {"platform": "pump_fun"}, "knownAccounts": {}}
        if "jup.ag" in url:
            return [{"id": MINT, "symbol": "TEST", "dev": self.jup_dev or self.creator}]
        if "/info" in url:
            return {"data": {"attributes": {"developer_address": self.gt_dev or self.creator}}}
        if "dexscreener.com/latest/dex/tokens" in url:
            return {"pairs": [{"chainId": "solana", "pairAddress": addr("pool"),
                               "baseToken": {"address": MINT, "symbol": "TEST"},
                               "quoteToken": {"address": WSOL, "symbol": "SOL"}, "liquidity": {"usd": 50000}}]}
        if "ohlcv" in url:
            return {"data": {"attributes": {"ohlcv_list": self.candles or []}}}
        return None


def scan_fake(fake):
    return scan.scan_token(MINT, None, fake.rpc, fake.get, use_cache=False)


class TestScanFake(unittest.TestCase):
    def test_cashed_out_end_to_end(self):
        t0 = 1797900000
        txs = [make_tx(CREATOR, 0, 80e6, 5, 1.9, programs=[PUMP], time_=t0),
               make_tx(CREATOR, 80e6, 2e6, 1.9, 88.4, programs=[PUMPSWAP], time_=t0 + 3600)]
        flow = [make_tx(CREATOR, 0, 0, 88, 4, transfers=[sys_transfer(CREATOR, "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9", 84.0)],
                        time_=t0 + 7200)]
        fake = FakeNet(token_txs=txs, balance=2e6, flow_txs=flow)
        rep = scan_fake(fake)
        self.assertEqual(rep["verdict"], "cashed_out")
        text = render.render_report(rep)
        self.assertIn("DEV CASHED OUT", text)
        self.assertIn("Binance", text)
        self.assertNotIn("http", text)

    def test_holding_end_to_end(self):
        txs = [make_tx(CREATOR, 0, 40e6, 5, 3.8, programs=[PUMP])]
        rep = scan_fake(FakeNet(token_txs=txs, balance=40e6))
        self.assertEqual(rep["verdict"], "holding")
        self.assertIn("DEV HASN'T CASHED OUT", render.render_report(rep))

    def test_moved_end_to_end(self):
        t0 = 1797900000
        txs = [make_tx(CREATOR, 0, 70e6, 5, 2.5, programs=[PUMP], time_=t0),
               make_tx(CREATOR, 70e6, 5e6, 2.5, 2.145, time_=t0 + 3600)]
        rep = scan_fake(FakeNet(token_txs=txs, balance=5e6))
        self.assertEqual(rep["verdict"], "moved")
        self.assertIn("MOVED COINS, NOT SOLD", render.render_report(rep))

    def test_fee_vault_creator_uses_jupiter_dev(self):
        vault = addr("vault")
        txs = [make_tx(CREATOR, 0, 40e6, 5, 3.8, programs=[PUMP])]
        fake = FakeNet(rc_creator=vault, owners={vault: PFEE}, token_txs=txs, balance=40e6)
        rep = scan_fake(fake)
        self.assertEqual(rep["creator"], CREATOR)
        self.assertIn("fee vault", render.render_report(rep))

    def test_unknown_creator(self):
        fake = FakeNet()
        fake.get_orig = fake.get

        def get(url):
            if "rugcheck" in url:
                return {"token": {"supply": "1", "decimals": 6}}
            if "jup.ag" in url:
                return [{"id": MINT, "symbol": "OLD"}]
            if "/info" in url:
                return {"data": {"attributes": {}}}
            return fake.get_orig(url)
        rep = scan.scan_token(MINT, None, fake.rpc, get, use_cache=False)
        self.assertEqual(rep["verdict"], "unknown_creator")
        self.assertIn("CREATOR UNKNOWN", render.render_report(rep))

    def test_wallet_input_rejected(self):
        fake = FakeNet()
        orig = fake.rpc

        def rpc(method, params):
            if method == "getAccountInfo" and params[0] == MINT:
                return {"value": {"owner": SYS, "lamports": 1}}
            return orig(method, params)
        with self.assertRaises(scan.NotToken):
            scan.scan_token(MINT, None, rpc, fake.get, use_cache=False)
        text, _ = check.run(MINT, rpc, fake.get)
        self.assertIn("looks like a wallet", text)


if __name__ == "__main__":
    unittest.main()
