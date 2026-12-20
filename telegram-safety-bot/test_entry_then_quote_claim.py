"""Offline tests for entry_then_quote_claim.py (RF-c). No network, no Telegram."""
import datetime
import unittest
from zoneinfo import ZoneInfo

import entry_then_quote_claim as EQC

TZ = ZoneInfo("America/Dawson_Creek")
T0 = datetime.datetime(2026, 11, 30, 14, 0, tzinfo=TZ)
ENTRY_ID = "1111111111111111111"
CLAIM_ID = "2222222222222222222"


def series():
    # Entry at T0: $10k. Peak $25k (2.5x) at +20m. Claim time +40m: $8k.
    return [
        {"ts": T0 - datetime.timedelta(minutes=5), "fdv_high_usd": 9_000, "fdv_close_usd": 9_000},
        {"ts": T0, "fdv_high_usd": 10_500, "fdv_close_usd": 10_000},
        {"ts": T0 + datetime.timedelta(minutes=20), "fdv_high_usd": 25_000, "fdv_close_usd": 24_000},
        {"ts": T0 + datetime.timedelta(minutes=40), "fdv_high_usd": 8_500, "fdv_close_usd": 8_000},
    ]


def entry_post():
    return {
        "id": ENTRY_ID,
        "kind": "original",
        "text": "entry $TEST CA: MintTEST111111111111111111111111111111111111",
        "created_at_pt": T0.isoformat(),
        "mints": ["MintTEST111111111111111111111111111111111111"],
    }


def claim_post(text="6x on my call", kind="quote"):
    return {
        "id": CLAIM_ID,
        "kind": kind,
        "text": text,
        "created_at_pt": (T0 + datetime.timedelta(minutes=40)).isoformat(),
        "referenced_tweets": [{"type": "quoted", "id": ENTRY_ID}],
        "mints_via_referenced": ["MintTEST111111111111111111111111111111111111"],
        "claim_multiples": [6.0] if "6x" in text else None,
    }


class ParseQuoteTests(unittest.TestCase):
    def test_quoted_id_from_referenced_tweets(self):
        self.assertEqual(EQC.quoted_id(claim_post()), ENTRY_ID)

    def test_quoted_id_from_kind_and_referenced(self):
        p = claim_post()
        p.pop("referenced_tweets")
        p["referenced"] = [ENTRY_ID]
        self.assertEqual(EQC.quoted_id(p), ENTRY_ID)

    def test_original_is_not_a_quote(self):
        self.assertIsNone(EQC.quoted_id(entry_post()))
        self.assertFalse(EQC.is_quote_claim(entry_post()))


class CheckTests(unittest.TestCase):
    def test_fires_when_claimed_exceeds_max_from_entry(self):
        # 6x claimed; max from entry is 2.5x; now below entry.
        r = EQC.check(6, entry_value=10_000, value_at_claim=8_000, high_since_entry=25_000)
        self.assertTrue(r["fires"])
        self.assertTrue(r["claimed_exceeds_max_from_entry"])
        self.assertIn("Claimed 6x from the quoted entry", r["note"])
        self.assertIn("reached 2.5x", r["note"])
        self.assertNotIn("liar", r["note"].lower())

    def test_honest_peak_claim_does_not_fire_after_pullback(self):
        # They really did reach 2.5x; claiming 2x after a dump is not a fire.
        r = EQC.check(2, entry_value=10_000, value_at_claim=8_000, high_since_entry=25_000)
        self.assertFalse(r["fires"])
        self.assertIsNone(r["note"])

    def test_equal_to_max_does_not_fire(self):
        r = EQC.check(2.5, entry_value=10_000, value_at_claim=25_000, high_since_entry=25_000)
        self.assertFalse(r["fires"])

    def test_missing_entry_does_not_fire(self):
        r = EQC.check(20, entry_value=None, value_at_claim=8_000)
        self.assertFalse(r["fires"])

    def test_uses_actual_when_no_high(self):
        r = EQC.check(6, entry_value=10_000, value_at_claim=12_000, high_since_entry=None)
        self.assertTrue(r["fires"])
        self.assertTrue(r["claimed_exceeds_actual"])
        self.assertIn("Claimed 6x", r["note"])


class PostsTests(unittest.TestCase):
    def test_check_posts_uses_quoted_entry_time(self):
        mint = "MintTEST111111111111111111111111111111111111"
        r = EQC.check_posts(
            [entry_post(), claim_post()],
            series=series(),
            mint=mint,
        )
        self.assertTrue(r["fires"])
        self.assertEqual(r["n_fired"], 1)
        self.assertIn("Claimed 6x from the quoted entry", r["note"])
        self.assertIn("reached 2.5x", r["note"])
        self.assertNotRegex(r["note"], r"(?i)liar")
        self.assertEqual(r["claims"][0]["entry_post_id"], ENTRY_ID)

    def test_skips_when_quoted_entry_missing(self):
        r = EQC.check_posts([claim_post()], series=series())
        self.assertFalse(r["fires"])
        self.assertEqual(r["claims"][0]["skip_reason"], "quoted entry post not in sample")

    def test_modest_claim_from_same_path_does_not_fire(self):
        p = claim_post(text="2x on my call")
        p["claim_multiples"] = [2.0]
        r = EQC.check_posts([entry_post(), p], series=series())
        self.assertFalse(r["fires"])
