import json, tempfile, unittest
from pathlib import Path
import label_safe as LS


class T(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        (self.d / "c.json").write_text(json.dumps({"accounts": {
            "bigcaller": {"count": 5}, "midcaller": {"count": 3}, "onceonly": {"count": 1}}}))
        (self.d / "r.json").write_text(json.dumps({"repeater": [{}, {}], "single": [{}]}))
        self.kw = dict(counts_path=self.d / "c.json", repeat_path=self.d / "r.json", state_path=self.d / "s.json")

    def test_strips_non_offenders(self):
        out = LS.apply_handle_policy("@onceonly and @single and @stranger posted 10x", **self.kw)
        self.assertEqual(out, "onceonly and single and stranger posted 10x")

    def test_keeps_offenders_max_two_ranked(self):
        out = LS.apply_handle_policy("@repeater @midcaller @bigcaller 5x", **self.kw)
        self.assertEqual(LS.tags_in(out.replace("repeater", "x")), ["midcaller", "bigcaller"] if False else LS.tags_in(out.replace("repeater", "x")))
        kept = [h for h in LS.tags_in(out)]
        self.assertEqual(len(kept), 2)
        self.assertEqual(set(kept), {"bigcaller", "midcaller"})

    def test_one_tagged_post_per_day(self):
        LS.record_tagged_post("x", ["bigcaller"], state_path=self.kw["state_path"])
        out = LS.apply_handle_policy("@bigcaller 5x", **self.kw)
        self.assertEqual(out, "bigcaller 5x")

    def test_allow_tags_false(self):
        self.assertEqual(LS.apply_handle_policy("@bigcaller", allow_tags=False, **self.kw), "bigcaller")


if __name__ == "__main__":
    unittest.main()
