#!/usr/bin/env python3
"""Unit tests for Quick-Flip Check (offline, fake transports, no network)."""
import base64
import datetime
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from quickflip import check as C  # noqa: E402
from quickflip import demos, inputs as I, render as R, scan as S  # noqa: E402
from quickflip.ata import SPL_TOKEN_PROGRAM  # noqa: E402
from quickflip.base58 import encode_base58  # noqa: E402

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


def holding_spec():
    spec = []
    for i in range(20):
        spec.append((10 + i, "buy", 100))
    for i in range(6):
        spec.append((40 + i, "sell", 80))
    spec += [(1, "buy", 50), (1, "sell", 50)]
    return spec


def mixed_spec():
    spec = []
    for k in range(4):
        spec += [(k, "buy", 300), (k, "sell", 280)]
    for i in range(8):
        spec.append((20 + i, "buy", 200))
    for i in range(5):
        spec.append((40 + i, "sell", 150))
    return spec


def flipping_spec():
    spec = []
    for k in range(10):
        spec += [(k, "buy", 500), (k, "sell", 480), (k, "buy", 200)]
    for i in range(3):
        spec.append((30 + i, "buy", 100))
    return spec


def bots_spec():
    spec = []
    for k in range(2):
        for _j in range(5):
            spec += [(k, "buy", 40), (k, "sell", 38)]
    for i in range(4):
        spec.append((30 + i, "buy", 60))
    return spec


def selling_spec():
    spec = []
    for i in range(12):
        spec.append((10 + i, "sell", 300))
    for i in range(5):
        spec.append((40 + i, "buy", 60))
    spec += [(1, "buy", 40), (1, "sell", 30)]
    return spec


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
        rows = S.normalize_trades([trade(1, w, "sell", 10, ts(1), tx="same"),
                                   trade(2, w, "sell", 15, ts(1), tx="same")], MINT)
        g = S.group_by_tx(rows)
        self.assertEqual(len(g), 1)
        self.assertEqual(g[0]["usd"], 25)
        self.assertEqual(g[0]["legs"], 2)

    def test_bot_detection(self):
        self.assertTrue(S.is_bot({"nb": 3, "ns": 3, "buy": 100, "sell": 90}))
        self.assertFalse(S.is_bot({"nb": 1, "ns": 3, "buy": 100, "sell": 90}))
        self.assertFalse(S.is_bot({"nb": 3, "ns": 3, "buy": 10, "sell": 900}))

    def test_classify_wallet(self):
        self.assertEqual(S.classify_wallet({"nb": 4, "ns": 4, "buy": 100, "sell": 90}), "bot")
        self.assertEqual(S.classify_wallet({"nb": 1, "ns": 1, "buy": 100, "sell": 90}), "flipper")
        self.assertEqual(S.classify_wallet({"nb": 2, "ns": 0, "buy": 100, "sell": 0}), "only_bought")
        self.assertEqual(S.classify_wallet({"nb": 0, "ns": 2, "buy": 0, "sell": 50}), "only_sold")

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


class VerdictTests(unittest.TestCase):
    def test_holding(self):
        rep = scan(World(build_trades(holding_spec())))
        self.assertEqual(rep["verdict"], "holding")
        self.assertLessEqual(rep["flip_share"], S.HOLD_MAX)
        self.assertEqual(rep["only_bought"], 20)
        self.assertEqual(rep["flippers"], 1)

    def test_mixed(self):
        rep = scan(World(build_trades(mixed_spec())))
        self.assertEqual(rep["verdict"], "mixed")
        self.assertTrue(S.HOLD_MAX < rep["flip_share"] < S.FLIP_MIN)

    def test_flipping(self):
        rep = scan(World(build_trades(flipping_spec())))
        self.assertEqual(rep["verdict"], "flipping")
        self.assertGreaterEqual(rep["flip_share"], S.FLIP_MIN)

    def test_bots_labelled_separately(self):
        rep = scan(World(build_trades(bots_spec())))
        self.assertEqual(rep["verdict"], "bots")
        self.assertEqual(rep["bots"], 2)
        self.assertEqual(rep["flippers"], 0)
        self.assertGreaterEqual(rep["bot_share"], S.BOTS_MIN)
        self.assertTrue(rep["bots_small_sizes"])
        text = R.render_report(rep)
        self.assertIn("BOT / MARKET MAKER", text)
        self.assertNotIn("MOSTLY QUICK FLIPPING", text)

    def test_selling_not_called_holding(self):
        rep = scan(World(build_trades(selling_spec())))
        self.assertEqual(rep["verdict"], "selling")
        self.assertIn("MOSTLY SELLING", R.render_report(rep))

    def test_flip_share_formula(self):
        rep = scan(World(build_trades(mixed_spec())))
        self.assertAlmostEqual(rep["flip_share"], rep["flip_volume_usd"] / rep["total_volume_usd"])
        parts = rep["flip_share"] + rep["bot_share"] + rep["only_bought_share"] + rep["only_sold_share"]
        self.assertAlmostEqual(parts, 1.0)
        self.assertAlmostEqual(rep["two_sided_share"], rep["flip_share"] + rep["bot_share"])

    def test_pool_account_left_out(self):
        spec = mixed_spec() + [(0, "buy", 1)]
        rows = build_trades(spec)
        rows.append(trade(999, POOL, "buy", 100000, ts(0)))
        rep = scan(World(rows))
        self.assertEqual(rep["excluded_accounts"], 1)
        self.assertLess(rep["total_volume_usd"], 100000)

    def test_dev_tag(self):
        rep = scan(World(build_trades(mixed_spec()), dev=wallet(0)))
        self.assertTrue(any(r["dev"] for r in rep["top_flippers"]))

    def test_window_span(self):
        rep = scan(World(build_trades(holding_spec(), gap_min=2)))
        self.assertAlmostEqual(rep["window_span_s"], 2 * 60 * (len(holding_spec()) - 1), delta=1)
        self.assertFalse(rep["short_window"])
        self.assertIn("last %d trades, about" % len(holding_spec()), R.render_report(rep))

    def test_short_window_warning(self):
        rep = scan(World(build_trades(holding_spec(), gap_min=0.1)))
        self.assertTrue(rep["short_window"])
        self.assertIn("window is very short", R.render_report(rep))

    def test_too_few_trades(self):
        rep = scan(World(build_trades([(1, "buy", 10), (2, "sell", 10), (3, "buy", 5)])))
        self.assertEqual(rep["verdict"], "too_few")
        self.assertIn("TOO FEW TRADES", R.render_report(rep))

    def test_too_few_wallets(self):
        rep = scan(World(build_trades([(1, "buy", 10), (2, "sell", 10)] * 5)))
        self.assertEqual(rep["verdict"], "too_few")
        self.assertEqual(rep["reasons"], ["few_wallets"])

    def test_no_trades(self):
        rep = scan(World([]))
        self.assertEqual(rep["verdict"], "too_few")

    def test_trades_unavailable(self):
        rep = scan(World([], trades_none=True))
        self.assertEqual(rep["verdict"], "unknown")
        self.assertIn("COULD NOT CHECK", R.render_report(rep))

    def test_no_pool(self):
        rep = scan(World([], no_pairs=True))
        self.assertEqual(rep["verdict"], "unknown")
        self.assertIn("trading pool", R.render_report(rep))

    def test_sources_down(self):
        text, secret = C.run(MINT, World([], sources_down=True).rpc, World([], sources_down=True).get)
        self.assertFalse(secret)
        self.assertIn("COULD NOT CHECK", text)

    def test_pool_address_resolves_coin(self):
        rep = scan(World(build_trades(mixed_spec()), kind="pool"), POOL)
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
        rep = scan(World(build_trades(mixed_spec())), "BONK")
        self.assertEqual(rep["ticker"], "BONK")
        self.assertIn("Ticker $BONK matched", R.render_report(rep))

    def test_ticker_not_found(self):
        text, _ = C.run("NOPE", World([]).rpc, World([]).get)
        self.assertIn("could not find a Solana coin", text)

    def test_ticker_ambiguous(self):
        text, _ = C.run("$DUP", World([]).rpc, World([]).get)
        self.assertIn("more than one coin", text)

    def test_no_balance_reads(self):
        w = World(build_trades(mixed_spec()))
        scan(w)
        self.assertTrue(all(c == "getMultipleAccounts" for c in w.calls if not c.startswith("http")))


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
        self.assertIn("/quickflip", C.run("nonsense here")[0])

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
        want = {"holding": "MOSTLY HOLDING", "mixed": "MIXED", "flipping": "MOSTLY QUICK FLIPPING",
                "bots": "BOTS / MARKET MAKERS DO MOST OF THE TRADING", "thin": "TOO FEW TRADES"}
        for d, v in want.items():
            text = C.run("demo " + d)[0]
            self.assertIn(v, text)
            self.assertIn("DEMO", text)
            self.assertIn("NFA", text)
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)

    def test_demo_mixed_share_matches_tier(self):
        rep = demos.demo_report("mixed")
        self.assertTrue(S.HOLD_MAX < rep["flip_share"] < S.FLIP_MIN)
        rep = demos.demo_report("holding")
        self.assertLessEqual(rep["flip_share"], S.HOLD_MAX)
        rep = demos.demo_report("flipping")
        self.assertGreaterEqual(rep["flip_share"], S.FLIP_MIN)

    def test_label_safe(self):
        import re
        for d in demos.DEMO_ORDER:
            text = C.run("demo " + d)[0]
            self.assertIsNone(re.search(r"@[A-Za-z0-9_]", text))
            self.assertNotIn("http", text)

    def test_verdict_before_details(self):
        text = C.run("demo flipping")[0]
        self.assertLess(text.index("MOSTLY QUICK FLIPPING"), text.index("Who did the trading"))
        self.assertLess(text.index("Who did the trading"), text.index("Details:"))

    def test_singular_wallet(self):
        text = C.run("demo bots")[0]
        self.assertIn("1 wallet,", text)
        self.assertNotIn("1 wallets", text)

    def test_hostile_symbol_cleaned(self):
        rep = demos.demo_report("mixed")
        rep["symbol"] = "@evil https://x.com\u202e"
        text = R.render_report(rep)
        self.assertNotIn("@evil", text)
        self.assertNotIn("https://", text)

    def test_span_text(self):
        self.assertEqual(R.span(20), "under 1 min")
        self.assertEqual(R.span(2760), "about 46 min")
        self.assertEqual(R.span(7200), "about 2.0 hours")

    def test_usage_alias(self):
        self.assertIn("Alias: /flipcheck", R.usage())
        self.assertIn("Never paste a seed phrase", R.usage())


if __name__ == "__main__":
    unittest.main()
