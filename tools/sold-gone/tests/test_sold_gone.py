#!/usr/bin/env python3
"""Unit tests for Sold-and-Gone Check (offline, fake transports, no network)."""
import base64
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from soldgone import check as C  # noqa: E402
from soldgone import demos, inputs as I, render as R, scan as S  # noqa: E402
from soldgone.ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM, associated_token_address  # noqa: E402

MINT = "5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump"
POOL = "6RNuG2Pzfr5qHA5JUzXBqLn5m2MdfKHdJLCdnrpGFKN"
WSOL = S.WSOL
NOW = 1798300000.0


def wallet(i):
    # deterministic valid-looking base58 addresses (32 bytes)
    from soldgone.base58 import encode_base58
    return encode_base58(bytes([i + 1]) * 32)


def mint_acc(program=SPL_TOKEN_PROGRAM, supply="1000000000000000", decimals=6):
    return {"owner": program, "executable": False,
            "data": {"parsed": {"type": "mint", "info": {"supply": supply, "decimals": decimals}}}}


def tok_acc(owner, amount_ui, mint=MINT, program=SPL_TOKEN_PROGRAM):
    return {"owner": program, "executable": False,
            "data": {"parsed": {"type": "account", "info": {"mint": mint, "owner": owner,
                                                            "tokenAmount": {"uiAmountString": str(amount_ui)}}}}}


def trade(i, w, side, usd, amt, ts, tx=None, pool_leg=None):
    a = {"block_timestamp": ts, "tx_hash": tx or "tx%d" % i, "tx_from_address": w, "kind": side,
         "volume_in_usd": str(usd)}
    if side == "sell":
        a.update({"from_token_address": MINT, "to_token_address": WSOL, "from_token_amount": str(amt),
                  "to_token_amount": "1"})  # nosec B105 - test fixture amount
    else:
        a.update({"from_token_address": WSOL, "to_token_address": MINT, "from_token_amount": "1",  # nosec B105 - test fixture amount
                  "to_token_amount": str(amt)})
    return {"id": "solana_%d" % i, "type": "trade", "attributes": a}


class World:
    """Fake RPC + HTTP world."""

    def __init__(self, trades, balances=None, tops=None, dev=None, pools=(POOL,), rug=True, kind="mint",
                 supply="1000000000000000", rpc_fail_balances=False, trades_none=False):
        self.trades = trades
        self.balances = balances or {}
        self.tops = tops or {}
        self.dev = dev
        self.pools = list(pools)
        self.rug = rug
        self.kind = kind
        self.supply = supply
        self.rpc_fail_balances = rpc_fail_balances
        self.trades_none = trades_none
        self.ata_owner = {}
        self.calls = []

    def rpc(self, method, params):
        self.calls.append(method)
        if method == "getMultipleAccounts":
            out = []
            for a in params[0]:
                if a == MINT:
                    out.append(mint_acc(supply=self.supply))
                elif a == POOL:
                    out.append({"owner": "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "executable": False,
                                "data": ["", "base64"]})
                elif a in self.ata_owner:
                    w, prog = self.ata_owner[a]
                    if self.rpc_fail_balances:
                        raise S.net.RpcError("down")
                    b = self.balances.get(w, "missing")
                    out.append(None if b == "missing" else tok_acc(w, b, program=prog))
                elif a == "Wa11et1111111111111111111111111111111111111":
                    out.append({"owner": S.SYSTEM, "executable": False, "data": ["", "base64"]})
                else:
                    out.append(None)
            return {"value": out}
        raise S.net.RpcError("unexpected " + method)

    def register(self, wallets):
        for w in wallets:
            for prog in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
                self.ata_owner[associated_token_address(w, MINT, prog)] = (w, prog)

    def get(self, url):
        self.calls.append(url)
        if "dexscreener.com/latest/dex/tokens/" in url:
            return {"pairs": [{"chainId": "solana", "pairAddress": POOL, "dexId": "pumpswap",
                               "liquidity": {"usd": 5000}, "baseToken": {"address": MINT, "symbol": "JESUS"},
                               "quoteToken": {"address": WSOL}}]}
        if "dexscreener.com/latest/dex/pairs/" in url:
            return {"pairs": [{"chainId": "solana", "pairAddress": POOL, "dexId": "pumpswap",
                               "baseToken": {"address": MINT}, "quoteToken": {"address": WSOL}}]}
        if "/trades" in url:
            return None if self.trades_none else {"data": self.trades}
        if "rugcheck" in url:
            if not self.rug:
                return None
            known = {p: {"name": "Pump Fun AMM", "type": "AMM"} for p in self.pools}
            if self.dev:
                known[self.dev] = {"name": "Creator", "type": "CREATOR"}
            return {"creator": self.dev, "knownAccounts": known, "markets": [],
                    "topHolders": [{"owner": o, "address": "acct" + o[:6], "uiAmount": v, "pct": 1.0}
                                   for o, v in self.tops.items()],
                    "token": {"supply": 1000000000000000, "decimals": 6}, "tokenMeta": {"symbol": "JESUS"},
                    "totalHolders": 200}
        if "jup.ag" in url:
            return [{"id": MINT, "symbol": "JESUS", "liquidity": 5000}]
        if "geckoterminal" in url and url.endswith("/info"):
            return {"data": {"attributes": {"symbol": "JESUS"}}}
        return None


def run_world(world, wallets, arg=MINT):
    world.register(wallets)
    kind = I.parse_input(arg)
    if kind["kind"] == "ticker":
        return S.scan_token(None, "token", world.rpc, world.get, now=NOW, use_cache=False, ticker=kind["ticker"])
    return S.scan_token(kind["address"], kind.get("hint"), world.rpc, world.get, now=NOW, use_cache=False)


def ts(i):
    import datetime
    return datetime.datetime.fromtimestamp(NOW - 60 * i, datetime.timezone.utc).isoformat().replace("+00:00", "Z")


class TradeTests(unittest.TestCase):
    def test_normalize_sides_and_amounts(self):
        w = wallet(1)
        rows = [trade(1, w, "sell", 10, 500, ts(1)), trade(2, w, "buy", 5, 200, ts(2))]
        out = S.normalize_trades(rows, MINT)
        self.assertEqual([t["side"] for t in out], ["sell", "buy"])
        self.assertEqual(out[0]["amt"], 500)
        self.assertEqual(out[1]["amt"], 200)

    def test_normalize_skips_bad_rows(self):
        rows = [{"attributes": {"volume_in_usd": "x"}}, None, {"nope": 1}, trade(1, "not base58 0OIl", "sell", 1, 1, ts(1))]
        self.assertEqual(S.normalize_trades(rows, MINT), [])

    def test_group_by_tx_merges_legs(self):
        w = wallet(1)
        rows = S.normalize_trades([trade(1, w, "sell", 10, 100, ts(1), tx="same"),
                                   trade(2, w, "sell", 15, 150, ts(1), tx="same")], MINT)
        g = S.group_by_tx(rows)
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0]["usd"], 25)
        self.assertEqual(g[0]["amt"], 250)
        self.assertEqual(g[0]["legs"], 2)

    def test_group_both_sides_keeps_net(self):
        w = wallet(1)
        rows = S.normalize_trades([trade(1, w, "sell", 10, 100, ts(1), tx="s"),
                                   trade(2, w, "buy", 4, 40, ts(1), tx="s")], MINT)
        g = S.group_by_tx(rows)
        self.assertEqual(g[0]["side"], "sell")
        self.assertEqual(g[0]["usd"], 6)

    def test_rank_net_sellers(self):
        a, b, c = wallet(1), wallet(2), wallet(3)
        txs = S.group_by_tx(S.normalize_trades([
            trade(1, a, "sell", 100, 10, ts(1)), trade(2, b, "sell", 50, 5, ts(2)),
            trade(3, b, "buy", 60, 6, ts(3)), trade(4, c, "sell", 70, 7, ts(4)),
            trade(5, POOL, "sell", 999, 9, ts(5))], MINT))
        r = S.rank_net_sellers(S.wallet_stats(txs), {POOL})
        self.assertEqual([x["w"] for x in r], [a, c])

    def test_bot_detection(self):
        self.assertTrue(S.is_bot({"nb": 3, "ns": 3, "buy": 100, "sell": 90}))
        self.assertFalse(S.is_bot({"nb": 1, "ns": 3, "buy": 100, "sell": 90}))
        self.assertFalse(S.is_bot({"nb": 3, "ns": 3, "buy": 10, "sell": 900}))

    def test_parse_time(self):
        self.assertAlmostEqual(S.parse_time("2026-12-26T16:43:10Z"), 1798303390.0, delta=1)
        self.assertEqual(S.parse_time(1798303393000), 1798303393.0)
        self.assertIsNone(S.parse_time("garbage"))

    def test_fmt_pt(self):
        self.assertTrue(S.fmt_pt(1798303390.0).endswith("PT"))
        self.assertEqual(S.fmt_pt(None), "unknown")


class ClassifyTests(unittest.TestCase):
    def s(self, sold=1000.0, w=None):
        return {"w": w or wallet(1), "sell_amt": sold}

    def test_left_zero(self):
        self.assertEqual(S.classify(self.s(), {"found": True, "balance": 0.0}, {}, True)[0], "left")

    def test_left_one_percent(self):
        self.assertEqual(S.classify(self.s(), {"found": True, "balance": 10.0}, {}, True)[0], "left")

    def test_sold_part(self):
        self.assertEqual(S.classify(self.s(), {"found": True, "balance": 400.0}, {}, True)[0], "sold_part")

    def test_missing_closed_is_left(self):
        st, b, note = S.classify(self.s(), {"found": False, "balance": 0.0}, {}, True)
        self.assertEqual((st, note), ("left", "token account closed"))

    def test_missing_but_top_holder_elsewhere(self):
        w = wallet(1)
        st, b, note = S.classify(self.s(w=w), {"found": False, "balance": 0.0}, {w: 800.0}, True)
        self.assertEqual((st, b, note), ("sold_part", 800.0, "holds in another token account"))

    def test_missing_rug_down_not_found(self):
        self.assertEqual(S.classify(self.s(), {"found": False, "balance": 0.0}, {}, False)[0], "not_found")

    def test_empty_ata_but_other_account_in_tops(self):
        w = wallet(1)
        st, b, _ = S.classify(self.s(w=w), {"found": True, "balance": 0.0}, {w: 900.0}, True)
        self.assertEqual((st, b), ("sold_part", 900.0))

    def test_token_amount_parsing(self):
        self.assertEqual(S.token_amount(tok_acc(wallet(1), "12.5"), MINT), 12.5)
        self.assertIsNone(S.token_amount(tok_acc(wallet(1), "12.5", mint=POOL), MINT))
        self.assertIsNone(S.token_amount(None, MINT))
        self.assertIsNone(S.token_amount(mint_acc(), MINT))

    def test_ata_derivation_differs_by_program(self):
        a = associated_token_address(wallet(1), MINT, SPL_TOKEN_PROGRAM)
        b = associated_token_address(wallet(1), MINT, TOKEN_2022_PROGRAM)
        self.assertTrue(a and b and a != b)


def scenario(kind):
    """Build trades + balances for a scenario. Returns (trades, balances, wallets)."""
    ws = [wallet(i) for i in range(1, 9)]
    rows, i = [], 0
    balances = {}
    if kind == "all_left":
        for k in range(6):
            i += 1
            rows.append(trade(i, ws[k], "sell", 1000 - 50 * k, 10_000_000 - k * 1000, ts(i)))
            balances[ws[k]] = "missing" if k % 2 else 0.0
        for k in range(6, 8):
            i += 1
            rows.append(trade(i, ws[k], "buy", 300, 3000, ts(i)))
    elif kind == "some_left":
        for k in range(6):
            i += 1
            rows.append(trade(i, ws[k], "sell", 1000 - 50 * k, 10_000_000, ts(i)))
            balances[ws[k]] = "missing" if k < 2 else 5_000_000.0
        i += 1
        rows.append(trade(i, ws[7], "buy", 300, 3000, ts(i)))
    elif kind == "still_hold":
        for k in range(4):
            i += 1
            rows.append(trade(i, ws[k], "sell", 1000 - 50 * k, 10_000_000, ts(i)))
            balances[ws[k]] = 6_000_000.0
        for k in range(4, 8):
            i += 1
            rows.append(trade(i, ws[k], "buy", 300, 3000, ts(i)))
    elif kind == "bots":
        for k in range(2):
            for _j in range(4):
                i += 1
                rows.append(trade(i, ws[k], "sell", 500, 5000, ts(i)))
                i += 1
                rows.append(trade(i, ws[k], "buy", 450, 4500, ts(i)))
            balances[ws[k]] = 0.0
        i += 1
        rows.append(trade(i, ws[7], "buy", 300, 3000, ts(i)))
    elif kind == "thin":
        rows.append(trade(1, ws[0], "sell", 10, 100, ts(1)))
        rows.append(trade(2, ws[1], "buy", 10, 100, ts(2)))
    return rows, balances, ws


class ScanFlowTests(unittest.TestCase):
    def scan(self, kind, **kw):
        rows, bal, ws = scenario(kind)
        w = World(rows, bal, **kw)
        return run_world(w, ws), ws

    def test_all_left(self):
        rep, ws = self.scan("all_left")
        self.assertEqual(rep["verdict"], "all_left")
        self.assertEqual(rep["left"], 6)
        self.assertEqual(rep["counted"], 6)
        self.assertAlmostEqual(rep["left_supply_pct"], sum(10_000_000 - k * 1000 for k in range(6)) / 1e9 * 100, 6)
        self.assertEqual(rep["got_earlier"], 6)
        notes = {s["note"] for s in rep["sellers"]}
        self.assertIn("token account closed", notes)
        self.assertIn("account open but empty", notes)

    def test_some_left(self):
        rep, _ = self.scan("some_left")
        self.assertEqual(rep["verdict"], "some_left")
        self.assertEqual((rep["left"], rep["counted"]), (2, 6))

    def test_still_hold(self):
        rep, _ = self.scan("still_hold")
        self.assertEqual(rep["verdict"], "still_hold")
        self.assertEqual(rep["left"], 0)

    def test_bots(self):
        rep, _ = self.scan("bots")
        self.assertEqual(rep["verdict"], "bots")
        self.assertTrue(all(s["status"] == "bot" for s in rep["sellers"]))

    def test_thin(self):
        rep, _ = self.scan("thin")
        self.assertEqual(rep["verdict"], "too_few")

    def test_pool_accounts_excluded(self):
        rows, bal, ws = scenario("still_hold")
        rows.append(trade(99, POOL, "sell", 99999, 9e8, ts(1)))
        rep = run_world(World(rows, bal), ws)
        self.assertNotIn(POOL, [s["w"] for s in rep["sellers"]])

    def test_dev_marked(self):
        rows, bal, ws = scenario("all_left")
        rep = run_world(World(rows, bal, dev=ws[0]), ws)
        self.assertTrue(rep["dev_in_sellers"])
        self.assertTrue(rep["sellers"][0]["dev"])
        t = R.render_report(rep)
        self.assertIn("DEV / creator", t)
        self.assertIn("/devcashout", t)

    def test_top_holder_second_look(self):
        rows, bal, ws = scenario("all_left")
        bal = dict(bal)
        bal[ws[1]] = "missing"
        rep = run_world(World(rows, bal, tops={ws[1]: 9_000_000.0}), ws)
        s1 = next(s for s in rep["sellers"] if s["w"] == ws[1])
        self.assertEqual(s1["status"], "sold_part")
        self.assertTrue(s1["top_holder_now"])

    def test_rugcheck_down_missing_balance_not_found(self):
        rows, bal, ws = scenario("all_left")
        rep = run_world(World(rows, bal, rug=False), ws)
        missing = [s for s in rep["sellers"] if s["note"] == "balance not found"]
        self.assertTrue(missing)
        self.assertTrue(all(s["status"] == "not_found" for s in missing))

    def test_balances_rpc_down_never_green(self):
        rows, bal, ws = scenario("still_hold")
        rep = run_world(World(rows, bal, rpc_fail_balances=True), ws)
        self.assertEqual(rep["verdict"], "unknown")
        t = R.render_report(rep)
        self.assertIn("COULD NOT CHECK", t)
        self.assertNotIn("\U0001F7E2", t)

    def test_trades_unavailable(self):
        rows, bal, ws = scenario("still_hold")
        rep = run_world(World(rows, bal, trades_none=True), ws)
        self.assertEqual(rep["verdict"], "unknown")
        self.assertIn("trades_unavailable", rep["reasons"])

    def test_pool_address_maps_to_coin(self):
        rows, bal, ws = scenario("all_left")
        w = World(rows, bal)
        w.register(ws)
        orig = w.rpc

        def rpc(method, params):
            if method == "getMultipleAccounts" and params[0][0] == POOL:
                return {"value": [{"owner": "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "executable": False,
                                   "data": ["", "base64"]}]}
            return orig(method, params)
        rep = S.scan_token(POOL, None, rpc, w.get, now=NOW, use_cache=False)
        self.assertEqual(rep["mint"], MINT)
        self.assertEqual(rep["pasted_pair"], POOL)
        self.assertIn("You pasted pool", R.render_report(rep))

    def test_ticker(self):
        rows, bal, ws = scenario("some_left")
        rep = run_world(World(rows, bal), ws, arg="$JESUS")
        self.assertEqual(rep["mint"], MINT)
        self.assertIn("Ticker $JESUS", R.render_report(rep))

    def test_wallet_rejected(self):
        w = World([], {})
        with self.assertRaises(S.NotToken):
            S.scan_token("Wa11et1111111111111111111111111111111111111", None, w.rpc, w.get, use_cache=False)

    def test_wallet_message(self):
        t, sec = C.run("Wa11et1111111111111111111111111111111111111",
                       World([], {}).rpc, World([], {}).get)
        self.assertIn("looks like a wallet", t)
        self.assertFalse(sec)

    def test_network_error_friendly(self):
        def bad(method, params):
            raise S.net.RpcError("network error")
        t, _ = C.run(MINT, bad, lambda u: None)
        self.assertIn("COULD NOT CHECK", t)

    def test_supply_from_mint(self):
        self.assertEqual(S.mint_supply(mint_acc()), 1e9)
        self.assertIsNone(S.mint_supply(None))

    def test_half_left_is_some(self):
        rows, bal, ws = scenario("some_left")
        for k in (2,):
            bal[ws[k]] = "missing"
        rep = run_world(World(rows, bal), ws)
        self.assertEqual((rep["left"], rep["counted"]), (3, 6))
        self.assertEqual(rep["verdict"], "some_left")

    def test_majority_left_is_red(self):
        rows, bal, ws = scenario("some_left")
        for k in (2, 3):
            bal[ws[k]] = "missing"
        rep = run_world(World(rows, bal), ws)
        self.assertEqual((rep["left"], rep["counted"]), (4, 6))
        self.assertEqual(rep["verdict"], "all_left")


class DemoTests(unittest.TestCase):
    WANT = {"still-hold": "BIG SELLERS STILL HOLD", "some-left": "SOME BIG SELLERS LEFT",
            "all-left": "BIG SELLERS SOLD OUT AND LEFT", "bots": "TRADERS / BOTS ARE THE BIG SELLERS",
            "thin": "TOO FEW TRADES"}

    def test_demo_verdicts(self):
        for d, want in self.WANT.items():
            t, _ = C.run("demo " + d)
            self.assertIn(want, t, d)
            self.assertIn("DEMO", t)

    def test_command_forms(self):
        for form in ("demo all-left", "demo-all-left", "demo allleft", "DEMO ALL-LEFT"):
            t, _ = C.run(form)
            self.assertIn("BIG SELLERS SOLD OUT AND LEFT", t, form)

    def test_demo_list(self):
        t, _ = C.run("demo")
        for d in demos.DEMO_ORDER:
            self.assertIn("demo " + d, t)

    def test_unknown_demo(self):
        t, _ = C.run("demo nope")
        self.assertIn("demo still-hold", t)

    def test_thin_demo_not_green(self):
        t, _ = C.run("demo thin")
        self.assertNotIn("\U0001F7E2", t)


class InputTests(unittest.TestCase):
    def test_mint(self):
        self.assertEqual(I.parse_input(MINT)["kind"], "address")

    def test_links(self):
        for link in ("https://solscan.io/token/" + MINT, "https://dexscreener.com/solana/" + POOL,
                     "https://pump.fun/coin/" + MINT, "https://birdeye.so/token/" + MINT):
            self.assertEqual(I.parse_input(link)["kind"], "address", link)

    def test_ticker(self):
        self.assertEqual(I.parse_input("$JESUS")["kind"], "ticker")

    def test_empty_and_invalid(self):
        self.assertEqual(I.parse_input("")["kind"], "empty")
        self.assertEqual(I.parse_input("https://example.com/claim")["kind"], "invalid")
        self.assertEqual(I.parse_input("0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045")["kind"], "invalid")

    def test_seed_phrase_secret(self):
        self.assertEqual(I.parse_input(" ".join(["abandon"] * 11 + ["about"]))["kind"], "secret")

    def test_base64_key_with_plus_and_slash_in_link(self):
        plus = None
        for i in range(2000):
            cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
            if "+" in cand and "/" in cand:
                plus = cand
                break
        self.assertEqual(I.parse_input("https://solscan.io/token/" + plus)["kind"], "secret")

    def test_hex_key_secret(self):
        self.assertEqual(I.parse_input("a3" * 32)["kind"], "secret")

    def test_secret_reply_never_echoes(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        t, sec = C.run(seed)
        self.assertTrue(sec)
        self.assertIn("STOP", t)
        self.assertNotIn("abandon", t)


class RenderTests(unittest.TestCase):
    def all_texts(self):
        return [R.render_report(demos.demo_report(d), demo=True) for d in demos.DEMO_ORDER]

    def test_all_demos_label_safe(self):
        for t in self.all_texts() + [R.usage(), R.demo_list()]:
            self.assertNotRegex(t, r"@[A-Za-z0-9_]")
            self.assertNotIn("http", t)
            self.assertIn("NFA", t)
            self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)
            self.assertNotIn("is a scam", t.lower())

    def test_usage_and_lists(self):
        u = R.usage()
        self.assertIn("/soldgone", u)
        self.assertIn("Alias: /exitedsellers", u)
        self.assertIn("Never paste a seed phrase", u)

    def test_plain_verdict_before_details(self):
        t = R.render_report(demos.demo_report("all-left"))
        self.assertLess(t.index("BIG SELLERS SOLD OUT AND LEFT"), t.index("Biggest recent net sellers"))
        self.assertLess(t.index("Biggest recent net sellers"), t.index("Details:"))

    def test_wallets_truncated(self):
        t = R.render_report(demos.demo_report("some-left"))
        self.assertNotIn("Some1111111111111111111111111111111111111a", t)
        self.assertIn("Some\u2026111a", t)

    def test_hostile_symbol_sanitized(self):
        rep = demos.demo_report("still-hold")
        rep["symbol"] = "@evil https://x.y \u202e"
        t = R.render_report(rep)
        self.assertNotIn("@evil", t)
        self.assertNotIn("https://", t)

    def test_not_token_and_ticker_messages(self):
        self.assertIn("wallet", R.not_token(MINT, "wallet"))
        self.assertIn("$ABC", R.ticker_problem("ABC", "not_found", []))
        t = R.ticker_problem("ABC", "ambiguous", [(MINT, "ABC", 100.0)])
        self.assertIn("5gXk\u2026pump", t)

    def test_formats(self):
        self.assertEqual(R.usd(1234), "$1,234")
        self.assertEqual(R.usd(42000), "$42.0k")
        self.assertEqual(R.tokens(2.5e6), "2.50M")
        self.assertEqual(R.pct(0.001), "<0.01%")
        self.assertEqual(R.span(5400), "1.5 hours")

    def test_grammar_one_left(self):
        rep = demos.demo_report("some-left")
        rep["left"] = 1
        self.assertIn("1 of the 5 biggest recent sellers of DEMOSOME now holds nothing", R.render_report(rep))


if __name__ == "__main__":
    unittest.main(verbosity=1)
