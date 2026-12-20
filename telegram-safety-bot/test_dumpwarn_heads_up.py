"""Tests for dump-warning / dev-sell Red Flags heads-up candidates."""
import datetime, zoneinfo, unittest
import dumpwarn_heads_up as H

TZ = zoneinfo.ZoneInfo("America/Dawson_Creek")
MINT = "CUg5AbCdEfGhIjKlmnopqrstuvpump"

def warn(signal="topholder_dump_rpc", mint=MINT, minutes_ago=15, change_pct=-80.0, gap=12):
    tw = datetime.datetime(2026, 11, 29, 16, 0, tzinfo=TZ) - datetime.timedelta(minutes=minutes_ago)
    # actually set from a fixed now in tests; t_warn_unix passed in
    return {
        "signal": signal, "mint": mint, "symbol": "TEST",
        "t_warn_unix": tw.timestamp(),
        "facts": {"change_pct": change_pct, "refresh_gap_min": gap, "role": "top1"},
    }

class TestSleepAndCA(unittest.TestCase):
    def test_sleep_window(self):
        self.assertTrue(H.in_sleep_window(datetime.datetime(2026, 11, 29, 23, 0, tzinfo=TZ)))
        self.assertTrue(H.in_sleep_window(datetime.datetime(2026, 11, 30, 3, 15, tzinfo=TZ)))
        self.assertTrue(H.in_sleep_window(datetime.datetime(2026, 11, 30, 7, 59, tzinfo=TZ)))
        self.assertFalse(H.in_sleep_window(datetime.datetime(2026, 11, 30, 8, 0, tzinfo=TZ)))
        self.assertFalse(H.in_sleep_window(datetime.datetime(2026, 11, 29, 22, 59, tzinfo=TZ)))
        self.assertFalse(H.in_sleep_window(datetime.datetime(2026, 11, 29, 10, 0, tzinfo=TZ)))

    def test_short_ca(self):
        self.assertEqual(H.short_ca(MINT), "CUg5Ab…" + "pump")
        self.assertTrue(H.short_ca(MINT).startswith("CUg5Ab"))
        self.assertTrue(H.short_ca(MINT).endswith("pump"))
        self.assertNotIn(MINT, H.short_ca(MINT))

class TestWording(unittest.TestCase):
    def test_top_holder_wording_and_280(self):
        w = warn()
        x = H.wording(w, channel="x")
        self.assertIn("one top wallet's balance fell 80% in the last 12 minutes on TEST", x)
        self.assertNotIn("sold", x.lower())
        self.assertNotIn("dumped", x.lower())
        self.assertIn("CUg5Ab…pump", x)
        self.assertIn("NFA.", x)
        self.assertNotIn("will go", x.lower())
        self.assertNotIn("sell now", x.lower())
        self.assertNotIn(MINT, x)
        self.assertTrue(H.passes_280(x), H.x_char_len(x))
        tg = H.wording(w, channel="telegram")
        self.assertIn("one top wallet's balance fell 80%", tg)
        self.assertNotIn("sold", tg.lower())
        self.assertNotIn("@", tg)

    def test_dev_sell_wording_is_factual(self):
        w = warn(signal="dev_sell_rpc", change_pct=-100)
        x = H.wording(w, channel="x")
        self.assertIn("creator wallet's token balance", x)
        self.assertIn("fell 100%", x)
        self.assertTrue(H.passes_280(x))

class TestCandidates(unittest.TestCase):
    def test_only_talked_about_and_deduped(self):
        now = datetime.datetime(2026, 11, 29, 16, 0, tzinfo=TZ)
        w1 = warn(minutes_ago=10)
        w1["t_warn_unix"] = now.timestamp() - 10 * 60
        w2 = warn(mint="OtherMint1111111111111111111111111111", minutes_ago=8)
        w2["t_warn_unix"] = now.timestamp() - 8 * 60
        talked = {MINT}
        cands = H.build_candidates([w1, w2], talked, now=now, posted_rows=[])
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0]["mint"], MINT)
        self.assertEqual(cands[0]["status"], "ready")
        self.assertTrue(cands[0]["passes_280"])
        self.assertEqual(cands[0]["priority"], "after_red_flags")

    def test_overnight_is_held(self):
        now = datetime.datetime(2026, 11, 29, 23, 30, tzinfo=TZ)
        w = warn()
        w["t_warn_unix"] = now.timestamp() - 5 * 60
        cands = H.build_candidates([w], {MINT}, now=now, posted_rows=[])
        self.assertEqual(cands[0]["status"], "hold_until_morning")
        self.assertTrue(cands[0]["hold_until"].startswith("2026-11-30T08:00:00"))

    def test_24h_dedupe_and_cap(self):
        now = datetime.datetime(2026, 11, 29, 16, 0, tzinfo=TZ)
        posted = [{"mint": MINT, "t_warn_unix": now.timestamp() - 3600}]
        w = warn()
        w["t_warn_unix"] = now.timestamp() - 60
        cands = H.build_candidates([w], {MINT}, now=now, posted_rows=posted)
        self.assertEqual(cands, [])
        # cap at 6 ready (keep all 8 snapshots inside the 120-min age window)
        warns, talked = [], set()
        for i in range(8):
            m = f"Mint{i:02d}xxxxxxxxxxxxxxxxxxxxxxxxxxpump"
            w = warn(mint=m, gap=0)
            w["t_warn_unix"] = now.timestamp() - i * 60
            warns.append(w); talked.add(m)
        cands = H.build_candidates(warns, talked, now=now, posted_rows=[], max_ready=6)
        self.assertEqual(sum(1 for c in cands if c["status"] == "ready"), 6)
        self.assertEqual(sum(1 for c in cands if c["status"] == "queued_over_cap"), 2)

    def test_stale_snapshot_over_120_min_is_skipped(self):
        now = datetime.datetime(2026, 11, 29, 16, 0, tzinfo=TZ)
        w = warn(minutes_ago=150, gap=0)
        w["t_warn_unix"] = now.timestamp() - 150 * 60
        w["facts"]["refresh_gap_min"] = 0
        cands = H.build_candidates([w], {MINT}, now=now, posted_rows=[])
        self.assertEqual(cands, [])

    def test_talked_about_from_files(self):
        import tempfile, json
        from pathlib import Path
        td = Path(tempfile.mkdtemp())
        (td / "posted.json").write_text(json.dumps({"items": [{"mint": "AAA"}]}))
        (td / "queue.jsonl").write_text(json.dumps({"mint": "BBB"}) + "\n")
        (td / "events.jsonl").write_text(json.dumps({"data": {"mint": "CCC"}}) + "\n")
        m = H.talked_about_mints(paths={"redflags_posted": td / "posted.json",
                                        "redflags_queue": td / "queue.jsonl",
                                        "cvr_events": td / "events.jsonl",
                                        "x_redflag_posts": td / "missing.jsonl",
                                        "watchlist": td / "missing.json",
                                        "prepump_flags": td / "missing.jsonl"})
        self.assertEqual(m, {"AAA", "BBB", "CCC"})

if __name__ == "__main__":
    unittest.main()
