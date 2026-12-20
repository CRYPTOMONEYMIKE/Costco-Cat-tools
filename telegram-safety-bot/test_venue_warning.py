"""Tests for the factual higher-risk launch venue line."""
import unittest
import venue_warning as VW

RATES = {
    "headline": {
        "meteoradbc": {"venue": "meteoradbc", "n": 718, "drain60_under_1k": 276, "drain60_under_1k_pct": 276/718},
        "pumpswap": {"venue": "pumpswap", "n": 2142, "drain60_under_1k": 674, "drain60_under_1k_pct": 674/2142},
        "pumpfun": {"venue": "pumpfun", "n": 273, "drain60_under_1k": 2, "drain60_under_1k_pct": 2/273},
    }
}

class TestNormalize(unittest.TestCase):
    def test_aliases(self):
        self.assertEqual(VW.normalize_venue("meteoradbc"), "meteoradbc")
        self.assertEqual(VW.normalize_venue("Meteora DBC"), "meteoradbc")
        self.assertEqual(VW.normalize_venue("PumpSwap"), "pumpswap")
        self.assertEqual(VW.normalize_venue("pump.fun"), "pumpfun")

class TestLine(unittest.TestCase):
    def test_meteora_line_cites_rates(self):
        line = VW.line_for_venue("meteoradbc", RATES, short=True)
        self.assertIsNotNone(line)
        self.assertIn("Higher-risk launch venue: Meteora DBC", line)
        self.assertIn("38.4%", line)
        self.assertIn("0.7%", line)
        self.assertIn("Pump.fun", line)
        self.assertIn("$25k", line)
        self.assertNotIn("buy", line.lower())
        self.assertNotIn("will rug", line.lower())

    def test_pumpswap_line(self):
        line = VW.line_for_venue("pumpswap", RATES, short=True)
        self.assertIn("PumpSwap", line)
        self.assertIn("31.5%", line)
        self.assertIn("0.7%", line)

    def test_pumpfun_is_not_high_risk_line(self):
        self.assertIsNone(VW.line_for_venue("pumpfun", RATES))
        self.assertIsNone(VW.line_for_venue("raydium", RATES))
        self.assertIsNone(VW.line_for_venue(None, RATES))

    def test_recompute_from_fixture_rows(self):
        rows = (
            [{"venue": "meteoradbc", "s15_liq": 30000, "s60_liq": 400}] * 38
            + [{"venue": "meteoradbc", "s15_liq": 30000, "s60_liq": 20000}] * 62
            + [{"venue": "pumpswap", "s15_liq": 30000, "s60_liq": 100}] * 315
            + [{"venue": "pumpswap", "s15_liq": 30000, "s60_liq": 8000}] * 685
            + [{"venue": "pumpfun", "s15_liq": 30000, "s60_liq": 100}] * 7
            + [{"venue": "pumpfun", "s15_liq": 30000, "s60_liq": 50000}] * 993
            + [{"venue": "meteoradbc", "s15_liq": 1000, "s60_liq": 0}] * 50  # below $25k, ignored
        )
        rates = VW.recompute(rows=rows, as_of_label="test")
        self.assertEqual(rates["headline"]["meteoradbc"]["n"], 100)
        self.assertAlmostEqual(rates["headline"]["meteoradbc"]["drain60_under_1k_pct"], 0.38, places=4)
        self.assertAlmostEqual(rates["headline"]["pumpswap"]["drain60_under_1k_pct"], 0.315, places=4)
        self.assertAlmostEqual(rates["headline"]["pumpfun"]["drain60_under_1k_pct"], 0.007, places=4)

    def test_decision_lookup(self):
        d = {"symbol": "FOO", "mint": "Abcdefghijk", "dex": "meteoradbc"}
        line = VW.line_for_decision(d, RATES, short=True)
        self.assertIn("Meteora DBC", line)

    def test_format_entry_includes_line(self):
        import venue_warning as VW
        import research_publish as RP
        orig = VW.load_rates
        VW.load_rates = lambda path=None, fallback=None: RATES
        try:
            decision = {"symbol": "FOO", "mint": "AbcdefGHJKLmnopump", "dex": "pumpswap",
                        "review_notes": "Claimed 100x on a 2-hour-old pool.", "reasons": []}
            text = RP.format_entry(decision)
            self.assertIn("Higher-risk launch venue: PumpSwap", text)
            self.assertIn("31.5%", text)
        finally:
            VW.load_rates = orig

if __name__ == "__main__":
    unittest.main()
