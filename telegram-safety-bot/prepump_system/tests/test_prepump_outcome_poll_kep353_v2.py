"""Regression tests for prepump_outcome_poll.due_mints (Dec 20 2026, Kepler #2 review low note). Temp DB only."""
import sqlite3, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import common
import prepump_outcome_poll as P


class DueMintsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "data").mkdir()
        common.set_root(root)
        c = common.db()
        c.execute("DROP TABLE IF EXISTS watch"); c.execute("DROP TABLE IF EXISTS prices")
        c.execute("CREATE TABLE watch(mint TEXT PRIMARY KEY, source TEXT, added_ts REAL)")
        c.execute("CREATE TABLE prices(mint TEXT, ts REAL, PRIMARY KEY(mint, ts))")
        self.t = 1_800_000_000.0
        rows = [  # mint, source, added ago h, last sample ago min (None = never)
            ("FRESH", "prepump_watch", 2, 3),
            ("OLD", "prepump_watch", 5, 50),
            ("NEVER", "research_universe", 1, None),
            ("MID", "research_universe", 3, 20),
            ("TOOOOLD", "prepump_watch", 30, None),
            ("OTHER", "late_party", 1, None),
        ]
        for m, s, ah, lm in rows:
            c.execute("INSERT INTO watch VALUES(?,?,?)", (m, s, self.t - ah * 3600))
            if lm is not None:
                c.execute("INSERT INTO prices VALUES(?,?)", (m, self.t - lm * 60))

    def tearDown(self):
        common.close_db()
        self.tmp.cleanup()

    def test_stalest_first_and_filters(self):
        self.assertEqual(P.due_mints(self.t), ["NEVER", "OLD", "MID"])

    def test_single_query(self):
        calls = []
        real = common.db()
        class Wrap:
            def execute(self, sql, *a):
                calls.append(sql); return real.execute(sql, *a)
        orig = P.db
        P.db = lambda: Wrap()
        try:
            P.due_mints(self.t)
        finally:
            P.db = orig
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
