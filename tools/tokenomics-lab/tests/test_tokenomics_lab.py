"""Unit tests for the Tokenomics Lab Python port (offline). Mirrors the web app's vitest cases."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tlab import format as F, inputs as I, math as M, presets as P, render as R, secret_guard  # noqa: E402
from tlab import summary as S  # noqa: E402
from tlab.base58 import encode_base58  # noqa: E402

BASE = {
    "circulatingSupply": 1_000,
    "totalSupply": 1_000,
    "price": 1,
    "poolLiquidityUsd": 2_000,
    "top10HolderPct": 20,
    "monthlyUnlockPct": 0,
    "nextCliffPct": 0,
    "positionUsd": 100,
}


def with_(**kw):
    d = dict(BASE)
    d.update(kw)
    return d


class Slippage(unittest.TestCase):
    def test_known_sell(self):
        pool = M.pool_from_inputs(BASE)
        self.assertEqual(pool["quoteReserve"], 1_000)
        self.assertEqual(pool["tokenReserve"], 1_000)
        self.assertEqual(pool["k"], 1_000_000)
        sell = M.sell_tokens(pool, 100)
        self.assertAlmostEqual(sell["quoteOut"], 1_000 * 100 / 1_100, places=10)
        self.assertAlmostEqual(sell["effectivePrice"], sell["quoteOut"] / 100, places=10)
        self.assertAlmostEqual(sell["priceImpactPct"], (1 - sell["effectivePrice"] / 1) * 100, places=10)
        self.assertAlmostEqual(sell["newSpotPrice"], (1_000 - sell["quoteOut"]) / 1_100, places=10)
        self.assertAlmostEqual(pool["tokenReserve"] * pool["quoteReserve"],
                               (pool["tokenReserve"] + 100) * (pool["quoteReserve"] - sell["quoteOut"]), places=8)

    def test_usd_notional(self):
        sell = M.sell_usd_notional(M.pool_from_inputs(BASE), 100)
        self.assertAlmostEqual(sell["tokensIn"], 100, places=10)
        self.assertAlmostEqual(sell["quoteOut"], 1_000 * 100 / 1_100, places=10)

    def test_zero_sell(self):
        sell = M.sell_tokens(M.pool_from_inputs(BASE), 0)
        self.assertEqual(sell["quoteOut"], 0)
        self.assertEqual(sell["priceImpactPct"], 0)
        self.assertTrue(sell["canExit"])

    def test_zero_liquidity(self):
        sell = M.sell_usd_notional(M.pool_from_inputs(with_(poolLiquidityUsd=0)), 250)
        self.assertFalse(sell["canExit"])
        self.assertEqual(sell["quoteOut"], 0)
        self.assertEqual(sell["priceImpactPct"], 100)
        self.assertEqual(sell["effectivePrice"], 0)

    def test_huge_sell(self):
        pool = M.pool_from_inputs(BASE)
        sell = M.sell_tokens(pool, 1e12)
        self.assertLess(sell["quoteOut"], pool["quoteReserve"])
        self.assertGreater(sell["quoteOut"], pool["quoteReserve"] * 0.999)
        self.assertGreater(sell["priceImpactPct"], 99)
        self.assertLess(sell["effectivePrice"], 0.01)


class Valuation(unittest.TestCase):
    def test_fdv(self):
        v = M.compute_valuation(with_(circulatingSupply=120, totalSupply=1_000, price=0.5))
        self.assertAlmostEqual(v["marketCap"], 60, places=10)
        self.assertAlmostEqual(v["fdv"], 500, places=10)
        self.assertAlmostEqual(v["floatRatio"], 0.12, places=10)
        self.assertAlmostEqual(v["overhangRatio"], 0.88, places=10)
        self.assertAlmostEqual(v["overhangMultiplier"], 1_000 / 120, places=10)
        self.assertEqual(v["lockedSupply"], 880)

    def test_full_float(self):
        v = M.compute_valuation(with_(price=2))
        self.assertEqual(v["floatRatio"], 1)
        self.assertEqual(v["overhangRatio"], 0)
        self.assertEqual(v["overhangMultiplier"], 1)
        self.assertEqual(v["fdv"], v["marketCap"])

    def test_clamp_circ(self):
        v = M.compute_valuation(with_(circulatingSupply=5_000))
        self.assertEqual(v["circulatingSupply"], 1_000)
        self.assertEqual(v["floatRatio"], 1)

    def test_draft_keeps_circ_when_total_cleared(self):
        drafted = M.draft_inputs(with_(circulatingSupply=800, totalSupply=0))
        self.assertEqual(drafted["circulatingSupply"], 800)
        self.assertEqual(drafted["totalSupply"], 0)
        self.assertEqual(M.analyze(drafted)["inputs"]["circulatingSupply"], 800)
        self.assertEqual(M.analyze(drafted)["valuation"]["totalSupply"], 0)

    def test_blur_clamp(self):
        self.assertEqual(M.clamp_circulating_to_total(with_(circulatingSupply=1_200))["circulatingSupply"], 1_000)
        self.assertEqual(M.clamp_circulating_to_total(with_(circulatingSupply=800, totalSupply=0))["circulatingSupply"],
                         800)

    def test_price_from_mcap(self):
        self.assertAlmostEqual(M.price_from_market_cap(200, 50), 0.25, places=10)
        self.assertEqual(M.price_from_market_cap(0, 50), 0)


class Unlocks(unittest.TestCase):
    def test_monthly(self):
        pts = M.unlock_timeline(with_(circulatingSupply=100, totalSupply=200, price=10, monthlyUnlockPct=10))
        self.assertEqual(len(pts), 13)
        self.assertEqual(pts[0]["circulating"], 100)
        self.assertAlmostEqual(pts[0]["priceToHoldMcap"], 10, places=10)
        self.assertEqual(pts[1]["unlockedThisMonth"], 20)
        self.assertEqual(pts[1]["circulating"], 120)
        self.assertAlmostEqual(pts[1]["priceToHoldMcap"], 1_000 / 120, places=10)
        self.assertEqual(pts[5]["circulating"], 200)
        self.assertEqual(pts[6]["circulating"], 200)
        self.assertAlmostEqual(pts[12]["priceToHoldMcap"], 5, places=10)

    def test_cliff(self):
        pts = M.unlock_timeline(with_(circulatingSupply=100, totalSupply=1_000, monthlyUnlockPct=2, nextCliffPct=8))
        self.assertEqual(pts[1]["unlockedThisMonth"], 100)
        self.assertEqual(pts[1]["circulating"], 200)
        self.assertEqual(pts[2]["unlockedThisMonth"], 20)
        self.assertEqual(pts[2]["circulating"], 220)

    def test_full_float_unchanged(self):
        pts = M.unlock_timeline(with_(monthlyUnlockPct=5, nextCliffPct=10))
        self.assertTrue(all(p["circulating"] == 1_000 for p in pts))
        self.assertTrue(all(p["unlockedThisMonth"] == 0 for p in pts))


class Analyze(unittest.TestCase):
    def test_scenarios(self):
        a = M.analyze(with_(totalSupply=2_000, positionUsd=20))
        self.assertAlmostEqual(a["you"]["tokensIn"], 20, places=10)
        self.assertAlmostEqual(a["whale"]["tokensIn"], 50, places=10)
        self.assertAlmostEqual(a["insiders"]["tokensIn"], 400, places=10)
        self.assertGreater(a["whale"]["priceImpactPct"], a["you"]["priceImpactPct"])
        self.assertGreater(a["insiders"]["priceImpactPct"], a["whale"]["priceImpactPct"])

    def test_empty_liquidity_extreme(self):
        a = M.analyze(with_(poolLiquidityUsd=0))
        self.assertFalse(a["you"]["canExit"])
        self.assertEqual(a["riskLevel"], "extreme")


class Presets(unittest.TestCase):
    def test_ids(self):
        self.assertEqual([p["id"] for p in P.PRESETS], ["healthy-fair-launch", "low-float-unlock", "thin-lp-microcap",
                                                        "bundled-insider", "custom"])

    def test_consistent(self):
        for preset in P.PRESETS:
            i = preset["inputs"]
            self.assertGreater(len(preset["name"]), 3)
            self.assertGreater(i["totalSupply"], 0)
            self.assertGreater(i["circulatingSupply"], 0)
            self.assertLessEqual(i["circulatingSupply"], i["totalSupply"])
            self.assertGreater(i["price"], 0)
            self.assertGreaterEqual(i["poolLiquidityUsd"], 0)
            self.assertTrue(0 <= i["top10HolderPct"] <= 100)
            self.assertGreaterEqual(i["monthlyUnlockPct"], 0)
            self.assertGreaterEqual(i["nextCliffPct"], 0)
            self.assertGreater(i["positionUsd"], 0)
            a = M.analyze(i)
            self.assertGreaterEqual(a["valuation"]["fdv"], a["valuation"]["marketCap"])
            self.assertEqual(len(a["unlocks"]), 13)

    def test_healthy_safer(self):
        hs = [M.analyze(p["inputs"]) for p in P.PRESETS[:4]]
        for trap in hs[1:]:
            self.assertLess(hs[0]["riskScore"], trap["riskScore"])
        self.assertGreater(hs[0]["valuation"]["floatRatio"], 0.7)
        self.assertLess(hs[1]["valuation"]["floatRatio"], 0.2)
        self.assertLess(hs[2]["valuation"]["lpToMcap"], 0.03)
        self.assertGreater(hs[3]["inputs"]["top10HolderPct"], 70)

    def test_no_banned_copy(self):
        import json
        blob = json.dumps(P.PRESETS).lower()
        for bad in ("$ccat", "costco cat", "rug", "scam"):
            self.assertNotIn(bad, blob)

    def test_unknown_preset_is_custom(self):
        self.assertEqual(P.get_preset("nope")["id"], "custom")


class Summaries(unittest.TestCase):
    def test_low_float(self):
        a = M.analyze(P.PRESETS[1]["inputs"])
        self.assertRegex(S.float_sentence(a), r"Only 12% of supply is circulating")
        self.assertRegex(S.float_sentence(a), r"88% overhang")

    def test_majority_float(self):
        a = M.analyze(P.PRESETS[0]["inputs"])
        self.assertEqual(S.float_sentence(a), "80% of supply is circulating \u2014 20% overhang waiting to unlock.")

    def test_full_float(self):
        i = dict(P.PRESETS[0]["inputs"])
        i["circulatingSupply"] = i["totalSupply"]
        self.assertRegex(S.float_sentence(M.analyze(i)), "(?i)no unlock overhang")

    def test_stamp_and_footer(self):
        import datetime as dt
        stamp = F.utc_stamp(dt.datetime(2026, 12, 23, 6, 18, tzinfo=dt.timezone.utc))
        self.assertEqual(stamp, "Simulated 2026-12-23 06:18 UTC")
        text = S.plain_text_summary(M.analyze(P.PRESETS[0]["inputs"]), P.PRESETS[0], stamp)
        self.assertIn("NFA \u00b7 Research aid only. Not affiliated with Costco Wholesale.", text)
        self.assertIn(stamp, text)
        self.assertEqual(F.utc_date_stamp(dt.datetime(2026, 12, 23, 6, 18, tzinfo=dt.timezone.utc)), "2026-12-23")

    def test_technical(self):
        lines = "\n".join(S.technical_lines(M.analyze(P.PRESETS[2]["inputs"])))
        self.assertIn("k = x \u00b7 y", lines)
        self.assertIn("FDV", lines)
        self.assertGreater(len(S.kid_summary(M.analyze(P.PRESETS[2]["inputs"]), P.PRESETS[2]["name"])["body"]), 40)


class TelegramInputs(unittest.TestCase):
    def test_usage_and_demos(self):
        self.assertEqual(I.parse_input("")["kind"], "usage")
        self.assertEqual(I.parse_input("demo")["kind"], "demos")
        self.assertEqual(I.parse_input("demo thin")["presetId"], "thin-lp-microcap")

    def test_suffixes(self):
        self.assertEqual(I.parse_value("400K"), 400_000)
        self.assertEqual(I.parse_value("$1.5m"), 1_500_000)
        self.assertEqual(I.parse_value("1B"), 1e9)
        self.assertIsNone(I.parse_value("abc"))

    def test_named_matches_preset(self):
        r = I.parse_input("circ=800M total=1B price=0.002 lp=400K top10=18 unlock=1 cliff=0 sell=500")
        self.assertEqual(M.analyze(r["inputs"]), M.analyze(P.PRESETS[0]["inputs"]))

    def test_mcap(self):
        r = I.parse_input("circ=800M mcap=1.6M")
        self.assertAlmostEqual(r["inputs"]["price"], 0.002, places=12)

    def test_address_message(self):
        r = I.parse_input("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v")
        self.assertEqual((r["kind"], r["reason"]), ("error", "address"))
        self.assertIn("offline simulator", R.run("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v")[0])

    def test_secrets(self):
        phrase = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        sol_key = encode_base58(bytes((i * 5 + 1) % 256 for i in range(64)))
        for s in (phrase, " ".join(["abandon"] * 23 + ["art"]), sol_key,
                  "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ",
                  "[" + ",".join(["7"] * 64) + "]", "https://solscan.io/account/" + sol_key,
                  '{"secretKey":[' + ",".join(["9"] * 64) + "]}"):
            self.assertEqual(I.parse_input(s)["kind"], "secret", s[:20])
            text, secret = R.run(s)
            self.assertTrue(secret)
            self.assertIn("STOP", text)
            self.assertNotIn(s[:16], text)

    def test_public_not_secret(self):
        for s in ("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", "demo healthy",
                  "circ=800M total=1B price=0.002 lp=400K top10=18 unlock=1 cliff=0 sell=500",
                  "https://solscan.io/token/EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"):
            self.assertIsNone(secret_guard.detect(s), s)
            self.assertNotEqual(I.parse_input(s)["kind"], "secret", s)

    def test_label_safe(self):
        for s in ("", "demo", "demo insider", "@someone https://example.com"):
            text = R.run(s)[0]
            self.assertNotIn("https://", text)
            self.assertNotRegex(text, r"@[A-Za-z0-9_]")
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)


if __name__ == "__main__":
    unittest.main()
