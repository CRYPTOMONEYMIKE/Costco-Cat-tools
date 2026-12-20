"""Offline tests for after_crash_counts.py (Dec 1 rules I, J). No network."""
import json
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo
from datetime import datetime

import after_crash_counts as ACC
import research_publish as RP

TZ = ZoneInfo("America/Dawson_Creek")


class ClaimTypeTests(unittest.TestCase):
    def test_plain_current_gain_claims(self):
        for t in (
            "17x on my call",
            "25x  up on my call",
            "up 5x from my call",
            "3.9x gain on my call",
            "48X gained from my call",
            "22x PUMP ON MY CALL",
            "still sending",
            "now at $80k",
            "now at 80k",
            "35x up",
            "9x profit made from my private call",
        ):
            self.assertTrue(ACC.is_plain_call_claim(t), t)
            self.assertFalse(ACC.is_past_peak_only(t), t)

    def test_past_peak_only_is_false(self):
        for t in (
            "touched $126k",
            "hit 10x earlier",
            "peaked at $200k",
            "ATH was $1M",
            "hit a high of 500k",
        ):
            self.assertFalse(ACC.is_plain_call_claim(t), t)
            self.assertTrue(ACC.is_past_peak_only(t), t)

    def test_both_current_and_past_peak_still_counts_as_plain(self):
        t = "touched $126k, now at $20k after my call"
        self.assertTrue(ACC.is_plain_call_claim(t))
        self.assertFalse(ACC.is_past_peak_only(t))

    def test_empty_is_not_a_claim(self):
        self.assertFalse(ACC.is_plain_call_claim(""))
        self.assertFalse(ACC.is_plain_call_claim(None))


class CountsAndRankTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "after_crash_claim_counts.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_dedupes_by_url_and_backs_up(self):
        now = datetime(2026, 12, 1, 11, 18, tzinfo=TZ)
        ACC.add_evidence("Alice", "https://x.com/Alice/status/1", text="10x on my call",
                         mint="MintA", path=self.path, now=now)
        ACC.add_evidence("Alice", "https://x.com/Alice/status/1", text="10x on my call",
                         path=self.path, now=now)  # dup
        ACC.add_evidence("@Alice", "https://x.com/Alice/status/2", text="5x from my call",
                         path=self.path, now=now)
        ACC.add_evidence("Bob", "https://x.com/Bob/status/3", text="still sending",
                         path=self.path, now=now)
        data = ACC.load_counts(self.path)
        self.assertEqual(data["accounts"]["Alice"]["count"], 2)
        self.assertEqual(data["accounts"]["Bob"]["count"], 1)
        self.assertTrue(data["updated_pt"].endswith("-07:00"))
        baks = list(self.path.parent.glob("after_crash_claim_counts.json.bak-*"))
        self.assertTrue(baks, "expected a backup before the second write")

    def test_rank_highest_count_first_ties_stable(self):
        now = datetime(2026, 12, 1, 11, 18, tzinfo=TZ)
        ACC.add_evidence("C", "https://x.com/C/status/1", path=self.path, now=now)
        ACC.add_evidence("A", "https://x.com/A/status/1", path=self.path, now=now)
        ACC.add_evidence("A", "https://x.com/A/status/2", path=self.path, now=now)
        ACC.add_evidence("B", "https://x.com/B/status/1", path=self.path, now=now)
        # A=2, B=1, C=1, D=0. B before C in the input, so B stays ahead of C.
        self.assertEqual(ACC.rank(["B", "C", "D", "A"], path=self.path),
                         ["A", "B", "C", "D"])


class SelectTagTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "after_crash_claim_counts.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_past_peak_only_never_tagged_and_ranked(self):
        now = datetime(2026, 12, 1, 11, 18, tzinfo=TZ)
        ACC.add_evidence("HighPri", "https://x.com/HighPri/status/9",
                         text="12x on my call", path=self.path, now=now)
        posts = [
            {"handle": "PeakOnly", "text": "touched $126k", "url": "https://x.com/PeakOnly/status/1",
             "mint": "Mint1"},
            {"handle": "LowPri", "text": "5x on my call", "url": "https://x.com/LowPri/status/2",
             "mint": "Mint1"},
            {"username": "HighPri", "text": "17x on my call", "url": "https://x.com/HighPri/status/3",
             "mint": "Mint1"},
            {"handle": "NoClaim", "text": "nice chart", "url": "https://x.com/NoClaim/status/4",
             "mint": "Mint1"},
        ]
        picked = ACC.select_accounts_to_tag(posts, path=self.path, max_per_token=4)
        handles = [p["handle"] for p in picked]
        self.assertEqual(handles, ["HighPri", "LowPri"])
        self.assertNotIn("PeakOnly", handles)
        self.assertNotIn("NoClaim", handles)

    def test_research_publish_reexport_filters_the_same_way(self):
        posts = [
            {"handle": "A", "text": "hit 10x earlier", "url": "https://x.com/A/status/1", "mint": "M"},
            {"handle": "B", "text": "8x from my call", "url": "https://x.com/B/status/2", "mint": "M"},
        ]
        # Dec 8 2026 label-safe rule: only repeat offenders (after-crash count >= 3) keep a real tag.
        import label_safe as LS
        self.assertEqual(RP.select_accounts_to_tag(posts, counts={"accounts": {}}, max_per_token=4), [])
        if LS.tag_budget_available():
            LS_orig = LS.offender_counts
            LS.offender_counts = lambda *a, **k: {"b": 3}
            try:
                picked = RP.select_accounts_to_tag(posts, counts={"accounts": {"B": {"count": 3, "claims": []}}}, max_per_token=4)
            finally:
                LS.offender_counts = LS_orig
            self.assertEqual([p["handle"] for p in picked], ["B"])
        self.assertTrue(RP.is_plain_call_claim("8x from my call"))
        self.assertFalse(RP.is_plain_call_claim("peaked at $50k"))


if __name__ == "__main__":
    unittest.main()
