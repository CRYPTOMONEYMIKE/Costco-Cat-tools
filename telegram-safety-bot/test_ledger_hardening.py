"""Regression tests for the Dec 22 2026 Kepler #2 hardening pass on caller_vs_random.py.
Covers: reads held inside the ledger lock during another process's index rebuild, index_status()
(streaming, lock, complete_from_start), early-return adoption clearing in-memory sets,
flock failure closing the lock fd, per-thread lock depth, and bad saved offsets."""
import fcntl, json, multiprocessing, os, sqlite3, tempfile, threading, time, unittest
from pathlib import Path
import caller_vs_random as C

PAD = "x" * 400


def _reader(root, bar, q, refreshed=None, go=None):
    C.set_paths(root=root)
    C.LEDGER_IDX_MIN_BYTES = bar
    lg = C.Ledger("draws")
    if refreshed is not None:
        # pause right after the first refresh returns, i.e. in the gap between refresh and the read
        orig = lg._refresh
        state = {"done": False}
        def paused():
            r = orig()
            if not state["done"]:
                state["done"] = True
                refreshed.set()
                go.wait(30)
            return r
        lg._refresh = paused
        lg._load = paused
    try:
        q.put({"has": lg.has("draw|79"), "has_call": lg.has_call("cm79"), "meta": lg.meta("draw|79"),
               "count": lg.row_count(), "status_ok": lg.index_status()["ok"]})
    except Exception as e:
        q.put({"error": repr(e)})
    lg.close()


def _rebuild_holder(root, bar, ready, release):
    """Child process: force a rebuild of draws index, pause in the middle (index emptied), then finish."""
    C.set_paths(root=root)
    C.LEDGER_IDX_MIN_BYTES = bar
    lg = C.Ledger("draws")
    orig = lg._ingest
    state = {"n": 0}
    def slow(r, to_disk, batch):
        orig(r, to_disk, batch)
        state["n"] += 1
        if state["n"] == 1:
            lg._flush_idx(batch)          # commit the emptied state marker path; index has ~1 row
            ready.set()
            release.wait(30)
    lg._ingest = slow
    # make the index look incomplete so _prepare_disk rebuilds it from byte 0
    con = sqlite3.connect(str(lg.idx_path))
    con.execute("DELETE FROM kvs WHERE k='complete_from_start'"); con.commit(); con.close()
    lg._refresh()
    lg.close()


class Hardening(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="TEST_cvr_hard_")
        self.old = C.set_paths(root=self.tmp.name)
        self.bar = C.LEDGER_IDX_MIN_BYTES
        C.LEDGER_IDX_MIN_BYTES = 20_000

    def tearDown(self):
        for lg in C.L.values():
            lg.close()
        C.LEDGER_IDX_MIN_BYTES = self.bar
        C.set_paths(root=self.old["root"])
        self.tmp.cleanup()

    def fill(self, lg, n, prefix="draw"):
        for i in range(n):
            lg.append(f"{prefix}|{i}", {"pad": PAD, "call_mint": f"cm{i}"})

    def big(self):
        lg = C.L["draws"]
        self.fill(lg, 80)
        self.assertTrue(lg._disk)
        lg.close()
        return C.Ledger("draws")

    # ---- item 1: concurrent reads during rebuild
    def test_reads_wait_for_concurrent_rebuild(self):
        lg = self.big()
        lg.has("draw|0")
        ctx = multiprocessing.get_context("spawn")
        ready, release = ctx.Event(), ctx.Event()
        p = ctx.Process(target=_rebuild_holder, args=(self.tmp.name, 20_000, ready, release))
        p.start()
        try:
            self.assertTrue(ready.wait(20), "child never reached mid-rebuild")
            # while the child holds the lock with a partly rebuilt index, confirm the index IS partial
            con = sqlite3.connect(f"file:{lg.idx_path}?mode=ro", uri=True)
            partial = con.execute("SELECT COUNT(*) FROM ids").fetchone()[0]
            con.close()
            self.assertLess(partial, 80)
            q = ctx.Queue()
            rd = ctx.Process(target=_reader, args=(self.tmp.name, 20_000, q))
            rd.start()
            time.sleep(1.0)
            self.assertTrue(rd.is_alive(), "reader did not wait for the rebuilding process")
            release.set()
            rd.join(30)
            self.assertFalse(rd.is_alive())
            results = q.get(timeout=5)
            self.assertNotIn("error", results, results)
            self.assertTrue(results["has"])
            self.assertTrue(results["has_call"])
            self.assertIsNotNone(results["meta"])
            self.assertEqual(results["count"], 80)
            self.assertTrue(results["status_ok"])
        finally:
            release.set(); p.join(30)

    def test_gap_between_refresh_and_read_is_locked(self):
        lg = self.big()
        lg.has("draw|0")
        ctx = multiprocessing.get_context("spawn")
        refreshed, go = ctx.Event(), ctx.Event()
        ready, release = ctx.Event(), ctx.Event()
        q = ctx.Queue()
        rd = ctx.Process(target=_reader, args=(self.tmp.name, 20_000, q, refreshed, go))
        rd.start()
        p = None
        try:
            self.assertTrue(refreshed.wait(20), "reader never finished its refresh")
            p = ctx.Process(target=_rebuild_holder, args=(self.tmp.name, 20_000, ready, release))
            p.start()
            mid = ready.wait(3)          # old code: rebuilder gets the lock in the gap; new code: reader still holds it
            go.set()
            if not mid:
                release.set()
                self.assertTrue(ready.wait(20))
            time.sleep(0.3)
            release.set()
            rd.join(30); p.join(30)
            results = q.get(timeout=5)
            self.assertNotIn("error", results, results)
            self.assertTrue(results["has"], results)
            self.assertTrue(results["has_call"], results)
            self.assertIsNotNone(results["meta"], results)
            self.assertEqual(results["count"], 80, results)
        finally:
            go.set(); release.set(); rd.join(10)
            if p is not None:
                p.join(10)

    def test_reads_inside_held_lock_do_not_deadlock(self):
        lg = self.big()
        with lg.locked():
            self.assertTrue(lg.has("draw|1"))
            self.assertTrue(lg.has_call("cm1"))
            self.assertIsNotNone(lg.meta("draw|1"))
            self.assertEqual(lg.row_count(), 80)
            self.assertTrue(lg.index_status()["ok"])

    # ---- item 2: index_status
    def test_index_status_requires_complete_marker(self):
        lg = self.big()
        lg.has("draw|0")
        st = lg.index_status()
        self.assertTrue(st["ok"], st)
        self.assertEqual(st["index"]["complete_from_start"], "1")
        con = sqlite3.connect(str(lg.idx_path))
        con.execute("DELETE FROM kvs WHERE k='complete_from_start'"); con.commit(); con.close()
        st = lg.index_status()
        self.assertFalse(st["ok"], st)
        self.assertEqual(st["index"]["missing"], 0)

    def test_index_status_detects_missing_extra_dupes(self):
        lg = self.big()
        con = sqlite3.connect(str(lg.idx_path))
        con.execute("DELETE FROM ids WHERE id='draw|5'")
        con.execute("INSERT INTO ids(id) VALUES('ghost|1')"); con.commit(); con.close()
        st = lg.index_status()
        self.assertEqual(st["index"]["missing"], 1)
        self.assertEqual(st["index"]["extra"], 1)
        self.assertFalse(st["ok"])
        # duplicate row in the file
        with open(lg.path, "a") as f:
            with open(lg.path) as src:
                f.write(src.readline())
        st = lg.index_status()
        self.assertEqual(st["duplicate_rows"], 1)
        self.assertEqual(st["file_rows"], 81)

    def test_index_status_does_not_use_python_sets_of_all_ids(self):
        import inspect
        src = inspect.getsource(C.Ledger._index_status_locked)
        self.assertNotIn("ids = set()", src)
        self.assertNotIn("set(r[0]", src)

    # ---- item 3
    def test_early_return_adoption_clears_memory_sets(self):
        lg = C.L["draws"]
        self.fill(lg, 20)
        self.assertLess(lg.path.stat().st_size, C.LEDGER_IDX_MIN_BYTES)
        self.assertFalse(lg._disk)
        self.assertTrue(lg._ids)
        other = C.Ledger("draws")
        for i in range(30, 80):
            other.append(f"draw|{i}", {"pad": PAD})
        other.close()
        self.assertGreaterEqual(lg.path.stat().st_size, C.LEDGER_IDX_MIN_BYTES)
        lg._refresh()
        self.assertTrue(lg._disk)
        self.assertEqual(lg._off, lg.path.stat().st_size)
        self.assertEqual(len(lg._ids), 0)
        self.assertEqual(len(lg._meta), 0)
        self.assertEqual(len(lg._calls), 0)
        self.assertTrue(lg.has("draw|0"))

    # ---- item 4
    def test_flock_failure_closes_fd(self):
        lg = C.L["draws"]
        opened = []
        real_open = open
        def spy(*a, **k):
            fh = real_open(*a, **k); opened.append(fh); return fh
        real_flock = fcntl.flock
        def boom(fd, op):
            raise OSError("simulated flock failure")
        import builtins
        builtins.open = spy
        fcntl.flock = boom
        try:
            with self.assertRaises(OSError):
                with lg.locked():
                    pass
        finally:
            builtins.open = real_open
            fcntl.flock = real_flock
        self.assertTrue(opened)
        self.assertTrue(all(fh.closed for fh in opened))
        self.assertEqual(lg._lock_depth(), 0)
        with lg.locked():
            pass

    def test_lock_depth_is_per_thread(self):
        lg = C.L["events"]
        lg.append("e|1", {})
        entered = threading.Event(); release = threading.Event(); got = {}
        def holder():
            with lg.locked():
                entered.set(); release.wait(10)
        th = threading.Thread(target=holder); th.start()
        self.assertTrue(entered.wait(5))
        self.assertEqual(lg._lock_depth(), 0, "other thread must not see the holder's depth")
        def other():
            t0 = time.time()
            got["has"] = lg.has("e|1")
            got["waited"] = time.time() - t0
        t2 = threading.Thread(target=other); t2.start()
        time.sleep(0.7)
        self.assertTrue(t2.is_alive(), "second thread skipped the flock")
        release.set(); th.join(5); t2.join(5)
        self.assertTrue(got["has"])

    # ---- item 5
    def test_bad_saved_offset_rebuilds(self):
        for bad in ("garbage", None):
            lg = self.big()
            con = sqlite3.connect(str(lg.idx_path))
            if bad is None:
                con.execute("UPDATE kvs SET v=NULL WHERE k='off'")
            else:
                con.execute("UPDATE kvs SET v=? WHERE k='off'", (bad,))
            con.commit(); con.close()
            fresh = C.Ledger("draws")
            self.assertFalse(fresh._off_start0)
            self.assertTrue(fresh.has("draw|0"), bad)
            self.assertTrue(fresh.index_status()["ok"])
            fresh.close()
        fresh = C.Ledger("events")
        self.assertIs(fresh._off_start0, False)


if __name__ == "__main__":
    unittest.main()
