"""Offline tests for the t10rf-v1 side-by-side paper variant (Nov 11 2026)."""
import os, sys, json, hashlib, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import variant_t10rf as VT

class T(unittest.TestCase):
    def test_cutoff_frozen(self):
        cfg = VT.vcfg(); self.assertEqual(cfg["rule"]["A_low_top10"]["max_top10_ex_pool_pct"], 18.6); self.assertTrue(cfg["paper_only"])
        fz = json.load(open(VT.FROZEN_PATH)); self.assertEqual(fz["files"]["variant_t10rf_config.json"], VT.cfg_hash())
    def test_decide(self):
        self.assertEqual(VT.decide(18.6, True), (True, True, True))
        self.assertEqual(VT.decide(18.61, True), (False, True, False))
        self.assertEqual(VT.decide(5.0, False), (True, False, False))
        self.assertEqual(VT.decide(None, True), (False, True, False))   # unknown top-10 = not passed
        self.assertEqual(VT.decide(5.0, None), (True, False, False))    # unknown rug filter = not passed
    def test_sample_labels(self):
        reg = VT.registered_ts()
        self.assertEqual(VT.sample_label(reg + 1, "x"), "forward")
        self.assertEqual(VT.sample_label(reg, "not-a-pool"), "replay_pre_registration")
        disc = next(iter(VT.discovery_pools()))
        self.assertEqual(VT.sample_label(reg - 10, disc), "replay_discovery")
        self.assertEqual(VT.sample_label(reg + 10, disc), "forward")

if __name__ == "__main__": unittest.main()
