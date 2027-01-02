"""Regression tests for the Dec 20 2026 Kepler #2 review fixes to cvr_db_health.py (KEP-353 v2).
All paths point at a temporary directory; the live ledger and databases are never touched."""
import io, json, os, sqlite3, sys, tempfile, time, unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cvr_db_health as h
import caller_vs_random as cvr


def _mk_cvr(root, now):
    (root / "cvr").mkdir()
    for name in ("samples.db", "outcomes.jsonl.idx.db"):
        c = sqlite3.connect(root / "cvr" / name); c.execute("CREATE TABLE t(x)"); c.commit(); c.close()
    c = sqlite3.connect(root / "cvr" / "samples.db"); c.execute("CREATE TABLE samples(ts)"); c.commit(); c.close()
    stamp = datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M:%S")
    (root / "cvr" / "run.log").write_text(f"{stamp} PT tick {{}}\n")


def _mk_state(root, now, last_run=True):
    (root / "state").mkdir(exist_ok=True)
    c = sqlite3.connect(root / "state" / "state.db")
    c.execute("CREATE TABLE snapshots(ts REAL, stage TEXT, missed INTEGER)")
    c.execute("INSERT INTO snapshots VALUES(?, 'S60', 0)", (now - 60,))
    c.execute("CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT)")
    if last_run:
        c.execute("INSERT INTO meta VALUES('prepump_outcome_poll_last_run', ?)", (str(now - 120),))
    c.execute("CREATE TABLE watch(mint TEXT PRIMARY KEY, source TEXT, added_ts REAL)")
    c.execute("CREATE TABLE prices(mint TEXT, ts REAL, PRIMARY KEY(mint, ts))")
    c.execute("INSERT INTO watch VALUES('M1', 'prepump_watch', ?)", (now - 3600,))
    c.execute("INSERT INTO prices VALUES('M1', ?)", (now - 60,))
    c.commit(); c.close()


class HealthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.now = time.time()
        _mk_cvr(self.root, self.now)
        _mk_state(self.root, self.now)
        self.saved = (h.CVR, h.STATE, cvr.DRAFTS, cvr.REDFLAGS_ROOT)
        h.CVR = self.root / "cvr"; h.STATE = self.root / "state" / "state.db"
        self.drafts = self.root / "drafts"; self.drafts.mkdir()
        cvr.DRAFTS = self.drafts; cvr.REDFLAGS_ROOT = self.root / "no_redflags"
        xs = self.drafts / "2026-12-20" / "r1" / "x_scan"; xs.mkdir(parents=True)
        (xs / "posts.json").write_text("[]")
        (h.CVR / "events.jsonl").write_text(json.dumps({"id": "call|M1", "written_at": datetime.fromtimestamp(self.now - 600, timezone.utc).isoformat()}) + "\n")
        self.argv = sys.argv; sys.argv = ["cvr_db_health.py"]

    def tearDown(self):
        h.CVR, h.STATE, cvr.DRAFTS, cvr.REDFLAGS_ROOT = self.saved
        sys.argv = self.argv
        self.tmp.cleanup()

    def run_main(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = h.main()
        return rc, buf.getvalue()

    def test_healthy_baseline_ok(self):
        rc, out = self.run_main()
        self.assertEqual(rc, 0, out)
        self.assertIn("cvr-db-health: OK", out)

    def test_call_ingest_exception_is_problem(self):
        orig = h.check_call_ingest
        def check_call_ingest(now): raise RuntimeError("boom-call")
        boom = check_call_ingest
        h.check_call_ingest = boom
        try:
            rc, out = self.run_main()
        finally:
            h.check_call_ingest = orig
        self.assertEqual(rc, 1)
        self.assertIn("check_call_ingest failed: RuntimeError: boom-call", out)

    def test_prepump_sampling_exception_is_problem(self):
        orig = h.check_prepump_sampling
        def check_prepump_sampling(now): raise sqlite3.OperationalError("database is locked")
        boom = check_prepump_sampling
        h.check_prepump_sampling = boom
        try:
            rc, out = self.run_main()
        finally:
            h.check_prepump_sampling = orig
        self.assertEqual(rc, 1)
        self.assertIn("check_prepump_sampling failed: OperationalError: database is locked", out)

    def test_missing_state_db_fails(self):
        h.STATE = self.root / "missing" / "state.db"
        rc, out = self.run_main()
        self.assertEqual(rc, 1, out)
        self.assertIn("cvr-db-health: ATTENTION", out)
        self.assertIn("s60_check failed", out)
        self.assertIn("check_prepump_sampling failed", out)

    def test_missing_last_run_message(self):
        c = sqlite3.connect(h.STATE); c.execute("DELETE FROM meta"); c.commit(); c.close()
        rc, out = self.run_main()
        self.assertEqual(rc, 1)
        self.assertIn("last run is not recorded", out)
        self.assertNotIn("for None min", out)

    def test_empty_events_no_epoch_number_when_nothing_missing(self):
        (h.CVR / "events.jsonl").write_text("")
        rc, out = self.run_main()
        self.assertEqual(rc, 0, out)
        self.assertNotIn("4993", out)

    def test_empty_events_with_missing_call_reports_no_readable_event(self):
        (h.CVR / "events.jsonl").write_text("")
        rc_ = self.root / "repeat.json"; rc_.write_text(json.dumps({"callerA": 1}))
        saved = cvr.REPEAT_CALLERS; cvr.REPEAT_CALLERS = rc_
        try:
            t = datetime.fromtimestamp(self.now - 20 * 3600, timezone.utc).isoformat()
            (self.drafts / "2026-12-20" / "r1" / "x_scan" / "posts.json").write_text(json.dumps([
                {"username": "callerA", "created_at_utc": t, "url": "u", "kind": "original", "mints": ["Q" * 40 + "pump"]}]))
            rc, out = self.run_main()
        finally:
            cvr.REPEAT_CALLERS = saved
        self.assertEqual(rc, 1, out)
        self.assertIn("events.jsonl has no readable call event", out)

    def test_quiet_stretch_no_false_alarm(self):
        # newest X-scan file is 20 h newer than the last call event, but every listed caller mint is already ingested
        old = datetime.fromtimestamp(self.now - 30 * 3600, timezone.utc).isoformat()
        (h.CVR / "events.jsonl").write_text(json.dumps({"id": "call|M1", "written_at": old}) + "\n")
        rc, out = self.run_main()
        self.assertEqual(rc, 0, out)
        self.assertIn('"uningested_repeat_caller_mints": 0', out)

    def test_real_stall_still_flagged(self):
        old = datetime.fromtimestamp(self.now - 30 * 3600, timezone.utc).isoformat()
        (h.CVR / "events.jsonl").write_text(json.dumps({"id": "call|M1", "written_at": old}) + "\n")
        rc_ = self.root / "repeat.json"; rc_.write_text(json.dumps({"callerA": 1}))
        saved = cvr.REPEAT_CALLERS; cvr.REPEAT_CALLERS = rc_
        try:
            t = datetime.fromtimestamp(self.now - 20 * 3600, timezone.utc).isoformat()
            (self.drafts / "2026-12-20" / "r1" / "x_scan" / "posts.json").write_text(json.dumps([
                {"username": "callerA", "created_at_utc": t, "url": "u", "kind": "original", "mints": ["Q" * 40 + "pump"]}]))
            rc, out = self.run_main()
        finally:
            cvr.REPEAT_CALLERS = saved
        self.assertEqual(rc, 1, out)
        self.assertIn("call ingest stalled", out)
        self.assertIn("1 listed repeat-caller mint(s)", out)

    def test_written_at_whitespace_regex(self):
        (h.CVR / "events.jsonl").write_text('{"id": "call|M1", "written_at":"%s"}\n' % datetime.fromtimestamp(self.now - 600, timezone.utc).isoformat())
        self.assertIsNotNone(h._tail_written_at(h.CVR / "events.jsonl"))


if __name__ == "__main__":
    unittest.main()
