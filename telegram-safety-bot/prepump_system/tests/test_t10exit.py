"""Offline tests for the t10exit-v1 paper pack (Nov 15 2026). No network, no live ledgers."""
import os, sys, json, hashlib, tempfile, unittest, datetime
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ["PREPUMP_ROOT"] = tempfile.mkdtemp(prefix="prepump_t10exit_")
import variant_t10exit as V
import exit_v1 as EV

T0 = 1_800_000_000.0
M = 60.0

def O(m, price, liq=20000.0, pair="PAIRAAAA"):
    return {"ts": T0 + m * M, "price": price, "liq": liq, "pair": pair}

CFG = V.vcfg()

class TestConfigFrozen(unittest.TestCase):
    def test_cutoff_and_sizing_frozen(self):
        cfg = V.vcfg()
        self.assertEqual(cfg["version"], "t10exit-v1")
        self.assertTrue(cfg["paper_only"])
        self.assertEqual(cfg["filter"]["max_top10_ex_pool_pct"], 18.6)
        self.assertEqual(cfg["default_rule"]["name"], "t30m")
        self.assertEqual(cfg["default_rule"]["hours"], 0.5)
        self.assertIsNone(cfg["default_rule"]["stop"])
        self.assertEqual(cfg["old_default_rule"]["name"], "exit-v1")
        self.assertEqual(cfg["old_default_rule"]["role"], "comparison")
        self.assertEqual(cfg["partial_rule"]["name"], "half2x_t30m")
        self.assertEqual(cfg["partial_rule"]["mult"], 2.0)
        self.assertEqual(cfg["partial_rule"]["sell_frac_at_2x"], 0.5)
        self.assertEqual(cfg["partial_rule"]["stop"], 0.30)
        self.assertEqual(cfg["stake_per_trade"], 100)
        self.assertEqual(cfg["sizing"]["usd_per_trade"], 100)
        self.assertFalse(cfg["sizing"]["compounding"])
        self.assertEqual(cfg["sizing"]["min_trades_positive_ev"], 100)
        self.assertEqual(cfg["launch_pace"]["floor_unique_mints_per_pt_day"], 15000)
        with open(V.FROZEN_PATH) as _f: fz = json.load(_f)
        self.assertEqual(fz["files"]["variant_t10exit_config.json"], V.cfg_hash())
        self.assertTrue(V.frozen_check()[0])

    def test_top10_pass(self):
        self.assertTrue(V.top10_pass(18.6, CFG))
        self.assertTrue(V.top10_pass(0.0, CFG))
        self.assertFalse(V.top10_pass(18.61, CFG))
        self.assertIsNone(V.top10_pass(None, CFG))

    def test_sample_label(self):
        reg = V.registered_ts()
        self.assertEqual(V.sample_label(reg + 1), "forward")
        self.assertEqual(V.sample_label(reg), "replay")
        self.assertEqual(V.sample_label(reg - 10), "replay")

class TestSimT30m(unittest.TestCase):
    def sim(self, hist, as_of=None, entry=1.0):
        return V.sim_t30m(entry, T0, hist, 6, as_of if as_of is not None else T0 + 8 * 3600, CFG)

    def test_exits_at_first_poll_after_30m(self):
        r = self.sim([O(10, 1.4), O(30, 1.10), O(40, 0.2)])
        self.assertEqual(r["outcome"], "time_exit_30m")
        self.assertEqual(r["status"], "closed")
        self.assertEqual(r["legs"][0]["px"], 1.10)
        self.assertEqual(r["time_to_outcome_min"], 30.0)
        self.assertAlmostEqual(r["gross_ret"], 0.10, places=5)
        self.assertAlmostEqual(r["net_ret"], 1.10 * 0.97 / 1.03 - 1, places=5)

    def test_gone_before_30m_is_dead(self):
        r = self.sim([O(5, 1.2), {"ts": T0 + 10 * M, "price": None, "liq": 0.0, "pair": "GONE"}])
        self.assertEqual(r["outcome"], "dead")
        self.assertEqual(r["legs"][0]["px"], 0.0)
        self.assertAlmostEqual(r["gross_ret"], -1.0, places=5)
        self.assertAlmostEqual(r["net_ret"], -1.0, places=5)

    def test_dead_liq_at_30m_is_zero(self):
        r = self.sim([O(30, 1.5, liq=50.0)])
        self.assertEqual(r["outcome"], "dead")
        self.assertEqual(r["legs"][0]["px"], 0.0)

    def test_waits_if_30m_not_due(self):
        self.assertIsNone(self.sim([O(10, 1.05)], as_of=T0 + 20 * M))

    def test_no_data_if_poll_too_late(self):
        # first poll after 30m is 50 minutes late (>15 min tolerance), and as_of is past the window
        self.assertIsNone(self.sim([O(10, 1.05), O(50, 1.20)], as_of=T0 + 60 * M))

    def test_does_not_use_the_old_tp30_or_stop(self):
        # +40% at 10 min then -40% at 30 min: default T30m holds through both and exits at 30 min
        r = self.sim([O(10, 1.4), O(30, 0.60)])
        self.assertEqual(r["outcome"], "time_exit_30m")
        self.assertEqual(r["legs"][0]["px"], 0.60)

class TestSimHalf2xT30m(unittest.TestCase):
    def sim(self, hist, as_of=None, entry=1.0):
        return V.sim_half2x_t30m(entry, T0, hist, 6, as_of if as_of is not None else T0 + 8 * 3600, CFG)

    def test_half_at_2x_remainder_at_30m(self):
        r = self.sim([O(10, 2.1), O(30, 1.2)])
        self.assertEqual(r["outcome"], "hit_2x_then_time_exit_30m")
        self.assertEqual(len(r["legs"]), 2)
        self.assertEqual(r["legs"][0]["frac"], 0.5)
        self.assertEqual(r["legs"][0]["px"], 2.1)
        self.assertEqual(r["legs"][0]["reason"], "hit_2x")
        self.assertEqual(r["legs"][1]["frac"], 0.5)
        self.assertEqual(r["legs"][1]["px"], 1.2)
        self.assertEqual(r["legs"][1]["reason"], "time_exit_30m")
        # gross: 0.5*2.1 + 0.5*1.2 = 1.65, ret = 0.65
        self.assertAlmostEqual(r["gross_ret"], 0.65, places=5)

    def test_stop_before_2x_sells_all(self):
        r = self.sim([O(5, 0.9), O(10, 0.69), O(20, 3.0)])
        self.assertEqual(r["outcome"], "stopped_-30")
        self.assertEqual(len(r["legs"]), 1)
        self.assertEqual(r["legs"][0]["frac"], 1.0)
        self.assertEqual(r["legs"][0]["px"], 0.69)

    def test_2x_then_stop_on_remainder(self):
        r = self.sim([O(5, 2.2), O(12, 0.60)])
        self.assertEqual(r["outcome"], "hit_2x_then_stopped_-30")
        self.assertEqual(r["legs"][0]["frac"], 0.5)
        self.assertEqual(r["legs"][0]["px"], 2.2)
        self.assertEqual(r["legs"][1]["frac"], 0.5)
        self.assertEqual(r["legs"][1]["px"], 0.60)
        self.assertAlmostEqual(r["gross_ret"], 0.5 * 2.2 + 0.5 * 0.60 - 1, places=5)

    def test_2x_and_30m_same_poll(self):
        r = self.sim([O(10, 1.1), O(30, 2.5)])
        self.assertEqual(r["outcome"], "hit_2x_then_time_exit_30m")
        self.assertEqual(r["legs"][0]["px"], 2.5)
        self.assertEqual(r["legs"][1]["px"], 2.5)
        self.assertAlmostEqual(r["gross_ret"], 1.5, places=5)

    def test_no_2x_just_time_exit(self):
        r = self.sim([O(10, 1.1), O(30, 1.05)])
        self.assertEqual(r["outcome"], "time_exit_30m")
        self.assertEqual(len(r["legs"]), 1)
        self.assertEqual(r["legs"][0]["frac"], 1.0)

    def test_2x_on_sub_1k_liq_is_dead_not_a_fill(self):
        # dead_liq and min_liq_for_2x are both $1,000, so a 2x print on a $200 pool is valued at 0, not taken
        r = self.sim([O(10, 2.5, liq=200.0), O(30, 1.1)])
        self.assertEqual(r["outcome"], "dead")
        self.assertEqual(r["legs"][0]["px"], 0.0)

    def test_gone_after_2x_zeroes_remainder(self):
        r = self.sim([O(8, 2.0), {"ts": T0 + 15 * M, "price": None, "liq": 0.0, "pair": "GONE"}])
        self.assertEqual(r["outcome"], "hit_2x_then_dead")
        self.assertEqual(r["legs"][1]["px"], 0.0)
        self.assertAlmostEqual(r["gross_ret"], 0.5 * 2.0 + 0.5 * 0.0 - 1, places=5)

    def test_dead_beats_2x_on_same_poll(self):
        r = self.sim([O(10, 2.5, liq=50.0)])
        self.assertEqual(r["outcome"], "dead")
        self.assertEqual(r["legs"][0]["px"], 0.0)

class TestSizingGate(unittest.TestCase):
    def test_below_100_stays_fixed(self):
        ok, txt = V.sizing_gate({"n": 62, "ev": 0.04}, CFG)
        self.assertFalse(ok)
        self.assertIn("Sizing stays fixed", txt)
        self.assertIn("100", txt)
        self.assertIn("n=62", txt)

    def test_100_but_negative_stays_fixed(self):
        ok, txt = V.sizing_gate({"n": 120, "ev": -0.10}, CFG)
        self.assertFalse(ok)
        self.assertIn("not yet positive", txt)
        self.assertIn("$100", txt)

    def test_100_and_positive_still_does_not_autoresize(self):
        ok, txt = V.sizing_gate({"n": 120, "ev": 0.05}, CFG)
        self.assertTrue(ok)
        self.assertIn("will not auto-size up", txt)
        self.assertIn("still fixed", txt)

class TestLaunchPaceWarning(unittest.TestCase):
    def test_healthy_no_warning(self):
        days = [
            {"date": "2026-11-13", "n": 15600, "complete": True},
            {"date": "2026-11-14", "n": 18000, "complete": True},
            {"date": "2026-11-15", "n": 14000, "complete": False, "hours_elapsed": 16.0, "pace": 21000.0},
        ]
        self.assertEqual(V.launch_pace_warning(days), "")

    def test_today_pace_warns(self):
        days = [
            {"date": "2026-11-14", "n": 20000, "complete": True},
            {"date": "2026-11-15", "n": 5000, "complete": False, "hours_elapsed": 22.0, "pace": 5454.5},
        ]
        # Pin as_of to the fixture's in-progress day so this does not flake after midnight PT.
        as_of = datetime.datetime(2026, 11, 15, 22, 0, tzinfo=V.TZ).timestamp()
        w = V.launch_pace_warning(days, as_of=as_of)
        self.assertTrue(w.startswith("**WARNING: collector launch capture is below the 15,000/day pace.**"))
        self.assertIn("5,000 unique mints", w)
        self.assertTrue("5,454/day" in w or "5,455/day" in w, w)

    def test_completed_day_below_floor_warns(self):
        days = [
            {"date": "2026-11-13", "n": 15621, "complete": True},
            {"date": "2026-11-14", "n": 9848, "complete": True},
            {"date": "2026-11-15", "n": 20000, "complete": False, "hours_elapsed": 22.0, "pace": 21818.0},
        ]
        w = V.launch_pace_warning(days)
        self.assertIn("WARNING", w)
        self.assertIn("2026-11-14 (9,848)", w)
        self.assertNotIn("still in progress", w)

    def test_today_not_projected_before_one_hour(self):
        days = [
            {"date": "2026-11-14", "n": 20000, "complete": True},
            {"date": "2026-11-15", "n": 100, "complete": False, "hours_elapsed": 0.4, "pace": None},
        ]
        self.assertEqual(V.launch_pace_warning(days), "")

class TestPackDoesNotTouchFrozenFiles(unittest.TestCase):
    def test_exit_v1_and_t10rf_hashes_untouched(self):
        root = HERE.parent
        fz = json.loads((root / "frozen_hashes.json").read_text())
        for f, h in fz["files"].items():
            self.assertEqual(hashlib.sha256((root / f).read_bytes()).hexdigest(), h, f)
        t10 = json.loads((root / "frozen_hashes_t10rf.json").read_text())
        self.assertEqual(hashlib.sha256((root / "variant_t10rf_config.json").read_bytes()).hexdigest(),
                         t10["files"]["variant_t10rf_config.json"])

if __name__ == "__main__":
    unittest.main()
