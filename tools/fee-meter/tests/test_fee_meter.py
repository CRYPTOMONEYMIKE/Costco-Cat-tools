"""Unit tests for Costco Cat Fee Meter (Telegram port, package fmeter). Offline."""
import gzip
import json
import math
import os
import subprocess  # nosec B404 - runs the local CLI in a test
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from fmeter import fees as FE, format as FO, guard, headline as H, presets as P, solprice as S  # noqa: E402
from fmeter.check import run  # noqa: E402
from fmeter.parse import parse  # noqa: E402
import parity_cases  # noqa: E402
import parity_py  # noqa: E402

BASE = {"tradeSizeUsd": 100, "frequencyMode": "day", "tradesPerPeriod": 2, "solPriceUsd": 100, "priorityFeeSol": 0,
        "jitoTipSol": 0, "slippagePct": 0,
        "custom": {"platformFeePct": 0.5, "priorityFeeSol": 0, "jitoTipSol": 0, "slippagePct": 0}}


def inp(**kw):
    d = json.loads(json.dumps(BASE))
    custom = kw.pop("custom", None)
    d.update(kw)
    if custom:
        d["custom"].update(custom)
    return d


def finite_tree(t, v):
    if isinstance(v, float):
        t.assertTrue(math.isfinite(v))
    elif isinstance(v, dict):
        for x in v.values():
            finite_tree(t, x)
    elif isinstance(v, list):
        for x in v:
            finite_tree(t, x)


def offline(*a, **k):
    raise OSError("offline")


class ApprovedV2Math(unittest.TestCase):
    """Mirrors the 22 approved web v2 vitest cases (src/lib/fees.test.ts)."""

    def test_round_trip_platform_and_slippage_both_sides(self):
        one = FE.one_way_fee_usd(100, 1, 0, 0, 0.5, 100)
        self.assertAlmostEqual(one, 1 + 0.5 + 0.0005, places=8)
        self.assertAlmostEqual(FE.round_trip_fee_usd(one), 3.001, places=8)
        self.assertAlmostEqual(FE.round_trip_fee_rate(FE.round_trip_fee_usd(one), 100), 0.03001, places=8)

    def test_priority_and_jito_in_dollars(self):
        one = FE.one_way_fee_usd(50, 1, 0.0001, 0.002, 0, 80)
        network = (0.000005 + 0.0001 + 0.002) * 80
        self.assertAlmostEqual(one, 0.5 + network, places=8)
        self.assertAlmostEqual(FE.round_trip_fee_usd(one), 2 * (0.5 + network), places=8)

    def test_zero_trade_size_no_nan(self):
        c = FE.compare_venues(inp(tradeSizeUsd=0, priorityFeeSol=0.0001, jitoTipSol=0.002, slippagePct=1))
        finite_tree(self, c)
        for v in c["venues"]:
            self.assertEqual(v["roundTripRate"], 0)
            self.assertEqual(v["breakEvenGainRate"], 0)

    def test_non_finite_inputs_as_zero(self):
        c = FE.compare_venues(inp(tradeSizeUsd=math.nan, tradesPerPeriod=math.inf, solPriceUsd=-math.inf))
        finite_tree(self, c)

    def test_break_even_15_pct(self):
        self.assertAlmostEqual(FE.break_even_gain_rate(0.15), 0.15 / 0.85, places=10)
        self.assertAlmostEqual(FE.break_even_gain_rate(0.15) * 100, 17.647, places=3)

    def test_break_even_zero_or_unrecoverable(self):
        self.assertEqual(FE.break_even_gain_rate(0), 0)
        self.assertEqual(FE.break_even_gain_rate(1), 0)
        self.assertEqual(FE.break_even_gain_rate(1.4), 0)
        self.assertTrue(math.isfinite(FE.break_even_gain_rate(0.99)))

    def test_unrecoverable_label(self):
        self.assertEqual(FO.format_break_even_label(1, FE.break_even_gain_rate(1)), "Fees >= trade")
        self.assertEqual(FO.format_break_even_label(1.25, FE.break_even_gain_rate(1.25)), "Fees >= trade")
        self.assertEqual(FO.format_break_even_label(0.15, FE.break_even_gain_rate(0.15)), "17.6%")

    def test_daily_burn(self):
        self.assertEqual(FE.trades_per_year("day", 3), 1095)
        annual = FE.annual_burn_usd(1.25, FE.trades_per_year("day", 3))
        self.assertAlmostEqual(annual, 1.25 * 1095, places=8)
        self.assertAlmostEqual(FE.monthly_burn_usd(annual), annual / 12, places=8)

    def test_weekly_burn(self):
        self.assertEqual(FE.trades_per_year("week", 4), 208)
        c = FE.compare_venues(inp(frequencyMode="week", tradesPerPeriod=4, tradeSizeUsd=250))
        j = FE.venue_by_id(c, "jupiter")
        self.assertAlmostEqual(j["annualBurnUsd"], j["oneWayUsd"] * 208, places=8)
        self.assertAlmostEqual(j["monthlyBurnUsd"], j["annualBurnUsd"] / 12, places=8)

    def test_savings_never_negative(self):
        self.assertEqual(FE.savings_vs_cheapest_annual_usd(500, 200), 300)
        self.assertEqual(FE.savings_vs_cheapest_annual_usd(200, 200), 0)
        self.assertEqual(FE.savings_vs_cheapest_annual_usd(100, 250), 0)

    def test_selected_venue_savings(self):
        c = FE.compare_venues(inp(jitoTipSol=0.002, slippagePct=0.5))
        b = FE.venue_by_id(c, "bots")
        self.assertAlmostEqual(b["savingsVsCheapestAnnualUsd"], b["annualBurnUsd"] - c["cheapest"]["annualBurnUsd"], places=8)
        self.assertEqual(c["cheapest"]["savingsVsCheapestAnnualUsd"], 0)

    def test_ranking_jupiter_cheapest(self):
        c = FE.compare_venues(inp(slippagePct=0.4, priorityFeeSol=0.0001, jitoTipSol=0.002))
        self.assertEqual([v["rank"] for v in c["venues"]], [1, 2, 3, 4, 5])
        self.assertEqual(c["cheapest"]["id"], "jupiter")
        self.assertEqual(FE.venue_by_id(c, "phantom")["platformFeePct"], 0.85)
        self.assertEqual(FE.venue_by_id(c, "metamask")["platformFeePct"], 0.875)
        self.assertEqual(FE.venue_by_id(c, "bots")["platformFeePct"], 1)
        self.assertGreater(FE.venue_by_id(c, "bots")["annualBurnUsd"], FE.venue_by_id(c, "phantom")["annualBurnUsd"])
        self.assertGreaterEqual(c["mostExpensive"]["annualBurnUsd"], c["cheapest"]["annualBurnUsd"])

    def test_cheaper_custom_ties(self):
        c = FE.compare_venues(inp(custom={"platformFeePct": 0}))
        self.assertIn(c["cheapest"]["id"], ["jupiter", "custom"])
        self.assertAlmostEqual(FE.venue_by_id(c, "custom")["annualBurnUsd"], FE.venue_by_id(c, "jupiter")["annualBurnUsd"], places=8)

    def test_zero_trades_jupiter_ahead_of_custom(self):
        c = FE.compare_venues(inp(tradesPerPeriod=0))
        self.assertEqual(c["tradesPerYear"], 0)
        self.assertTrue(all(v["annualBurnUsd"] == 0 for v in c["venues"]))
        self.assertEqual(c["cheapest"]["id"], "jupiter")
        self.assertEqual(c["venues"][0]["name"], "Jupiter Direct")
        self.assertLess(FE.venue_by_id(c, "jupiter")["oneWayUsd"], FE.venue_by_id(c, "custom")["oneWayUsd"])

    def test_custom_not_recommended_unless_selected(self):
        c = FE.compare_venues(inp(custom={"platformFeePct": 0}, priorityFeeSol=0.0001))
        self.assertLess(FE.venue_by_id(c, "custom")["oneWayUsd"], FE.venue_by_id(c, "jupiter")["oneWayUsd"])
        self.assertEqual(FE.recommended_switch_venue(c, "bots")["id"], "jupiter")
        self.assertEqual(FE.recommended_switch_venue(c, "custom")["id"], "custom")

    def test_preset_small_bag(self):
        p = P.preset_by_id("small-bag")
        self.assertEqual((p["tradeSizeUsd"], p["tradesPerPeriod"], p["frequencyMode"], p["venueId"], p["jitoTipSol"]),
                         (25, 5, "day", "bots", 0.002))
        c = FE.compare_venues(P.inputs_from_preset(p, 100))
        self.assertGreater(FE.venue_by_id(c, "bots")["roundTripUsd"], FE.venue_by_id(c, "jupiter")["roundTripUsd"])
        self.assertGreater(FE.venue_by_id(c, "bots")["monthlyBurnUsd"], 0)
        self.assertGreater(FE.venue_by_id(c, "bots")["breakEvenGainRate"], 0)
        self.assertEqual(c["cheapest"]["id"], "jupiter")
        finite_tree(self, c)

    def test_preset_casual(self):
        p = P.preset_by_id("casual")
        self.assertEqual((p["tradeSizeUsd"], p["tradesPerPeriod"], p["frequencyMode"], p["venueId"]), (250, 4, "week", "phantom"))
        c = FE.compare_venues(P.inputs_from_preset(p, 100))
        ph = FE.venue_by_id(c, "phantom")
        self.assertEqual(ph["platformFeePct"], 0.85)
        self.assertGreater(ph["annualBurnUsd"], FE.venue_by_id(c, "jupiter")["annualBurnUsd"])
        self.assertGreater(ph["savingsVsCheapestAnnualUsd"], 0)

    def test_preset_degen(self):
        p = P.preset_by_id("degen")
        self.assertEqual((p["tradeSizeUsd"], p["tradesPerPeriod"], p["frequencyMode"], p["jitoTipSol"], p["venueId"]),
                         (300, 8, "day", 0.005, "bots"))
        c = FE.compare_venues(P.inputs_from_preset(p, 100))
        self.assertEqual(FE.venue_by_id(c, "bots")["jitoTipSol"], 0.005)
        self.assertGreater(FE.venue_by_id(c, "bots")["annualBurnUsd"], 1000)
        self.assertEqual(len(P.PRESETS), 3)

    def _headline(self, c, vid, size, mode, count, target=None):
        return H.build_headline(size, mode, count, FE.venue_by_id(c, vid), target or c["cheapest"])

    def test_headline_plain_english(self):
        c = FE.compare_venues(inp(tradeSizeUsd=150, tradesPerPeriod=3, jitoTipSol=0.002))
        h = self._headline(c, "bots", 150, "day", 3)
        self.assertIn("Trading $150.00 per swap 3 times a day", h)
        self.assertIn("/month", h)
        self.assertIn("jupiter", h.lower())

    def test_headline_singular(self):
        c = FE.compare_venues(inp(tradesPerPeriod=1))
        d = self._headline(c, "bots", 100, "day", 1)
        w = self._headline(c, "phantom", 100, "week", 1)
        self.assertIn("1 time a day", d)
        self.assertNotIn("1 times", d)
        self.assertIn("1 time a week", w)

    def test_sol_price_most_liquid(self):
        price = S.pick_sol_price_usd({"pairs": [
            {"priceUsd": "10", "liquidity": {"usd": 100}, "baseToken": {"symbol": "SOL"}, "quoteToken": {"symbol": "USDC"}},
            {"priceUsd": "59.5", "liquidity": {"usd": 9000000}, "baseToken": {"symbol": "SOL"}, "quoteToken": {"symbol": "USDC"}},
            {"priceUsd": "1", "liquidity": {"usd": 99000000}, "baseToken": {"symbol": "BONK"}, "quoteToken": {"symbol": "SOL"}}]})
        self.assertEqual(price, 59.5)

    def test_sol_price_prefers_solana_chain(self):
        price = S.pick_sol_price_usd({"pairs": [
            {"chainId": "ethereum", "priceUsd": "12", "liquidity": {"usd": 50000000}, "baseToken": {"symbol": "SOL"},
             "quoteToken": {"symbol": "USDC"}},
            {"chainId": "solana", "priceUsd": "59.2", "liquidity": {"usd": 8000000}, "baseToken": {"symbol": "SOL"},
             "quoteToken": {"symbol": "USDC"}}]})
        self.assertEqual(price, 59.2)


class Parity(unittest.TestCase):
    def test_parity_with_approved_v2(self):
        ref_path = os.path.join(HERE, "parity_reference_output.json.gz")
        with gzip.open(ref_path, "rt") as f:
            ref = json.load(f)
        py = json.loads(json.dumps(parity_py.run(parity_cases.build())))
        total = bad = 0
        notes = []

        def close(a, b):
            if isinstance(a, bool) or isinstance(b, bool):
                return a == b
            if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                return a == b or abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))
            if isinstance(a, dict) and isinstance(b, dict):
                return a.keys() == b.keys() and all(close(a[k], b[k]) for k in a)
            if isinstance(a, list) and isinstance(b, list):
                return len(a) == len(b) and all(close(x, y) for x, y in zip(a, b, strict=True))
            return a == b

        def leaves(v):
            if isinstance(v, dict):
                return sum(leaves(x) for x in v.values())
            if isinstance(v, list):
                return sum(leaves(x) for x in v)
            return 1

        for k in ref:
            a, b = ref[k], py[k]
            items = list(enumerate(a)) if isinstance(a, list) else [(0, a)]
            bb = b if isinstance(b, list) else [b]
            for i, x in items:
                total += 1
                self.leaf_count = getattr(self, "leaf_count", 0) + leaves(x)
                if not close(x, bb[i]):
                    bad += 1
                    notes.append((k, i))
        print("PARITY items %d, leaf values %d, mismatches %d" % (total, getattr(self, "leaf_count", 0), bad))
        self.assertEqual(bad, 0, notes[:5])
        self.assertGreaterEqual(total, 490)


class Formatting(unittest.TestCase):
    def test_usd_buckets(self):
        self.assertEqual(FO.format_usd(1234567), "$1.23M")
        self.assertEqual(FO.format_usd(12345.5), "$12,346")
        self.assertEqual(FO.format_usd(1.005), "$1.01")  # Intl rounds the shortest decimal
        self.assertEqual(FO.format_usd(math.nan), "$0.00")

    def test_sol_and_pct(self):
        self.assertEqual(FO.format_sol(0.002), "0.002000 SOL")
        self.assertEqual(FO.format_sol(0.5), "0.500 SOL")
        self.assertEqual(FO.format_pct(0.03001), "3.00%")
        self.assertEqual(FO.format_input_draft(5.0), "5")


class SolFetch(unittest.TestCase):
    def test_fetch_ok(self):
        payload = {"pairs": [{"chainId": "solana", "priceUsd": "123.4", "liquidity": {"usd": 5},
                              "baseToken": {"symbol": "SOL"}, "quoteToken": {"symbol": "USDC"}}]}
        seen = []

        def t(url, timeout):
            seen.append((url, timeout))
            return 200, payload
        self.assertEqual(S.fetch_sol_price_usd(transport=t, use_cache=False), 123.4)
        self.assertEqual(seen[0][0], S.DEXSCREENER_SOL_URL)
        self.assertEqual(seen[0][1], 7.0)

    def test_fetch_failures_return_none(self):
        self.assertIsNone(S.fetch_sol_price_usd(transport=lambda u, t: (429, None), use_cache=False))
        self.assertIsNone(S.fetch_sol_price_usd(transport=offline, use_cache=False))
        self.assertIsNone(S.fetch_sol_price_usd(transport=lambda u, t: (200, {"pairs": []}), use_cache=False))

    def test_http_refuses_other_hosts_and_http(self):
        for url in ("http://api.dexscreener.com/x", "https://evil.example/x"):
            with self.assertRaises(ValueError):
                S.http_get_json(url)


class Parser(unittest.TestCase):
    def test_usage(self):
        for s in ("", "help", "?", "how"):
            self.assertEqual(parse(s)["kind"], "usage")

    def test_presets(self):
        for s, pid, vid in (("small-bag", "small-bag", "bots"), ("casual", "casual", "phantom"), ("degen", "degen", "bots")):
            p = parse(s)
            self.assertEqual((p["kind"], p["preset"], p["venueId"]), ("calc", pid, vid))

    def test_custom_numbers(self):
        p = parse("$250 4/week phantom")
        self.assertEqual(p["kind"], "calc")
        self.assertEqual(p["inputs"]["tradeSizeUsd"], 250)
        self.assertEqual(p["inputs"]["tradesPerPeriod"], 4)
        self.assertEqual(p["inputs"]["frequencyMode"], "week")
        self.assertEqual(p["venueId"], "phantom")

    def test_default_venue_is_bots(self):
        self.assertEqual(parse("25 5")["venueId"], "bots")

    def test_options(self):
        p = parse("100 3 custom cfee=0.25 tip=0.001 sol=150")
        self.assertEqual(p["venueId"], "custom")
        self.assertEqual(p["inputs"]["custom"]["platformFeePct"], 0.25)
        self.assertEqual(p["inputs"]["jitoTipSol"], 0.001)
        self.assertTrue(p["solTyped"])
        self.assertEqual(p["inputs"]["solPriceUsd"], 150)

    def test_errors(self):
        for s in ("25", "abc", "25 5 day week", "25 5 jupiter phantom", "25 5 foo=1", "1e999 5", "25 5 " + "9" * 20):
            self.assertEqual(parse(s)["kind"], "error", s)
        self.assertEqual(parse("25 5 bots " + "?" * 320)["kind"], "error")


class Guard(unittest.TestCase):
    # Public BIP39 test-vector words (not a real wallet), built from a list so it is clearly a fixture.
    SEED = " ".join(["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract",
                     "absurd", "abuse", "access", "accident"])

    def test_secrets_refused(self):
        cases = [self.SEED, " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(self.SEED.split())),
                 "my seed phrase is " + self.SEED, "a" * 64, "0x" + "b" * 64,
                 json.dumps(list(range(64))), json.dumps({"secretKey": [3] * 64}),
                 "-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + " abc", "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
                 "nsec1" + "q" * 58]
        for c in cases:
            self.assertEqual(parse(c)["kind"], "secret", c[:20])

    def test_normal_inputs_not_secret(self):
        for c in ("25 5 bots", "small-bag", "250 4/week phantom", "100 3 custom cfee=0.5 sol=150"):
            self.assertFalse(guard.looks_like_secret(c), c)

    def test_secret_makes_no_network_call(self):
        calls = []

        def t(url, timeout):
            calls.append(url)
            return 200, {}
        text, secret, _ = run(self.SEED, transport=t)
        self.assertTrue(secret)
        self.assertEqual(calls, [])
        self.assertIn("STOP", text)
        self.assertNotIn("abandon", text)


class Rendering(unittest.TestCase):
    def safe(self, t):
        self.assertNotRegex(t, r"@[A-Za-z0-9_]")
        self.assertNotIn("http", t)
        self.assertIn("Not financial advice", t)
        self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)

    def test_usage_and_presets_render(self):
        text, _, _ = run("", transport=offline)
        self.assertIn("/feemeter small-bag", text)
        self.safe(text)
        for p in ("small-bag", "casual", "degen"):
            text, secret, d = run(p, transport=offline)
            self.assertFalse(secret)
            self.assertIn("Side-by-side", text)
            self.assertIn("fallback", text)
            self.safe(text)

    def test_live_price_used(self):
        payload = {"pairs": [{"chainId": "solana", "priceUsd": "200", "liquidity": {"usd": 5},
                              "baseToken": {"symbol": "SOL"}, "quoteToken": {"symbol": "USDC"}}]}
        S._cache["price"] = None
        text, _, d = run("small-bag", transport=lambda u, t: (200, payload))
        self.assertEqual(d["solPriceUsd"], 200)
        self.assertIn("live from DexScreener", text)
        S._cache["price"] = None

    def test_typed_sol_skips_network(self):
        calls = []
        text, _, d = run("25 5 bots sol=150", transport=lambda u, t: calls.append(u))
        self.assertEqual(calls, [])
        self.assertIn("the SOL price you typed", text)

    def test_unrecoverable_label_in_output(self):
        text, _, _ = run("1 1 custom cslip=80", transport=offline)
        self.assertIn("Fees >= trade", text)

    def test_cli(self):
        o = subprocess.run([sys.executable, os.path.join(ROOT, "cli.py"), "casual", "--offline"], capture_output=True, text=True)  # noqa: S603  # nosec B603 - fixed args, local CLI
        self.assertEqual(o.returncode, 0, o.stderr)
        self.assertIn("Casual Weekly Swapper", o.stdout)


if __name__ == "__main__":
    unittest.main()
