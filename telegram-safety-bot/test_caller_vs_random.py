"""Offline tests for caller_vs_random (cvr-v1). Fake fetchers only; no network, no posting."""
import json, sqlite3, tempfile, unittest
from datetime import datetime
from pathlib import Path
import caller_vs_random as C

H0 = datetime.fromisoformat(C.REGISTERED_AT).timestamp()   # first drawn hour

def mk_pools(path, n_bond=400, n_amm=12):
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE pools(pool TEXT PRIMARY KEY, mint TEXT, name TEXT, dex TEXT, quote TEXT, created_ts REAL, discovered_ts REAL, status TEXT, hot INTEGER, d0 TEXT)")
    for i in range(n_bond):
        con.execute("INSERT INTO pools VALUES(?,?,?,?,?,?,?,?,?,?)", (f"PB{i}", f"MintB{i:03d}", "", "pump-fun", "", H0 + i * 8, H0 + i * 8 + 60, "new", 0, json.dumps({"price": 1e-6, "fdv": 2000, "liq": None})))
    for i in range(n_amm):
        con.execute("INSERT INTO pools VALUES(?,?,?,?,?,?,?,?,?,?)", (f"PA{i}", f"MintA{i:03d}", "", "pumpswap", "", H0 + i * 200, H0 + i * 200 + 60, "new", 0, json.dumps({"price": 1e-5, "fdv": 50000, "liq": 20000})))
    # a mint first seen BEFORE the hour must not enter that hour's universe
    con.execute("INSERT INTO pools VALUES(?,?,?,?,?,?,?,?,?,?)", ("POLD", "MintOLD", "", "pump-fun", "", H0 - 7200, H0 - 7200, "new", 0, "{}"))
    con.execute("INSERT INTO pools VALUES(?,?,?,?,?,?,?,?,?,?)", ("POLD2", "MintOLD", "", "pumpswap", "", H0 + 100, H0 + 100, "new", 0, "{}"))
    con.commit(); con.close()

class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="TEST_cvr_"); r = Path(self.tmp.name)
        mk_pools(r / "state.db")
        (r / "rc.json").write_text(json.dumps({"CallerOne": [], "CallerTwo": []}))
        d = r / "drafts" / "2026-11-15" / "230000-0700-r2300" / "x_scan"; d.mkdir(parents=True)
        posts = [{"username": "CallerOne", "created_at_utc": "2026-11-16T05:40:00.000Z", "mints": ["MintA001"], "kind": "original", "url": "u1"},
                 {"username": "callertwo", "created_at_utc": "2026-11-16T05:20:00.000Z", "mints": ["MintA001"], "kind": "quote", "url": "u2"},
                 {"username": "Stranger", "created_at_utc": "2026-11-16T05:00:00.000Z", "mints": ["MintA002"], "kind": "original", "url": "u3"},
                 {"username": "CallerOne", "created_at_utc": "2026-11-16T05:00:00.000Z", "mints": [C.CCAT], "kind": "original", "url": "u4"}]
        (d / "posts.json").write_text(json.dumps(posts))
        self.old = C.set_paths(root=r / "cvr", pools_db=r / "state.db", repeat_callers=r / "rc.json", drafts=r / "drafts")
    def tearDown(self):
        C.set_paths(**self.old); self.tmp.cleanup()

def fake_dx(mints):
    return {m: {"pair": "P" + m, "dex": "pumpswap", "price": 1e-5, "fdv": 50000, "liq": 20000, "vol_h24": 1, "created_ts": H0} for m in mints if m.startswith("MintA")}

class Draws(Base):
    def test_census_all_panel_stratified_idempotent(self):
        rows = C.draw_closed_hours(H0 + 3600 + 400)
        self.assertEqual(len(rows), 1)
        d = rows[0]["data"]
        self.assertEqual(d["universe_n"], 412)                  # MintOLD excluded
        self.assertEqual(d["strata_n"], {"amm": 12, "bonding": 400})
        self.assertEqual(d["panel_n"], 12 + 75)                  # all AMM (<=50), 75 of 400 bonding (Dec 28 2026 disk cap)
        self.assertAlmostEqual(d["panel_inclusion_prob"]["bonding"], 0.1875)
        self.assertEqual(C.draw_closed_hours(H0 + 3600 + 400), [])  # locked once
        con = C.db()
        self.assertEqual(con.execute("SELECT COUNT(*) FROM track WHERE arm='census'").fetchone()[0], 412)
        self.assertTrue(C.L["draws"].verify())
    def test_same_seed_same_panel(self):
        a = C.draw_closed_hours(H0 + 3600 + 400)[0]["data"]["panel_mints"]
        C.set_paths(root=Path(self.tmp.name) / "cvr2")
        b = C.draw_closed_hours(H0 + 3600 + 400)[0]["data"]["panel_mints"]
        self.assertEqual(a, b)
    def test_open_hour_not_drawn(self):
        self.assertEqual(C.draw_closed_hours(H0 + 3000), [])

class Sampling(Base):
    def test_schedule_and_outcomes_from_samples(self):
        C.draw_closed_hours(H0 + 3600 + 400)
        t = H0 + 2 * 3600
        s = C.sample_due(t, fetch=fake_dx)
        self.assertGreater(s["sampled"], 0)
        n = C.outcomes_due(t + 2000)
        rows = [r["data"] for r in C.L["outcomes"].rows()]
        amm = [r for r in rows if r["mint"].startswith("MintA") and r["horizon_h"] == 1 and r["state"] != "unavailable"]
        bond = [r for r in rows if r["mint"].startswith("MintB") and r["horizon_h"] == 1 and r["state"] != "unavailable"]
        self.assertTrue(all(abs(r["gross_return"]) < 1e-9 for r in amm if r["arm"] == "census"))
        self.assertTrue(all(r["dead"] and r["gross_return"] == -1.0 for r in bond))   # dropped by DexScreener
        self.assertTrue(C.L["outcomes"].verify())
    def test_next_due_grid(self):
        t0 = 1000.0
        self.assertEqual(C._next_due("census", t0, t0 + 3600 + 5, None, t0 + 168 * 3600), t0 + 6 * 3600)
        self.assertEqual(C._next_due("panel", t0, t0 + 1900, t0 + 86400, t0 + 168 * 3600), t0 + 3600)
        self.assertEqual(C._next_due("panel", t0, t0 + 86400 + 10, t0 + 86400, t0 + 168 * 3600), t0 + 30 * 3600)
        self.assertIsNone(C._next_due("census", t0, t0 + 168 * 3600, None, t0 + 168 * 3600))

class Calls(Base):
    def test_earliest_listed_post_only_and_match(self):
        ev, n = C.collect_call_events()
        self.assertEqual(set(ev), {"MintA001"})                   # stranger + CCAT excluded
        self.assertEqual(ev["MintA001"]["post_url"], "u2")         # earliest listed post, case-insensitive
        rows = C.ingest_calls(now_ts=H0 + 4 * 3600, fetch=fake_dx)
        self.assertEqual(len(rows), 1)
        m = C.L["matched"].rows()[0]["data"]
        self.assertEqual(m["state"], "matched"); self.assertEqual(len(m["controls"]), 3)
        self.assertNotIn("MintA001", m["controls"])
        self.assertTrue(all(c.startswith("MintA") for c in m["controls"]))   # same FDV/liquidity band
        self.assertEqual(C.ingest_calls(now_ts=H0 + 5 * 3600, fetch=fake_dx), [])  # append once
    def test_candle_outcome(self):
        C.ingest_calls(now_ts=H0 + 4 * 3600, fetch=fake_dx)
        con = C.db(); t0 = C.L["events"].rows()[0]["data"]["t0"]
        base = int(t0 // 900 * 900)
        for k in range(-2, 10):
            p = 1.0 + 0.1 * max(k, 0)
            con.execute("INSERT INTO candles VALUES(?,?,?,?,?,?,?,?)", ("MintA001", "P", base + k * 900, p, p * 1.5, p * 0.5, p, 10))
        con.execute("INSERT INTO samples VALUES(?,?,?,?,?,?,?,?,?,?)", ("MintA001", t0 + 3600, 1, 1, 20000, 1, "P", "x", 1, "dexscreener_horizon"))
        con.commit()
        o = C.compute_outcome(con, "called", "MintA001", t0, 1)
        self.assertEqual(o["state"], "observed")
        self.assertGreater(o["max_gain"], 0.4); self.assertLess(o["max_drawdown"], -0.4)
        self.assertGreater(o["gross_return"], 0)

class Report(Base):
    def test_report_runs_empty(self):
        r = C.report(); self.assertEqual(r["events"], 0)

# ---- Nov 17 2026 ledger lock fix (Mike approved 5:47 PM Pacific): no forks / duplicates from concurrent writers
import hashlib, os, subprocess, sys, textwrap

WORKER = textwrap.dedent("""
    import sys, time
    sys.path.insert(0, sys.argv[1])
    import caller_vs_random as C
    from pathlib import Path
    C.set_paths(root=Path(sys.argv[2]))
    tag, n = sys.argv[3], int(sys.argv[4])
    stale = C.L["matched"]; stale.has("warm-up")          # load the index once, then keep using it (old bug path)
    for i in range(n):
        C.L["events"].append(f"ev|{tag}|{i}", {"i": i, "tag": tag})
        # both processes race to match the SAME calls with DIFFERENT controls
        stale.append(f"matched|Call{i:03d}", {"call_mint": f"Call{i:03d}", "controls": [f"{tag}{i}a", f"{tag}{i}b"], "state": "matched"})
""")

def _row(rid, data, prev, written_at):
    b = {"id": rid, "version": C.VERSION, "written_at": written_at, "data": data, "prev_hash": prev}
    b["hash"] = hashlib.sha256(json.dumps(b, sort_keys=True, default=str).encode()).hexdigest()
    return b

class LedgerLock(Base):
    def test_two_processes_no_fork_no_duplicate(self):
        root = Path(self.tmp.name) / "cvr"; root.mkdir(parents=True, exist_ok=True)
        here = str(Path(C.__file__).resolve().parent)
        ps = [subprocess.Popen([sys.executable, "-c", WORKER, here, str(root), tag, "120"]) for tag in ("X", "Y")]
        for p in ps:
            self.assertEqual(p.wait(timeout=120), 0)
        C.set_paths(root=root)
        ev = C.L["events"].rows(); mt = C.L["matched"].rows()
        self.assertEqual(len(ev), 240)
        self.assertEqual(len(mt), 120)                                     # one row per call, never two
        self.assertEqual(len({r["id"] for r in mt}), 120)
        for led in ("events", "matched"):
            d = C.L[led].verify_detail()
            self.assertTrue(d["ok_strict"], d)
            self.assertTrue(C.L[led].verify())
        self.assertEqual(C.first_matches()["duplicate_rows"], [])

    def test_stale_instance_sees_other_writer(self):
        a, b = C.Ledger("matched"), C.Ledger("matched")
        self.assertFalse(a.has("matched|M1"))                              # a's index is now "loaded"
        b.append("matched|M1", {"call_mint": "M1", "controls": ["c1"], "state": "partial"})
        self.assertTrue(a.has("matched|M1"))                               # re-reads rows appended elsewhere
        self.assertIsNone(a.append("matched|M1", {"call_mint": "M1", "controls": ["c2"], "state": "partial"}))
        self.assertIsNone(a.append("matched|M1b", {"call_mint": "M1", "controls": ["c3"]}))   # same call, other id: refused
        self.assertIsNotNone(a.append("matched|M2", {"call_mint": "M2", "controls": [], "state": "no_match"}))
        self.assertTrue(C.L["matched"].verify_detail()["ok_strict"])

    def test_historic_vs_new_forks_and_first_match_report(self):
        root = Path(self.tmp.name) / "cvr"; root.mkdir(parents=True, exist_ok=True)
        old = "2026-11-17T10:00:00-07:00"; z = "0" * 64
        r1 = _row("matched|A", {"call_mint": "A", "call_t0": "t", "controls": ["a1", "a2"], "state": "partial"}, z, old)
        r2 = _row("matched|B", {"call_mint": "B", "call_t0": "t", "controls": ["b1"], "state": "partial"}, r1["hash"], old)
        r3 = _row("matched|A", {"call_mint": "A", "call_t0": "t", "controls": ["a9"], "state": "partial"}, r1["hash"], old)  # historic fork + dup
        (root / "matched.jsonl").write_text("".join(json.dumps(r) + "\n" for r in (r1, r2, r3)))
        C.set_paths(root=root)
        d = C.L["matched"].verify_detail()
        self.assertEqual(d["n_historic_forks"], 1); self.assertEqual(d["n_new_forks"], 0)
        self.assertEqual(d["historic_duplicate_ids"], 1); self.assertTrue(d["ok"]); self.assertFalse(d["ok_strict"])
        fm = C.first_matches()
        self.assertEqual((fm["calls"], fm["controls_counted"]), (2, 3))
        self.assertEqual(fm["excluded_extra_controls"], [{"line": 3, "call_mint": "A", "extra_controls": ["a9"]}])
        # appends after the fix chain onto the true tail (r3), not a stale parent
        C.L["matched"].append("matched|C", {"call_mint": "C", "controls": [], "state": "no_match"})
        self.assertEqual(C.L["matched"].rows()[-1]["prev_hash"], r3["hash"])
        # a NEW fork (written after the fix timestamp) fails verify
        late = "2099-01-01T00:00:00-07:00"
        r5 = _row("matched|D", {"call_mint": "D", "controls": []}, r1["hash"], late)
        with open(root / "matched.jsonl", "a") as f:
            f.write(json.dumps(r5) + "\n")
        d = C.L["matched"].verify_detail()
        self.assertEqual(d["n_new_forks"], 1); self.assertFalse(d["ok"]); self.assertFalse(C.L["matched"].verify())

    def test_report_counts_first_match_controls_only(self):
        root = Path(self.tmp.name) / "cvr"
        C.set_paths(root=root)
        C.L["matched"].append("matched|A", {"call_mint": "A", "call_t0": "T0", "controls": ["a1"], "state": "partial"})
        # simulate a pre-fix duplicate row (bypassing the lock refusal, as the old code did)
        rows = C.L["matched"].rows()
        r = _row("matched|A", {"call_mint": "A", "call_t0": "T0", "controls": ["zz"], "state": "partial"}, rows[-1]["hash"], "2026-11-17T09:00:00-07:00")
        with open(root / "matched.jsonl", "a") as f:
            f.write(json.dumps(r) + "\n")
        for m in ("a1", "zz"):
            C.L["outcomes"].append(f"outcome|matched|{m}|T0|1h", {"arm": "matched", "mint": m, "t0": "T0", "horizon_h": 1,
                                                                  "state": "observed", "gross_return": 0.0, "max_gain": 0.0, "dead": False})
        rep = C.report()
        self.assertEqual(rep["arms"]["matched_1h"]["n"], 1)                # zz (duplicate control) excluded
        self.assertEqual(rep["matched_first_only"]["excluded_matched_outcome_rows"], 1)
        self.assertEqual(rep["matched_first_only"]["controls_counted"], 1)
        self.assertEqual(len(C.L["matched"].rows()), 2)                    # raw rows kept

    def test_losing_matcher_does_not_track_controls(self):
        C.ingest_calls(now_ts=H0 + 4 * 3600, fetch=fake_dx)
        con = C.db(); n0 = con.execute("SELECT COUNT(*) FROM track WHERE arm='matched'").fetchone()[0]
        ev = C.L["events"].rows()[0]["data"]
        stale = C.Ledger("matched"); stale._reset()                          # pretend another process never saw it
        C.L["matched"] = stale
        self.assertIsNone(C.match_call(ev, now_ts=H0 + 5 * 3600, fetch=fake_dx))
        self.assertEqual(con.execute("SELECT COUNT(*) FROM track WHERE arm='matched'").fetchone()[0], n0)
        self.assertEqual(len(C.L["matched"].rows()), 1)


class LockRetryAndRematch(Base):
    """Nov 18 2026 8:58 PM Pacific: retry locked SQLite; rematch leftover events."""

    def test_sqlite_retry_succeeds_after_locks(self):
        n = {"i": 0}
        def fn():
            n["i"] += 1
            if n["i"] < 3:
                raise sqlite3.OperationalError("database is locked")
            return "ok"
        sleeps = []
        self.assertEqual(C.sqlite_retry(fn, sleep=sleeps.append), "ok")
        self.assertEqual(n["i"], 3)
        self.assertEqual(len(sleeps), 2)

    def test_sqlite_retry_reraises_other_errors(self):
        def fn():
            raise sqlite3.OperationalError("no such table: missing")
        with self.assertRaises(sqlite3.OperationalError) as ctx:
            C.sqlite_retry(fn, sleep=lambda s: None)
        self.assertIn("no such table", str(ctx.exception))
        self.assertFalse(C.is_lock_error(ValueError("locked")))
        self.assertTrue(C.is_lock_error(sqlite3.OperationalError("database is locked")))

    def test_ingest_rematch_leftovers_without_new_event_rows(self):
        # Simulate the 2:16 PM crash: events appended, matching not finished.
        rows = C.ingest_calls(now_ts=H0 + 4 * 3600, fetch=fake_dx, do_match=False)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(C.L["matched"].rows()), 0)
        self.assertTrue(C.L["events"].verify())
        # Retry (0 new events) fills the missing match row; no rewrite.
        rows2 = C.ingest_calls(now_ts=H0 + 5 * 3600, fetch=fake_dx, do_match=True, sleep=lambda s: None)
        self.assertEqual(rows2, [])
        self.assertEqual(len(C.L["events"].rows()), 1)
        self.assertEqual(len(C.L["matched"].rows()), 1)
        self.assertEqual(C.L["matched"].rows()[0]["data"]["state"], "matched")
        self.assertTrue(C.L["events"].verify())
        self.assertTrue(C.L["matched"].verify())
        self.assertEqual(C.L["events"].verify_detail()["n_new_forks"], 0)
        self.assertEqual(C.L["matched"].verify_detail()["n_new_forks"], 0)
        # Third call is a no-op
        self.assertEqual(C.ingest_calls(now_ts=H0 + 6 * 3600, fetch=fake_dx, sleep=lambda s: None), [])
        self.assertEqual(len(C.L["matched"].rows()), 1)

    def test_sqlite_retry_wraps_locked_ingest_append(self):
        real_db = C.db
        n = {"i": 0}
        def flaky():
            n["i"] += 1
            if n["i"] == 1:
                raise sqlite3.OperationalError("database is locked")
            return real_db()
        C.db = flaky
        try:
            rows = C.ingest_calls(now_ts=H0 + 4 * 3600, fetch=fake_dx, sleep=lambda s: None)
        finally:
            C.db = real_db
        self.assertEqual(len(rows), 1)
        self.assertGreaterEqual(n["i"], 2)
        self.assertTrue(C.L["events"].verify())
        self.assertEqual(C.L["events"].verify_detail()["n_new_forks"], 0)





class TickCaps(Base):
    """Time limit / batch cap / incremental scoring so a tick finishes quickly."""

    def test_ledger_iter_rows_and_count(self):
        C.L["events"].append("ev|1", {"a": 1})
        C.L["events"].append("ev|2", {"a": 2})
        self.assertEqual(C.L["events"].row_count(), 2)
        self.assertEqual(len(list(C.L["events"].iter_rows())), 2)
        self.assertEqual(len(C.L["events"].rows()), 2)
        self.assertEqual(C.L["events"].rows()[0]["id"], "ev|1")

    def test_outcomes_due_respects_limit_then_catches_up(self):
        C.draw_closed_hours(H0 + 3600 + 400)
        t = H0 + 2 * 3600 + 2000
        C.sample_due(H0 + 2 * 3600, fetch=fake_dx)
        n1 = C.outcomes_due(t, limit=5, time_budget_s=30)
        self.assertEqual(n1, 5)
        self.assertEqual(C.L["outcomes"].row_count(), 5)
        n2 = C.outcomes_due(t, limit=5, time_budget_s=30)
        self.assertEqual(n2, 5)
        self.assertEqual(C.L["outcomes"].row_count(), 10)

    def test_outcomes_due_time_budget_stops_early(self):
        C.draw_closed_hours(H0 + 3600 + 400)
        C.sample_due(H0 + 2 * 3600, fetch=fake_dx)
        n = C.outcomes_due(H0 + 2 * 3600 + 2000, limit=1000, time_budget_s=0)
        self.assertEqual(n, 0)
        self.assertEqual(C.L["outcomes"].row_count(), 0)

    def test_disk_index_has_and_meta_without_loading_ids(self):
        old = C.LEDGER_IDX_MIN_BYTES
        C.LEDGER_IDX_MIN_BYTES = 0
        try:
            C.L["events"].close()
            C.L["events"] = C.Ledger("events")
            C.L["events"].append("ev|disk|1", {"state": "ok", "call_mint": "M1"})
            C.L["events"].append("ev|disk|2", {"state": "unavailable"})
            C.L["events"].close()
            C.L["events"] = C.Ledger("events")
            self.assertTrue(C.L["events"].has("ev|disk|1"))
            self.assertFalse(C.L["events"].has("ev|missing"))
            self.assertEqual(C.L["events"].meta("ev|disk|1")[1], "ok")
            self.assertEqual(C.L["events"].meta("ev|disk|2")[1], "unavailable")
            self.assertTrue(C.L["events"].has_call("M1"))
            self.assertEqual(C.L["events"].row_count(), 2)
            self.assertTrue(C.L["events"].verify())
            self.assertTrue(C.L["events"]._disk)
            self.assertFalse(C.L["events"]._ids)  # ids live in sqlite, not RAM
        finally:
            C.LEDGER_IDX_MIN_BYTES = old
            C.L["events"].close()
            C.L["events"] = C.Ledger("events")

if __name__ == "__main__":
    unittest.main()
