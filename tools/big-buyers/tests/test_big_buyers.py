#!/usr/bin/env python3
"""Unit tests for Big Buyers Check (offline, fake transports, no network)."""
import base64
import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from bigbuyers import check as C  # noqa: E402
from bigbuyers import demos, inputs as I, render as R, scan as S  # noqa: E402
from bigbuyers.ata import SPL_TOKEN_PROGRAM  # noqa: E402
from bigbuyers.base58 import encode_base58  # noqa: E402

MINT = "5gXkGQd3oEagc7gkRi2m19gpn9zNnkJyxqu5k2w6pump"
POOL = "6RNuG2Pzfr5qHA5JUzXBqLn5m2MdfKHdJLCdnrpGFKN"
WALLET = "Wa11et1111111111111111111111111111111111111"
WSOL = S.WSOL
NOW = 1798300000.0


def wallet(i):
    return encode_base58(bytes([i + 1]) * 32)


def mint_acc():
    return {"owner": SPL_TOKEN_PROGRAM, "executable": False,
            "data": {"parsed": {"type": "mint", "info": {"supply": "1000000000000000", "decimals": 6}}}}


def trade(i, w, side, usd, ts, tx=None, amt=100):
    a = {"block_timestamp": ts, "tx_hash": tx or "tx%d" % i, "tx_from_address": w, "kind": side,
         "volume_in_usd": str(usd)}
    if side == "sell":
        a.update({"from_token_address": MINT, "to_token_address": WSOL, "from_token_amount": str(amt),
                  "to_token_amount": "1"})  # nosec B105 - test fixture amount
    else:
        a.update({"from_token_address": WSOL, "to_token_address": MINT, "from_token_amount": "1",  # nosec B105 - test fixture amount
                  "to_token_amount": str(amt)})
    return {"id": "solana_%d" % i, "type": "trade", "attributes": a}


def ts(minutes_ago, secs=0):
    return datetime.datetime.fromtimestamp(NOW - 60 * minutes_ago - secs, datetime.timezone.utc).isoformat().replace(
        "+00:00", "Z")


class World:
    """Fake RPC + HTTP world."""

    def __init__(self, trades, pools=(POOL,), rug=True, kind="mint", trades_none=False, no_pairs=False,
                 sources_down=False, dev=None):
        self.trades = trades
        self.pools = list(pools)
        self.rug = rug
        self.kind = kind
        self.trades_none = trades_none
        self.no_pairs = no_pairs
        self.sources_down = sources_down
        self.dev = dev
        self.calls = []

    def rpc(self, method, params):
        self.calls.append(method)
        if method == "getMultipleAccounts":
            out = []
            for a in params[0]:
                if a == MINT:
                    out.append(mint_acc())
                elif a == POOL and self.kind == "pool":
                    out.append({"owner": "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "executable": False,
                                "data": ["", "base64"]})
                elif a == WALLET:
                    out.append({"owner": S.SYSTEM, "executable": False, "data": ["", "base64"]})
                else:
                    out.append(None)
            return {"value": out}
        raise S.net.RpcError("unexpected " + method)

    def get(self, url):
        self.calls.append(url)
        if self.sources_down:
            return None
        if "dexscreener.com/latest/dex/tokens/" in url:
            if self.no_pairs:
                return {"pairs": []}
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
            return {"creator": self.dev, "knownAccounts": known, "markets": [], "topHolders": [],
                    "token": {"supply": 1000000000000000, "decimals": 6}, "tokenMeta": {"symbol": "JESUS"},
                    "totalHolders": 200}
        if "jup.ag" in url:
            if "query=BONK" in url:
                return [{"id": MINT, "symbol": "BONK", "liquidity": 500000}]
            if "query=NOPE" in url:
                return []
            if "query=DUP" in url:
                return [{"id": MINT, "symbol": "DUP", "liquidity": 5000},
                        {"id": POOL, "symbol": "DUP", "liquidity": 4000}]
            return [{"id": MINT, "symbol": "JESUS", "liquidity": 5000}]
        if "geckoterminal" in url and url.endswith("/info"):
            return {"data": {"attributes": {"symbol": "JESUS"}}}
        if "geckoterminal" in url and url.endswith("/pools"):
            return {"data": []}
        return None




def scan(world, arg=MINT):
    kind = I.parse_input(arg)
    if kind["kind"] == "ticker":
        return S.scan_token(None, "token", world.rpc, world.get, now=NOW, use_cache=False, ticker=kind["ticker"])
    return S.scan_token(kind["address"], kind.get("hint"), world.rpc, world.get, now=NOW, use_cache=False)


def build_trades(spec, gap_min=1):
    """spec: list of (wallet_index, side, usd). Newest first."""
    return [trade(i, wallet(w), side, usd, ts(i * gap_min)) for i, (w, side, usd) in enumerate(spec)]


def many_spec():
    spec = []
    for i in range(30):
        spec.append((10 + i, "buy", 100))
    for i in range(6):
        spec.append((10 + i, "buy", 90))
    for i in range(8):
        spec.append((50 + i, "sell", 70))
    return spec


def some_spec():
    spec = []
    for k in range(3):
        for _j in range(3):
            spec.append((k, "buy", 500))
    for i in range(20):
        spec.append((20 + i, "buy", 300))
    for i in range(5):
        spec.append((50 + i, "sell", 100))
    return spec


def few_spec():
    """YANG-style: 3 wallets make most of the buys, over and over."""
    spec = []
    for _j in range(40):
        spec.append((0, "buy", 50))
    for _j in range(30):
        spec.append((1, "buy", 40))
    for _j in range(20):
        spec.append((2, "buy", 30))
    for i in range(10):
        spec.append((20 + i, "buy", 60))
    for i in range(6):
        spec.append((50 + i, "sell", 40))
    return spec


def pool_doc(h1=None, h6=None):
    tx = {}
    if h1:
        tx["h1"] = {"buys": h1[0], "buyers": h1[1], "sells": h1[2], "sellers": h1[3]}
    if h6:
        tx["h6"] = {"buys": h6[0], "buyers": h6[1], "sells": h6[2], "sellers": h6[3]}
    return {"data": {"attributes": {"address": POOL, "transactions": tx}}}


class PoolWorld(World):
    def __init__(self, trades, pool=None, jup_stats=None, **kw):
        super().__init__(trades, **kw)
        self.pool = pool
        self.jup_stats = jup_stats

    def get(self, url):
        if self.sources_down:
            return None
        if "geckoterminal" in url and "/pools/" in url and not url.endswith("/trades"):
            self.calls.append(url)
            return self.pool
        if "jup.ag" in url and self.jup_stats is not None and "query=" + MINT in url:
            self.calls.append(url)
            return [{"id": MINT, "symbol": "JESUS", "liquidity": 5000, "stats1h": self.jup_stats}]
        return super().get(url)


class TradeTests(unittest.TestCase):
    def test_normalize_sides(self):
        w = wallet(1)
        out = S.normalize_trades([trade(1, w, "sell", 10, ts(1)), trade(2, w, "buy", 5, ts(2))], MINT)
        self.assertEqual([t["side"] for t in out], ["sell", "buy"])

    def test_normalize_skips_bad_rows(self):
        rows = [{"attributes": {"volume_in_usd": "x"}}, None, {"nope": 1},
                trade(1, "not base58 0OIl", "sell", 1, ts(1))]
        self.assertEqual(S.normalize_trades(rows, MINT), [])

    def test_group_by_tx_merges_legs(self):
        w = wallet(1)
        rows = S.normalize_trades([trade(1, w, "buy", 10, ts(1), tx="same"),
                                   trade(2, w, "buy", 15, ts(1), tx="same")], MINT)
        g = S.group_by_tx(rows)
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0]["usd"], 25)
        self.assertEqual(g[0]["legs"], 2)

    def test_median(self):
        self.assertEqual(S.median([]), None)
        self.assertEqual(S.median([3, 1, 2]), 2)
        self.assertEqual(S.median([4, 1, 2, 3]), 2.5)

    def test_parse_time(self):
        self.assertAlmostEqual(S.parse_time("2026-12-26T16:43:10Z"), 1798303390.0, delta=1)
        self.assertEqual(S.parse_time(1798303393000), 1798303393.0)
        self.assertIsNone(S.parse_time("garbage"))

    def test_fmt_pt(self):
        self.assertTrue(S.fmt_pt(1798303390.0).endswith("PT"))
        self.assertEqual(S.fmt_pt(None), "unknown")

    def test_gecko_window(self):
        g = S.gecko_window(pool_doc(h1=(4224, 21, 3900, 30)), "h1")
        self.assertEqual((g["buys"], g["buyers"]), (4224, 21))
        self.assertAlmostEqual(g["buys_per_buyer"], 4224 / 21)
        self.assertIsNone(S.gecko_window(pool_doc(h1=(5, 0, 1, 1)), "h1")["buyers"])
        self.assertIsNone(S.gecko_window(None, "h1"))
        self.assertIsNone(S.gecko_window(pool_doc(), "h6"))
        self.assertIsNone(S.gecko_window({"data": {"attributes": {}}}, "h1"))

    def test_tier_rules(self):
        self.assertEqual(S.tier_from(0.10, 1.2, 50), "many")
        self.assertEqual(S.tier_from(0.36, 1.2, 50), "some")
        self.assertEqual(S.tier_from(0.10, 2.1, 50), "some")
        self.assertEqual(S.tier_from(0.50, 1.2, 50), "few")
        self.assertEqual(S.tier_from(0.10, 3.0, 50), "few")
        self.assertEqual(S.tier_from(None, 4.0, 21), "few")
        self.assertEqual(S.tier_from(None, 1.1, 21), "many")


class VerdictTests(unittest.TestCase):
    def test_many(self):
        rep = scan(World(build_trades(many_spec())))
        self.assertEqual(rep["verdict"], "many")
        self.assertEqual(rep["buying_wallets"], 30)
        self.assertEqual(rep["buys"], 36)
        self.assertLess(rep["top3_share"], S.SOME_TOP3)
        self.assertIn("MANY DIFFERENT BUYERS", R.render_report(rep))

    def test_some(self):
        rep = scan(World(build_trades(some_spec())))
        self.assertEqual(rep["verdict"], "some")
        self.assertTrue(S.SOME_TOP3 <= rep["top3_share"] < S.FEW_TOP3 or rep["buys_per_buyer"] >= S.SOME_BPB)
        self.assertIn("SOME BUYING IS CONCENTRATED", R.render_report(rep))

    def test_few(self):
        rep = scan(World(build_trades(few_spec())))
        self.assertEqual(rep["verdict"], "few")
        self.assertEqual(rep["buying_wallets"], 13)
        self.assertGreaterEqual(rep["top3_share"], S.FEW_TOP3)
        text = R.render_report(rep)
        self.assertIn("A FEW WALLETS ARE DOING MOST OF THE BUYING", text)
        self.assertIn("only 13 wallets made the buys", text)
        self.assertIn("buys over and over", text)

    def test_shares_formula(self):
        rep = scan(World(build_trades(some_spec())))
        rows = rep["buyers_list"]
        self.assertAlmostEqual(rep["top1_share"], rows[0]["buy_usd"] / rep["buy_volume_usd"])
        self.assertAlmostEqual(rep["top3_share"], sum(r["buy_usd"] for r in rows[:3]) / rep["buy_volume_usd"])
        self.assertAlmostEqual(rep["buys_per_buyer"], rep["buys"] / rep["buying_wallets"])
        self.assertGreaterEqual(rep["top3_share"], rep["top1_share"])
        self.assertEqual(rep["one_buy_buyers"] + sum(1 for r in rows if r["buys"] > 1) >= rep["one_buy_buyers"], True)

    def test_sellers_not_counted_as_buyers(self):
        rep = scan(World(build_trades(many_spec())))
        self.assertEqual(rep["buying_wallets"], 30)
        self.assertEqual(rep["sells"], 8)

    def test_pool_account_left_out(self):
        rows = build_trades(many_spec())
        rows.append(trade(999, POOL, "buy", 100000, ts(0)))
        rep = scan(World(rows))
        self.assertEqual(rep["excluded_accounts"], 1)
        self.assertLess(rep["buy_volume_usd"], 100000)
        self.assertEqual(rep["verdict"], "many")

    def test_dev_tag(self):
        rep = scan(World(build_trades(few_spec()), dev=wallet(0)))
        self.assertTrue(rep["buyers_list"][0]["dev"])
        self.assertIn("DEV / creator", R.render_report(rep))

    def test_window_span(self):
        rep = scan(World(build_trades(many_spec(), gap_min=2)))
        self.assertAlmostEqual(rep["window_span_s"], 2 * 60 * (len(many_spec()) - 1), delta=1)
        self.assertIn("last %d trades, about" % len(many_spec()), R.render_report(rep))

    def test_cross_checks_shown(self):
        w = PoolWorld(build_trades(many_spec()), pool=pool_doc(h1=(96, 71, 60, 44), h6=(520, 330, 410, 260)),
                      jup_stats={"numBuys": 101, "numTraders": 120, "numOrganicBuyers": 64, "buyVolume": 31000})
        rep = scan(w)
        self.assertEqual(rep["gecko_h1"]["buyers"], 71)
        self.assertEqual(rep["gecko_h6"]["buys"], 520)
        self.assertEqual(rep["jup_1h"]["organic_buyers"], 64)
        text = R.render_report(rep)
        self.assertIn("GeckoTerminal last hour: 96 buys from 71 buyers", text)
        self.assertIn("GeckoTerminal last 6 hours: 520 buys from 330 buyers", text)
        self.assertIn("Jupiter last hour: 101 buys, 120 traders, 64 organic buyers", text)
        self.assertEqual(rep["basis"], "trades")

    def test_missing_h1_buyers_ok(self):
        w = PoolWorld(build_trades(many_spec()), pool=pool_doc(h1=(96, 0, 60, 44)))
        rep = scan(w)
        self.assertIsNone(rep["gecko_h1"]["buyers"])
        self.assertIn("96 buys from ? buyers", R.render_report(rep))

    def test_fallback_to_gecko_when_trades_missing(self):
        w = PoolWorld([], pool=pool_doc(h1=(4224, 21, 3900, 30)), trades_none=True)
        rep = scan(w)
        self.assertEqual(rep["verdict"], "few")
        self.assertEqual(rep["basis"], "gecko_h1")
        text = R.render_report(rep)
        self.assertIn("only 21 wallets made the buys", text)
        self.assertIn("buyer counts only", text)
        self.assertNotIn("top 3 made", text)

    def test_fallback_h6_when_h1_quiet(self):
        w = PoolWorld([], pool=pool_doc(h1=(1, 1, 0, 0), h6=(300, 200, 100, 90)), trades_none=True)
        rep = scan(w)
        self.assertEqual(rep["basis"], "gecko_h6")
        self.assertEqual(rep["verdict"], "many")

    def test_trades_unavailable_and_no_gecko(self):
        rep = scan(PoolWorld([], trades_none=True))
        self.assertEqual(rep["verdict"], "unknown")
        self.assertIn("COULD NOT CHECK", R.render_report(rep))

    def test_too_few_buys(self):
        rep = scan(World(build_trades([(1, "buy", 10), (2, "sell", 10), (3, "buy", 5)])))
        self.assertEqual(rep["verdict"], "too_few")
        self.assertIn("TOO FEW TRADES", R.render_report(rep))

    def test_too_few_buyers(self):
        rep = scan(World(build_trades([(1, "buy", 10), (2, "buy", 10)] * 5)))
        self.assertEqual(rep["verdict"], "too_few")
        self.assertEqual(rep["reasons"], ["few_buyers"])

    def test_thin_trades_rescued_by_gecko(self):
        w = PoolWorld(build_trades([(1, "buy", 10), (2, "buy", 10)]), pool=pool_doc(h1=(50, 40, 20, 15)))
        rep = scan(w)
        self.assertEqual(rep["basis"], "gecko_h1")
        self.assertEqual(rep["verdict"], "many")

    def test_no_trades(self):
        rep = scan(World([]))
        self.assertEqual(rep["verdict"], "too_few")

    def test_no_pool(self):
        rep = scan(World([], no_pairs=True))
        self.assertEqual(rep["verdict"], "unknown")
        self.assertIn("trading pool", R.render_report(rep))

    def test_sources_down(self):
        w = World([], sources_down=True)
        text, secret = C.run(MINT, w.rpc, w.get)
        self.assertFalse(secret)
        self.assertIn("COULD NOT CHECK", text)

    def test_pool_address_resolves_coin(self):
        rep = scan(World(build_trades(many_spec()), kind="pool"), POOL)
        self.assertEqual(rep["mint"], MINT)
        self.assertEqual(rep["pasted_pair"], POOL)
        self.assertIn("You pasted pool", R.render_report(rep))

    def test_wallet_is_not_a_coin(self):
        text, _ = C.run(WALLET, World([]).rpc, World([]).get)
        self.assertIn("looks like a wallet", text)

    def test_stablecoin_refused(self):
        w = World([])
        orig = w.rpc

        def rpc(method, params):
            if params[0][0] == S.USDC:
                return {"value": [mint_acc()]}
            return orig(method, params)
        text, _ = C.run(S.USDC, rpc, w.get)
        self.assertIn("stablecoin", text)

    def test_ticker(self):
        rep = scan(World(build_trades(many_spec())), "BONK")
        self.assertEqual(rep["ticker"], "BONK")
        self.assertIn("Ticker $BONK matched", R.render_report(rep))

    def test_ticker_not_found(self):
        text, _ = C.run("NOPE", World([]).rpc, World([]).get)
        self.assertIn("could not find a Solana coin", text)

    def test_ticker_ambiguous(self):
        text, _ = C.run("$DUP", World([]).rpc, World([]).get)
        self.assertIn("more than one coin", text)

    def test_no_balance_reads(self):
        w = World(build_trades(many_spec()))
        scan(w)
        self.assertTrue(all(c == "getMultipleAccounts" for c in w.calls if not c.startswith("http")))

    def test_only_free_hosts(self):
        w = PoolWorld(build_trades(many_spec()), pool=pool_doc(h1=(9, 8, 1, 1)))
        scan(w)
        for c in w.calls:
            if c.startswith("http"):
                self.assertNotIn("helius", c)
                self.assertNotIn("birdeye", c)


class InputTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(I.parse_input("")["kind"], "empty")
        self.assertIn("How to use", C.run("")[0])

    def test_demos(self):
        for d in demos.DEMO_ORDER:
            self.assertEqual(I.parse_input("demo " + d), {"kind": "demo", "demo": d})
            self.assertEqual(I.parse_input("demo-" + d), {"kind": "demo", "demo": d})
        self.assertEqual(I.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(I.parse_input("demo nope")["kind"], "demo_unknown")

    def test_address_and_links(self):
        self.assertEqual(I.parse_input(MINT)["address"], MINT)
        self.assertEqual(I.parse_input("https://solscan.io/token/" + MINT)["address"], MINT)
        self.assertEqual(I.parse_input("https://dexscreener.com/solana/" + POOL)["address"], POOL)
        self.assertEqual(I.parse_input("https://pump.fun/coin/" + MINT)["address"], MINT)
        self.assertEqual(I.parse_input("$BONK"), {"kind": "ticker", "ticker": "BONK"})

    def test_invalid(self):
        self.assertEqual(I.parse_input("hello world!")["kind"], "invalid")
        self.assertEqual(I.parse_input("https://example.com/claim")["kind"], "invalid")
        self.assertEqual(I.parse_input("0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045")["kind"], "invalid")
        self.assertIn("/bigbuyers", C.run("nonsense here")[0])

    def test_secrets(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        kp = base64.b64encode(bytes(range(64))).decode()
        for s in (seed, kp, "a3" * 32, "https://solscan.io/account/" + kp.replace("+", "%2B")):
            self.assertEqual(I.parse_input(s)["kind"], "secret", s[:12])
            text, secret = C.run(s)
            self.assertTrue(secret)
            self.assertIn("STOP", text)
            self.assertNotIn(s[:20], text)
        self.assertNotEqual(I.parse_input(MINT)["kind"], "secret")


class RenderTests(unittest.TestCase):
    def test_demo_verdicts(self):
        want = {"many": "MANY DIFFERENT BUYERS", "some": "SOME BUYING IS CONCENTRATED",
                "few": "A FEW WALLETS ARE DOING MOST OF THE BUYING", "thin": "TOO FEW TRADES"}
        for d, v in want.items():
            text = C.run("demo " + d)[0]
            self.assertIn(v, text)
            self.assertIn("DEMO", text)
            self.assertIn("NFA", text)
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)

    def test_demo_tiers_match(self):
        self.assertEqual(demos.demo_report("many")["verdict"], "many")
        some = demos.demo_report("some")
        self.assertEqual(S.tier_from(some["top3_share"], some["buys_per_buyer"], some["buying_wallets"]), "some")
        few = demos.demo_report("few")
        self.assertEqual(S.tier_from(few["top3_share"], few["buys_per_buyer"], few["buying_wallets"]), "few")

    def test_label_safe(self):
        import re
        for d in demos.DEMO_ORDER:
            text = C.run("demo " + d)[0]
            self.assertIsNone(re.search(r"@[A-Za-z0-9_]", text))
            self.assertNotIn("http", text)

    def test_verdict_before_details(self):
        text = C.run("demo few")[0]
        self.assertLess(text.index("A FEW WALLETS ARE DOING MOST OF THE BUYING"), text.index("Who made the buys"))
        self.assertLess(text.index("Who made the buys"), text.index("Details:"))

    def test_no_wash_trade_wording(self):
        for d in demos.DEMO_ORDER:
            text = C.run("demo " + d)[0].lower()
            for bad in ("wash", "scam", "rug pull", "rugpull", "manipulat"):
                self.assertNotIn(bad, text)

    def test_singular_forms(self):
        self.assertEqual(R._plural(1, "buy", "buys"), "buy")
        self.assertEqual(R._plural(2, "wallet", "wallets"), "wallets")

    def test_hostile_symbol_cleaned(self):
        rep = demos.demo_report("some")
        rep["symbol"] = "@evil https://x.com\u202e"
        text = R.render_report(rep)
        self.assertNotIn("@evil", text)
        self.assertNotIn("https://", text)

    def test_span_text(self):
        self.assertEqual(R.span(20), "under 1 min")
        self.assertEqual(R.span(2760), "about 46 min")
        self.assertEqual(R.span(7200), "about 2.0 hours")

    def test_usage_alias(self):
        self.assertIn("Alias: /buyercheck", R.usage())
        self.assertIn("Never paste a seed phrase", R.usage())

    def test_message_length_live_shape(self):
        rep = scan(World(build_trades(few_spec())))
        self.assertLessEqual(len(R.render_report(rep).encode("utf-16-le")) // 2, 4096)


if __name__ == "__main__":
    unittest.main()
