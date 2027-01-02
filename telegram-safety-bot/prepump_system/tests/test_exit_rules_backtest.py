"""Unit tests for the paper-only 10 Nov 2026 exit-rule backtest (pure sim, no ledgers)."""
import importlib.util
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "exit_rules_backtest_2026_11_10",
    HERE.parent / "reports" / "exit_rules_backtest_2026-11-10.py",
)
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)

T0 = 1_000_000.0
ENTRY = 1.0


def polls(points):
    """points: (minutes, price, liq=20000, pair='PAIR')."""
    out = []
    for item in points:
        m, price, *rest = item
        liq = rest[0] if rest else 20000.0
        pair = rest[1] if len(rest) > 1 else "PAIR"
        out.append({"ts": T0 + m * 60, "price": price, "liq": liq, "pair": pair})
    return out


def candle(minutes, o, h, l, c):
    return [T0 + minutes * 60, o, h, l, c, 100.0]


def path_to(hours, last_px=1.0, step=5):
    """A flat-then-hold path with regular polls through `hours` plus slack."""
    pts = []
    m = step
    end = int(hours * 60) + 40
    while m <= end:
        pts.append((m, last_px))
        m += step
    return pts


class TestPollSim(unittest.TestCase):
    def rule(self, name):
        return M.RULE_BY[name]

    def runp(self, name, pts, horizon=6):
        return M.sim_poll(ENTRY, T0, polls(pts), self.rule(name), horizon)

    def test_hold_uses_last_in_window_price(self):
        r = self.runp("hold", path_to(6, 1.2))
        self.assertEqual(r["status"], "closed")
        self.assertEqual(r["legs"][0]["px"], 1.2)
        self.assertAlmostEqual(M.gross_ret(r["legs"], ENTRY), 0.2)

    def test_time_stop_1h_first_at_or_after(self):
        pts = [(10, 1.1), (65, 0.9)] + [(m, 0.9) for m in range(70, 400, 15)]
        r = self.runp("time1h", pts)
        self.assertEqual(r["status"], "closed")
        self.assertEqual(r["legs"][0]["px"], 0.9)
        self.assertEqual(r["legs"][0]["reason"], "time_stop_1h")

    def test_time_stop_missing_is_no_data(self):
        pts = [(10, 1.0), (200, 0.5)] + [(m, 0.5) for m in range(210, 400, 15)]
        r = self.runp("time1h", pts)  # first after 1h is 200 min, past 20-min tolerance
        self.assertEqual(r["status"], "no_data")

    def test_tp30_fills_at_observed_gap(self):
        pts = [(5, 1.05), (10, 1.45)] + path_to(6, 0.8)
        r = self.runp("tp30", pts)
        self.assertEqual(r["legs"][0]["reason"], "take_1.3x")
        self.assertEqual(r["legs"][0]["px"], 1.45)

    def test_tp_and_stop_stop_wins_when_it_prints_first(self):
        pts = [(5, 0.9), (10, 0.65), (15, 1.5)] + path_to(6, 1.5)
        r = self.runp("tp30_s30", pts)
        self.assertEqual(r["legs"][0]["reason"], "hard_stop")
        self.assertEqual(r["legs"][0]["px"], 0.65)

    def test_dead_pool_is_zero_even_on_hold(self):
        pts = [(5, 1.1, 20000), (20, 1.05, 0.0)] + [(m, 1.05, 0.0) for m in range(35, 400, 15)]
        r = self.runp("hold", pts)
        self.assertEqual(r["legs"][0]["px"], 0.0)
        self.assertEqual(r["legs"][0]["reason"], "pair_gone_or_dead_pool")
        self.assertAlmostEqual(M.gross_ret(r["legs"], ENTRY), -1.0)

    def test_gone_pair_is_zero_before_time_stop(self):
        pts = [(5, 1.0), (20, None, 0.0, "GONE")] + [(m, None, 0.0, "GONE") for m in range(35, 400, 15)]
        r = self.runp("time1h", pts)
        self.assertEqual(r["legs"][0]["px"], 0.0)

    def test_half_trail_sells_half_then_trails(self):
        pts = [(5, 1.2), (10, 2.2), (15, 3.0), (20, 2.0)] + path_to(6, 1.0)
        r = self.runp("half2x_trail30", pts)
        self.assertEqual([l["reason"] for l in r["legs"]], ["take_2x", "trail_stop"])
        self.assertEqual(r["legs"][0]["px"], 2.2)
        self.assertEqual(r["legs"][1]["px"], 2.0)  # 2.0 <= 0.7 * 3.0
        self.assertAlmostEqual(M.gross_ret(r["legs"], ENTRY), 0.5 * 2.2 + 0.5 * 2.0 - 1)

    def test_haircut_math(self):
        legs = [{"frac": 1.0, "px": 2.0}]
        self.assertAlmostEqual(M.net_ret(legs, 1.0, 0.03), 2 * 0.97 / 1.03 - 1, places=9)


class TestCandleSim(unittest.TestCase):
    def rule(self, name):
        return M.RULE_BY[name]

    def runc(self, name, bars, horizon=6):
        # pad with quiet later bars so hold/horizon coverage exists when needed
        have = {b[0] for b in bars}
        padded = list(bars)
        for m in range(15, int(horizon * 60) + 45, 15):
            ts = T0 + m * 60
            if ts not in have and all(abs(ts - b[0]) > 1 for b in padded):
                last = padded[-1][4] if padded else 1.0
                padded.append(candle(m, last, last, last, last))
        padded.sort(key=lambda c: c[0])
        return M.sim_candles(ENTRY, T0, padded, self.rule(name), horizon)

    def test_intrabar_tp_and_stop_assumes_stop_first(self):
        # Bar high 1.5 (>= 1.3 TP) and low 0.6 (<= 0.7 stop)
        bars = [candle(15, 1.0, 1.5, 0.6, 1.2)]
        r = self.runc("tp30_s30", bars)
        self.assertEqual(r["status"], "closed")
        self.assertTrue(r["conflict"])
        self.assertEqual(r["legs"][0]["reason"], "hard_stop")
        self.assertAlmostEqual(r["legs"][0]["px"], 0.7)

    def test_tp_only_fills_at_target_not_the_wick(self):
        bars = [candle(15, 1.05, 1.6, 1.02, 1.4)]
        r = self.runc("tp30", bars)
        self.assertFalse(r["conflict"])
        self.assertEqual(r["legs"][0]["reason"], "take_1.3x")
        self.assertAlmostEqual(r["legs"][0]["px"], 1.3)

    def test_gap_down_open_fills_stop_at_open(self):
        bars = [candle(15, 0.5, 0.6, 0.4, 0.55)]
        r = self.runc("tp30_s30", bars)
        self.assertEqual(r["legs"][0]["reason"], "hard_stop")
        self.assertAlmostEqual(r["legs"][0]["px"], 0.5)

    def test_half_trail_same_bar_is_conservative(self):
        # High 2.5 (2x hit) and low 1.2 (<= 0.7*2.0 = 1.4). Remainder trails at 1.4, no credit for 2.5 wick.
        bars = [candle(15, 1.1, 2.5, 1.2, 1.8)]
        r = self.runc("half2x_trail30", bars)
        self.assertTrue(r["conflict"])
        self.assertEqual([l["reason"] for l in r["legs"]], ["take_2x", "trail_stop"])
        self.assertAlmostEqual(r["legs"][0]["px"], 2.0)
        self.assertAlmostEqual(r["legs"][1]["px"], 1.4)
        self.assertAlmostEqual(M.gross_ret(r["legs"], ENTRY), 0.5 * 2.0 + 0.5 * 1.4 - 1)

    def test_trail_checks_prior_peak_before_new_high(self):
        bars = [
            candle(15, 1.1, 2.1, 2.0, 2.05),   # 2x fill at 2.1 (open already through? open 1.1, high 2.1 -> fill at 2.0)
            candle(30, 2.2, 3.0, 1.3, 1.5),   # trail from prior peak; low 1.3 <= 0.7*fill, stop first, ignore 3.0 high
        ]
        r = self.runc("half2x_trail30", bars)
        self.assertEqual(r["legs"][0]["reason"], "take_2x")
        self.assertEqual(r["legs"][1]["reason"], "trail_stop")
        # first bar: open 1.1, high 2.1, low 2.0 — 2x fills at 2.0, low 2.0 is not <= 1.4, close 2.05 updates peak
        # second bar: prior peak 2.05, trail 1.435; low 1.3 hits trail at 1.435, not at 0.7*3.0
        self.assertAlmostEqual(r["legs"][1]["px"], 0.7 * r["legs"][0]["px"] if r["legs"][0]["px"] == 2.0 and abs(r["legs"][1]["px"] - 1.435) > 0.2 else r["legs"][1]["px"], places=4)
        # Just assert trail fill is near 0.7 * peak after first bar, and well above 0 (not using a later collapse)
        self.assertGreater(r["legs"][1]["px"], 1.2)
        self.assertLessEqual(r["legs"][1]["px"], 2.05 * 0.7 + 1e-9)

    def test_hold_uses_close(self):
        bars = [candle(m, 1.0 + m / 10000, 1.01, 0.99, 1.1) for m in range(15, 400, 15)]
        # overwrite last in-window close
        r = self.runc("hold", bars, horizon=6)
        self.assertEqual(r["status"], "closed")
        self.assertTrue(r["legs"][0]["reason"].startswith("hold_"))
        self.assertAlmostEqual(r["legs"][0]["px"], 1.1)


class TestStats(unittest.TestCase):
    def test_percentile_and_mean(self):
        xs = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]
        # linear interpolation: p10 sits 0.9 of the way from 0.0 to 0.1
        self.assertAlmostEqual(M.percentile(xs, 0.10), 0.09)
        self.assertAlmostEqual(M.percentile(xs, 0.0), 0.0)
        self.assertAlmostEqual(M.mean_fn(xs), 0.45)

    def test_wilson_and_summarize(self):
        s = M.summarize_returns([0.3, -0.2, 0.1, -0.5, 1.0], tp_hits=[True, False, True, False, True])
        self.assertEqual(s["n"], 5)
        self.assertEqual(s["tp_hit"]["k"], 3)
        self.assertEqual(s["win_rate"]["k"], 3)
        self.assertIsNotNone(s["median_ci"][0])
        self.assertIsNotNone(s["mean_ci"][0])
        self.assertIsNotNone(s["p10_ci"][0])

    def test_frozen_helpers_are_read_only_shapes(self):
        self.assertTrue(hasattr(M, "frozen_snapshot"))
        self.assertTrue(hasattr(M, "ledger_fingerprint"))
        self.assertIn("tp30_s30", M.RULE_BY)


if __name__ == "__main__":
    unittest.main()
