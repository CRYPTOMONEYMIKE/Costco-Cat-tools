"""Offline tests for dumpwarn_auto_hold.py (Dec 1 rule M). No network, no Telegram."""
import datetime
import json
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

import dumpwarn_auto_hold as DAH
import dumpwarn_heads_up as H

TZ = ZoneInfo("America/Dawson_Creek")
MINT = "8cQWtKFCzNMqmwwvLWbYwUsZM3NdPSgwzLgTBFHNJ4z2"


class ShouldHoldTests(unittest.TestCase):
    def test_holds_liquidity_under_1000(self):
        r = DAH.should_hold(liquidity=999.99, symbol="TEST")
        self.assertTrue(r["hold"])
        self.assertIn(DAH.REASON_LIQUIDITY, r["reasons"])
        self.assertNotIn(DAH.REASON_NO_TICKER, r["reasons"])

    def test_holds_zero_liquidity(self):
        r = DAH.should_hold(warning={"symbol": "CATE", "facts": {"liquidity_usd": 0}})
        self.assertTrue(r["hold"])
        self.assertIn(DAH.REASON_LIQUIDITY, r["reasons"])

    def test_exactly_1000_is_not_under(self):
        r = DAH.should_hold(liquidity=1000, symbol="TEST")
        self.assertFalse(r["hold"])

    def test_holds_missing_ticker(self):
        r = DAH.should_hold(liquidity=50_000, symbol=None)
        self.assertTrue(r["hold"])
        self.assertEqual(r["reasons"], [DAH.REASON_NO_TICKER])

    def test_holds_placeholder_ticker(self):
        r = DAH.should_hold(liquidity=50_000, symbol="?")
        self.assertTrue(r["hold"])
        self.assertIn(DAH.REASON_NO_TICKER, r["reasons"])

    def test_cate_style_zero_liq_and_no_ticker(self):
        warning = {
            "mint": MINT,
            "symbol": None,
            "facts": {"change_pct": -100, "reserve_in_usd": 0},
        }
        r = DAH.should_hold(warning=warning)
        self.assertTrue(r["hold"])
        self.assertEqual(r["reasons"], [DAH.REASON_LIQUIDITY, DAH.REASON_NO_TICKER])
        self.assertTrue(r["private"])
        self.assertEqual(r["status"], "auto_hold")

    def test_missing_liquidity_alone_does_not_hold_if_ticker_present(self):
        r = DAH.should_hold(warning={"symbol": "TEST", "facts": {}})
        self.assertFalse(r["hold"])
        self.assertIsNone(r["liquidity_usd"])

    def test_mint_is_not_a_ticker(self):
        r = DAH.should_hold(warning={"symbol": MINT, "liquidity_usd": 5_000})
        self.assertTrue(r["hold"])
        self.assertIn(DAH.REASON_NO_TICKER, r["reasons"])


class LogAndCandidatesTests(unittest.TestCase):
    def test_log_holds_is_append_only_and_private(self):
        td = Path(tempfile.mkdtemp())
        path = td / "dumpwarn_auto_holds.jsonl"
        cand = {"mint": MINT, "symbol": None, "status": "auto_hold", "auto_hold": True,
                "hold_reason": "liquidity under $1,000; no ticker/symbol",
                "hold_reasons": [DAH.REASON_LIQUIDITY, DAH.REASON_NO_TICKER],
                "hold_liquidity_usd": 0, "signal": "topholder_dump_rpc"}
        n = DAH.log_holds([cand], path=path, now=datetime.datetime(2026, 12, 1, 14, 57, tzinfo=TZ))
        self.assertEqual(n, 1)
        DAH.log_holds([cand], path=path, now=datetime.datetime(2026, 12, 1, 15, 0, tzinfo=TZ))
        lines = path.read_text().strip().splitlines()
        self.assertEqual(len(lines), 2)
        row = json.loads(lines[0])
        self.assertTrue(row["private"])
        self.assertEqual(row["mint"], MINT)
        self.assertIn("liquidity under $1,000", row["hold_reason"])
        self.assertTrue(row["logged_pt"].endswith("-07:00"))
        self.assertNotIn("Z", row["logged_pt"])

    def test_build_candidates_auto_holds_no_ticker(self):
        now = datetime.datetime(2026, 11, 29, 16, 0, tzinfo=TZ)
        w = {
            "signal": "topholder_dump_rpc",
            "mint": MINT,
            "symbol": None,
            "t_warn_unix": now.timestamp() - 10 * 60,
            "facts": {"change_pct": -100, "refresh_gap_min": 12, "liquidity_usd": 0},
        }
        cands = H.build_candidates([w], {MINT}, now=now, posted_rows=[])
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0]["status"], "auto_hold")
        self.assertTrue(cands[0]["private"])
        self.assertTrue(cands[0]["auto_hold"])
        self.assertIn("liquidity under $1,000", cands[0]["hold_reason"])
        self.assertIn("no ticker/symbol", cands[0]["hold_reason"])
        # Public text must not be the hold reason, and must not go out as ready.
        self.assertNotIn("liar", (cands[0].get("x_text") or "").lower())

    def test_ready_candidate_with_ticker_and_liq_stays_ready(self):
        now = datetime.datetime(2026, 11, 29, 16, 0, tzinfo=TZ)
        w = {
            "signal": "topholder_dump_rpc",
            "mint": MINT,
            "symbol": "TEST",
            "t_warn_unix": now.timestamp() - 10 * 60,
            "facts": {"change_pct": -80, "refresh_gap_min": 12, "liquidity_usd": 25_000},
        }
        cands = H.build_candidates([w], {MINT}, now=now, posted_rows=[])
        self.assertEqual(cands[0]["status"], "ready")
        self.assertFalse(cands[0].get("auto_hold"))


if __name__ == "__main__":
    unittest.main()
