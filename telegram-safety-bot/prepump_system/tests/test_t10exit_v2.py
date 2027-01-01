"""Offline tests for t10exit-v2 (parallel half30/s15/t30m variant, top-10 lane) and deadpool.py. No network, no live ledgers."""
import os, sys, json, tempfile, unittest, re
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ["PREPUMP_ROOT"] = tempfile.mkdtemp(prefix="prepump_t10exit_v2_")
import variant_t10exit_v2 as V
import deadpool as DP

T0 = 1_800_000_000.0
M = 60.0
CFG = V.vcfg()

def O(m, price, liq=20000.0, pair="PAIRAAAA"):
    return {"ts": T0 + m * M, "price": price, "liq": liq, "pair": pair}

class TestConfig(unittest.TestCase):
    def test_frozen_and_paper_only(self):
        self.assertEqual(CFG["version"], "t10exit-v2"); self.assertTrue(CFG["paper_only"])
        r = CFG["rule"]
        self.assertEqual((r["tp_mult"], r["sell_frac_at_tp"], r["stop"], r["hours"]), (1.30, 0.5, 0.15, 0.5))
        self.assertEqual(CFG["filter"]["max_top10_ex_pool_pct"], 18.6)
        self.assertTrue(V.frozen_check()[0])
    def test_top10_pass(self):
        self.assertTrue(V.top10_pass(18.6, CFG)); self.assertFalse(V.top10_pass(18.61, CFG)); self.assertIsNone(V.top10_pass(None, CFG))
    def test_no_trading_or_messaging_code(self):
        src = (HERE.parent / "variant_t10exit_v2.py").read_text() + (HERE.parent / "deadpool.py").read_text()
        for bad in ("import requests", "telegram", "sendMessage", "wallet.connect", "buffer", "urllib", "socket"):
            self.assertNotIn(bad, src.replace("PAPER-ONLY", ""), bad)

class TestSim(unittest.TestCase):
    def sim(self, hist, as_of=None, entry=1.0):
        return V.sim_half30_s15_t30m(entry, T0, hist, as_of if as_of is not None else T0 + 8 * 3600, CFG)
    def test_plain_time_exit(self):
        r = self.sim([O(10, 1.05), O(30, 1.10)]); self.assertEqual(r["outcome"], "time_exit_30m"); self.assertEqual(len(r["legs"]), 1)
    def test_half_at_30_then_time(self):
        r = self.sim([O(10, 1.31), O(20, 1.2), O(31, 1.1)])
        self.assertEqual(r["outcome"], "hit_30_then_time_exit_30m"); self.assertEqual([l["frac"] for l in r["legs"]], [0.5, 0.5])
        self.assertAlmostEqual(r["gross_ret"], 0.5 * 1.31 + 0.5 * 1.1 - 1, places=4)
    def test_stop_15(self):
        r = self.sim([O(5, 1.0), O(10, 0.84)]); self.assertEqual(r["outcome"], "stopped_-15"); self.assertAlmostEqual(r["gross_ret"], -0.16, places=4)
    def test_hit_then_stop(self):
        r = self.sim([O(5, 1.4), O(10, 0.8)]); self.assertEqual(r["outcome"], "hit_30_then_stopped_-15")
        self.assertAlmostEqual(r["gross_ret"], 0.5 * 1.4 + 0.5 * 0.8 - 1, places=4)
    def test_dead_and_gone(self):
        self.assertEqual(self.sim([O(10, 1.1), O(20, 0.5, liq=50.0)])["outcome"], "dead")
        self.assertEqual(self.sim([O(10, 1.4), O(20, None, pair="GONE")])["outcome"], "hit_30_then_dead")
    def test_tp_needs_liquidity(self):
        r = self.sim([O(10, 1.5, liq=2000.0), O(31, 1.5, liq=2000.0)]); self.assertEqual(r["outcome"], "hit_30_then_time_exit_30m")
        r = self.sim([O(10, 1.5, liq=500.0)]); self.assertEqual(r["outcome"], "dead")   # low-liquidity print is never a TP fill
    def test_not_decidable_yet(self):
        self.assertIsNone(self.sim([O(10, 1.05)], as_of=T0 + 20 * M))
    def test_costs_applied(self):
        r = self.sim([O(30, 1.0)]); self.assertAlmostEqual(r["net_ret"], 0.97 / 1.03 - 1, places=4)

class TestDeadPool(unittest.TestCase):
    def pts(self, *a): return [dict(ts=T0 + m * M, price=p, liq=l, pair="P") for m, p, l in a]
    def test_zero_liq_entry_is_not_winner_or_dead(self):
        t = DP.tag_path(1.0, 0.004, self.pts((10, 80.0, 0.0), (20, 0.5, 0.0)), t0=T0)
        self.assertEqual(t["tag"], "glitch_zero_liq"); self.assertIsNone(t["win_valid"]); self.assertFalse(t["dead"]); self.assertTrue(t["win_raw"])
    def test_glitch_peak_50x_on_zero_liq_print(self):
        t = DP.tag_path(1.0, 20000.0, self.pts((10, 60.0, 0.01), (20, 1.1, 18000.0)), t0=T0)
        self.assertTrue(t["glitch_peak"]); self.assertEqual(t["tag"], "dead_real")   # liquidity collapsed in-window: primary tag is dead_real, flag stays
        self.assertFalse(t["win_valid"]); self.assertTrue(t["win_raw"]); self.assertAlmostEqual(t["peak_x_valid"], 1.1)
        t2 = DP.tag_path(1.0, 20000.0, self.pts((10, 1.0, 20000.0), (900, 60.0, 0.01)), t0=T0, dead_until=T0 + 45 * M)
        self.assertEqual(t2["tag"], "glitch_peak"); self.assertFalse(t2["dead"]); self.assertFalse(t2["win_valid"])
    def test_real_winner_with_liquidity(self):
        t = DP.tag_path(1.0, 20000.0, self.pts((10, 2.5, 15000.0)), t0=T0)
        self.assertEqual(t["tag"], "live"); self.assertTrue(t["win_valid"])
    def test_dead_real_after_liquid_entry(self):
        t = DP.tag_path(1.0, 20000.0, self.pts((10, 1.0, 20000.0), (20, 0.1, 10.0)), t0=T0)
        self.assertEqual(t["tag"], "dead_real"); self.assertTrue(t["dead"])
    def test_gone_counts_only_inside_window(self):
        pts = self.pts((10, 1.0, 20000.0)) + [dict(ts=T0 + 600 * M, price=None, liq=0.0, pair="GONE")]
        self.assertEqual(DP.tag_path(1.0, 20000.0, pts, t0=T0, dead_until=T0 + 45 * M)["tag"], "live")
        self.assertEqual(DP.tag_path(1.0, 20000.0, pts, t0=T0)["tag"], "dead_real")
    def test_unknown_entry_liq(self):
        t = DP.tag_path(1.0, None, self.pts((10, 3.0, 9000.0)), t0=T0); self.assertEqual(t["tag"], "unknown_liq"); self.assertIsNone(t["win_valid"])

class TestLaneReport(unittest.TestCase):
    def row(self, ref, of, top10, ret, tag="live"):
        return {"ref": ref, "of": of, "A_low_top10": top10, "net_ret": ret, "gross_ret": ret, "pool_tag": tag, "pool_glitch_peak": tag == "glitch_peak", "entry_price_paper": 1.0, "legs": []}
    def test_excludes_zero_liq_and_pairs_baseline(self):
        rows = [self.row("a", "flag", True, -0.1), self.row("b", "flag", True, 0.2), self.row("c", "flag", False, -0.5),
                self.row("z", "flag", True, 50.0, tag="glitch_zero_liq")]
        base = {"a": {"net_ret": -0.2}, "b": {"net_ret": 0.1}, "c": {"net_ret": -0.5}, "z": {"net_ret": 50.0}}
        rep = V.lane_report(rows, base, {}, CFG)
        self.assertEqual(rep["excluded_tags"]["glitch_zero_liq"], 1)
        self.assertEqual(rep["lanes"]["flags_all"]["v2"]["n"], 3)
        self.assertEqual(rep["lanes"]["flags_top10"]["v2"]["n"], 2)
        self.assertAlmostEqual(rep["lanes"]["flags_top10"]["v2"]["ev"], 0.05, places=6)
        self.assertAlmostEqual(rep["lanes"]["flags_top10"]["paired_t30m"]["ev"], -0.05, places=6)
        self.assertEqual(rep["lanes"]["flags_not_top10"]["v2"]["n"], 1)

    def test_scoring_writes_only_own_ledger_and_dryrun_writes_nothing(self):
        import exit_v1 as EV
        before = sorted(p.name for p in V.P.ledgers.glob("*.jsonl"))
        sink = []; V.score_outcomes(sink=sink, budget_s=5)   # temp root: no entries, nothing to score
        self.assertEqual(sink, []); self.assertEqual(before, sorted(p.name for p in V.P.ledgers.glob("*.jsonl")))

if __name__ == "__main__":
    unittest.main()
