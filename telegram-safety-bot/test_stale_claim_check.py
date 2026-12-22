"""Offline tests for the stale current-value Red Flag check. No network, no Telegram, no file writes."""
import json
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import fake_mcap_check as FMC
import research_publish as RP
import stale_claim_check as SCC

PT = ZoneInfo("America/Dawson_Creek")
RUN = Path("/workspace/telegram/research_drafts/2026-11-21/142100-0700")
URANUS_MINT = "3WH7zg7a14ER4rq3nzXahYpqGym9knkWT41WHVxSpump"
URANUS_TEXT = (
    "Tbh, called $UrAnus at 81K.\n\n"
    "Now 515K — 6X. Receipts up.\n\n"
    "happened in 18m\n\n"
    "6X like this lands the group first\n\n"
    f"CA: {URANUS_MINT}\n\n"
    "🟣 Chain: SOLANA https://t.co/c2xPYAJ8SH"
)
# tony_leveau, Nov 21 2026 2:11:37 PM PT (21:11:37 UTC)
URANUS_POST_TIME = datetime(2026, 11, 21, 14, 11, 37, tzinfo=PT)
# 2:11 PM 1-minute candle close FDV (contains the post time)
URANUS_POOL_USD = 2377.6050004837457
URANUS_CLAIM = 515_000


def uranus_obs():
    payload = json.loads((RUN / "gt_ohlcv_1m_3WH7zg.json").read_text())
    return [payload]


class ParseCurrentClaims(unittest.TestCase):
    def test_now_515k_without_dollar_sign(self):
        rows = SCC.parse_current_claims(URANUS_TEXT)
        usd = [r["claimed_usd"] for r in rows if r.get("claimed_usd")]
        self.assertIn(URANUS_CLAIM, usd)
        # "called at 81K" is a past basis, not a current claim
        self.assertNotIn(81_000, usd)

    def test_sitting_at_300k_mc(self):
        rows = SCC.parse_current_claims("sitting at 300k mc, still early")
        self.assertTrue(any(abs(r["claimed_usd"] - 300_000) < 1 for r in rows if r.get("claimed_usd")))

    def test_volume_figure_is_skipped(self):
        rows = SCC.parse_current_claims("Now vol 515K, volume exploding")
        self.assertFalse(any(r.get("claimed_usd") == URANUS_CLAIM for r in rows))

    def test_no_current_language_is_empty(self):
        rows = SCC.parse_current_claims("called $UrAnus at 81K. Receipts up.")
        self.assertFalse(any(r.get("claimed_usd") for r in rows))


class UranusRealCase(unittest.TestCase):
    def test_now_515k_vs_2k4_pool_fires(self):
        r = SCC.check(
            URANUS_TEXT, uranus_obs(),
            post_time=URANUS_POST_TIME, mint=URANUS_MINT, symbol="UrAnus",
            checked_at=datetime(2026, 11, 21, 14, 38, tzinfo=PT),
        )
        self.assertEqual(r["status"], "compared")
        self.assertTrue(r["fires"], r)
        self.assertEqual(r["claimed_usd"], URANUS_CLAIM)
        self.assertAlmostEqual(r["pool_usd"], URANUS_POOL_USD, delta=50)
        self.assertGreater(r["ratio"], 3.0)
        # ~$2.4K, not the ~$512K all-time high
        self.assertLess(r["pool_usd"], 5_000)
        self.assertGreater(r["ratio"], 100)
        self.assertIn("515", r["note"])
        self.assertIn("2:11 PM", r["note"])
        self.assertIn(SCC.TZ_LABEL, r["note"])
        self.assertIn("1-minute", r["note"])
        self.assertRegex(r["note"], r"\$2\.[0-9]K")
        self.assertTrue(r["checked_at"].endswith("-07:00"))
        self.assertNotIn("Z", r["checked_at"])
        for word in ("scam", "rug", "fraud", "liar"):
            self.assertNotRegex(r["note"], rf"(?i)\b{word}")

    def test_fires_even_though_claim_is_near_ath(self):
        """515K is about the $512K pool high, so fake_mcap would not fire."""
        r = SCC.check(URANUS_TEXT, uranus_obs(), post_time=URANUS_POST_TIME, mint=URANUS_MINT, symbol="UrAnus")
        self.assertTrue(r["fires"])
        ath = FMC.check(
            URANUS_TEXT, uranus_obs(), mint=URANUS_MINT, symbol="UrAnus",
        )
        # fake_mcap either ignores "Now 515K" (no $ / MC keyword) or compares to ATH
        if ath.get("claimed_usd") and ath.get("pool_high_usd"):
            self.assertFalse(ath["fires"] or (ath["claimed_usd"] / ath["pool_high_usd"] > 3), ath)

    def test_single_post_is_below_public_bar(self):
        r = SCC.check(URANUS_TEXT, uranus_obs(), post_time=URANUS_POST_TIME, mint=URANUS_MINT, symbol="UrAnus")
        self.assertTrue(r["fires"])
        self.assertFalse(r["public"])
        self.assertFalse(SCC.meets_public_bar(r))


class DoesNotFire(unittest.TestCase):
    def _obs(self, usd, ts=None):
        ts = ts or URANUS_POST_TIME
        return [{"ts": ts, "fdv_usd": usd, "source": "test series"}]

    def test_retweet_ignored(self):
        r = SCC.check(
            "Now 515K", self._obs(2400), post_time=URANUS_POST_TIME,
            post={"kind": "retweet", "text": "RT @tony_leveau: Now 515K"},
        )
        self.assertFalse(r["fires"])
        self.assertEqual(r["status"], "ignored")
        self.assertEqual(r["ignore_reason"], "retweet")

    def test_prediction_going_to_1m_ignored(self):
        r = SCC.check("going to 1M tonight", self._obs(2400), post_time=URANUS_POST_TIME, symbol="UrAnus")
        self.assertFalse(r["fires"])
        self.assertEqual(r["status"], "ignored")
        self.assertEqual(r["ignore_reason"], "prediction")

    def test_prediction_next_stop_ignored(self):
        r = SCC.check("next stop 515K", self._obs(2400), post_time=URANUS_POST_TIME, symbol="UrAnus")
        self.assertFalse(r["fires"])
        self.assertEqual(r["ignore_reason"], "prediction")

    def test_multi_token_ignored(self):
        text = "Now 515K on $UrAnus and $GTAVI"
        r = SCC.check(text, self._obs(2400), post_time=URANUS_POST_TIME, mint=URANUS_MINT, symbol="UrAnus")
        self.assertFalse(r["fires"])
        self.assertEqual(r["ignore_reason"], "multi_token")

    def test_missing_post_time_incomplete(self):
        r = SCC.check("Now 515K", self._obs(2400), post_time=None)
        self.assertFalse(r["fires"])
        self.assertEqual(r["status"], "incomplete")

    def test_missing_candles_incomplete(self):
        r = SCC.check("Now 515K", [], post_time=URANUS_POST_TIME)
        self.assertFalse(r["fires"])
        self.assertEqual(r["status"], "incomplete")

    def test_no_current_claim(self):
        r = SCC.check("called $UrAnus at 81K. Receipts up.", self._obs(2400), post_time=URANUS_POST_TIME)
        self.assertFalse(r["fires"])
        self.assertEqual(r["status"], "no_current_claim")

    def test_accurate_current_claim_does_not_fire(self):
        r = SCC.check("Now 2.4K mc", self._obs(2400), post_time=URANUS_POST_TIME)
        self.assertEqual(r["status"], "compared")
        self.assertFalse(r["fires"])
        self.assertLessEqual(r["ratio"], 3.0)

    def test_exactly_3x_does_not_fire(self):
        r = SCC.check("sitting at 300k mc", self._obs(100_000), post_time=URANUS_POST_TIME)
        self.assertFalse(r["fires"])
        self.assertEqual(r["ratio"], 3.0)

    def test_just_over_3x_fires(self):
        r = SCC.check("Now $30,001", self._obs(10_000), post_time=URANUS_POST_TIME)
        self.assertTrue(r["fires"])
        self.assertGreater(r["ratio"], 3.0)

    def test_claim_below_ath_but_stale_still_fires(self):
        # Claim $200K, ATH would be $500K, pool now $10K → 20x stale, not a fake ATH
        obs = [
            {"ts": URANUS_POST_TIME, "fdv_close_usd": 10_000, "fdv_high_usd": 10_000, "source": "1m"},
            {"ts": datetime(2026, 11, 21, 14, 0, tzinfo=PT), "fdv_close_usd": 500_000, "fdv_high_usd": 500_000, "source": "1m"},
        ]
        r = SCC.check("Now 200K mc", obs, post_time=URANUS_POST_TIME)
        self.assertTrue(r["fires"])
        self.assertAlmostEqual(r["pool_usd"], 10_000, delta=1)
        self.assertAlmostEqual(r["ratio"], 20.0)


class RangeStyleCurrentClaims(unittest.TestCase):
    """Nov 29 2026: catch '35K to 85K' style claims; use the end value vs live pool."""

    def test_parse_range_variants_use_end_value(self):
        cases = (
            "35K to 85K, 2X",
            "35k->85k",
            "from 35K to 85K",
            "35K to 85K — 2X clean",
        )
        for text in cases:
            rows = SCC.parse_current_claims(text)
            usd = [r["claimed_usd"] for r in rows if r.get("claimed_usd")]
            self.assertIn(85_000, usd, text)
            self.assertNotIn(35_000, usd, text)
            self.assertTrue(any(r.get("kind") == "range_reached" for r in rows), text)

    def test_auronfxt_85k_on_inucrypted_is_stale(self):
        # Regression: @auronfxt "35K to 85K — 2X clean" while the pool was ~$1.5K.
        t = datetime(2026, 11, 29, 14, 58, tzinfo=PT)
        obs = [{"ts": t.replace(minute=57), "fdv_usd": 1_500, "source": "GeckoTerminal 1-minute OHLCV"}]
        r = SCC.check(
            "35K to 85K — 2X clean", obs, post_time=t,
            mint="17PsQKfGj34JjTqPgBkmFyb8n4JCTAqgvB1SiUGpump", symbol="INUCRYPTED",
        )
        self.assertEqual(r["status"], "compared", r)
        self.assertTrue(r["fires"], r)
        self.assertEqual(r["claimed_usd"], 85_000)
        self.assertAlmostEqual(r["pool_usd"], 1_500, delta=1)
        self.assertGreater(r["ratio"], 3.0)
        self.assertIn("85", r["note"])

    def test_bare_called_at_is_still_not_a_current_claim(self):
        rows = SCC.parse_current_claims("called $UrAnus at 81K. Receipts up.")
        self.assertFalse(any(r.get("claimed_usd") for r in rows))


class CheckPostsPublicBar(unittest.TestCase):
    def test_three_posts_meet_public_bar(self):
        t = URANUS_POST_TIME
        obs = [{"ts": t, "fdv_usd": 2400, "source": "test"}]
        posts = [
            {"id": "1", "username": "a", "author_id": "a", "kind": "original",
             "text": "Now 515K", "mints": [URANUS_MINT],
             "created_at_utc": t.isoformat()},
            {"id": "2", "username": "b", "author_id": "b", "kind": "original",
             "text": "sitting at 500k mc", "mints": [URANUS_MINT],
             "created_at_utc": t.isoformat()},
            {"id": "3", "username": "c", "author_id": "c", "kind": "original",
             "text": "Now 480K", "mints": [URANUS_MINT],
             "created_at_utc": t.isoformat()},
        ]
        r = SCC.check_posts(posts, obs, mint=URANUS_MINT, symbol="UrAnus")
        self.assertTrue(r["fires"])
        self.assertEqual(r["n_posts"], 3)
        self.assertEqual(r["n_accounts"], 3)
        self.assertTrue(r["public"])
        self.assertIn("3 posts", r["note"])

    def test_one_post_stays_private(self):
        t = URANUS_POST_TIME
        obs = [{"ts": t, "fdv_usd": 2400, "source": "test"}]
        posts = [
            {"id": "1", "username": "a", "author_id": "a", "kind": "original",
             "text": "Now 515K", "mints": [URANUS_MINT],
             "created_at_utc": t.isoformat()},
        ]
        r = SCC.check_posts(posts, obs, mint=URANUS_MINT, symbol="UrAnus")
        self.assertTrue(r["fires"])
        self.assertFalse(r["public"])
        self.assertIn("Kept private", r["public_reason"])


if __name__ == "__main__":
    unittest.main()
