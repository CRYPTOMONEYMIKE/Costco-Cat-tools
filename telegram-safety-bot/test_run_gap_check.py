import datetime as dt, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_gap_check as g


class T(unittest.TestCase):
    def test_gaps(self):
        with tempfile.TemporaryDirectory() as td:
            drafts = os.path.join(td, "research_drafts"); os.makedirs(os.path.join(drafts, "2026-11-15", "142700-0700-r1427"))
            os.makedirs(os.path.join(drafts, "2026-11-15", "084800-0700-interim"))
            os.makedirs(os.path.join(td, "research_work", "r20261114_2015"))
            starts = g.run_starts(drafts)
            self.assertEqual(len(starts), 2)  # interim dir ignored
            now = dt.datetime(2026, 11, 15, 17, 50, tzinfo=g.PT)
            miss = [m.strftime("%b %-d %-I %p") for m in g.gaps(now, 24, starts)]
            self.assertEqual(miss, ["Nov 15 2 AM", "Nov 15 8 AM"])

    def test_freeze_parse(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("[sand-supervisor] cgroup interactive: cpu=0.0% of 1 core over 51305s stalled=0.0%\n"
                    "[sand-supervisor] cgroup interactive: cpu=1.0% of 1 core over 60s stalled=0.0%\n")
        self.assertEqual(g.long_freezes(f.name), [51305])
        os.remove(f.name)


if __name__ == "__main__":
    unittest.main()
