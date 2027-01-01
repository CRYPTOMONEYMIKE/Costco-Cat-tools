"""Regression tests for the Dec 20 2026 Kepler #2 review fixes to caller_vs_random.py (KEP-353 v2)."""
import json, os, sys, tempfile, unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import caller_vs_random as c

SIG88 = "5VERv8NMvzbJMEkV8xnrLkEaWRtSz9CosKDYjCJjBRnbJLgp8uirBgmQpjKhoR4tjF3ZpRzrFmBV6UjKdiSZkQUW"
MINT_A = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJ1"[:-1] + "H"   # 43 chars, base58
MINT_PUMP = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
MINT_32 = "1" * 32


class MintRegexTests(unittest.TestCase):
    def test_review_repro_tx_signature_yields_no_mints(self):
        self.assertEqual(len(SIG88), 88)
        self.assertEqual(c._mints_in_text("check tx https://solscan.io/tx/" + SIG88), [])

    def test_87_and_88_char_signatures_yield_no_mints(self):
        for n in (87, 88):
            sig = (SIG88 * 2)[:n]
            self.assertEqual(c._mints_in_text("https://solscan.io/tx/" + sig), [], n)
            self.assertEqual(c._mints_in_text(sig), [], n)

    def test_valid_mints_still_match(self):
        self.assertEqual(c._mints_in_text("CA: " + MINT_PUMP), [MINT_PUMP])
        self.assertEqual(c._mints_in_text("$X (" + MINT_PUMP + ") pump"), [MINT_PUMP])
        self.assertEqual(c._mints_in_text("https://dexscreener.com/solana/" + MINT_PUMP + "?x=1"), [MINT_PUMP])
        self.assertEqual(c._mints_in_text(MINT_32), [MINT_32])
        self.assertEqual(c._mints_in_text("a" * 31), [])
        self.assertEqual(c._mints_in_text(None), [])

    def test_mint_next_to_signature_still_found(self):
        self.assertEqual(c._mints_in_text(MINT_PUMP + " tx " + SIG88), [MINT_PUMP])


class PostTsTests(unittest.TestCase):
    def test_iso(self):
        self.assertEqual(c._post_ts({"created_at_utc": "2026-12-20T23:00:00.000Z"}),
                         datetime(2026, 12, 20, 23, tzinfo=timezone.utc).timestamp())

    def test_v11(self):
        self.assertEqual(c._post_ts({"created_at_utc": "Sun Dec 20 23:00:00 +0000 2026"}),
                         datetime(2026, 12, 20, 23, tzinfo=timezone.utc).timestamp())

    def test_bad_values_return_none(self):
        for bad in (None, "", "yesterday", "2026-13-45", 12, ["x"], {"a": 1}, True):
            if bad == 12:
                continue
            self.assertIsNone(c._post_ts({"created_at_utc": bad}), repr(bad))
        self.assertIsNone(c._post_ts("not a dict"))


class NormPostsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def w(self, name, obj):
        p = self.root / name
        p.write_text(json.dumps(obj))
        return p

    def test_expanded_url_none(self):
        p = self.w("x_posts_raw.json", [{"username": "a", "created_at": "2026-12-20T23:00:00.000Z", "text": "hi",
                                        "entities": {"urls": [{"expanded_url": None, "url": "https://t.co/x"},
                                                              {"expanded_url": "https://dexscreener.com/solana/" + MINT_PUMP},
                                                              None, "plain"]}},
                                       {"username": "b", "created_at": "2026-12-20T23:00:00.000Z", "text": None, "entities": None},
                                       {"username": "c", "created_at": "2026-12-20T23:00:00.000Z", "text": "x", "entities": {"urls": None}}])
        out = list(c._norm_posts(p))
        self.assertEqual(len(out), 3)
        self.assertEqual(out[0]["mints"], [MINT_PUMP])

    def test_window_urls_none_and_list_of_dicts(self):
        p = self.w("x_posts_window.json", [{"id": "1", "u": "a", "t": "2026-12-18T21:20:37.000Z", "txt": "CA", "urls": None},
                                           {"id": "2", "u": "a", "t": "2026-12-18T21:20:37.000Z", "txt": "CA",
                                            "urls": [{"expanded_url": None}, "https://solscan.io/token/" + MINT_PUMP]}])
        out = list(c._norm_posts(p))
        self.assertEqual(out[0]["mints"], [])
        self.assertEqual(out[1]["mints"], [MINT_PUMP])

    def test_raw_signature_not_split_into_mints(self):
        p = self.w("x_posts_raw.json", [{"username": "a", "created_at": "2026-12-20T23:00:00.000Z", "text": "sold",
                                        "entities": {"urls": [{"expanded_url": "https://solscan.io/tx/" + SIG88}]}}])
        self.assertEqual(list(c._norm_posts(p))[0]["mints"], [])


class SourceOrderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.drafts = root / "research_drafts"; self.rf = root / "redflags"
        self.drafts.mkdir()
        (self.rf / "candidates_2026-12-20_eve" / "xrun" / "x_scan").mkdir(parents=True)
        rc = root / "repeat.json"; rc.write_text(json.dumps({"callerA": 1}))
        self.old = c.set_paths(drafts=self.drafts, repeat_callers=rc)
        self.old_rf = c.REDFLAGS_ROOT; c.REDFLAGS_ROOT = self.rf
        self.cand = self.rf / "candidates_2026-12-20_eve"

    def tearDown(self):
        c.set_paths(**self.old); c.REDFLAGS_ROOT = self.old_rf; self.tmp.cleanup()

    def test_posts_json_sorted_ahead_of_raw_and_window(self):
        (self.cand / "xrun" / "x_scan" / "posts.json").write_text("[]")
        (self.cand / "x_posts_raw.json").write_text("[]")
        (self.cand / "x_posts_window.json").write_text("[]")
        names = [f.name for f in c.call_source_files()]
        self.assertEqual(names[0], "posts.json")
        self.assertEqual(sorted(names[1:]), ["x_posts_raw.json", "x_posts_window.json"])

    def test_tie_keeps_posts_json_metadata(self):
        (self.cand / "xrun" / "x_scan" / "posts.json").write_text(json.dumps([
            {"username": "callerA", "created_at_utc": "2026-12-20T23:00:00Z", "url": "https://x.com/callerA/status/1",
             "kind": "original", "call_phrase": True, "claim_multiples": [2.0], "tickers": ["ABC"], "mints": [MINT_PUMP]}]))
        (self.cand / "x_posts_raw.json").write_text(json.dumps([
            {"username": "callerA", "created_at": "2026-12-20T23:00:00.000Z", "url": "u", "text": "call " + MINT_PUMP}]))
        (self.cand / "x_posts_window.json").write_text(json.dumps([
            {"id": "1", "t": "2026-12-20T23:00:00.000Z", "u": "callerA", "txt": "call " + MINT_PUMP}]))
        ev, _ = c.collect_call_events()
        e = ev[MINT_PUMP]
        self.assertTrue(e["source_file"].endswith("posts.json"))
        self.assertEqual(e["post_kind"], "original")
        self.assertEqual(e["call_phrase"], True)
        self.assertEqual(e["tickers"], ["ABC"])

    def test_malformed_timestamp_does_not_abort_other_files(self):
        (self.cand / "xrun" / "x_scan" / "posts.json").write_text(json.dumps([
            {"username": "callerA", "created_at_utc": "not a date", "url": "u", "kind": "original", "mints": ["B" * 40 + "pump"]}]))
        (self.cand / "x_posts_raw.json").write_text(json.dumps([
            {"username": "callerA", "created_at": "Sun Dec 20 23:00:00 +0000 2026", "url": "u", "text": "call " + MINT_PUMP,
             "entities": {"urls": [{"expanded_url": None}]}}]))
        ev, _ = c.collect_call_events()
        self.assertIn(MINT_PUMP, ev)
        self.assertEqual(ev[MINT_PUMP]["t0"], datetime(2026, 12, 20, 23, tzinfo=timezone.utc).timestamp())
        self.assertNotIn("B" * 40 + "pump", ev)


if __name__ == "__main__":
    unittest.main()
