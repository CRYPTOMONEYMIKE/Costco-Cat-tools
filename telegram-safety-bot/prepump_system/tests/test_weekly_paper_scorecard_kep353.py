"""Regression tests for the Dec 20 2026 weekly-scorecard fixes (glitch filter, 1h note, coverage, TP section)."""
import json, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import weekly_paper_scorecard as S


def outcome(of, h, t0, *, peak=1.2, ret=0.1, cov=True, n=10, dd=-0.1, mint="M"):
    return {"type": "outcome", "id": f"{mint}|{h}", "ts": t0, "data": {
        "of": of, "horizon_h": h, "t0": t0, "mint": mint, "ref": mint, "coverage_ok": cov, "n_points": n,
        "peak_x": peak, "ret_end": ret, "hit_2x": 1 if peak >= 2 else 0, "max_drawdown_from_peak": dd}}


class GlitchFilterTests(unittest.TestCase):
    def test_hamx_control_is_glitch(self):
        self.assertTrue(S.is_glitch_prepump({"peak_x": 13546.1373, "ret_end": 13504.0072}))

    def test_real_rows_kept(self):
        self.assertFalse(S.is_glitch_prepump({"peak_x": 9.9, "ret_end": 3.0}))
        self.assertFalse(S.is_glitch_prepump({"peak_x": None, "ret_end": None}))

    def test_stats_exclude_glitch_and_count_it(self):
        rows = [outcome("control", 6, "2026-12-14T16:27:24-07:00", peak=13546.1373, ret=13504.0072)["data"],
                outcome("control", 6, "2026-12-14T17:00:00-07:00", peak=1.1, ret=-0.2)["data"]]
        st = S.hit_stats_prepump(rows, "control", 6)
        self.assertEqual(st["n"], 1)
        self.assertEqual(st["n_glitch_excluded"], 1)
        self.assertEqual(st["hits"], 0)
        self.assertAlmostEqual(st["median_return"], -0.2)
        raw = S.hit_stats_prepump(rows, "control", 6, drop_glitches=False)
        self.assertEqual(raw["n"], 2)


class ReportTests(unittest.TestCase):
    def test_report_sections(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            led = root / "pw.jsonl"
            lines = [
                {"type": "flag", "id": "F1", "ts": "2026-12-15T10:00:00-07:00", "data": {"t0": "2026-12-15T10:00:00-07:00", "mint": "F1"}},
                outcome("flag", 6, "2026-12-15T10:00:00-07:00", peak=2.5, ret=-0.6, dd=-0.8, mint="F1"),
                outcome("flag", 24, "2026-12-15T10:00:00-07:00", peak=2.5, ret=-0.9, cov=False, n=3, mint="F1"),
                outcome("control", 6, "2026-12-14T16:27:24-07:00", peak=13546.1373, ret=13504.0072, mint="C1"),
            ]
            led.write_text("".join(json.dumps(x) + "\n" for x in lines))
            before = led.read_bytes()
            rep = S.build_report(week_ending="2026-12-20", prepump_path=led, cvr_root=root / "cvr", out_dir=root / "out")
            md = rep["_markdown"]
            self.assertEqual(led.read_bytes(), before, "ledger must not be modified")
            self.assertIn("not scored (by design)", md)
            self.assertIn("## 1b. Pre-pump take-profit / dump-risk", md)
            self.assertIn("### Coverage check", md)
            wk = rep["prepump_watch"]["stats"]["week"]["control"]["6"]
            self.assertEqual(wk["n"], 0)
            self.assertEqual(wk["n_glitch_excluded"], 1)
            tp = rep["prepump_watch"]["take_profit_dump_risk"]["week"]["flag"]["6"]
            self.assertEqual(tp["n"], 1)
            self.assertEqual(tp["n_peak_2x"], 1)
            self.assertEqual(tp["peak2x_end_below_entry"], 1.0)
            cov = rep["prepump_watch"]["coverage"]["week"]["flag"]
            self.assertEqual(cov["6"]["coverage_ok"], 1)
            self.assertEqual(cov["24"]["coverage_ok"], 0)


if __name__ == "__main__":
    unittest.main()
