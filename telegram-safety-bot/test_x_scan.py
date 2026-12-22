import io, json, os, sys, tempfile, unittest, contextlib, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import x_scan as xs

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_fixtures", "x_scan")
MINT1 = "FvyErZ5ofKhEKDrPe66bdmZJxpLjPaoxweeLNcDspump"
MINT2 = "8dbLrW3ZTTu4qeAKYYBjuuSSAPhMvABwUes3eWoXpump"


def run(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = xs.main(argv)
    return rc, json.loads(buf.getvalue())


def tw(i, user_id, text, kind=None, ref=None, t="2026-11-15T21:00:00.000Z"):
    d = {"id": str(i), "author_id": user_id, "text": text, "created_at": t,
         "url": f"https://x.com/u{user_id}/status/{i}"}
    if kind:
        d["referenced_tweets"] = [{"type": kind, "id": ref or "999"}]
    return d


def write_result(path, payload, minute_left=25, day_left=900):
    with open(path, "w") as f:
        f.write('<cursor_untrusted_data_redacted source="CallDynamicTool">\n\n')
        f.write(json.dumps(payload) + "\n")
        f.write(f"X reads left for this user: {minute_left} of 30 this minute (resets at 2026-11-16T00:51:00.000Z), {day_left} of 1000 today (resets at 2026-11-17T00:00:00.000Z).\n")
        f.write("\n</cursor_untrusted_data_redacted>")


class ParseTests(unittest.TestCase):
    def test_parse_large_format(self):
        p, rate, _ = xs.parse_raw(open(os.path.join(FIX, "search_large_format.txt")).read())
        self.assertEqual(p["meta"]["result_count"], 25)
        self.assertTrue(rate and rate["day_limit"] == 1000)

    def test_parse_wrapped_counts_and_empty(self):
        p, rate, _ = xs.parse_raw(open(os.path.join(FIX, "counts_wrapped.txt")).read())
        self.assertIn("total_tweet_count", p["meta"])
        p2, _, _ = xs.parse_raw(open(os.path.join(FIX, "search_empty_wrapped.txt")).read())
        self.assertEqual(p2["meta"]["result_count"], 0)

    def test_mints_and_claims(self):
        self.assertTrue(xs.is_solana_address(MINT1))
        self.assertFalse(xs.is_solana_address("b26v89c19zqg8o3juzow693currsf4jjq744rw6gik1od"))
        txt = f"Sweet 20x up on my call $Trump\n{MINT1}\nhttps://x.com/a/status/{MINT2}"
        self.assertEqual(xs.find_mints(txt), [MINT1])  # URL-embedded strings ignored
        self.assertEqual(xs.claim_multiples(txt), [20.0])
        self.assertEqual(xs.claim_multiples("TG printing 5.1x pump on my call"), [5.1])
        # Hashtags / cashtags / URLs are not claims, even when a nearby word
        # would have matched CLAIM_RE ("call", "pump", "printing").
        self.assertEqual(xs.claim_multiples("#memecoin1000x printing on my call"), [])
        self.assertEqual(xs.claim_multiples("#100xgem"), [])
        self.assertEqual(xs.claim_multiples("#1000xCalls"), [])
        self.assertEqual(xs.claim_multiples("$1000x pumping"), [])
        self.assertEqual(xs.claim_multiples("https://example.com/token/1000x"), [])
        self.assertEqual(xs.claim_multiples("11x on my call #100xgem"), [11.0])

    def test_kinds(self):
        self.assertEqual(xs.post_kind(tw(1, "a", "x")), "original")
        self.assertEqual(xs.post_kind(tw(1, "a", "x", "quoted")), "quote")
        self.assertEqual(xs.post_kind(tw(1, "a", "x", "retweeted")), "retweet")
        self.assertEqual(xs.post_kind(tw(1, "a", "x", "replied_to")), "reply")

    def test_pt_label(self):
        self.assertEqual(xs.pt_label("2026-11-15T21:25:12.000Z"), "Nov 15 2:25 PM PT")


class LoopTests(unittest.TestCase):
    """Simulate a whole run: plan -> next -> fake MCP results -> record ... -> DONE."""

    def fake_payload(self, call):
        a = call["arguments"]
        if call["tool"] == "get_posts_counts_recent":
            if a["query"] in (MINT1, MINT2):
                return {"data": [], "meta": {"total_tweet_count": 40}}
            # busiest hour falls in slice 2
            return {"data": [{"start": "2026-11-15T20:00:00.000Z", "end": "2026-11-15T21:00:00.000Z", "tweet_count": 5},
                             {"start": "2026-11-15T22:00:00.000Z", "end": "2026-11-15T23:00:00.000Z", "tweet_count": 90}],
                    "meta": {"total_tweet_count": 95}}
        base = abs(hash(call["call_id"])) % 10**6 * 100
        data = [
            tw(base + 1, "u1", f"Sweet 20x up on my call $AAA\n{MINT1}"),
            tw(base + 2, "u2", f"Sweet 20x up on my call $AAA\n{MINT1}"),
            tw(base + 3, "u3", f"Sweet 20x up on my call $AAA\n{MINT1}"),
            tw(base + 4, "u4", "Nice 5x on my call", "quoted", "777"),
            tw(base + 5, "u5", f"RT {MINT1}", "retweeted", "778"),
            tw(base + 6, "u6", f"TG printing {MINT2}"),
        ]
        users = [{"id": f"u{i}", "username": f"acct{i}"} for i in range(1, 7)]
        inc = {"users": users, "tweets": [{"id": "777", "text": f"CA {MINT2}"}]}
        meta = {"result_count": 25, "next_token": "tok" + call["call_id"]}
        return {"data": data, "includes": inc, "meta": meta}

    def test_full_loop_budget_and_summary(self):
        with tempfile.TemporaryDirectory() as td:
            rc, out = run(["plan", "--run-dir", td, "--end", "2026-11-15T16:50:00-08:00", "--hours", "6"])
            self.assertEqual(out["status"], "planned")
            made, rounds = [], 0
            while True:
                rounds += 1
                self.assertLess(rounds, 40)
                rc, nx = run(["next", "--run-dir", td])
                if nx["status"] in ("DONE",):
                    break
                self.assertEqual(nx["status"], "CALL")
                self.assertLessEqual(len(nx["calls"]), 8)
                argv = ["record", "--run-dir", td]
                for c in nx["calls"]:
                    self.assertTrue(c["write_to_file"])
                    f = os.path.join(td, c["call_id"] + ".res")
                    write_result(f, self.fake_payload(c))
                    argv += ["--call", c["call_id"], f]
                    made.append(c["call_id"])
                run(argv)
            self.assertLessEqual(len(made), 30)
            self.assertEqual(len(made), len(set(made)))
            # busiest slice is 2 -> extra pages only there
            self.assertIn("s_B1_2_p5", made)
            self.assertFalse(any(m.startswith(("s_B1_1_p2", "s_B1_3_p2")) for m in made))
            self.assertIn("s_B2_all_p2", made)
            self.assertTrue(any(m.startswith("m_FvyErZ5o") for m in made))
            frozen = json.load(open(os.path.join(td, "x_scan", "followup_mints.json")))
            self.assertEqual(frozen[0]["mint"], MINT1)
            rc, summ = run(["summary", "--run-dir", td])
            top = {m["mint"]: m for m in summ["top_mints"]}
            self.assertEqual(top[MINT1]["distinct_original_accounts"], 3)
            self.assertEqual(top[MINT1]["distinct_retweet_accounts"], 1)
            self.assertTrue(top[MINT1]["triage_3plus_original_same_text"])
            self.assertEqual(top[MINT2]["distinct_quote_accounts"], 1)  # mint via quoted post
            # raw results immutable copies
            raws = os.listdir(os.path.join(td, "x_scan", "raw"))
            self.assertEqual(len(raws), len(made))
            # record is idempotent
            rc, r = run(["record", "--run-dir", td, "--call", made[0], os.path.join(td, made[0] + ".res")])
            self.assertEqual(r[0]["status"], "already_recorded")

    def test_rate_wait_and_daily_stop(self):
        with tempfile.TemporaryDirectory() as td:
            run(["plan", "--run-dir", td, "--end", "2026-11-15T16:50:00-08:00"])
            rc, nx = run(["next", "--run-dir", td])
            c = nx["calls"][0]
            f = os.path.join(td, "a.res"); write_result(f, self.fake_payload(c), minute_left=2)
            run(["record", "--run-dir", td, "--call", c["call_id"], f])
            rc, nx = run(["next", "--run-dir", td])
            self.assertEqual(nx["status"], "WAIT")
            c2 = nx.get("calls", [{"call_id": "cnt_B1"}])[0] if nx.get("calls") else {"call_id": "cnt_B1", "tool": "get_posts_counts_recent", "arguments": {"query": "x"}}
            f2 = os.path.join(td, "b.res"); write_result(f2, self.fake_payload(c2), minute_left=20, day_left=100)
            run(["record", "--run-dir", td, "--call", "cnt_B1", f2])
            rc, nx = run(["next", "--run-dir", td])
            self.assertEqual(nx["status"], "DONE")
            self.assertIn("daily", nx["why"])

    def test_plan_end_not_in_future(self):
        with tempfile.TemporaryDirectory() as td:
            run(["plan", "--run-dir", td])
            plan = json.load(open(os.path.join(td, "x_scan", "plan.json")))
            self.assertLess(xs.parse_time(plan["window_end"]), xs.now_utc() - dt.timedelta(seconds=30))



class TruncatedRecordTests(unittest.TestCase):
    """When the recorded file is a truncated preview, automatically read the Full text path."""

    def _full_payload(self):
        data = [tw(i, f"u{i}", f"Sweet 20x up on my call {MINT1}") for i in range(1, 6)]
        users = [{"id": f"u{i}", "username": f"acct{i}"} for i in range(1, 6)]
        return {"data": data, "includes": {"users": users},
                "meta": {"result_count": 25, "next_token": "tokABC"}}

    def _write_full_and_preview(self, td):
        full = os.path.join(td, "full_saved.txt")
        write_result(full, self._full_payload(), minute_left=20, day_left=800)
        full_text = open(full).read()
        # Mimic the tool's truncated preview: mid-line omission + Full text pointer
        mid = len(full_text) // 3
        preview = (
            full_text[:mid]
            + "\n[... 20385 bytes from the middle of line 1 omitted (the full text is 3 lines, "
            + f"{len(full_text)} bytes). Full text: {full}. To see more, run grep -o with a pattern "
            + "or cut -b on that file with Shell; fetch only the part you need, in the same step "
            + "as your next tool call if you can. ...]\n"
            + full_text[-200:]
        )
        prev = os.path.join(td, "truncated_preview.txt")
        with open(prev, "w") as f:
            f.write(preview)
        return full, prev

    def test_read_saved_result_resolves_full_file(self):
        with tempfile.TemporaryDirectory() as td:
            full, prev = self._write_full_and_preview(td)
            text, used, resolved, notes = xs.read_saved_result(prev)
            self.assertTrue(resolved)
            self.assertEqual(os.path.abspath(used), os.path.abspath(full))
            self.assertTrue(any("automatically read full saved file" in n for n in notes))
            payload, rate, _ = xs.parse_raw(text)
            self.assertEqual(payload["meta"]["result_count"], 25)
            self.assertEqual(len(payload["data"]), 5)
            self.assertTrue(rate and rate["day_left"] == 800)

    def test_record_uses_full_file_and_is_ok(self):
        with tempfile.TemporaryDirectory() as td:
            run(["plan", "--run-dir", td, "--end", "2026-11-15T16:50:00-08:00", "--hours", "6"])
            rc, nx = run(["next", "--run-dir", td])
            self.assertEqual(nx["status"], "CALL")
            cid = nx["calls"][0]["call_id"]
            full, prev = self._write_full_and_preview(td)
            rc, out = run(["record", "--run-dir", td, "--call", cid, prev])
            self.assertEqual(out[0]["ok"], True)
            self.assertEqual(out[0]["result_count"], 25)
            self.assertTrue(out[0]["has_next"])
            self.assertEqual(os.path.abspath(out[0]["resolved_full_file"]), os.path.abspath(full))
            # archived raw copy is the full file, not the preview
            raws = os.listdir(os.path.join(td, "x_scan", "raw"))
            self.assertEqual(len(raws), 1)
            raw = open(os.path.join(td, "x_scan", "raw", raws[0])).read()
            self.assertNotIn("bytes from the middle of line", raw)
            payload, _, _ = xs.parse_raw(raw)
            self.assertEqual(payload["meta"]["result_count"], 25)
            ledger = json.load(open(os.path.join(td, "x_scan", "ledger.jsonl"))) if False else None
            row = json.loads(open(os.path.join(td, "x_scan", "ledger.jsonl")).readline())
            self.assertTrue(row["source_was_truncated"])
            self.assertTrue(row["ok"])

    def test_truncated_with_missing_full_file_stays_not_ok(self):
        with tempfile.TemporaryDirectory() as td:
            missing = os.path.join(td, "does_not_exist.txt")
            prev = os.path.join(td, "preview.txt")
            with open(prev, "w") as f:
                f.write('{"meta":{"result_count":')
                f.write("\n[... 100 bytes from the middle of line 1 omitted (the full text is 2 lines, 50 bytes). ")
                f.write(f"Full text: {missing}. To see more, run grep.\n")
            text, used, resolved, notes = xs.read_saved_result(prev)
            self.assertFalse(resolved)
            self.assertEqual(used, prev)
            self.assertTrue(any("full saved file not found" in n for n in notes))
            run(["plan", "--run-dir", td, "--end", "2026-11-15T16:50:00-08:00", "--hours", "6"])
            rc, nx = run(["next", "--run-dir", td])
            cid = nx["calls"][0]["call_id"]
            rc, out = run(["record", "--run-dir", td, "--call", cid, prev])
            self.assertFalse(out[0]["ok"])
            self.assertNotIn("resolved_full_file", out[0])



if __name__ == "__main__":
    unittest.main()
