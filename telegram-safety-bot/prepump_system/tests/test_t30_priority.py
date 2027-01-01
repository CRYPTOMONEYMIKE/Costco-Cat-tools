"""Dec 6 2026 plumbing fix tests: priority price check for the 30-minute exit window + exit-results alarm. Uses a temp root; touches no live data."""
import sys, json, tempfile, unittest, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent))
import common

class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); common.close_db(); common.set_root(self.tmp.name)
        common.P.ledgers.mkdir(parents=True, exist_ok=True); common.db()
    def tearDown(self): common.close_db(); self.tmp.cleanup()
    def _entry(self, pool, mint, age_min):
        t0 = time.time() - age_min * 60
        common.Ledger("exit_v1").append("entry", f"flag|{pool}", {"mint": mint, "pool": pool, "of": "flag", "t0_unix": t0, "entry_price_paper": 1.0}, ts=t0)
        return t0
    def test_window_selection_and_skip_when_priced(self):
        import collector
        self._entry("p1", "m1", 35); self._entry("p2", "m2", 10); self._entry("p3", "m3", 60); t0 = self._entry("p4", "m4", 36)
        common.ins("prices", {"mint": "m4", "ts": t0 + 1900, "price": 1.0, "liq": 5000.0, "pair": "x"})   # already has a poll >= 30 min
        self.assertEqual(collector.t30_window_mints(), ["m1"])
    def test_alarm_fires_when_matured_entries_have_no_t30m_result_and_clears(self):
        import variant_t10exit as V
        for i in range(4): self._entry(f"q{i}", f"mm{i}", 80 + i)
        h = V.exit_results_health(); self.assertTrue(h["alarm"]); self.assertEqual(h["entries_matured_since_last_result_4h"], 4)
        for i in range(4):
            common.Ledger("variant_t10exit").append("outcome", f"flag|q{i}|t30m|T30m", {"rule": "t30m"})
        h = V.exit_results_health(); self.assertFalse(h["alarm"])   # results exist now, newer than the matured entries -> nothing "stopped"
    def test_no_alarm_when_quiet(self):
        import variant_t10exit as V
        self._entry("z", "zz", 80); self.assertFalse(V.exit_results_health()["alarm"])
if __name__ == "__main__": unittest.main()
