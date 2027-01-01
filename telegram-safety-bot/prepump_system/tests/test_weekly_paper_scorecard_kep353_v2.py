"""Regression tests for weekly_paper_scorecard.py low notes from the Dec 20 2026 Kepler #2 review."""
import json, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import weekly_paper_scorecard as S


def outcome(of, h, t0, *, peak=1.2, ret=0.1, dd=-0.1, mint="M"):
    return {"type": "outcome", "id": f"{mint}|{h}", "ts": t0, "data": {
        "of": of, "horizon_h": h, "t0": t0, "mint": mint, "ref": mint, "coverage_ok": True, "n_points": 10,
        "peak_x": peak, "ret_end": ret, "hit_2x": 1 if peak >= 2 else 0, "max_drawdown_from_peak": dd}}


class GlitchGuardTests(unittest.TestCase):
    def test_nan_inf_and_strings_do_not_raise(self):
        self.assertFalse(S.is_glitch_prepump({"peak_x": float("nan"), "ret_end": "abc"}))
        self.assertFalse(S.is_glitch_prepump({"peak_x": "nan", "ret_end": None}))
        self.assertFalse(S.is_glitch_prepump({"peak_x": True, "ret_end": [1]}))
        self.assertTrue(S.is_glitch_prepump({"peak_x": "13546.1", "ret_end": None}))
        self.assertTrue(S.is_glitch_prepump({"peak_x": None, "ret_end": float("inf")}))

    def test_boundaries_unchanged(self):
        self.assertFalse(S.is_glitch_prepump({"peak_x": 10.0, "ret_end": 9.0}))
        self.assertTrue(S.is_glitch_prepump({"peak_x": 10.01, "ret_end": 0}))
        self.assertTrue(S.is_glitch_prepump({"peak_x": 1, "ret_end": 9.01}))
        self.assertFalse(S.is_glitch_prepump({"peak_x": None, "ret_end": None}))


class Section1bSmallNTests(unittest.TestCase):
    def test_small_n_rates_hidden_and_no_na_star(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            led = root / "pw.jsonl"
            lines = [outcome("flag", 6, f"2026-12-15T1{i}:00:00-07:00", peak=1.6, ret=0.2, dd=None, mint=f"F{i}") for i in range(3)]
            lines += [{"type": "flag", "id": f"F{i}", "ts": "2026-12-15T10:00:00-07:00", "data": {"t0": "2026-12-15T10:00:00-07:00", "mint": f"F{i}"}} for i in range(3)]
            led.write_text("".join(json.dumps(x) + "\n" for x in lines))
            rep = S.build_report(week_ending="2026-12-20", prepump_path=led, cvr_root=root / "cvr", out_dir=root / "out")
            md = rep["_markdown"]
            sec = md[md.index("## 1b."):md.index("Of the coins that touched 2x")]
            row = [l for l in sec.splitlines() if l.startswith("| this week | 6h | flag |")][0]
            cells = [c.strip() for c in row.strip("|").split("|")]
            self.assertEqual(cells[3], "3")
            self.assertEqual(cells[9], "n=3 (too small)", row)    # End > 0
            self.assertEqual(cells[11], "n=3 (too small)", row)   # Drop from peak >= 50%
            self.assertNotIn("n/a *", md)
            self.assertNotIn("_hlabel", Path(S.__file__).read_text())


if __name__ == "__main__":
    unittest.main()
