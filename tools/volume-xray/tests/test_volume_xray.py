#!/usr/bin/env python3
"""Offline unit tests for Volume X-Ray (Telegram port of web v2). No network: fixtures captured Dec 25 2026."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from vx import detectors as D  # noqa: E402
from vx.guard import inspect_volume_input as insp  # noqa: E402
from vx.lookup import resolve_ticker, run_check  # noqa: E402
from vx.net import NetworkUnavailableError, VolumeClient, _check_url  # noqa: E402
from vx.parse import merge_market_payloads, parse_gecko_trades  # noqa: E402
from vx.render import render  # noqa: E402
from vx.scenarios import SCENARIOS, run_scenario  # noqa: E402
from vx.score import analyze_tape  # noqa: E402

FIX = json.load(open(os.path.join(os.path.dirname(HERE), "fixtures", "live-jup-bonk.json")))
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
BONK_POOL = merge_market_payloads([FIX["bonk_solana"], FIX["bonk_any"]], BONK)["pairAddress"]

WORDS12 = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"


class Fake:
    def __init__(self, fail=False, trades_fail=False, jup_fail=False):
        self.calls = []
        self.fail, self.trades_fail, self.jup_fail = fail, trades_fail, jup_fail

    def dex_solana(self, mint):
        self.calls.append(("dex_solana", mint))
        if self.fail:
            raise NetworkUnavailableError("down")
        if mint == JUP:
            return FIX["jup_solana"]
        return FIX["bonk_solana"] if mint == BONK else []

    def dex_any(self, mint):
        self.calls.append(("dex_any", mint))
        if self.fail:
            raise NetworkUnavailableError("down")
        if mint == JUP:
            return FIX["jup_any"]
        return FIX["bonk_any"] if mint == BONK else {"pairs": None}

    def dex_pair(self, pair, chain="solana"):
        self.calls.append(("dex_pair", pair))
        if pair == "C8Gr6AUuq9hEdSYJzoEpNcdjpojPZwqG5MtQbeouNNwg":
            pairs = [p for p in FIX["jup_any"].get("pairs") or [] if p.get("pairAddress") == pair]
            return {"pairs": pairs}
        return {"pairs": None}

    def dex_search(self, ticker):
        self.calls.append(("dex_search", ticker))
        return FIX["bonk_dexsearch"]

    def jup_search(self, ticker):
        self.calls.append(("jup_search", ticker))
        if self.jup_fail:
            raise NetworkUnavailableError("down")
        return FIX["jup_search"] if ticker.upper() == "BONK" else []

    def gecko_trades(self, network, pool):
        self.calls.append(("gecko", pool))
        if self.trades_fail:
            raise NetworkUnavailableError("down")
        return FIX["bonk_trades"] if pool == BONK_POOL else FIX["jup_trades"]


def tape(n, wallets, size=100.0, side=None, start=1_700_000_000_000):
    out = []
    for i in range(n):
        out.append({"wallet": "W%d" % (i % wallets), "side": side or ("buy" if i % 2 == 0 else "sell"),
                    "volumeUsd": size * (1 + (i % 5) * 0.2), "timestamp": start + i * 30_000})
    return out


class ScenarioTests(unittest.TestCase):
    def test_scenarios_match_expected(self):
        for sid, s in SCENARIOS.items():
            r = run_scenario(sid)
            self.assertEqual(r["verdict"], s["expectedVerdict"], sid)

    def test_wash_loop_score_low(self):
        self.assertLess(run_scenario("wash-loop")["organicScore"], 20)

    def test_organic_tape_has_no_spikes(self):
        r = run_scenario("organic-tape")
        self.assertEqual(sum(1 for b in r["histogram"] if b["spike"]), 0)

    def test_demo_commands(self):
        for q, v in (("demo wash", "wash"), ("demo mixed", "mixed"), ("demo organic", "organic")):
            res = run_check(q, None)
            self.assertEqual(res["kind"], "result")
            self.assertEqual(res["result"]["verdict"], v)
        self.assertEqual(run_check("demo", None)["kind"], "scenario-list")


class DetectorTests(unittest.TestCase):
    def test_top_wallet_volume_share_ranked_by_volume(self):
        # v1 should-fix 4: one wallet with many tiny trades, another with one huge trade.
        trades = [{"wallet": "small", "side": "buy", "volumeUsd": 1.0, "timestamp": i} for i in range(30)]
        trades.append({"wallet": "whale", "side": "sell", "volumeUsd": 5000.0, "timestamp": 100})
        c = D.detect_concentration(trades)
        self.assertGreater(c["topWalletVolumeShare"], 0.98)
        self.assertAlmostEqual(c["topWalletTradeShare"], 30 / 31)

    def test_single_bin_tiny_tape_not_spike(self):
        # v2 optional polish: identical-size tiny tape is not marked as a spike.
        trades = tape(5, 5, size=25.0)
        for t in trades:
            t["volumeUsd"] = 25.0
        bins = D.build_histogram(trades, 25.0)
        self.assertEqual(len(bins), 1)
        self.assertFalse(bins[0]["spike"])

    def test_single_bin_robotic_tape_is_spike(self):
        trades = [{"wallet": "W%d" % i, "side": "buy", "volumeUsd": 25.0, "timestamp": i} for i in range(60)]
        bins = D.build_histogram(trades, 25.0)
        self.assertTrue(bins[0]["spike"])

    def test_unsorted_input_sorted_before_last_300(self):
        trades = run_scenario("organic-tape") and SCENARIOS["organic-tape"]["trades"]()
        shuffled = list(reversed(trades))
        a = analyze_tape(trades, SCENARIOS["organic-tape"]["market"])
        b = analyze_tape(shuffled, SCENARIOS["organic-tape"]["market"])
        self.assertAlmostEqual(a["organicScore"], b["organicScore"])
        self.assertEqual(a["verdict"], b["verdict"])

    def test_few_trades_insufficient(self):
        r = analyze_tape(tape(5, 5), None)
        self.assertEqual(r["verdict"], "insufficient")
        self.assertEqual(r["organicScore"], 0)

    def test_thin_tape_not_organic(self):
        r = analyze_tape(tape(15, 15), {"liquidityUsd": 500000, "volume": {"h24": 10000}})
        self.assertNotEqual(r["verdict"], "organic")

    def test_thin_buy_only_insufficient(self):
        r = analyze_tape(tape(12, 12, side="buy"), {"liquidityUsd": 500000, "volume": {"h24": 10000}})
        self.assertEqual(r["verdict"], "insufficient")
        self.assertNotIn("mixed buy and sell sizes", r["plainEnglish"])

    def test_deep_liquidity_softening_not_for_wash_like(self):
        # Wash-like tapes (<= 10 unique wallets) are never softened.
        trades = []
        for i in range(120):
            trades.append({"wallet": "B%d" % (i % 3), "side": "buy" if i % 2 == 0 else "sell", "volumeUsd": 50.0,
                           "timestamp": 1_700_000_000_000 + i * 20_000})
        r = analyze_tape(trades, {"liquidityUsd": 5_000_000, "volume": {"h24": 1_000_000}})
        self.assertFalse(r["softening"]["appliedDeepLiquidity"])
        self.assertEqual(r["verdict"], "wash")

    def test_wash_copy_says_top_3(self):
        trades = []
        for i in range(100):
            w = "T%d" % (i % 3) if i < 70 else "O%d" % i
            trades.append({"wallet": w, "side": "buy" if i % 3 else "sell", "volumeUsd": 10.0 + i * 3.7,
                           "timestamp": 1_700_000_000_000 + i * 900_000})
        r = analyze_tape(trades, {"liquidityUsd": 5000, "volume": {"h24": 90000}})
        if "came from the top" in r["plainEnglish"]:
            self.assertIn("top 3 wallets", r["plainEnglish"])
            self.assertNotIn("top 4 wallets", r["plainEnglish"])


class ParseTests(unittest.TestCase):
    def test_market_fixture(self):
        m = merge_market_payloads([FIX["jup_solana"], FIX["jup_any"]], JUP)
        self.assertEqual(m["tokenSymbol"], "JUP")
        self.assertEqual(m["chainId"], "solana")
        self.assertGreater(m["liquidityUsd"], 0)

    def test_trades_fixture_sorted_and_capped(self):
        tr = parse_gecko_trades(FIX["jup_trades"])
        self.assertLessEqual(len(tr), 300)
        self.assertGreater(len(tr), 50)
        self.assertEqual(tr, sorted(tr, key=lambda t: t["timestamp"]))

    def test_gecko_iso_timestamp(self):
        tr = parse_gecko_trades({"data": [{"attributes": {"tx_from_address": "A", "kind": "buy",
                                                          "volume_in_usd": "12.5",
                                                          "block_timestamp": "2026-12-25T10:00:00Z"}}]})
        self.assertEqual(len(tr), 1)
        self.assertAlmostEqual(tr[0]["timestamp"], 1798192800000, delta=1)


class LookupTests(unittest.TestCase):
    def test_live_fixture_jup_organic(self):
        res = run_check(JUP, Fake())
        self.assertEqual(res["kind"], "result")
        self.assertEqual(res["result"]["verdict"], "organic")

    def test_ticker_prefers_verified_real_bonk(self):
        f = Fake()
        res = run_check("BONK", f)
        self.assertEqual(res["ticker"]["picked"]["mint"], BONK)
        self.assertTrue(res["ticker"]["picked"]["verified"])

    def test_ticker_fallback_dex_ranks_by_volume(self):
        picked, _ = resolve_ticker(Fake(jup_fail=True), "BONK")
        self.assertEqual(picked["mint"], BONK)
        self.assertEqual(picked["source"], "dexscreener")

    def test_pool_address(self):
        res = run_check("C8Gr6AUuq9hEdSYJzoEpNcdjpojPZwqG5MtQbeouNNwg", Fake())
        self.assertEqual(res["kind"], "result")
        self.assertTrue(res["poolMode"])

    def test_not_found(self):
        res = run_check("EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm", Fake())  # WIF mint: no fixture -> not found
        self.assertEqual(res["kind"], "not-found")

    def test_market_unavailable(self):
        res = run_check(JUP, Fake(fail=True))
        self.assertEqual(res["kind"], "unavailable")

    def test_trades_unavailable_is_not_a_verdict(self):
        res = run_check(JUP, Fake(trades_fail=True))
        self.assertEqual(res["kind"], "result")
        self.assertTrue(res["tradesFailed"])
        self.assertEqual(res["result"]["verdict"], "insufficient")
        self.assertIn("recent-trades feed did not answer", render(res))

    def test_ticker_not_found(self):
        self.assertEqual(run_check("ZZZZQQ", Fake())["kind"], "ticker-not-found")


SECRETS = [
    WORDS12,
    "my seed phrase is " + WORDS12,
    "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about",
    "1. abandon 2. ability 3. able 4. about 5. above 6. absent 7. absorb 8. abstract 9. absurd 10. abuse "
    "11. access 12. accident",
    "a" * 64,
    "0x" + "b" * 64,
    "0x" + "c" * 128,
    "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5,
    "xprv" + "A" * 100,
    "nsec1" + "q" * 50,
    json.dumps(list(range(64))),
    "[" + ",".join('"%d"' % (i * 3) for i in range(64)) + "]",
    " ".join(str(i) for i in range(64)),
    "5" + "K" * 87,
]


class GuardTests(unittest.TestCase):
    def test_secrets_refused(self):
        for s in SECRETS:
            g = insp(s)
            self.assertFalse(g["ok"], s[:20])
            self.assertTrue(g["refused_private"], s[:20])

    def test_secret_never_reaches_network(self):
        for s in SECRETS:
            f = Fake()
            res = run_check(s, f)
            self.assertEqual(res["kind"], "secret-blocked")
            self.assertEqual(f.calls, [])
            text = render(res)
            self.assertNotIn(s[:16], text)

    def test_secret_inside_link_refused(self):
        g = insp("https://solscan.io/token/" + "a" * 64)
        self.assertTrue(g.get("refused_private"))

    def test_accepts(self):
        self.assertEqual(insp(JUP)["kind"], "address")
        self.assertEqual(insp("BONK")["kind"], "ticker")
        self.assertEqual(insp("$WIF")["ticker"], "WIF")
        self.assertEqual(insp("https://dexscreener.com/solana/" + JUP)["address"], JUP)
        self.assertEqual(insp("https://solscan.io/token/" + JUP)["address"], JUP)
        self.assertEqual(insp("0x" + "a" * 40)["chain"], "evm")
        self.assertEqual(insp("")["kind"], "usage")

    def test_bad_input(self):
        g = insp("hello there friend")
        self.assertFalse(g["ok"])
        self.assertFalse(g["refused_private"])


class RenderTests(unittest.TestCase):
    def label_safe(self, text):
        import re
        self.assertIsNone(re.search(r"@[A-Za-z0-9_]", text))
        self.assertNotIn("http", text)
        self.assertIn("Not financial advice", text)
        self.assertLessEqual(len(text), 4096)

    def test_outputs_label_safe(self):
        for q in ("", "demo", "demo wash", "demo mixed", "demo organic", JUP, "BONK", "nope nope"):
            self.label_safe(render(run_check(q, Fake())))

    def test_copy_rules(self):
        blob = ""
        for q in ("", "demo wash", "demo mixed", "demo organic", JUP, "BONK"):
            blob += render(run_check(q, Fake())).lower()
        for root in ("vx",):
            base = os.path.join(os.path.dirname(HERE), root)
            for fn in os.listdir(base):
                if fn.endswith(".py"):
                    with open(os.path.join(base, fn), encoding="utf-8") as fh:
                        blob += fh.read().lower()
        self.assertNotIn("doxx", blob)
        self.assertNotIn("doxed", blob)
        self.assertNotIn("zero minimum", blob)

    def test_hostile_symbol_cleaned(self):
        res = run_check(JUP, Fake())
        res["result"]["market"]["tokenSymbol"] = "@evil\u202eX"
        res["result"]["market"]["tokenName"] = "see https://bad @here"
        text = render(res)
        self.label_safe(text)


class NetTests(unittest.TestCase):
    def test_allow_list(self):
        for bad in ("http://api.dexscreener.com/x", "https://evil.example/x", "https://api.dexscreener.com:8443/x",
                    "https://user@api.dexscreener.com/x"):
            with self.assertRaises(NetworkUnavailableError):
                _check_url(bad)
        _check_url("https://api.geckoterminal.com/api/v2/x")
        _check_url("https://lite-api.jup.ag/tokens/v2/search?query=BONK")

    def test_client_rejects_bad_inputs_before_fetch(self):
        calls = []
        c = VolumeClient(fetch=lambda url: calls.append(url))
        for fn, arg in ((c.dex_solana, "../x"), (c.dex_any, "a/b")):
            with self.assertRaises(NetworkUnavailableError):
                fn(arg)
        with self.assertRaises(NetworkUnavailableError):
            c.gecko_trades("sol", "../pool")
        with self.assertRaises(NetworkUnavailableError):
            c.jup_search("a b&c=d")
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
