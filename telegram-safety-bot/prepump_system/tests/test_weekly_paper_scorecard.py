"""Offline tests for the weekly paper scorecard."""
import json, sys, tempfile, unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import weekly_paper_scorecard as S

PT = ZoneInfo("America/Dawson_Creek")


def rec(typ, data, ts="2026-12-01T10:00:00-07:00", id_=None):
    return {"type": typ, "id": id_ or data.get("mint") or typ, "ts": ts, "data": data}


def cvr(arm, mint, t0, horizon, *, gross=-0.5, max_gain=0.0, dead=False, state="ok", supersedes=None, id_=None):
    d = {
        "arm": arm, "mint": mint, "t0": t0, "horizon_h": horizon,
        "gross_return": gross, "max_gain": max_gain, "dead": dead, "state": state,
    }
    if supersedes:
        d["supersedes"] = supersedes
    return {"id": id_ or f"outcome|{arm}|{mint}|{t0}|{horizon}h", "data": d}


class WeekWindowTests(unittest.TestCase):
    def test_wednesday_uses_mon_sun_of_that_week(self):
        start, end, monday, sunday = S.week_window("2026-12-02", now=datetime(2026, 12, 2, 9, 30, tzinfo=PT))
        self.assertEqual(monday.isoformat(), "2026-11-30")
        self.assertEqual(sunday.isoformat(), "2026-12-06")
        self.assertEqual(start.isoformat(), "2026-11-30T00:00:00-07:00")
        self.assertEqual(end.hour, 23)


class ScorecardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ledger = self.root / "prepump_watch.jsonl"
        self.cvr = self.root / "cvr"
        self.cvr.mkdir()
        self.out = self.root / "scorecards"
        # week of Dec 2: Mon Nov 30 – Sun Dec 6. Also an older Nov 20 row (prior week).
        rows = [
            rec("flag", {"mint": "FlagNew1", "t0": "2026-12-01T10:00:00-07:00", "paper_only": True, "rule": "A+B"}, id_="f1"),
            rec("flag", {"mint": "FlagOld1", "t0": "2026-11-20T10:00:00-07:00", "paper_only": True, "rule": "A+B"}, id_="f0"),
            rec("control", {"mint": "CtrlNew1", "t0": "2026-12-01T10:00:00-07:00", "for_flag": "FlagNew1"}, id_="c1"),
            rec("outcome", {"of": "flag", "mint": "FlagNew1", "t0": "2026-12-01T10:00:00-07:00", "horizon_h": 6,
                            "n_points": 10, "coverage_ok": True, "hit_2x": 1, "ret_end": 0.5, "peak_x": 2.2}),
            rec("outcome", {"of": "flag", "mint": "FlagNew1", "t0": "2026-12-01T10:00:00-07:00", "horizon_h": 24,
                            "n_points": 20, "coverage_ok": True, "hit_2x": 1, "ret_end": -0.2, "peak_x": 2.2}),
            rec("outcome", {"of": "control", "mint": "CtrlNew1", "t0": "2026-12-01T10:00:00-07:00", "horizon_h": 6,
                            "n_points": 10, "coverage_ok": True, "hit_2x": 0, "ret_end": -0.8, "peak_x": 1.1}),
            rec("outcome", {"of": "flag", "mint": "FlagOld1", "t0": "2026-11-20T10:00:00-07:00", "horizon_h": 6,
                            "n_points": 10, "coverage_ok": True, "hit_2x": 0, "ret_end": -0.9, "peak_x": 1.0}),
            rec("outcome", {"of": "flag", "mint": "FlagPoor", "t0": "2026-12-01T11:00:00-07:00", "horizon_h": 6,
                            "n_points": 1, "coverage_ok": False, "hit_2x": 1, "ret_end": 3.0, "peak_x": 4.0}),
        ]
        self.ledger.write_text("".join(json.dumps(r) + "\n" for r in rows))

        # CVR: one call this week (2x at 6h), one matched control (not 2x), one prior-week call
        events = [
            {"id": "call|CalledNew", "data": {"mint": "CalledNew", "t0": "2026-12-01T12:00:00-07:00"}},
            {"id": "call|CalledOld", "data": {"mint": "CalledOld", "t0": "2026-11-20T12:00:00-07:00"}},
        ]
        matched = [
            {"id": "matched|CalledNew", "data": {"call_mint": "CalledNew", "call_t0": "2026-12-01T12:00:00-07:00",
                                                 "state": "matched", "controls": ["CtrlCvr1"]}},
            # duplicate later row with an extra control — must be ignored
            {"id": "matched|CalledNew|dup", "data": {"call_mint": "CalledNew", "call_t0": "2026-12-01T12:00:00-07:00",
                                                     "state": "matched", "controls": ["CtrlCvr1", "CtrlExtra"]}},
        ]
        outcomes = [
            cvr("called", "CalledNew", "2026-12-01T12:00:00-07:00", 6, gross=0.2, max_gain=1.5),
            cvr("called", "CalledNew", "2026-12-01T12:00:00-07:00", 1, gross=-0.1, max_gain=0.2),
            cvr("matched", "CtrlCvr1", "2026-12-01T12:00:00-07:00", 6, gross=-0.6, max_gain=0.1),
            cvr("matched", "CtrlExtra", "2026-12-01T12:00:00-07:00", 6, gross=9.0, max_gain=9.0),  # excluded extra
            cvr("called", "CalledOld", "2026-11-20T12:00:00-07:00", 6, gross=-0.9, max_gain=0.0, dead=True),
            cvr("panel", "PanelNew", "2026-12-01T12:00:00-07:00", 6, gross=-0.4, max_gain=0.0),
            # superseded row: first -0.99, later revision -0.5
            cvr("called", "CalledNew", "2026-12-01T12:00:00-07:00", 24, gross=-0.99, max_gain=0.0,
                id_="outcome|called|CalledNew|2026-12-01T12:00:00-07:00|24h"),
            cvr("called", "CalledNew", "2026-12-01T12:00:00-07:00", 24, gross=-0.5, max_gain=0.0,
                supersedes="outcome|called|CalledNew|2026-12-01T12:00:00-07:00|24h",
                id_="outcome|called|CalledNew|2026-12-01T12:00:00-07:00|24h|rev1"),
        ]
        (self.cvr / "events.jsonl").write_text("".join(json.dumps(r) + "\n" for r in events))
        (self.cvr / "matched.jsonl").write_text("".join(json.dumps(r) + "\n" for r in matched))
        (self.cvr / "outcomes.jsonl").write_text("".join(json.dumps(r) + "\n" for r in outcomes))

    def tearDown(self):
        self.tmp.cleanup()

    def test_week_stats_and_all_time(self):
        report = S.build_report(
            week_ending="2026-12-02",
            now=datetime(2026, 12, 2, 9, 30, tzinfo=PT),
            prepump_path=self.ledger,
            cvr_root=self.cvr,
            out_dir=self.out,
            write=True,
        )
        self.assertTrue(report["paper_only"])
        self.assertEqual(report["prepump_watch"]["calls_week"], 1)
        self.assertEqual(report["prepump_watch"]["calls_all_time"], 2)
        week6 = report["prepump_watch"]["stats"]["week"]["flag"]["6"]
        self.assertEqual(week6["n"], 1)          # poor-coverage row excluded
        self.assertEqual(week6["hits"], 1)
        self.assertAlmostEqual(week6["median_return"], 0.5)
        ctrl6 = report["prepump_watch"]["stats"]["week"]["control"]["6"]
        self.assertEqual(ctrl6["hits"], 0)
        self.assertAlmostEqual(ctrl6["median_return"], -0.8)
        # all-time flags at 6h: FlagNew (hit) + FlagOld (miss) = 2, 1 hit; poor cov still out
        all6 = report["prepump_watch"]["stats"]["all_time"]["flag"]["6"]
        self.assertEqual(all6["n"], 2)
        self.assertEqual(all6["hits"], 1)

        self.assertEqual(report["cvr_v1"]["calls_week"], 1)
        self.assertEqual(report["cvr_v1"]["calls_all_time"], 2)
        called6 = report["cvr_v1"]["stats"]["week"]["called"]["6"]
        self.assertEqual(called6["n"], 1)
        self.assertEqual(called6["hits_2x"], 1)
        self.assertAlmostEqual(called6["median_return"], 0.2)
        matched6 = report["cvr_v1"]["stats"]["week"]["matched"]["6"]
        self.assertEqual(matched6["n"], 1)  # CtrlExtra excluded
        self.assertEqual(matched6["hits_2x"], 0)
        called24 = report["cvr_v1"]["stats"]["week"]["called"]["24"]
        self.assertAlmostEqual(called24["median_return"], -0.5)  # superseding row

        self.assertTrue((self.out / "weekly_paper_scorecard_2026-12-06.md").exists())
        self.assertTrue((self.out / "weekly_paper_scorecard_2026-12-06.json").exists())
        md = report["_markdown"]
        self.assertIn("PRIVATE, PAPER-ONLY", md)
        self.assertIn("prepump_watch", md)

    def test_median_even_odd(self):
        self.assertEqual(S.median([1, 3, 2]), 2)
        self.assertEqual(S.median([1.0, 3.0]), 2.0)
        self.assertIsNone(S.median([]))


if __name__ == "__main__":
    unittest.main()
