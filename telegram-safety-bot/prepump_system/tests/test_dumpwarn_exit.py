"""Offline tests for dumpwarn-exit-v1 (paper only). No network, no live ledgers."""
import os, sys, json, hashlib, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ["PREPUMP_ROOT"] = tempfile.mkdtemp(prefix="prepump_dumpwarn_")
import dumpwarn_exit as D
import exit_v1 as EV
import retired_variants as RV

T0 = 1_800_000_000.0
M = 60.0

def O(m, price, liq=20000.0, pair="PAIRAAAA"):
    return {"ts": T0 + m * M, "price": price, "liq": liq, "pair": pair}

def W(minutes, change_pct=-80.0, mint="MINT"):
    return {"signal": "topholder_dump_rpc", "mint": mint, "t_warn_unix": T0 + minutes * M,
            "facts": {"change_pct": change_pct, "role": "top1"}}

CFG = D.vcfg()

class TestConfigFrozen(unittest.TestCase):
    def test_rule_and_hash(self):
        cfg = D.vcfg()
        self.assertEqual(cfg["version"], "dumpwarn-exit-v1")
        self.assertTrue(cfg["paper_only"])
        self.assertEqual(cfg["rule"]["name"], "dumpwarn_t6h")
        self.assertEqual(cfg["rule"]["signal"], "topholder_dump_rpc")
        self.assertEqual(cfg["rule"]["hours"], 6)
        self.assertEqual(cfg["rule"]["tolerance_min"], 20)
        self.assertEqual(cfg["haircut_each_way"], 0.03)
        self.assertEqual(cfg["stake_per_trade"], 100)
        self.assertEqual(cfg["dead_liq_usd"], 1000)
        ok, hh = D.frozen_check()
        self.assertTrue(ok)
        self.assertEqual(hh, D.cfg_hash())
        self.assertEqual(hh, hashlib.sha256(D.CFG_PATH.read_bytes()).hexdigest())

    def test_sample_label(self):
        reg = D.registered_ts()
        self.assertEqual(D.sample_label(reg + 1), "forward")
        self.assertEqual(D.sample_label(reg), "replay")
        self.assertEqual(D.sample_label(reg - 10), "replay")

class TestWarningIndex(unittest.TestCase):
    def test_first_after_entry_only(self):
        rows = [W(-10), W(15), W(40)]
        idx = D.dump_warnings_index(rows=rows)
        w = D.first_dump_warning("MINT", T0, idx)
        self.assertIsNotNone(w)
        self.assertEqual(w["t_warn_unix"], T0 + 15 * M)
        self.assertIsNone(D.first_dump_warning("OTHER", T0, idx))
        self.assertIsNone(D.first_dump_warning("MINT", T0 + 50 * M, idx))

    def test_ignores_other_signals(self):
        rows = [{"signal": "topholder_dump_rc", "mint": "MINT", "t_warn_unix": T0 + 5 * M},
                {"signal": "dev_sell_rpc", "mint": "MINT", "t_warn_unix": T0 + 6 * M}]
        idx = D.dump_warnings_index(rows=rows)
        self.assertIsNone(D.first_dump_warning("MINT", T0, idx))

class TestSim(unittest.TestCase):
    def sim(self, hist, warning=None, as_of=None, entry=1.0):
        return D.sim_dumpwarn(entry, T0, hist, 6, as_of if as_of is not None else T0 + 8 * 3600, CFG, warning=warning)

    def test_exits_at_first_poll_after_warning(self):
        w = W(20)
        r = self.sim([O(10, 1.2), O(25, 0.80), O(40, 0.10)], warning=w)
        self.assertEqual(r["outcome"], "dump_warning_exit")
        self.assertEqual(r["status"], "closed")
        self.assertEqual(r["legs"][0]["px"], 0.80)
        self.assertEqual(r["time_to_outcome_min"], 25.0)
        self.assertAlmostEqual(r["gross_ret"], -0.20, places=5)
        self.assertAlmostEqual(r["net_ret"], 0.80 * 0.97 / 1.03 - 1, places=5)

    def test_time_exit_at_6h_when_no_warning(self):
        r = self.sim([O(30, 1.1), O(360, 0.70), O(400, 0.20)], warning=None)
        self.assertEqual(r["outcome"], "time_exit_6h")
        self.assertEqual(r["legs"][0]["px"], 0.70)
        self.assertEqual(r["time_to_outcome_min"], 360.0)
        self.assertAlmostEqual(r["net_ret"], 0.70 * 0.97 / 1.03 - 1, places=5)

    def test_dead_before_warning_closes_at_zero(self):
        w = W(40)
        r = self.sim([O(5, 1.1), {"ts": T0 + 10 * M, "price": None, "liq": 0.0, "pair": "GONE"}, O(45, 0.5)], warning=w)
        self.assertEqual(r["outcome"], "dead")
        self.assertEqual(r["legs"][0]["px"], 0.0)
        self.assertAlmostEqual(r["gross_ret"], -1.0, places=5)
        self.assertAlmostEqual(r["net_ret"], -1.0, places=5)

    def test_dead_liq_at_warning_poll_is_zero(self):
        w = W(30)
        r = self.sim([O(30, 1.5, liq=50.0)], warning=w)
        self.assertEqual(r["outcome"], "dead")
        self.assertEqual(r["legs"][0]["px"], 0.0)

    def test_same_poll_dead_beats_warning(self):
        w = W(30)
        r = self.sim([O(30, 0.4, liq=10.0)], warning=w)
        self.assertEqual(r["outcome"], "dead")

    def test_waits_if_neither_due(self):
        self.assertIsNone(self.sim([O(10, 1.05)], warning=None, as_of=T0 + 20 * M))
        self.assertIsNone(self.sim([O(10, 1.05)], warning=W(60), as_of=T0 + 20 * M))

    def test_6h_fallback_still_used_if_warning_is_after_6h(self):
        # warning at 7h should not be used; 6h time exit comes first
        w = W(420)
        r = self.sim([O(360, 0.55), O(420, 0.10)], warning=w)
        self.assertEqual(r["outcome"], "time_exit_6h")
        self.assertEqual(r["legs"][0]["px"], 0.55)

class TestRetiredSidecar(unittest.TestCase):
    def test_plus30_and_half2x_retired_after_cut(self):
        cfg = json.loads((HERE.parent / "retired_variants.json").read_text())
        cut = RV.retired_at_ts(cfg)
        self.assertTrue(RV.is_retired("exit-v1", cut + 1, cfg))
        self.assertTrue(RV.is_retired("tp30_s30", cut + 1, cfg))
        self.assertTrue(RV.is_retired("half2x_t30m", cut + 1, cfg))
        self.assertTrue(RV.is_retired("R1_half2x_trail30", cut + 1, cfg))
        self.assertFalse(RV.is_retired("exit-v1", cut, cfg))
        self.assertFalse(RV.is_retired("exit-v1", cut - 10, cfg))
        self.assertFalse(RV.is_retired("t30m", cut + 1, cfg))
        self.assertFalse(RV.is_retired("dumpwarn_t6h", cut + 1, cfg))
        self.assertFalse(RV.is_retired("T30m_time_exit", cut + 1, cfg))
        # Isolated test roots (no sidecar) must not silently retire synthetic entries
        self.assertFalse(RV.is_retired("exit-v1", cut + 1))



class TestHorizonCap(unittest.TestCase):
    """A 6h time-exit must not be reported as a 1h result."""

    def test_1h_does_not_copy_6h_time_exit(self):
        hist = [O(30, 1.1), O(360, 0.70), O(400, 0.20)]
        r1 = D.sim_dumpwarn(1.0, T0, hist, 1, T0 + 8 * 3600, CFG, warning=None)
        r6 = D.sim_dumpwarn(1.0, T0, hist, 6, T0 + 8 * 3600, CFG, warning=None)
        self.assertIsNone(r1)
        self.assertIsNotNone(r6)
        self.assertEqual(r6["outcome"], "time_exit_6h")

    def test_1h_still_exits_on_early_warning(self):
        hist = [O(10, 1.2), O(25, 0.80), O(360, 0.10)]
        r1 = D.sim_dumpwarn(1.0, T0, hist, 1, T0 + 8 * 3600, CFG, warning=W(20))
        self.assertEqual(r1["outcome"], "dump_warning_exit")
        self.assertEqual(r1["time_to_outcome_min"], 25.0)

    def test_1h_ignores_warning_after_1h(self):
        hist = [O(30, 1.1), O(180, 0.80), O(360, 0.70)]
        r1 = D.sim_dumpwarn(1.0, T0, hist, 1, T0 + 8 * 3600, CFG, warning=W(150))
        r6 = D.sim_dumpwarn(1.0, T0, hist, 6, T0 + 8 * 3600, CFG, warning=W(150))
        self.assertIsNone(r1)
        self.assertEqual(r6["outcome"], "dump_warning_exit")
        self.assertEqual(r6["time_to_outcome_min"], 180.0)

    def test_md_section_reports_only_6h(self):
        text = D.md_section()
        self.assertIn("Dump-warning exit", text)
        self.assertIn("max hold is 6 hours", text)
        # Must not present a 1h checkpoint row (that previously copied the 6h close).
        self.assertNotIn("\n| 1h |", text.replace("\r",""))
        self.assertNotIn("| 1h |", text)


if __name__ == "__main__":
    unittest.main()
