"""Offline tests for the fake market-cap Red Flag check. No network, no Telegram, no file writes."""
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

import fake_mcap_check as FMC
import research_publish as RP

PT = ZoneInfo("America/Dawson_Creek")
CHECK_AT = datetime(2026, 11, 11, 14, 16, tzinfo=PT)

# Today's 2:15 PM PT run examples
BURN_TEXT = "22.8X, called early  $363K MC"
BURN_CLAIM = 363_000
BURN_CONTEMPORANEOUS_HIGH = 54_000   # top of the $26k-$54k pool range during the claims
BURN_CONTEMPORANEOUS_LOW = 26_000
BURN_GT_ATH = 143_836                # GeckoTerminal 5m high at 10:30 AM PT * DexScreener supply
MIHAO_TEXT = "An 11:11 AM PT post claimed '$7.1K to $12.1M MC, 1,704x' for this mint"
MIHAO_CLAIM = 12_100_000
MIHAO_POOL_HIGH = 112_000


class ParseTests(unittest.TestCase):
    def test_parses_k_mc_claim(self):
        rows = FMC.parse_claimed_mcaps(BURN_TEXT)
        self.assertEqual([r["claimed_usd"] for r in rows], [363_000])

    def test_parses_range_reached_value(self):
        rows = FMC.parse_claimed_mcaps(MIHAO_TEXT)
        values = sorted(r["claimed_usd"] for r in rows)
        self.assertIn(12_100_000, values)
        reached = [r for r in rows if r.get("kind") == "range_reached"]
        self.assertEqual(reached[0]["claimed_usd"], 12_100_000)
        self.assertEqual(reached[0]["range_from_usd"], 7_100)

    def test_parses_mc_prefix(self):
        rows = FMC.parse_claimed_mcaps("MC: $72.4K | Liq: $21.9K")
        self.assertTrue(any(abs(r["claimed_usd"] - 72_400) < 1 for r in rows))


class ThresholdTests(unittest.TestCase):
    def test_exactly_3x_does_not_fire(self):
        r = FMC.assess(30_000, 10_000, claimed_source="post", pool_source="DexScreener", checked_at=CHECK_AT)
        self.assertFalse(r["fires"])
        self.assertEqual(r["status"], "compared")
        self.assertEqual(r["ratio"], 3.0)

    def test_just_over_3x_fires(self):
        r = FMC.assess(30_001, 10_000, claimed_source="post", pool_source="DexScreener", checked_at=CHECK_AT)
        self.assertTrue(r["fires"])
        self.assertGreater(r["ratio"], 3.0)

    def test_below_3x_does_not_fire(self):
        r = FMC.assess(29_999, 10_000, claimed_source="post", pool_source="DexScreener", checked_at=CHECK_AT)
        self.assertFalse(r["fires"])

    def test_incomplete_does_not_fire(self):
        for claimed, pool in ((None, 10_000), (30_000, None), (0, 10_000), (30_000, 0), ("n/a", 10_000)):
            r = FMC.assess(claimed, pool, claimed_source="post", pool_source="DexScreener", checked_at=CHECK_AT)
            self.assertFalse(r["fires"], (claimed, pool))
            self.assertEqual(r["status"], "incomplete")

    def test_records_required_fields(self):
        r = FMC.assess(
            BURN_CLAIM, BURN_CONTEMPORANEOUS_HIGH,
            claimed_source="promotional post: $363K MC",
            pool_source="GeckoTerminal",
            checked_at=CHECK_AT,
            mint="AnHnaqCGxWjjybUn6qEa4kbwYu5nxTifRvJDa128pump",
            symbol="BURN",
        )
        self.assertEqual(r["claimed_usd"], BURN_CLAIM)
        self.assertEqual(r["pool_high_usd"], BURN_CONTEMPORANEOUS_HIGH)
        self.assertAlmostEqual(r["ratio"], BURN_CLAIM / BURN_CONTEMPORANEOUS_HIGH)
        self.assertEqual(r["claimed_source"], "promotional post: $363K MC")
        self.assertEqual(r["pool_source"], "GeckoTerminal")
        self.assertEqual(r["checked_at"], "2026-11-11T14:16:00-07:00")
        self.assertNotIn("Z", r["checked_at"])
        self.assertTrue(r["checked_at"].endswith("-07:00"))
        self.assertEqual(r["timezone_label"], "Vancouver time")
        self.assertTrue(r["fires"])

    def test_wording_is_facts_only_and_names_lower_source(self):
        r = FMC.assess(
            BURN_CLAIM, BURN_CONTEMPORANEOUS_HIGH,
            claimed_source="promotional post",
            pool_source="GeckoTerminal",
            checked_at=CHECK_AT,
        )
        self.assertIn("GeckoTerminal", r["note"])
        self.assertIn("$363K", r["note"])
        self.assertIn("$54K", r["note"] or r["note"].replace("$54.0K", "$54K"))
        self.assertIn("Vancouver time", r["note"])
        self.assertEqual(r["lower_source"], "GeckoTerminal")
        low = r["note"].lower()
        for banned in ("scam", "fraud", "rug", "shill", "avoid"):
            self.assertNotIn(banned, low)

    def test_review_update_only_when_fired(self):
        fired = FMC.assess(BURN_CLAIM, BURN_CONTEMPORANEOUS_HIGH, claimed_source="p", pool_source="GeckoTerminal", checked_at=CHECK_AT)
        quiet = FMC.assess(BURN_CLAIM, BURN_GT_ATH, claimed_source="p", pool_source="GeckoTerminal", checked_at=CHECK_AT)
        self.assertEqual(FMC.review_update(fired)["serious_unresolved"], True)
        self.assertEqual(FMC.review_update(quiet), {})
        self.assertEqual(FMC.review_update(None), {})


class TodayExamplesTests(unittest.TestCase):
    """BURN and mihao from the Nov 11, 2026 2:15 PM Pacific run."""

    def test_burn_fires_against_contemporaneous_pool_range(self):
        for pool, source in (
            (BURN_CONTEMPORANEOUS_HIGH, "GeckoTerminal contemporaneous pool FDV"),
            (BURN_CONTEMPORANEOUS_LOW, "GeckoTerminal contemporaneous pool FDV"),
        ):
            r = FMC.check(
                BURN_TEXT, [{"pool_high_usd": pool, "source": source}],
                checked_at=CHECK_AT, symbol="BURN",
                mint="AnHnaqCGxWjjybUn6qEa4kbwYu5nxTifRvJDa128pump",
            )
            self.assertTrue(r["fires"], pool)
            self.assertGreater(r["ratio"], 3.0)
            self.assertEqual(r["claimed_usd"], BURN_CLAIM)

    def test_burn_does_not_fire_against_gt_window_ath(self):
        """The 10:30 AM PT GeckoTerminal candle high (~$144K) is less than 3x below $363K."""
        r = FMC.assess(
            BURN_CLAIM, BURN_GT_ATH,
            claimed_source="promotional post: $363K MC",
            pool_source="GeckoTerminal OHLCV high at 10:30 AM Vancouver time",
            checked_at=CHECK_AT, symbol="BURN",
        )
        self.assertFalse(r["fires"])
        self.assertLess(r["ratio"], 3.0)
        self.assertGreater(r["ratio"], 2.4)

    def test_mihao_fires_against_pool_high(self):
        r = FMC.check(
            MIHAO_TEXT,
            [{"pool_high_usd": MIHAO_POOL_HIGH, "source": "GeckoTerminal pool high"}],
            checked_at=CHECK_AT, symbol="mihao",
            mint="Z5ijNneoDubKBEhzTumUgfm18m6PjUDred4gp7Xpump",
        )
        self.assertTrue(r["fires"])
        self.assertEqual(r["claimed_usd"], MIHAO_CLAIM)
        self.assertEqual(r["pool_high_usd"], MIHAO_POOL_HIGH)
        self.assertGreater(r["ratio"], 100)
        self.assertIn("GeckoTerminal", r["note"])

    def test_ohlcv_high_times_supply(self):
        # 10:30 AM PT BURN candle high * morning DexScreener implied supply
        ohlcv = [[1794415800, 5.4e-5, 0.00014840115334331858, 4.7e-5, 0.0001176, 61310]]
        derived = FMC.fdv_high_from_ohlcv(ohlcv, 969_245_283.018868, "GeckoTerminal OHLCV")
        self.assertIsNotNone(derived)
        self.assertAlmostEqual(derived["pool_high_usd"], BURN_GT_ATH, delta=5)
        self.assertTrue(derived["observed_at"].endswith("-07:00"))


class PublishWordingTests(unittest.TestCase):
    def test_format_entry_includes_fake_mcap_note(self):
        r = FMC.assess(
            MIHAO_CLAIM, MIHAO_POOL_HIGH,
            claimed_source="promotional post",
            pool_source="GeckoTerminal",
            checked_at=CHECK_AT,
        )
        decision = {
            "section": "red_flags",
            "symbol": "mihao",
            "mint": "Z5ijNneoDubKBEhzTumUgfm18m6PjUDred4gp7Xpump",
            "reasons": ["reviewer: serious unresolved"],
            "review_notes": r["note"],
            "fake_mcap_check": r,
        }
        text = RP.format_entry(decision)
        self.assertIn("GeckoTerminal", text)
        self.assertIn("$12.1M", text)
        self.assertNotRegex(text, r"(?i)\b(scam|fraud|rug|shill)\b")
        # Same wording is attached from the check field when review_notes are empty.
        bare = dict(decision, review_notes="")
        text2 = RP.format_entry(bare)
        self.assertIn("GeckoTerminal", text2)
        self.assertIn("$12.1M", text2)



class EligibilityFilterTests(unittest.TestCase):
    """Nov 17 2026 3:21 PM Pacific: ignore retweets, predictions, multi-token posts."""

    POOL = [{"pool_high_usd": 50_000, "source": "GeckoTerminal"}]
    MINT = "ERiM8Nxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxpump"
    BIG = "I called this at $12K, now $2.0M MC"

    def test_plain_current_claim_still_fires(self):
        r = FMC.check(self.BIG, self.POOL, checked_at=CHECK_AT, mint=self.MINT, symbol="GTAVI")
        self.assertTrue(r["fires"])
        self.assertEqual(r["status"], "compared")

    def test_prediction_i_think_we_get_is_ignored(self):
        text = "I think we get $10M $GTAVI before GTA 6"
        self.assertTrue(FMC.is_prediction_post(text))
        r = FMC.check(text, self.POOL, checked_at=CHECK_AT, mint=self.MINT, symbol="GTAVI")
        self.assertFalse(r["fires"])
        self.assertEqual(r["status"], "ignored")
        self.assertEqual(r["ignore_reason"], "prediction")

    def test_could_hit_and_going_to_are_ignored(self):
        for text in ("this could hit $10M MC", "going to hit $10M", "it will reach $50M"):
            r = FMC.check(text, self.POOL, checked_at=CHECK_AT, mint=self.MINT, symbol="GTAVI")
            self.assertEqual(r["status"], "ignored", text)
            self.assertEqual(r["ignore_reason"], "prediction", text)
            self.assertFalse(r["fires"], text)

    def test_retweet_is_ignored(self):
        post = {"kind": "retweet", "text": "now at $10M MC", "mints": [self.MINT], "tickers": ["GTAVI"]}
        r = FMC.check(post["text"], self.POOL, checked_at=CHECK_AT, mint=self.MINT, symbol="GTAVI", post=post)
        self.assertFalse(r["fires"])
        self.assertEqual(r["ignore_reason"], "retweet")
        # RT @ prefix also counts without kind
        r2 = FMC.check("RT @someone now at $10M MC", self.POOL, checked_at=CHECK_AT, mint=self.MINT, symbol="GTAVI")
        self.assertEqual(r2["ignore_reason"], "retweet")

    def test_multi_token_leaderboard_is_ignored(self):
        # Motivating case: CYBEROPOLYPSE mint next to a $GTAVI $1.36M figure.
        text = "$GTAVI $1.36M MC leading the pack"
        other = "5eNrFJxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxpump"
        post = {"kind": "original", "text": text, "mints": [other], "tickers": ["GTAVI"]}
        r = FMC.check(text, self.POOL, checked_at=CHECK_AT, mint=other, symbol="CYBEROPOLYPSE", post=post)
        self.assertFalse(r["fires"])
        self.assertEqual(r["ignore_reason"], "multi_token")

    def test_single_matching_ticker_and_mint_is_allowed(self):
        post = {"kind": "original", "text": self.BIG, "mints": [self.MINT], "tickers": ["GTAVI"]}
        r = FMC.check(self.BIG, self.POOL, checked_at=CHECK_AT, mint=self.MINT, symbol="GTAVI", post=post)
        self.assertTrue(r["fires"])

    def test_quote_is_not_treated_as_retweet(self):
        post = {"kind": "quote", "text": self.BIG, "mints": [self.MINT], "tickers": ["GTAVI"]}
        r = FMC.check(self.BIG, self.POOL, checked_at=CHECK_AT, mint=self.MINT, symbol="GTAVI", post=post)
        self.assertTrue(r["fires"])
        self.assertNotEqual(r.get("ignore_reason"), "retweet")



class VolumeAndHistoricalHighTests(unittest.TestCase):
    """Nov 18 2026 8:39 AM Pacific: ignore Vol figures; only use pool historical highs."""

    CHECK_AT = CHECK_AT
    KODA_TEXT = (
        "$KODA\n\nKoda is a Solana project with limited public details on its core focus. "
        "It may draw attention as visibility grows within the ecosystem.\n\n"
        "MC: $104.5K\n\n1h Vol: $712.4K\n\n"
        "FWrtYbukgGRxozggKzxgMJ78PQDFqgBHSJ8sd1MF1dPx https://t.co/Mu7tbwRzQg https://t.co/Vovokvidwa"
    )
    FAILED_TEXT = (
        "🌐 Solana\n📢 From The Trenches - VOLUME + SM | WR 55.88% | 1.12K subs\n\n"
        "CA: DSVypWKZuZ85pZFUDBwbUMbJ96gTricPTJmgxSqhQhCF | ⏱ 16m 17s old\n\n"
        "$55.49K mcap | 13.88 fees | 18.93% top 10\n"
        "717 holders | 7.83% fresh wallets\n\n"
        "https://t.co/sxaE4QL2xe\n📨 https://t.co/jaddTULMPY"
    )
    KODA_MINT = "FWrtYbukgGRxozggKzxgMJ78PQDFqgBHSJ8sd1MF1dPx"
    FAILED_MINT = "DSVypWKZuZ85pZFUDBwbUMbJ96gTricPTJmgxSqhQhCF"

    def test_volume_figure_is_not_a_market_cap_claim(self):
        self.assertEqual(FMC.parse_claimed_mcaps("1h Vol: $712.4K"), [])
        self.assertEqual(FMC.parse_claimed_mcaps("5m vol at call: $29,566"), [])
        self.assertEqual(FMC.parse_claimed_mcaps("Volume $181.7K"), [])

    def test_mc_claim_kept_when_volume_is_on_the_next_line(self):
        rows = FMC.parse_claimed_mcaps(self.KODA_TEXT)
        values = [r["claimed_usd"] for r in rows]
        self.assertTrue(any(abs(v - 104_500) < 1 for v in values), values)
        self.assertFalse(any(abs(v - 712_400) < 1 for v in values), values)

    def test_mcap_claim_kept_when_volume_is_only_in_the_header(self):
        rows = FMC.parse_claimed_mcaps(self.FAILED_TEXT)
        values = [r["claimed_usd"] for r in rows]
        self.assertTrue(any(abs(v - 55_490) < 1 for v in values), values)

    def test_current_snapshot_is_not_used_as_pool_high(self):
        current = {"fdv_usd": 61_490, "source": "DexScreener (current)"}
        self.assertTrue(FMC.is_current_snapshot(current))
        self.assertFalse(FMC.is_historical_high_obs(current))
        best, rows = FMC.pool_observed_high([current])
        self.assertIsNone(best)
        self.assertEqual(rows, [])

    def test_explicit_pool_high_still_counts(self):
        hist = {"pool_high_usd": 231_312, "source": "GeckoTerminal 5-min OHLCV high x observed supply"}
        self.assertFalse(FMC.is_current_snapshot(hist))
        best, rows = FMC.pool_observed_high([hist, {"fdv_usd": 61_490, "source": "DexScreener (current)"}])
        self.assertIsNotNone(best)
        self.assertAlmostEqual(best["pool_high_usd"], 231_312)

    def test_koda_false_alarm_cleared(self):
        # Morning run compared $712.4K volume to DexScreener current FDV $61.5K.
        r = FMC.check(
            self.KODA_TEXT,
            [{"fdv_usd": 61_490, "source": "DexScreener (current)"}],
            checked_at=CHECK_AT, mint=self.KODA_MINT, symbol="Koda",
            post={"kind": "quote", "text": self.KODA_TEXT, "mints": [self.KODA_MINT], "tickers": ["KODA"]},
        )
        self.assertFalse(r["fires"])
        self.assertEqual(r["status"], "incomplete")
        self.assertIsNone(r["pool_high_usd"])
        # The remaining MC claim is $104.5K, not the volume figure.
        self.assertTrue(any(abs(c["claimed_usd"] - 104_500) < 1 for c in r["claims"]))
        self.assertFalse(any(abs(c["claimed_usd"] - 712_400) < 1 for c in r["claims"]))

    def test_failed_false_alarm_cleared(self):
        # Morning run compared a real $55.49K mcap claim to DexScreener current FDV $4,594.
        r = FMC.check(
            self.FAILED_TEXT,
            [{"fdv_usd": 4_594, "source": "DexScreener (current)"}],
            checked_at=CHECK_AT, mint=self.FAILED_MINT, symbol="FAILED",
            post={"kind": "original", "text": self.FAILED_TEXT, "mints": [self.FAILED_MINT]},
        )
        self.assertFalse(r["fires"])
        self.assertEqual(r["status"], "incomplete")
        self.assertIsNone(r["pool_high_usd"])
        self.assertTrue(any(abs(c["claimed_usd"] - 55_490) < 1 for c in r["claims"]))

    def test_failed_still_quiet_against_todays_fallback_high(self):
        # Fallback historical high for FAILED was about $42.8K; $55.49K is not 3x that.
        r = FMC.check(
            self.FAILED_TEXT,
            [{"pool_high_usd": 42_763, "source": "GeckoTerminal fallback OHLCV high x observed supply"}],
            checked_at=CHECK_AT, mint=self.FAILED_MINT, symbol="FAILED",
        )
        self.assertFalse(r["fires"])
        self.assertEqual(r["status"], "compared")
        self.assertLess(r["ratio"], 3.0)

    def test_real_inflated_mc_still_fires_against_historical_high(self):
        r = FMC.check(
            "now at $2.0M MC",
            [
                {"fdv_usd": 4_594, "source": "DexScreener (current)"},
                {"pool_high_usd": 42_763, "source": "GeckoTerminal fallback OHLCV high"},
            ],
            checked_at=CHECK_AT, symbol="FAILED",
        )
        self.assertTrue(r["fires"])
        self.assertAlmostEqual(r["pool_high_usd"], 42_763)
        self.assertGreater(r["ratio"], 3.0)




class Dec1SpikeHighTests(unittest.TestCase):
    def test_stonk_single_candle_spike_ignored_in_ath(self):
        ohlcv = [
            [1000, 0.9e-5, 1.0e-5, 0.8e-5, 0.95e-5, 1],
            [1060, 0.9e-4, 1.0e-4, 0.8e-4, 0.95e-4, 1],
            [1120, 0.9e-5, 1.1e-5, 0.8e-5, 1.0e-5, 1],
        ]
        supply = 1_000_000_000
        spiked = FMC.fdv_high_from_ohlcv(ohlcv, supply, "gt", quote_symbol="STONK")
        raw = FMC.fdv_high_from_ohlcv(ohlcv, supply, "gt", quote_symbol="SOL")
        self.assertIsNotNone(spiked)
        self.assertEqual(spiked.get("spike_note"), "single-candle spike ignored")
        self.assertLess(spiked["pool_high_usd"], raw["pool_high_usd"])
        self.assertAlmostEqual(raw["pool_high_usd"], 1.0e-4 * supply, delta=1)
        self.assertLess(spiked["pool_high_usd"], 2e-5 * supply)


if __name__ == "__main__":
    unittest.main()
