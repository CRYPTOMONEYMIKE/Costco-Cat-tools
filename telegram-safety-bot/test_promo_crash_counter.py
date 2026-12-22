"""Offline tests for promo_crash_counter.py (Dec 1 rule K). No network."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import promo_crash_counter as PCC

TZ = ZoneInfo("America/Dawson_Creek")
PROMO = "9MXb2p3FwokbSNnugEZniB6E6ggqmvrQDCNdyWBBpump"
CMP = "6JDih4Vc1VvLhdyZZFdUt3Br8AWiArodEsKxLKE2pump"
START = datetime(2026, 12, 1, 2, 27, tzinfo=TZ)


def write_run(root):
    d = Path(root) / "2026-12-01" / "022733-0700"
    (d / "x_scan").mkdir(parents=True)
    (d / "x_scan" / "summary.json").write_text(json.dumps({"mints": [
        {"mint": PROMO, "tickers": ["MUUNGKEY"], "distinct_promoting_accounts": 19,
         "distinct_original_accounts": 16, "first_pt": "Dec 1 2:27 AM PT",
         "last_pt": "Dec 1 3:10 AM PT"},
        {"mint": CMP, "tickers": ["SpaceX"], "distinct_promoting_accounts": 3,
         "distinct_original_accounts": 1, "first_pt": "Dec 1 2:40 AM PT",
         "last_pt": "Dec 1 3:00 AM PT"},
    ]}))
    return d


class SyncDueSummaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.log = self.root / "promoted_then_crashed.jsonl"
        self.run = write_run(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_sync_schedules_promoted_and_comparison_idempotent(self):
        added = PCC.sync_from_run(self.run, self.log, now=START, early_leads=self.root / "nope.jsonl")
        # 2 tokens x 2 horizons
        self.assertEqual(len(added), 4)
        cohorts = {(r["mint"], r["horizon"], r["cohort"]) for r in added}
        self.assertIn((PROMO, "30_60", "promoted"), cohorts)
        self.assertIn((PROMO, "6h", "promoted"), cohorts)
        self.assertIn((CMP, "30_60", "comparison"), cohorts)
        self.assertIn((CMP, "6h", "comparison"), cohorts)
        # due times: start+30m and start+6h, Pacific
        p30 = next(r for r in added if r["mint"] == PROMO and r["horizon"] == "30_60")
        self.assertEqual(p30["due_at"], "2026-12-01T02:57:00-07:00")
        p6 = next(r for r in added if r["mint"] == PROMO and r["horizon"] == "6h")
        self.assertEqual(p6["due_at"], "2026-12-01T08:27:00-07:00")
        self.assertFalse(p30["posts_to_telegram"])
        self.assertTrue(p30["private"])
        added2 = PCC.sync_from_run(self.run, self.log, now=START, early_leads=self.root / "nope.jsonl")
        self.assertEqual(added2, [])

    def test_due_respects_time_and_run_due_dry(self):
        PCC.sync_from_run(self.run, self.log, now=START, early_leads=self.root / "nope.jsonl")
        self.assertEqual(PCC.due(self.log, now=START + timedelta(minutes=29)), [])
        due_30 = PCC.due(self.log, now=START + timedelta(minutes=30))
        # Comparison burst starts later (2:40), so only the promoted 30_60 row is due at 2:57.
        self.assertEqual({(d["mint"], d["horizon"]) for d in due_30}, {(PROMO, "30_60")})
        due_cmp = PCC.due(self.log, now=START + timedelta(minutes=43))  # 3:10 AM
        self.assertEqual({d["horizon"] for d in due_cmp}, {"30_60"})
        self.assertEqual({d["mint"] for d in due_cmp}, {PROMO, CMP})
        due_6 = PCC.due(self.log, now=START + timedelta(hours=6))
        self.assertEqual({d["horizon"] for d in due_6}, {"30_60", "6h"})

        def fetch(url):
            # current far below a high so crashed_70 is true
            if "dexscreener" in url:
                mint = url.rsplit("/", 1)[-1]
                return [{"chainId": "solana", "baseToken": {"address": mint, "symbol": "T"},
                         "pairAddress": "Pool11111111111111111111111111111111111111",
                         "priceUsd": "0.000002", "fdv": 2000, "liquidity": {"usd": 1000}}]
            # one high candle + a low close
            t0 = START.timestamp()
            return {"data": {"attributes": {"ohlcv_list": [
                [t0, 0.0002, 0.00023, 0.00019, 0.00022],
                [t0 + 1800, 0.000003, 0.000003, 0.000001, 0.000002],
            ]}}}

        results = PCC.run_due(self.log, now=START + timedelta(minutes=43),
                              fetch=fetch, dry_run=True, sleep=None)
        self.assertEqual(len(results), 2)  # both 30_60 rows
        self.assertTrue(all(not w for _, w in results))
        self.assertFalse(any(r.get("event") == "observation" for r in PCC.load_events(self.log)))
        results = PCC.run_due(self.log, now=START + timedelta(minutes=43),
                              fetch=fetch, dry_run=False, sleep=None)
        self.assertEqual(sum(1 for _, w in results if w), 2)
        obs = [e for e in PCC.load_events(self.log) if e["event"] == "observation"]
        self.assertEqual(len(obs), 2)
        self.assertTrue(all(o["crashed_70"] for o in obs))
        # idempotent
        results = PCC.run_due(self.log, now=START + timedelta(minutes=43),
                              fetch=fetch, dry_run=False, sleep=None)
        self.assertTrue(all(not w for _, w in results))

    def test_summary_inconclusive_until_20_promoted(self):
        # 2 promoted 6h observations, 1 comparison
        def obs(mint, cohort, crashed, i):
            return {
                "event": "observation", "schedule_id": f"{mint}|6h|{i}",
                "mint": mint, "cohort": cohort, "horizon": "6h",
                "burst_start_at": f"2026-12-01T02:27:00-07:00",
                "crashed_70": crashed,
            }
        # overwrite log with finished cases (unique mints)
        rows = []
        for i in range(3):
            rows.append(obs(f"P{i}", "promoted", i < 2, i))  # 2/3 crashed
        rows.append(obs("C0", "comparison", False, 0))
        self.log.write_text("".join(json.dumps(r) + "\n" for r in rows))
        s = PCC.summary(self.log, horizon="6h")
        self.assertEqual(s["promoted_crashed_over_total"], "2/3")
        self.assertEqual(s["comparison_crashed_over_total"], "0/1")
        self.assertTrue(s["inconclusive"])
        self.assertIn("inconclusive until 20 promoted cases", s["note"])
        self.assertIn("inconclusive until 20", PCC.format_summary(s))
        # 20 promoted cases -> conclusive
        rows = [obs(f"P{i}", "promoted", True, i) for i in range(20)]
        self.log.write_text("".join(json.dumps(r) + "\n" for r in rows))
        s = PCC.summary(self.log, horizon="6h")
        self.assertFalse(s["inconclusive"])
        self.assertEqual(s["promoted_crashed_over_total"], "20/20")


if __name__ == "__main__":
    unittest.main()
