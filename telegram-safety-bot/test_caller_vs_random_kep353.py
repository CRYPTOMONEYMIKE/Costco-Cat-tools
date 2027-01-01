"""Regression tests for the Dec 20 2026 caller_vs_random call-source fix (reads /workspace/redflags layouts too)."""
import json, os, sys, tempfile, time, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import caller_vs_random as c


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.drafts = root / "research_drafts"; self.rf = root / "redflags"
        (self.drafts / "2026-12-11" / "202000-0700" / "x_scan").mkdir(parents=True)
        (self.rf / "candidates_2026-12-13_am" / "xrun" / "x_scan").mkdir(parents=True)
        (self.rf / "candidates_2026-12-20_eve").mkdir(parents=True)
        (self.rf / "candidates_2026-12-18_pm").mkdir(parents=True)
        rc = root / "repeat.json"; rc.write_text(json.dumps({"callerA": 1}))
        self.old = c.set_paths(drafts=self.drafts, repeat_callers=rc)
        self.old_rf = c.REDFLAGS_ROOT; c.REDFLAGS_ROOT = self.rf
        post = lambda u, t, m: {"username": u, "created_at_utc": t, "url": "u", "kind": "post", "mints": [m]}
        (self.drafts / "2026-12-11" / "202000-0700" / "x_scan" / "posts.json").write_text(json.dumps([post("callerA", "2026-12-12T03:00:00Z", "A" * 40 + "pump")]))
        (self.rf / "candidates_2026-12-13_am" / "xrun" / "x_scan" / "posts.json").write_text(json.dumps([post("callerA", "2026-12-13T15:00:00Z", "B" * 40 + "pump"), post("other", "2026-12-13T15:00:00Z", "Z" * 40)]))
        (self.rf / "candidates_2026-12-20_eve" / "x_posts_raw.json").write_text(json.dumps([
            {"username": "callerA", "created_at": "2026-12-20T23:00:00.000Z", "url": "u", "text": "call " + "C" * 40 + "pump"}]))
        (self.rf / "candidates_2026-12-18_pm" / "x_posts_window.json").write_text(json.dumps([
            {"id": "1", "t": "2026-12-18T21:20:37.000Z", "u": "callerA", "txt": "CA: " + "D" * 40 + "pump", "mints": ["D" * 40 + "pump"]}]))

    def tearDown(self):
        c.set_paths(**self.old); c.REDFLAGS_ROOT = self.old_rf; self.tmp.cleanup()

    def test_reads_all_layouts(self):
        ev, n = c.collect_call_events()
        self.assertEqual(sorted(m[0] for m in ev), ["A", "B", "C", "D"])
        self.assertEqual(len(c.call_source_files()), 4)

    def test_run_dir_argument_still_scoped(self):
        ev, n = c.collect_call_events([self.drafts / "2026-12-11" / "202000-0700"])
        self.assertEqual([m[0] for m in ev], ["A"])


if __name__ == "__main__":
    unittest.main()
