"""Offline tests for impossible_multiple.py (Dec 1 rule L, Dec 5 from-low update).

No network, no Telegram. Times are America/Dawson_Creek (Pacific).
"""
import datetime
import unittest
from zoneinfo import ZoneInfo

import impossible_multiple as IM

TZ = ZoneInfo("America/Dawson_Creek")
# A Saturday afternoon window, 1-minute candles as unix seconds.
T0 = datetime.datetime(2026, 12, 5, 13, 0, tzinfo=TZ)


def ts(minutes=0, seconds=0):
    return (T0 + datetime.timedelta(minutes=minutes, seconds=seconds)).timestamp()


def pt(minutes=0):
    return T0 + datetime.timedelta(minutes=minutes)


def ohlcv(minutes, open_, high, low, close, supply=1):
    """One 1-minute candle already in USD FDV terms (supply=1)."""
    return [ts(minutes), open_, high, low, close, 0]


# TREV path: open ~$24K, dip ~$5K, then peak ~$186K. 34x is plausible
# from the low (186/5 = 37.2x) and was wrongly flagged from the open
# (186/24 = 7.75x).
TREV = [
    ohlcv(0, 24_000, 24_000, 24_000, 24_000),
    ohlcv(5, 20_000, 20_000, 5_000, 6_000),
    ohlcv(15, 6_000, 186_000, 6_000, 150_000),
    ohlcv(25, 150_000, 150_000, 40_000, 40_000),
]


class ParseAndFmtTests(unittest.TestCase):
    def test_parse_plain_and_decimal(self):
        self.assertEqual(IM.parse_claimed_multiples("2x / 4x / 6x"), [2.0, 4.0, 6.0])
        self.assertIn(6.5, IM.parse_claimed_multiples("6.5X on my call"))
        self.assertIn(37.93, IM.parse_claimed_multiples("37.93X"))
        self.assertEqual(IM.parse_claimed_multiples("still sending"), [])
        self.assertNotIn(1.0, IM.parse_claimed_multiples("1x nothing"))

    def test_fmt(self):
        self.assertEqual(IM.fmt_multiple(6), "6x")
        self.assertEqual(IM.fmt_multiple(6.0), "6x")
        self.assertEqual(IM.fmt_multiple(3.14), "3.1x")
        self.assertEqual(IM.fmt_multiple(5.924), "5.9x")

    def test_fmt_mcap_rounds(self):
        self.assertEqual(IM.fmt_mcap(5_000), "$5K")
        self.assertEqual(IM.fmt_mcap(5_100), "$5K")
        self.assertEqual(IM.fmt_mcap(13_000), "$13K")
        self.assertEqual(IM.fmt_mcap(22_000), "$22K")
        self.assertEqual(IM.fmt_mcap(186_000), "$186K")
        self.assertEqual(IM.fmt_mcap(1_200_000), "$1.2M")

    def test_parse_stated_entries(self):
        vals = [e["entry_usd"] for e in IM.parse_stated_entries("called at $13K, still sending")]
        self.assertEqual(vals, [13_000])
        vals = [e["entry_usd"] for e in IM.parse_stated_entries("entry 20k")]
        self.assertEqual(vals, [20_000])
        vals = [e["entry_usd"] for e in IM.parse_stated_entries("called $TREV at 13K")]
        self.assertEqual(vals, [13_000])
        self.assertEqual(IM.parse_stated_entries("called at 2x"), [])
        self.assertEqual(IM.parse_stated_entries("called at 13"), [])  # bare 13, no unit


class PathMathTests(unittest.TestCase):
    def test_trev_max_is_from_low_not_open(self):
        candles, _ = IM.candles_from_ohlcv(TREV, supply=1, apply_filter=False)
        info = IM.max_achievable_from_low(candles, claim_time=pt(26))
        self.assertIsNotNone(info)
        # 186K / 5K = 37.2x, not 186K / 24K = 7.75x
        self.assertAlmostEqual(info["max_multiple"], 186_000 / 5_000, places=6)
        self.assertEqual(info["low_usd"], 5_000)
        self.assertEqual(info["high_usd"], 186_000)
        self.assertGreater(info["high_ts"], info["low_ts"])
        from_open = IM.max_possible_multiple(186_000, 24_000)
        self.assertAlmostEqual(from_open, 186_000 / 24_000, places=6)
        self.assertGreater(info["max_multiple"], from_open * 4)

    def test_does_not_use_global_high_over_global_low_when_low_is_after_high(self):
        # Open $24K, peak $186K, then dip to $5K. A 34x claim at the end
        # is impossible: the $5K low came after the peak, so the best
        # path is 186K / 24K ≈ 7.75x (or same-candle moves).
        rows = [
            ohlcv(0, 24_000, 24_000, 24_000, 24_000),
            ohlcv(10, 24_000, 186_000, 24_000, 150_000),
            ohlcv(20, 150_000, 150_000, 5_000, 6_000),
        ]
        candles, _ = IM.candles_from_ohlcv(rows, supply=1, apply_filter=False)
        info = IM.max_achievable_from_low(candles, claim_time=pt(21))
        self.assertIsNotNone(info)
        # Must not be 186K/5K = 37.2x
        self.assertLess(info["max_multiple"], 10)
        self.assertAlmostEqual(info["max_multiple"], 186_000 / 24_000, places=5)

    def test_spike_filter_ignores_single_candle_spike_for_high_and_low(self):
        # Neighbour highs ~$10K; a $80K spike in the middle should be dropped.
        rows = [
            ohlcv(0, 10_000, 10_000, 10_000, 10_000),
            ohlcv(1, 10_000, 80_000, 1_000, 10_000),  # spike high (and a fake low)
            ohlcv(2, 10_000, 10_000, 10_000, 10_000),
            ohlcv(3, 10_000, 12_000, 9_000, 11_000),
        ]
        candles, note = IM.candles_from_ohlcv(rows, supply=1, apply_filter=True)
        self.assertEqual(note, "single-candle spike ignored")
        self.assertEqual(len(candles), 3)
        info = IM.max_achievable_from_low(candles, claim_time=pt(4))
        # Without the spike, best is 12K / 9K = 1.333x, not 80K / 1K = 80x
        self.assertLess(info["max_multiple"], 2)
        self.assertNotEqual(info["high_usd"], 80_000)
        self.assertNotEqual(info["low_usd"], 1_000)


class CheckTests(unittest.TestCase):
    def test_trev_34x_is_plausible_from_the_low(self):
        r = IM.check(
            34,
            pool_high=186_000,
            pool_open=24_000,
            pool_at_claim=40_000,
            ohlcv=TREV,
            supply=1,
            claim_time=pt(26),
        )
        self.assertEqual(r["verdict"], "plausible")
        self.assertFalse(r["fires"])
        self.assertFalse(r["tagging_eligible"])
        self.assertIsNone(r["note"])
        self.assertAlmostEqual(r["max_possible_multiple"], 186_000 / 5_000, places=6)
        # The old (wrong) open-based figure is still reported, but not used to fire.
        self.assertAlmostEqual(r["max_from_open_multiple"], 186_000 / 24_000, places=6)
        self.assertGreater(r["max_possible_multiple"], 34)
        self.assertIsNone(r["note"])

    def test_trev_40x_is_impossible_from_the_low(self):
        r = IM.check(
            40,
            pool_high=186_000,
            pool_open=24_000,
            pool_at_claim=40_000,
            ohlcv=TREV,
            supply=1,
            claim_time=pt(26),
        )
        self.assertEqual(r["verdict"], "impossible")
        self.assertTrue(r["fires"])
        self.assertTrue(r["tagging_eligible"])
        self.assertTrue(r["public"])
        self.assertIn("Claimed 40x", r["note"])
        self.assertIn("lowest market cap", r["note"])
        self.assertIn("$5K", r["note"])
        self.assertIn("$186K", r["note"])
        self.assertNotIn("pool", r["note"].lower())
        self.assertNotIn("liar", r["note"].lower())
        self.assertIn("PT", r["high_used_pt_label"] or r["claim_pt_label"] or "")
        self.assertTrue(r["high_used_pt"])  # ISO Pacific timestamp also present

    def test_old_open_test_no_longer_fires_without_a_path(self):
        # Missing 1-minute path: do not fall back to high/open (the TREV bug).
        r = IM.check(6, pool_high=178_915, pool_open=30_200, pool_at_claim=5_100)
        self.assertFalse(r["fires"])
        self.assertIsNone(r["verdict"])
        self.assertTrue(r["incomplete"])
        self.assertIsNone(r["note"])

    def test_below_open_alone_does_not_fire(self):
        # 3x is possible from the low (37x). Being below the $24K open
        # at claim time is not a flag on its own.
        r = IM.check(
            3,
            pool_high=186_000,
            pool_open=24_000,
            pool_at_claim=6_000,
            ohlcv=TREV,
            supply=1,
            claim_time=pt(26),
        )
        self.assertFalse(r["fires"])
        self.assertEqual(r["verdict"], "plausible")
        self.assertTrue(r["below_open_at_claim"])

    def test_equal_to_max_does_not_exceed(self):
        rows = [
            ohlcv(0, 10_000, 10_000, 10_000, 10_000),
            ohlcv(1, 10_000, 50_000, 10_000, 20_000),
        ]
        r = IM.check(5, ohlcv=rows, supply=1, claim_time=pt(2), pool_at_claim=20_000)
        self.assertFalse(r["fires"])
        self.assertEqual(r["verdict"], "plausible")

    def test_missing_open_or_path_does_not_fire(self):
        r = IM.check(50, pool_high=100, pool_open=None)
        self.assertFalse(r["fires"])


class StatedEntryTests(unittest.TestCase):
    def test_called_at_13k_claimed_12_5x_at_22k(self):
        # Strong receipt: they said they called at $13K; at $22K that is
        # under 2x, not 12.5x. A dip to $1K makes 12.5x possible from the
        # low, so this is a stated-entry mismatch, not impossible.
        rows = [
            ohlcv(0, 13_000, 13_000, 13_000, 13_000),
            ohlcv(5, 10_000, 10_000, 1_000, 2_000),
            ohlcv(10, 2_000, 22_000, 2_000, 22_000),
        ]
        r = IM.check(
            12.5,
            ohlcv=rows,
            supply=1,
            claim_time=pt(11),
            stated_entry=13_000,
            value_at_claim=22_000,
            pool_at_claim=22_000,
        )
        self.assertEqual(r["verdict"], "stated_entry_mismatch")
        self.assertTrue(r["fires"])
        self.assertTrue(r["tagging_eligible"])
        self.assertEqual(
            r["note"],
            "Said they called at $13K; claimed 12.5x when the coin was about $22K, under 2x.",
        )
        self.assertNotIn("liar", r["note"].lower())
        self.assertNotIn("pool", r["note"].lower())
        self.assertAlmostEqual(r["actual_from_entry_multiple"], 22_000 / 13_000, places=6)
        # 12.5x is possible from the $1K low, so not impossible.
        self.assertGreater(r["max_possible_multiple"], 12.5)
        self.assertFalse(r["claimed_exceeds_max"])

    def test_stated_entry_within_slack_is_unproven(self):
        # Called at $10K, coin at $20K (2x), claimed 2.5x: over the entry
        # but within 1.5x slack (2.5 < 3.0). Possible from the low.
        rows = [
            ohlcv(0, 10_000, 10_000, 8_000, 10_000),
            ohlcv(5, 10_000, 20_000, 10_000, 20_000),
        ]
        r = IM.check(
            2.5,
            ohlcv=rows,
            supply=1,
            claim_time=pt(6),
            stated_entry=10_000,
            value_at_claim=20_000,
        )
        self.assertEqual(r["verdict"], "unproven")
        self.assertFalse(r["fires"])
        self.assertFalse(r["tagging_eligible"])
        self.assertFalse(r["public"])
        self.assertTrue(r["private"])
        self.assertIsNone(r["note"])
        self.assertIn("Unproven", r["fact_line"])
        self.assertIn("$10K", r["fact_line"])
        self.assertIn("unproven", r["private_note"].lower())
        self.assertNotIn("liar", r["fact_line"].lower())
        self.assertNotIn("pool", r["fact_line"].lower())


class PostsTests(unittest.TestCase):
    def test_check_posts_trev_34x_is_plausible(self):
        mint = "TREV_MINT"
        posts = [{
            "username": "caller1",
            "text": "34x on my call",
            "mints": [mint],
            "created_at_pt": pt(26).isoformat(),
        }]
        r = IM.check_posts(
            posts, pool_high=186_000, pool_open=24_000,
            ohlcv=TREV, supply=1, mint=mint, symbol="TREV",
        )
        self.assertFalse(r["fires"])
        self.assertEqual(r["verdict"], "plausible")
        self.assertFalse(r["tagging_eligible"])
        self.assertIsNone(r["note"])
        self.assertAlmostEqual(r["claims"][0]["max_possible_multiple"], 37.2, places=1)

    def test_check_posts_reads_stated_entry_from_same_and_earlier_post(self):
        mint = "EX_MINT"
        posts = [
            {
                "username": "moonrunner001",
                "text": "called at $13K",
                "mints": [mint],
                "created_at_pt": pt(1).isoformat(),
            },
            {
                "username": "moonrunner001",
                "text": "12.5x on my call",
                "mints": [mint],
                "created_at_pt": pt(11).isoformat(),
                "pool_at_claim": 22_000,
            },
        ]
        rows = [
            ohlcv(0, 13_000, 13_000, 13_000, 13_000),
            ohlcv(5, 10_000, 10_000, 1_000, 2_000),
            ohlcv(10, 2_000, 22_000, 2_000, 22_000),
        ]
        r = IM.check_posts(posts, ohlcv=rows, supply=1, mint=mint)
        self.assertTrue(r["fires"])
        self.assertEqual(r["verdict"], "stated_entry_mismatch")
        self.assertTrue(r["tagging_eligible"])
        self.assertIn("Said they called at $13K", r["note"])
        self.assertIn("12.5x", r["note"])
        self.assertIn("$22K", r["note"])
        self.assertIn("under 2x", r["note"])
        self.assertNotRegex(r["note"], r"(?i)liar")
        self.assertNotRegex(r["note"], r"(?i)\bpool\b")

    def test_unproven_does_not_fire_or_tag(self):
        mint = "EX_MINT"
        posts = [{
            "username": "caller1",
            "text": "entry 10k, 2.5x already",
            "mints": [mint],
            "created_at_pt": pt(6).isoformat(),
            "pool_at_claim": 20_000,
        }]
        rows = [
            ohlcv(0, 10_000, 10_000, 8_000, 10_000),
            ohlcv(5, 10_000, 20_000, 10_000, 20_000),
        ]
        r = IM.check_posts(posts, ohlcv=rows, supply=1, mint=mint)
        self.assertFalse(r["fires"])
        self.assertEqual(r["verdict"], "unproven")
        self.assertFalse(r["tagging_eligible"])
        self.assertIsNone(r["note"])
        self.assertIn("Unproven", r["private_note"])

    def test_check_posts_uses_series_lows_when_present(self):
        mint = "8qe7mX3Dt9ZdYe4NrizF9s6bvpVj2CDJ9N9FZGdXpump"
        posts = [{
            "username": "moonrunner001",
            "text": "40x on my call",
            "mints": [mint],
            "created_at_pt": pt(26).isoformat(),
        }]
        series = IM.candles_from_ohlcv(TREV, supply=1, apply_filter=False)[0]
        r = IM.check_posts(
            posts, pool_high=186_000, pool_open=24_000,
            series=series, mint=mint,
        )
        self.assertTrue(r["fires"])
        self.assertEqual(r["verdict"], "impossible")
        self.assertIn("Claimed 40x", r["note"])
        self.assertNotRegex(r["note"], r"(?i)liar")
        self.assertNotRegex(r["note"], r"(?i)\bpool\b")


class IgnoreHashtagAndUrlClaimsTests(unittest.TestCase):
    """Hashtags, cashtags, @handles, and URLs are not claimed multiples."""

    def test_hashtags_urls_handles_are_not_claims(self):
        for text in (
            "#memecoin1000x",
            "#100xgem",
            "#1000xCalls",
            "check #memecoin1000x today",
            "https://example.com/token/1000x",
            "www.example.com/path/1000x",
            "see @alpha1000x for charts",
            "$1000x pumping",
            "#memecoin1000x printing on my call",
        ):
            with self.subTest(text=text):
                self.assertEqual(IM.parse_claimed_multiples(text), [])

    def test_real_claims_still_count(self):
        self.assertEqual(IM.parse_claimed_multiples("11x on my call"), [11.0])
        self.assertEqual(IM.parse_claimed_multiples("did 20x"), [20.0])
        self.assertEqual(IM.parse_claimed_multiples("7x from entry"), [7.0])

    def test_real_claim_kept_beside_hashtags_and_urls(self):
        self.assertEqual(
            IM.parse_claimed_multiples("11x on my call #100xgem"), [11.0]
        )
        self.assertEqual(
            IM.parse_claimed_multiples("went 11x on my call after #1000xCalls spam"),
            [11.0],
        )
        self.assertEqual(
            IM.parse_claimed_multiples("$PEPE did 20x https://example.com/token/1000x"),
            [20.0],
        )
        self.assertEqual(
            IM.parse_claimed_multiples("7x from entry @alpha1000x"),
            [7.0],
        )

    def test_check_posts_ignores_hashtag_only_text(self):
        # A hashtag is not a claim, so there is nothing to judge.
        r = IM.check_posts(
            [{"text": "just aped #memecoin1000x #100xgem #1000xCalls", "created_at": pt(26)}],
            ohlcv=TREV, supply=1,
        )
        self.assertEqual(r["n_claims"], 0)
        self.assertFalse(r.get("fires"))


if __name__ == "__main__":
    unittest.main()


