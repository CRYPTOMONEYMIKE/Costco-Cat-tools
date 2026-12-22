import io, json, os, sys, tempfile, unittest, contextlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repeat_callers_update as rc

M_DOWN = "FvyErZ5ofKhEKDrPe66bdmZJxpLjPaoxweeLNcDspump"
M_UP = "8dbLrW3ZTTu4qeAKYYBjuuSSAPhMvABwUes3eWoXpump"
M_FLAG = "9saVhF12eXhKzBQVZ5QHeKM9BhDB2nvupE6ASM13pump"


def post(i, user, mint, kind="original", text="Sweet 20x up on my call $AAA", mult=(20.0,), via_ref=False):
    return {"id": str(i), "url": f"https://x.com/{user}/status/{i}", "username": user, "kind": kind,
            "created_at_utc": f"2026-11-15T21:{i:02d}:00.000Z", "created_pt": f"Nov 15 2:{i:02d} PM PT",
            "text": text, "mints": [] if via_ref else [mint], "mints_via_referenced": [mint] if via_ref else [],
            "tickers": ["AAA"], "claim_multiples": list(mult), "call_phrase": True}


OUTCOMES = {M_DOWN: {"checked_pt": "2026-11-15 17:55 PT", "summary": {"pool_found": True, "pct_change_6h": -95.5, "pct_change_24h": -95.5, "fdv_now": 1300, "symbol": "AAA"}},
            M_UP: {"checked_pt": "2026-11-15 17:55 PT", "summary": {"pool_found": True, "pct_change_6h": 13.7, "pct_change_24h": 13.7, "fdv_now": 33000, "symbol": "BBB"}},
            M_FLAG: {"checked_pt": "2026-11-15 17:55 PT", "summary": {"pool_found": True, "pct_change_6h": -10, "pct_change_24h": -20, "fdv_now": 1800}}}


class T(unittest.TestCase):
    def test_qualify_and_group(self):
        existing = {"oldacct": [{"acct": "oldacct", "mint": "x", "claim_url": "https://x.com/oldacct/status/1"}]}
        posts = [post(1, "oldacct", M_UP),                    # listed account -> yes (dup URL -> skipped)
                 post(2, "oldacct", M_UP),                    # listed account -> yes
                 post(3, "newacct", M_DOWN, mult=(5.0,)),     # down 90%+ -> yes
                 post(4, "newacct", M_DOWN, mult=(8.0,)),     # folded into same row
                 post(5, "other", M_UP),                      # not qualified
                 post(6, "flagger", M_FLAG, kind="quote", via_ref=True),  # published Red Flag via quoted post
                 post(7, "rt", M_DOWN, kind="retweet")]       # retweets never count as claims
        new, skipped = rc.build_rows(posts, existing, OUTCOMES, {M_FLAG: {}}, "b1")
        by = {(r["acct"], r["mint"]): r for r in new}
        self.assertEqual(len(new), 3)
        self.assertEqual(skipped["duplicate"], 1)
        self.assertEqual(skipped["not_qualified"], 1)
        r = by[("newacct", M_DOWN)]
        self.assertEqual(r["n_claim_posts"], 2)
        self.assertEqual(r["claim_multiples"], [5.0, 8.0])
        self.assertEqual(r["first_claim_url"], "https://x.com/newacct/status/3")
        self.assertIn("mint_down_90pct__6h", r["qualify_reason"])
        self.assertTrue(r["private"])
        self.assertIn("PT", r["claim_time_pt"])
        self.assertIn("already_listed_caller", by[("oldacct", M_UP)]["qualify_reason"])
        f = by[("flagger", M_FLAG)]
        self.assertTrue(f["later_flagged"]); self.assertEqual(f["mint_source"], "quoted/referenced post")
        for row in new:
            for bad in ("scam", "rug", "fraud"):
                self.assertNotIn(bad, json.dumps(row).lower())

    def test_append_only_and_backup(self):
        with tempfile.TemporaryDirectory() as td:
            run_dir = os.path.join(td, "run"); os.makedirs(os.path.join(run_dir, "x_scan"))
            json.dump([post(3, "newacct", M_DOWN), post(9, "oldacct", M_UP)], open(os.path.join(run_dir, "x_scan", "posts.json"), "w"))
            json.dump(OUTCOMES, open(os.path.join(run_dir, "x_scan", "outcomes_dexscreener.json"), "w"))
            lp = os.path.join(td, "repeat_callers.json")
            old = {"oldacct": [{"acct": "oldacct", "mint": "zzz", "claim_url": "u0", "note": "keep me"}]}
            json.dump(old, open(lp, "w"))
            pp = os.path.join(td, "posted.json"); json.dump({}, open(pp, "w"))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc.main(["--run-dir", run_dir, "--batch", "t1", "--dry-run", "--list-path", lp, "--posted-path", pp])
            self.assertEqual(json.load(open(lp)), old)  # dry run writes nothing
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc.main(["--run-dir", run_dir, "--batch", "t1", "--list-path", lp, "--posted-path", pp])
            res = json.loads(buf.getvalue())
            self.assertEqual(res["new_rows"], 2)
            self.assertTrue(os.path.exists(res["backup"]))
            self.assertEqual(json.load(open(res["backup"])), old)
            new = json.load(open(lp))
            self.assertEqual(new["oldacct"][0], old["oldacct"][0])
            self.assertTrue(rc.verify_append_only(old, new))
            # second run: same posts are duplicates -> nothing appended
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc.main(["--run-dir", run_dir, "--batch", "t2", "--list-path", lp, "--posted-path", pp])
            self.assertEqual(json.loads(buf.getvalue())["new_rows"], 0)

    def test_verify_append_only_detects_edit(self):
        old = {"a": [{"x": 1}]}
        self.assertFalse(rc.verify_append_only(old, {"a": [{"x": 2}]}))
        self.assertFalse(rc.verify_append_only(old, {}))
        self.assertTrue(rc.verify_append_only(old, {"a": [{"x": 1}, {"x": 3}], "b": []}))

    def test_outcome_fetch_stub_and_errors(self):
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "x_scan"))
            def fetcher(m):
                if m == M_UP:
                    raise OSError("timeout")
                return {"pairs": [{"chainId": "solana", "liquidity": {"usd": 5}, "fdv": 100, "priceChange": {"h6": -92, "h24": -93}, "baseToken": {"symbol": "AAA"}}]}
            out = rc.load_outcomes(td, [M_DOWN, M_UP], True, fetcher)
            self.assertEqual(out[M_DOWN]["summary"]["pct_change_6h"], -92)
            self.assertIsNone(out[M_UP]["summary"]); self.assertIn("timeout", out[M_UP]["error"])
            self.assertIn("unavailable", rc.outcome_text(None, False))


if __name__ == "__main__":
    unittest.main()
