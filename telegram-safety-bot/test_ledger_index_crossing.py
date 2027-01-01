"""Regression tests for the Dec 22 2026 draws-index fix (8 MiB memory->sqlite switch).
Reproduces: a process loads a ledger in memory below the size bar, the file then grows past the bar,
and the switch to the sqlite index must not lose the earlier ids."""
import json, os, sqlite3, tempfile, unittest
from pathlib import Path
import caller_vs_random as C

PAD = "x" * 400

class Crossing(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="TEST_cvr_idx_")
        self.old = C.set_paths(root=self.tmp.name)
        self.bar = C.LEDGER_IDX_MIN_BYTES
        C.LEDGER_IDX_MIN_BYTES = 20_000

    def tearDown(self):
        for lg in C.L.values():
            lg.close()
        C.LEDGER_IDX_MIN_BYTES = self.bar
        C.set_paths(root=self.old["root"])
        self.tmp.cleanup()

    def fill(self, lg, prefix, n, start=0):
        for i in range(start, start + n):
            lg.append(f"{prefix}|{i}", {"pad": PAD})

    def idx_ids(self, lg):
        con = sqlite3.connect(str(lg.idx_path))
        try:
            return set(r[0] for r in con.execute("SELECT id FROM ids")), dict(con.execute("SELECT k, v FROM kvs"))
        finally:
            con.close()

    def test_same_process_crossing_keeps_old_ids(self):
        lg = C.L["draws"]
        self.fill(lg, "draw", 30)
        self.assertFalse(lg._disk)
        self.assertLess(lg.path.stat().st_size, C.LEDGER_IDX_MIN_BYTES)
        self.fill(lg, "draw", 40, start=30)          # crosses the bar inside this process
        self.assertTrue(lg._disk)
        for i in range(70):
            self.assertTrue(lg.has(f"draw|{i}"), i)
        ids, kv = self.idx_ids(lg)
        self.assertEqual(len(ids), 70)
        self.assertEqual(kv.get("complete_from_start"), "1")
        self.assertIsNone(lg.append("draw|0", {"pad": PAD}))   # duplicate refused
        self.assertEqual(sum(1 for _ in lg.iter_rows()), 70)

    def test_other_writer_grows_file_past_bar(self):
        lg = C.L["draws"]
        self.fill(lg, "draw", 30)
        other = C.Ledger("draws")                  # second process-like instance
        self.fill(other, "draw", 40, start=30)
        other.close()
        for i in range(70):
            self.assertTrue(lg.has(f"draw|{i}"), i)
        self.assertIsNone(lg.append("draw|5", {}))

    def test_legacy_partial_index_is_rebuilt(self):
        lg = C.L["draws"]
        self.fill(lg, "draw", 80)
        lg.close()
        # simulate the old buggy index: only the tail ids, off at end, no complete_from_start marker
        rows = list(lg.iter_rows())
        con = sqlite3.connect(str(lg.idx_path))
        con.execute("DELETE FROM ids"); con.execute("DELETE FROM kvs")
        con.executemany("INSERT INTO ids(id, written_at) VALUES(?,?)", [(r["id"], r["written_at"]) for r in rows[-5:]])
        con.execute("INSERT INTO kvs VALUES('off', ?)", (str(lg.path.stat().st_size),))
        con.execute("INSERT INTO kvs VALUES('last', ?)", (rows[-1]["hash"],))
        con.commit(); con.close()
        fresh = C.Ledger("draws")
        self.assertTrue(fresh.has("draw|0"))
        self.assertIsNone(fresh.append("draw|3", {}))
        ids, kv = self.idx_ids(fresh)
        self.assertEqual(len(ids), 80)
        self.assertEqual(kv.get("complete_from_start"), "1")
        self.assertTrue(fresh.index_status()["ok"])
        fresh.close()

    def test_restart_reuses_complete_index(self):
        lg = C.L["draws"]
        self.fill(lg, "draw", 80)
        lg.close()
        fresh = C.Ledger("draws")
        fresh.has("draw|1")
        self.assertTrue(fresh._disk)
        self.assertEqual(fresh._off, fresh.path.stat().st_size)
        fresh.append("draw|80", {"pad": PAD})
        ids, kv = self.idx_ids(fresh)
        self.assertEqual(len(ids), 81)
        self.assertEqual(kv.get("complete_from_start"), "1")
        fresh.close()

    def test_append_inside_lock_does_not_deadlock(self):
        lg = C.L["draws"]
        with lg.locked():
            lg.append("draw|x", {"pad": PAD})
            self.assertTrue(lg.has("draw|x"))

if __name__ == "__main__":
    unittest.main()
