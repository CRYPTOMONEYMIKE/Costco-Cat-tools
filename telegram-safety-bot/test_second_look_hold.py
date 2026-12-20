"""Offline tests for the Worth a Second Look hold-and-recheck gate. No network, no Telegram, no posts."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import second_look_hold as SLH
import research

PT = ZoneInfo("America/Dawson_Creek")
# Motivating GEKKO-like figures (8 AM hold ~61% of high; 2 PM drop well below 50%).
MINT = "GYZ3toxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxpump"
SL = {
    "why_interesting": "Two-sided flow, 4,351 holders, mint/freeze authority null.",
    "specific_concern": "Promotion-heavy and the pair is only a few hours old.",
    "missing_evidence": "Top-10 holder share on-chain not checked.",
    "next_checks": "Re-check FDV vs pool high at the next run.",
}
DECISION = {
    "section": "second_look",
    "mint": MINT,
    "symbol": "GEKKO",
    "chain": "solana",
    "entry": SL,
    "draft_only": True,
}
NOW_AM = datetime(2026, 11, 17, 8, 19, tzinfo=PT)
NOW_PM = datetime(2026, 11, 17, 14, 28, tzinfo=PT)
HIGH = 458_000
FDV_AM = 280_000  # ~61.1% of high
FDV_PM = 67_700   # ~14.8% of high


class HoldMathTests(unittest.TestCase):
    def test_exactly_50_holds(self):
        self.assertTrue(SLH.holds_above(50, 100))
        self.assertAlmostEqual(SLH.hold_pct(50, 100), 50.0)

    def test_just_under_50_does_not_hold(self):
        self.assertFalse(SLH.holds_above(49.9, 100))

    def test_missing_figures_do_not_hold(self):
        self.assertIsNone(SLH.hold_pct(None, 100))
        self.assertFalse(SLH.holds_above(None, 100))
        self.assertFalse(SLH.holds_above(80, None))

    def test_effective_high_uses_the_max(self):
        self.assertEqual(SLH.effective_high(100, 120, 90), 120)
        self.assertEqual(SLH.effective_high(100, 80, 150), 150)


class DeferAndRecheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "second_look_hold.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def _process(self, decisions, quotes, batch, now):
        return SLH.process_second_look_drafts(
            decisions, quotes, batch=batch, now=now, path=self.path,
        )

    def test_first_run_defers_and_does_not_send(self):
        out = self._process(
            [DECISION],
            {MINT: {"current_usd": FDV_AM, "high_usd": HIGH, "source": "DexScreener"}},
            "r20261117_0815", NOW_AM,
        )
        self.assertEqual(out["n_deferred"], 1)
        self.assertEqual(out["n_released"], 0)
        self.assertIsNone(out["draft"])
        self.assertTrue(out["draft_only"])
        rec = out["deferred"][0]
        self.assertEqual(rec["action"], "deferred")
        self.assertAlmostEqual(rec["hold_pct"], FDV_AM / HIGH * 100.0)
        self.assertTrue(rec["holds"])  # 61% would have qualified, but it is still deferred
        self.assertIn("DRAFT HELD", rec["note"])
        self.assertIn("Vancouver time", rec["note"])
        # Ledger is append-only with one row
        rows = SLH.load_records(self.path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["action"], "deferred")

    def test_next_run_releases_when_still_above_50(self):
        self._process(
            [DECISION],
            {MINT: {"current_usd": FDV_AM, "high_usd": HIGH, "source": "DexScreener"}},
            "r20261117_0815", NOW_AM,
        )
        out = self._process(
            [],  # not re-classified this run; still rechecked
            {MINT: {"current_usd": 240_000, "high_usd": HIGH, "source": "DexScreener"}},
            "r20261117_1415", NOW_PM,
        )
        self.assertEqual(out["n_released"], 1)
        self.assertEqual(out["n_dropped"], 0)
        self.assertEqual(out["n_deferred"], 0)
        self.assertIsNotNone(out["draft"])
        self.assertIn(MINT, out["draft"])
        self.assertIn("DRAFT ONLY", out["draft"])
        self.assertIn("still holds", out["released"][0]["second_look_hold"]["note"])
        rows = SLH.load_records(self.path)
        self.assertEqual([r["action"] for r in rows], ["deferred", "released"])

    def test_next_run_drops_when_below_50(self):
        # GEKKO-like: 61% at first run, ~15% at the next run
        self._process(
            [DECISION],
            {MINT: {"current_usd": FDV_AM, "high_usd": HIGH, "source": "DexScreener"}},
            "r20261117_0815", NOW_AM,
        )
        out = self._process(
            [],
            {MINT: {"current_usd": FDV_PM, "high_usd": HIGH, "source": "GeckoTerminal"}},
            "r20261117_1415", NOW_PM,
        )
        self.assertEqual(out["n_dropped"], 1)
        self.assertEqual(out["n_released"], 0)
        self.assertIsNone(out["draft"])
        dropped = out["dropped"][0]
        self.assertEqual(dropped["action"], "dropped")
        self.assertLess(dropped["hold_pct"], 50)
        self.assertFalse(dropped["holds"])
        self.assertIn("draft dropped", dropped["note"].lower())
        rows = SLH.load_records(self.path)
        self.assertEqual([r["action"] for r in rows], ["deferred", "dropped"])
        # History is not rewritten
        self.assertEqual(rows[0]["action"], "deferred")
        self.assertAlmostEqual(rows[0]["current_usd"], FDV_AM)

    def test_incomplete_recheck_stays_pending(self):
        self._process(
            [DECISION],
            {MINT: {"current_usd": FDV_AM, "high_usd": HIGH, "source": "DexScreener"}},
            "r20261117_0815", NOW_AM,
        )
        out = self._process([], {}, "r20261117_1415", NOW_PM)
        self.assertEqual(out["n_incomplete"], 1)
        self.assertEqual(out["n_released"], 0)
        self.assertEqual(out["n_dropped"], 0)
        self.assertIn("incomplete", out["incomplete"][0]["note"].lower())
        # A later run with figures can still drop
        out2 = self._process(
            [],
            {MINT: {"current_usd": FDV_PM, "high_usd": HIGH, "source": "DexScreener"}},
            "r20261117_2015", datetime(2026, 11, 17, 20, 15, tzinfo=PT),
        )
        self.assertEqual(out2["n_dropped"], 1)
        self.assertEqual([r["action"] for r in SLH.load_records(self.path)],
                         ["deferred", "recheck_incomplete", "dropped"])

    def test_format_second_look_still_works_on_raw_decisions(self):
        # The hold gate is separate; research.format_second_look is unchanged
        text = research.format_second_look([DECISION])
        self.assertIn(MINT, text)
        self.assertIn("DRAFT ONLY", text)

    def test_ledger_is_append_only(self):
        self._process(
            [DECISION],
            {MINT: {"current_usd": FDV_AM, "high_usd": HIGH, "source": "DexScreener"}},
            "r20261117_0815", NOW_AM,
        )
        first = self.path.read_text()
        self._process(
            [],
            {MINT: {"current_usd": FDV_PM, "high_usd": HIGH, "source": "DexScreener"}},
            "r20261117_1415", NOW_PM,
        )
        later = self.path.read_text()
        self.assertTrue(later.startswith(first))
        self.assertGreater(len(later), len(first))


if __name__ == "__main__":
    unittest.main()
