"""Offline tests for gated Red Flags auto-publish. No Telegram network."""
import json
import re
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import research_publish as RP

RF = {
    "version": "three-section-v1",
    "chain": "solana",
    "mint": "MintRF1111111111111111111111111111111111111",
    "symbol": "TESTCOIN",
    "section": "red_flags",
    "reasons": ["observed pool quote mintAuthority live", "reviewer: serious unresolved"],
    "review_notes": "Main pool quoted in a tokenized stock whose issuer keeps mint authority; caller burst observed.",
}
SL = {
    "version": "three-section-v1",
    "chain": "solana",
    "mint": "MintSL2222222222222222222222222222222222222",
    "symbol": "LOOK",
    "section": "second_look",
    "entry": {
        "why_interesting": "x",
        "specific_concern": "y",
        "missing_evidence": "z",
        "next_checks": "n",
    },
}
PM = {
    "version": "three-section-v1",
    "chain": "solana",
    "mint": "MintPM3333333333333333333333333333333333333",
    "symbol": "MOON",
    "section": "possible_mooner",
}


class PublishGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "research_work").mkdir()
        (self.root / "config.json").write_text(
            json.dumps({"research_publish": {"red_flags_auto": False, "quiet_hours_pt": [0, 6], "dedupe_hours": 24, "max_posts_per_day": 6}})
        )
        self.here_patch = mock.patch.object(RP, "HERE", self.root)
        self.here_patch.start()

    def tearDown(self):
        self.here_patch.stop()
        self.tmp.cleanup()

    def test_switch_off_never_sends(self):
        sent = []
        plan = RP.process([RF, SL, PM], send=lambda t: sent.append(t) or {"ok": True, "result": {"message_id": 1}}, force_enable=False)
        self.assertEqual(plan["action"], "switch_off")
        self.assertEqual(sent, [])
        self.assertIn(RF["mint"], plan["chosen_mints"])
        self.assertIn(RP.DISCLAIMER, plan["preview"])

    def test_ignores_second_look_and_mooner(self):
        chosen, skipped = RP.select_for_publish([RF, SL, PM])
        self.assertEqual([c["mint"] for c in chosen], [RF["mint"]])
        reasons = {s["mint"]: s["reason"] for s in skipped}
        self.assertEqual(reasons[SL["mint"]], "section_second_look")
        self.assertEqual(reasons[PM["mint"]], "section_possible_mooner")

    def test_quiet_hours_queue(self):
        sent = []
        # 3 AM PT
        now = datetime(2026, 11, 9, 3, 0, tzinfo=RP.PT)
        plan = RP.process([RF], now=now, send=lambda t: sent.append(t) or {"ok": True, "result": {"message_id": 9}}, force_enable=True)
        self.assertEqual(plan["action"], "queued_quiet_hours")
        self.assertEqual(sent, [])
        q = RP.read_queue()
        self.assertEqual(len(q), 1)
        self.assertEqual(q[0]["decisions"][0]["mint"], RF["mint"])

    def test_quiet_hours_dry_run_does_not_enqueue(self):
        """--dry-run during quiet hours must not write redflags_queue.jsonl."""
        sent = []
        now = datetime(2026, 11, 9, 3, 0, tzinfo=RP.PT)
        plan = RP.process(
            [RF], now=now, dry_run=True, force_enable=True,
            send=lambda t: sent.append(t) or {"ok": True, "result": {"message_id": 9}},
        )
        self.assertEqual(plan["action"], "would_queue_quiet_hours")
        self.assertTrue(plan.get("queue_retained_for_dry_run"))
        self.assertTrue(plan.get("preview"))
        self.assertIn(RP.DISCLAIMER, plan["preview"])
        self.assertEqual(sent, [])
        self.assertEqual(RP.read_queue(), [])
        # A later non-dry run still queues once (no leftover dry-run line).
        plan2 = RP.process([RF], now=now, force_enable=True, send=lambda t: {"ok": True})
        self.assertEqual(plan2["action"], "queued_quiet_hours")
        self.assertEqual(len(RP.read_queue()), 1)

    def test_flush_after_quiet_hours(self):
        now_quiet = datetime(2026, 11, 9, 2, 0, tzinfo=RP.PT)
        RP.process([RF], now=now_quiet, force_enable=True, send=lambda t: {"ok": True, "result": {"message_id": 1}})
        sent = []
        now_day = datetime(2026, 11, 9, 6, 5, tzinfo=RP.PT)

        def send(t):
            sent.append(t)
            return {"ok": True, "result": {"message_id": 42}}

        plan = RP.flush_queue(now=now_day, send=send, force_enable=True)
        self.assertEqual(plan["action"], "posted")
        self.assertEqual(len(sent), 1)
        self.assertIn(RP.DISCLAIMER, sent[0])
        self.assertNotIn(RF["mint"], sent[0])                    # Nov 17 2026: never the full CA in public text
        self.assertIn("CA: " + RP.short_ca(RF["mint"]), sent[0])
        self.assertEqual(RP.read_queue(), [])

    def test_dedupe_same_fingerprint(self):
        sent = []

        def send(t):
            sent.append(t)
            return {"ok": True, "result": {"message_id": len(sent)}}

        noon = datetime(2026, 11, 8, 12, 0, tzinfo=RP.PT)
        p1 = RP.process([RF], now=noon, send=send, force_enable=True)
        self.assertEqual(p1["action"], "posted")
        p2 = RP.process([RF], now=datetime(2026, 11, 8, 18, 0, tzinfo=RP.PT), send=send, force_enable=True)
        self.assertEqual(p2["action"], "nothing_to_post")
        self.assertEqual(len(sent), 1)

    def test_dedupe_allows_material_change(self):
        sent = []

        def send(t):
            sent.append(t)
            return {"ok": True, "result": {"message_id": len(sent)}}

        noon = datetime(2026, 11, 8, 12, 0, tzinfo=RP.PT)
        RP.process([RF], now=noon, send=send, force_enable=True)
        changed = dict(RF, review_notes="Pool liquidity now about $1.5K after a further drop; quote mint authority still live.")
        p = RP.process([changed], now=datetime(2026, 11, 8, 15, 0, tzinfo=RP.PT), send=send, force_enable=True)
        self.assertEqual(p["action"], "posted")
        self.assertEqual(len(sent), 2)

    def test_dedupe_gi_regression_volatile_notes_do_not_defeat_dedupe(self):
        """Dec 4 2026: GI was posted 2:34 PM; at 5:42 PM only live numbers/times in the notes had changed
        (old fingerprint-compare treated that as 'material_change' and re-posted)."""
        GI = dict(RF, mint="GgCiqasMhugwrkZcCaA8FStmUQFwvnUXUi15xuhcpump", symbol="GI",
                  reasons=["unresolved security report: Low Liquidity $374.58 Low amount of liquidity in the token pool",
                           "reviewer: serious unresolved"],
                  review_notes="GI: ~$1.8K at 2:30 PM PT (liquidity ~$1.8K). After the drop 2 accounts posted 3 claims. Mint/freeze authority null (RugCheck).")
        sent = []

        def send(t):
            sent.append(t)
            return {"ok": True, "result": {"message_id": len(sent)}}

        RP.process([GI], now=datetime(2026, 12, 4, 14, 34, tzinfo=RP.PT), send=send, force_enable=True)
        GI2 = dict(GI, reasons=["unresolved security report: Low Liquidity $199.68 Low amount of liquidity in the token pool",
                                "reviewer: serious unresolved"],
                   review_notes="GI: ~$1.3K at 5:38 PM PT (liquidity ~$1.4K). After the drop 6 accounts posted 11 claims (9x-50x). Stepped claims: 13x, 14x, 50x. Mint/freeze authority null (RugCheck).")
        self.assertNotEqual(RP.fact_fingerprint(GI), RP.fact_fingerprint(GI2))
        chosen, skipped = RP.select_for_publish([GI2], now=datetime(2026, 12, 4, 17, 42, tzinfo=RP.PT))
        self.assertEqual(chosen, [])
        self.assertTrue(skipped[0]["reason"].startswith("dedupe_"))
        p2 = RP.process([GI2], now=datetime(2026, 12, 4, 17, 42, tzinfo=RP.PT), send=send, force_enable=True)
        self.assertEqual(p2["action"], "nothing_to_post")
        self.assertEqual(len(sent), 1)
        # legacy ledger record (no risk_sig, as written before this fix) also dedupes in-window
        posted = {GI["mint"]: {"fingerprint": "41256fb4c1596ab3", "ts": datetime(2026, 12, 4, 14, 34, tzinfo=RP.PT).timestamp()}}
        skip, why = RP.should_skip(GI["mint"], "other", posted=posted, now=datetime(2026, 12, 4, 17, 42, tzinfo=RP.PT), decision=GI2)
        self.assertTrue(skip)
        # after 24h it may post again
        skip, why = RP.should_skip(GI["mint"], "other", posted=posted, now=datetime(2026, 12, 5, 15, 0, tzinfo=RP.PT), decision=GI2)
        self.assertFalse(skip)

    def test_format_bans_scam_word(self):
        bad = dict(RF, review_notes="This looks like a scam setup.")
        with self.assertRaises(ValueError):
            RP.format_red_flags_post([bad])

    def test_disclaimer_exact(self):
        text = RP.format_red_flags_post([RF], scanned_at_label="test")
        self.assertTrue(text.strip().endswith(RP.DISCLAIMER))

    def test_tg_still_blocks_mooner_and_second_look(self):
        """AST check: tg.py hard gate unchanged for non-red sections."""
        import ast
        from pathlib import Path as P
        # Read real tg.py (not patched HERE)
        src = (P(__file__).resolve().parent / "tg.py").read_text()
        self.assertIn('if kind in ("possible_mooner", "second_look")', src)
        self.assertIn("draft-only until reviewed evidence publication gate", src)



class CopycatLine(unittest.TestCase):
    def test_copycat_real_token_line_pump(self):
        d = {
            "symbol": "PUMP",
            "mint": "7oSoYaDs5zngkbFnPhBpm3g55pj7eFZjYpvc2QQrC2oH",
            "section": "red_flags",
            "review_notes": "This token uses the $PUMP ticker but is NOT the established pump.fun PUMP token (different mint; RugCheck flags it as a copycat).",
            "reasons": ["reviewer: serious unresolved"],
        }
        line = RP.copycat_real_token_line(d)
        self.assertIsNotNone(line)
        self.assertIn("Not the real $PUMP", line)
        self.assertNotIn("pumpCmXqMfrsAkQ5r49WcJnRayYRqmXz6ae8H7H9Dfn", line)   # real CA shortened too
        self.assertIn("pumpCm…9Dfn", line)
        self.assertNotRegex(line, r"(?i)scam")
        body = RP.format_entry(d)
        self.assertIn(line, body)
        # Real mint must still appear as the flagged CA, separate from the real-token line
        self.assertIn("CA: 7oSoYa…C2oH", body)
        self.assertNotIn("7oSoYaDs5zngkbFnPhBpm3g55pj7eFZjYpvc2QQrC2oH", body)

    def test_non_copycat_gets_no_line(self):
        d = dict(RF)
        self.assertIsNone(RP.copycat_real_token_line(d))


class PostCrashPublicBar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "research_work").mkdir()
        (self.root / "config.json").write_text(
            json.dumps({"research_publish": {"red_flags_auto": False, "quiet_hours_pt": [0, 6], "dedupe_hours": 24, "max_posts_per_day": 6}})
        )
        self.here_patch = mock.patch.object(RP, "HERE", self.root)
        self.here_patch.start()

    def tearDown(self):
        self.here_patch.stop()
        self.tmp.cleanup()

    def test_thin_post_crash_is_not_selected(self):
        thin = dict(RF, post_crash_check={
            "fires": True,
            "n_call_claim_after_crash": 1,
            "n_accounts_after_crash": 1,
            "note": "1 call/claim post by 1 account appeared after that drop.",
        })
        chosen, skipped = RP.select_for_publish([thin])
        self.assertEqual(chosen, [])
        self.assertEqual(skipped[0]["reason"], "post_crash_thin_evidence")
        self.assertEqual(skipped[0]["mint"], RF["mint"])

    def test_two_account_post_crash_is_selected(self):
        ok = dict(RF, post_crash_check={
            "fires": True,
            "n_call_claim_after_crash": 2,
            "n_accounts_after_crash": 2,
        })
        chosen, skipped = RP.select_for_publish([ok])
        self.assertEqual([c["mint"] for c in chosen], [RF["mint"]])

    def test_thin_crash_with_fake_mcap_still_selected(self):
        both = dict(RF, post_crash_check={
            "fires": True,
            "n_call_claim_after_crash": 1,
            "n_accounts_after_crash": 1,
        }, fake_mcap_check={"fires": True, "note": "claimed 12x the pool high"})
        chosen, skipped = RP.select_for_publish([both])
        self.assertEqual([c["mint"] for c in chosen], [RF["mint"]])

    def test_nested_1min_thin_is_not_selected(self):
        nested = dict(RF, post_crash_check={
            "5min": {"fires": False, "n_call_claim_after_crash": 0, "n_accounts_after_crash": 0},
            "1min": {"fires": True, "n_call_claim_after_crash": 1, "n_accounts_after_crash": 1},
        })
        chosen, skipped = RP.select_for_publish([nested])
        self.assertEqual(chosen, [])
        self.assertEqual(skipped[0]["reason"], "post_crash_thin_evidence")

    def test_thin_crash_with_public_stale_claim_is_selected(self):
        both = dict(RF, post_crash_check={
            "fires": True,
            "n_call_claim_after_crash": 1,
            "n_accounts_after_crash": 1,
        }, stale_claim_check={
            "fires": True,
            "n_posts": 3,
            "n_accounts": 3,
            "note": "A promotional post stated a current market cap of $515.0K.",
        })
        chosen, skipped = RP.select_for_publish([both])
        self.assertEqual([c["mint"] for c in chosen], [RF["mint"]])

    def test_thin_crash_with_private_stale_claim_is_not_selected(self):
        both = dict(RF, post_crash_check={
            "fires": True,
            "n_call_claim_after_crash": 1,
            "n_accounts_after_crash": 1,
        }, stale_claim_check={
            "fires": True,
            "n_posts": 1,
            "n_accounts": 1,
            "note": "A promotional post stated a current market cap of $515.0K.",
        })
        chosen, skipped = RP.select_for_publish([both])
        self.assertEqual(chosen, [])
        self.assertEqual(skipped[0]["reason"], "post_crash_thin_evidence")

    def test_template_text_alone_does_not_unblock_thin_crash(self):
        both = dict(RF, post_crash_check={
            "fires": True,
            "n_call_claim_after_crash": 1,
            "n_accounts_after_crash": 1,
        }, template_text_check={
            "fires": True,
            "standalone": False,
            "public": False,
            "one_liner": "Same promo text posted on 2 other tokens in the last 24h.",
        })
        chosen, skipped = RP.select_for_publish([both])
        self.assertEqual(chosen, [])
        self.assertEqual(skipped[0]["reason"], "post_crash_thin_evidence")



class ShortCA(unittest.TestCase):
    """Nov 17 2026 (Mike approved 5:47 PM Pacific): public Red Flags text shows first 6 + "…" + last 4 only."""
    FULL = "CUg5AbCdEfGhJkMnPqRsTuVwXyZ123456789abcpump"

    def test_short_format(self):
        self.assertEqual(RP.short_ca(self.FULL), "CUg5Ab…pump")
        self.assertEqual(RP.short_ca(""), "?")

    def test_post_never_has_full_ca_even_in_notes(self):
        d = dict(RF, mint=self.FULL, review_notes=f"Same deployer as {SL['mint']} earlier today.")
        text = RP.format_red_flags_post([d], scanned_at_label="Nov 17 2:15 PM PT")
        self.assertEqual(RP.find_full_cas(text), [])
        self.assertIn("CA: CUg5Ab…pump", text)
        self.assertIn(RP.short_ca(SL["mint"]), text)
        self.assertNotIn(self.FULL, text)

    def test_public_x_text_and_guard(self):
        out = RP.public_x_text(f"$CEO (mint {self.FULL}) fell 80%")
        self.assertIn("CUg5Ab…pump", out)
        with self.assertRaises(ValueError):
            RP.assert_no_full_ca(f"CA: {self.FULL}")

    def test_private_log_keeps_full_ca(self):
        tmp = tempfile.TemporaryDirectory(); root = Path(tmp.name); (root / "research_work").mkdir()
        (root / "config.json").write_text(json.dumps({"research_publish": {"red_flags_auto": True, "quiet_hours_pt": [0, 6]}}))
        sent = []
        with mock.patch.object(RP, "HERE", root):
            plan = RP.process([dict(RF, mint=self.FULL)], now=datetime(2026, 11, 17, 14, 30, tzinfo=RP.PT), force_enable=True,
                              send=lambda t: sent.append(t) or {"ok": True, "result": {"message_id": 7}})
            self.assertEqual(plan["action"], "posted")
            self.assertNotIn(self.FULL, sent[0])
            self.assertIn(self.FULL, plan["chosen_mints"])
            self.assertIn(self.FULL, RP.load_posted(RP._paths()["posted"]))
        tmp.cleanup()

    def test_legacy_daily_alert_block_short(self):
        import redflags as RFm
        t = {"mint": self.FULL, "symbol": "CEO", "name": "CEO coin", "age_hours": 3,
             "flags": [{"key": "top10", "text": "Top 10 wallets hold 62%", "weight": 2, "source": "x"}]}
        blk = RFm.token_block(t)
        self.assertIn("CA: CUg5Ab…pump", blk); self.assertNotIn(self.FULL, blk)




class CallerStatLine(unittest.TestCase):
    """Nov 18 2026 9:49 PM Pacific: one caller-stat line on qualifying public Red Flags posts."""
    STAT = {
        "n": 333,
        "median_return": -0.8572198779804865,
        "median_pct": 86,
        "as_of": "Nov 18 9:54 PM Pacific",
    }
    HANDLE = "example_caller_for_tests"
    LINE = (
        "In our tracking, coins called this way fell a median 86% within 6 hours of the call "
        "(n=333, as of Nov 18 9:54 PM Pacific)."
    )

    def _decision(self, **extra):
        d = dict(RF, post_crash_check={
            "fires": True,
            "n_call_claim_after_crash": 2,
            "n_accounts_after_crash": 2,
            "posts": [{"username": self.HANDLE, "fires": True}],
        })
        d.update(extra)
        return d

    def test_line_added_once_on_telegram_post(self):
        d = self._decision()
        text = RP.format_red_flags_post(
            [d, d],
            caller_stat=self.STAT,
            repeat_set={self.HANDLE},
        )
        self.assertEqual(text.count(self.LINE), 1)
        self.assertLess(text.index(self.LINE), text.index(RP.DISCLAIMER))
        self.assertNotIn(self.HANDLE, text)
        self.assertIsNone(RP.BANNED.search(text.replace("RugCheck", "")))

    def test_skips_when_n_below_100(self):
        small = dict(self.STAT, n=99)
        text = RP.format_red_flags_post([self._decision()], caller_stat=small, repeat_set={self.HANDLE})
        self.assertNotIn("coins called this way", text)

    def test_skips_when_stat_unreadable(self):
        text = RP.format_red_flags_post([self._decision()], caller_stat=None, repeat_set={self.HANDLE})
        self.assertNotIn("coins called this way", text)

    def test_skips_when_no_claim(self):
        text = RP.format_red_flags_post([dict(RF)], caller_stat=self.STAT, repeat_set={self.HANDLE})
        self.assertNotIn("coins called this way", text)

    def test_skips_when_caller_not_on_list(self):
        text = RP.format_red_flags_post(
            [self._decision()],
            caller_stat=self.STAT,
            repeat_set={"someone_else"},
        )
        self.assertNotIn("coins called this way", text)

    def test_mint_fallback_when_no_usernames(self):
        d = dict(RF, post_crash_check={"fires": True, "n_call_claim_after_crash": 2, "n_accounts_after_crash": 2})
        text = RP.format_red_flags_post(
            [d], caller_stat=self.STAT, repeat_set=set(), called_mints={RF["mint"]}
        )
        self.assertIn(self.LINE, text)

    def test_fake_mcap_claim_also_qualifies(self):
        d = dict(RF, fake_mcap_check={"fires": True, "note": "claimed 12x the pool high"},
                 posts=[{"username": self.HANDLE}])
        text = RP.format_red_flags_post([d], caller_stat=self.STAT, repeat_set={self.HANDLE})
        self.assertIn(self.LINE, text)
        self.assertNotIn(self.HANDLE, text)

    def test_x_helper_appends_and_shortens_ca(self):
        full = "CUg5AbCdEfGhJkMnPqRsTuVwXyZ123456789abcpump"
        out = RP.with_caller_stat_line(
            f"$TEST ({full}) had call claims after the drop.",
            [self._decision()],
            stat=self.STAT,
            repeat_set={self.HANDLE},
        )
        self.assertIn(self.LINE, out)
        self.assertIn("CUg5Ab…pump", out)
        self.assertNotIn(full, out)
        self.assertNotIn(self.HANDLE, out)

    def test_load_stat_from_report_and_rejects_small_n(self):
        report = {
            "generated_pt": "Nov 18 9:54 PM Pacific",
            "arms": {"called_6h": {"n": 456, "n_unavailable": 123, "median_return": -0.8572198779804865}},
        }
        st = RP.load_caller_6h_stat(report=report)
        self.assertEqual(st["n"], 333)
        self.assertEqual(st["median_pct"], 86)
        self.assertEqual(RP.format_caller_stat_line(st), self.LINE)
        small = {"generated_pt": "Nov 18 9:54 PM Pacific",
                 "arms": {"called_6h": {"n": 80, "n_unavailable": 0, "median_return": -0.5}}}
        self.assertIsNone(RP.load_caller_6h_stat(report=small))
        self.assertIsNone(RP.load_caller_6h_stat(report=lambda: (_ for _ in ()).throw(RuntimeError("boom"))))

class SplitOverlongXTweets(unittest.TestCase):
    """Nov 21 2026: Buffer/X cut last-thread tweets at 280; split instead of truncating."""

    AI_TWEET = (
        '2/ $AI (mint C9sdZ4…pump): pool opened 1:06 AM, ~$53.4k FDV high at 1:16 AM, ~$1.3k by 1:19 AM.\n\n'
        'After the drop, 2 accounts posted 2 "3x"-"3.8x" on-my-call claims (1:19 AM-1:20 AM). '
        'At 6:30 AM: FDV ~$1.3k, liquidity ~$1.3k.\n\n'
        'Claims unverified.\n\n'
        'In our tracking, coins called this way fell a median 88% within 6 hours of the call '
        '(n=523, as of Nov 21 6:30 AM Pacific).\n\n'
        'NFA. Based on info at the time of this scan, which can change fast. Not an accusation, just a heads-up. DYOR.'
    )
    CLOSER = (
        'In our tracking, coins called this way fell a median 88% within 6 hours of the call '
        '(n=523, as of Nov 21 6:30 AM Pacific).\n\n'
        'NFA. Based on info at the time of this scan, which can change fast. Not an accusation, just a heads-up. DYOR.'
    )

    def test_ascii_len_matches_python_len(self):
        s = "After the drop, 2 accounts posted 2 claims."
        self.assertEqual(RP.x_char_len(s), len(s))

    def test_url_counts_as_23(self):
        self.assertEqual(RP.x_char_len("See https://example.com/path now"), len("See  now") + 23)

    def test_short_tweets_unchanged(self):
        tweets = ["Hello.", "Second tweet."]
        self.assertEqual(RP.split_overlong_x_tweets(tweets), tweets)

    def test_ant_ai_closer_is_split_not_truncated(self):
        self.assertGreater(RP.x_char_len(self.AI_TWEET), RP.X_TWEET_LIMIT)
        out = RP.split_overlong_x_tweets([self.AI_TWEET])
        self.assertGreaterEqual(len(out), 2)
        self.assertTrue(all(RP.x_char_len(t) <= RP.X_TWEET_LIMIT for t in out))
        joined = "\n\n".join(out)
        self.assertIn(self.CLOSER, joined)
        self.assertIn("Claims unverified.", out[0])
        self.assertTrue(out[-1].startswith("In our tracking,"))
        self.assertTrue(out[-1].endswith("DYOR."))
        # The mid-sentence truncation that went live is not present as a final tweet
        self.assertFalse(any(t.endswith("coins called this") for t in out))

    def test_does_not_drop_a_full_ca_guard(self):
        full = "CUg5AbCdEfGhJkMnPqRsTuVwXyZ123456789abcpump"
        out = RP.split_overlong_x_tweets([f"$TEST (mint {full}) looks long but is short."])
        self.assertEqual(len(out), 1)
        self.assertIn("CUg5Ab…pump", out[0])
        self.assertNotIn(full, out[0])

    def test_skips_blank_entries(self):
        self.assertEqual(RP.split_overlong_x_tweets(["", "  ", "Keep me."]), ["Keep me."])


class StaleClaimAndTemplatePublish(unittest.TestCase):
    """Nov 21 2026 3:29 PM Pacific: stale-claim public bar + template one-liner."""

    def test_format_entry_appends_stale_claim_and_template_line(self):
        d = dict(
            RF,
            stale_claim_check={
                "fires": True,
                "note": "A promotional post stated a current market cap of $515.0K at 2:11 PM Vancouver time. The stated figure is 216.6x the pool value at claim time.",
            },
            template_text_check={
                "fires": True,
                "standalone": False,
                "one_liner": "Same promo text posted on 2 other tokens in the last 24h.",
            },
        )
        body = RP.format_entry(d)
        self.assertIn("current market cap of $515.0K", body)
        self.assertIn("Same promo text posted on 2 other tokens in the last 24h.", body)
        self.assertNotRegex(body, r"(?i)\b(scam|rug|fraud|liar)\b")

    def test_format_entry_skips_unfired_stale_claim(self):
        d = dict(RF, stale_claim_check={"fires": False, "note": "No current market-cap claims."})
        body = RP.format_entry(d)
        self.assertNotIn("No current market-cap claims.", body)


class FastAlertAndEarlyLeadPublish(unittest.TestCase):
    """Nov 22 2026 1:57 PM Pacific: fast-alert priority + copied-text early lead."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "research_work").mkdir()
        (self.root / "config.json").write_text(
            json.dumps({"research_publish": {"red_flags_auto": False, "quiet_hours_pt": [0, 6], "dedupe_hours": 24, "max_posts_per_day": 6}})
        )
        self.here_patch = mock.patch.object(RP, "HERE", self.root)
        self.here_patch.start()

    def tearDown(self):
        self.here_patch.stop()
        self.tmp.cleanup()

    def test_fast_alert_is_selected_and_sorted_first(self):
        ordinary = dict(RF, mint="MintOrdinary11111111111111111111111111111", symbol="ORD")
        fast = dict(RF, mint="MintFast222222222222222222222222222222222", symbol="FAST",
                    fast_alert_check={"fires": True, "n_accounts": 3, "n_posts": 3,
                                      "note": "Pool FDV fell 92.0% in 10 minutes. Fast-track Red Flag candidate; numbers still need a two-source re-check before posting."})
        lead = dict(RF, mint="MintLead333333333333333333333333333333333", symbol="LEAD",
                    template_text_check={"fires": True, "standalone": False, "early_lead": True,
                                         "one_liner": "Same promo text posted on 2 other tokens in the last 24h."})
        chosen, skipped = RP.select_for_publish([ordinary, lead, fast])
        self.assertEqual([c["symbol"] for c in chosen], ["FAST", "LEAD", "ORD"])

    def test_early_lead_alone_is_not_published_when_not_red_flags(self):
        watch = {
            "mint": "MintWatch444444444444444444444444444444444",
            "symbol": "WATCH",
            "section": "second_look",
            "template_text_check": {"fires": True, "standalone": False, "early_lead": True,
                                    "one_liner": "Same promo text posted on 2 other tokens in the last 24h."},
        }
        chosen, skipped = RP.select_for_publish([watch])
        self.assertEqual(chosen, [])
        self.assertEqual(skipped[0]["reason"], "section_second_look")
        leads = RP.early_leads([watch])
        self.assertEqual(len(leads), 1)
        self.assertTrue(leads[0]["early_lead"])
        self.assertFalse(leads[0]["standalone"])
        self.assertFalse(leads[0]["public"])

    def test_format_entry_appends_fast_alert_note(self):
        d = dict(RF, fast_alert_check={
            "fires": True,
            "n_accounts": 3,
            "note": "Pool FDV fell 92.0% in 10 minutes. Fast-track Red Flag candidate; numbers still need a two-source re-check before posting.",
        })
        body = RP.format_entry(d)
        self.assertIn("Fast-track Red Flag candidate", body)
        self.assertIn("two-source re-check", body)

    def test_thin_crash_with_fast_alert_is_selected(self):
        both = dict(RF, post_crash_check={
            "fires": True, "n_call_claim_after_crash": 1, "n_accounts_after_crash": 1,
        }, fast_alert_check={"fires": True, "n_accounts": 3, "n_posts": 3})
        chosen, skipped = RP.select_for_publish([both])
        self.assertEqual([c["mint"] for c in chosen], [RF["mint"]])


class HeadsUpNewToPublicBar(unittest.TestCase):
    """Nov 29 2026: tokens new to the public bar start with 'Heads-up:'."""

    def test_new_mint_telegram_entry_starts_with_heads_up(self):
        body = RP.format_entry(dict(RF), posted={})
        self.assertIn("• Heads-up: " + RF["review_notes"], body)
        # Idempotent if review notes already have the label
        d = dict(RF, review_notes="Heads-up: pool opened today.")
        body2 = RP.format_entry(d, posted={})
        self.assertIn("• Heads-up: pool opened today.", body2)
        self.assertNotIn("Heads-up: Heads-up:", body2)

    def test_already_posted_mint_does_not_get_heads_up(self):
        posted = {RF["mint"]: {"ts": 1, "fingerprint": "x"}}
        body = RP.format_entry(dict(RF), posted=posted)
        self.assertNotIn("Heads-up:", body)
        self.assertIn(RF["review_notes"], body)

    def test_format_red_flags_post_uses_posted_ledger(self):
        text = RP.format_red_flags_post([RF], scanned_at_label="test", posted={}, caller_stat=None)
        self.assertIn("• Heads-up: ", text)
        text2 = RP.format_red_flags_post(
            [RF], scanned_at_label="test",
            posted={RF["mint"]: {"ts": 1, "fingerprint": "x"}},
            caller_stat=None,
        )
        self.assertNotIn("• Heads-up: ", text2)

    def test_x_opener_prefixed_only_when_all_tokens_are_new(self):
        opener = "2 coins fell 97-98% from their highs."
        new_mints = ["MintA11111111111111111111111111111111111111", "MintB22222222222222222222222222222222222222"]
        out = RP.with_heads_up_opener(opener, new_mints, posted={})
        self.assertTrue(out.startswith("Heads-up: 2 coins fell"))
        # Already-posted token in the thread: do not prefix the opener
        posted = {new_mints[0]: {"ts": 1}}
        out2 = RP.with_heads_up_opener(opener, new_mints, posted=posted)
        self.assertEqual(out2, opener)
        # Idempotent
        out3 = RP.with_heads_up_opener("Heads-up: 2 coins fell 97-98% from their highs.", new_mints, posted={})
        self.assertEqual(out3, "Heads-up: 2 coins fell 97-98% from their highs.")


    # Dec 8 2026 (KEP-143): review notes that start with their own "Red Flag:" label
    # (Telegram msg 4629, $Poppy) must not read "Heads-up: Red Flag:".
    def test_review_notes_starting_with_red_flag_label_show_one_heading(self):
        notes = "$Poppy (9622oM\u2026pump): accounts posted big 'my call' wins after the crash."
        d = dict(RF, review_notes="Red Flag: " + notes)
        body = RP.format_entry(d, posted={})
        self.assertIn("\u2022 Heads-up: " + notes, body)
        self.assertNotIn("Heads-up: Red Flag:", body)
        text = RP.format_red_flags_post([d], scanned_at_label="test", posted={}, caller_stat=None)
        self.assertEqual(text.count("Heads-up: Red Flag:"), 0)
        self.assertIn("\u2022 Heads-up: $Poppy", text)

    def test_stacked_labels_collapse_to_one_heads_up(self):
        self.assertEqual(
            RP.with_heads_up_prefix("Heads-up: Red Flag: pool opened today.", new=True),
            "Heads-up: pool opened today.",
        )
        self.assertEqual(
            RP.with_heads_up_prefix("Red Flags: Red Flag: pool opened today.", new=True),
            "Heads-up: pool opened today.",
        )

    def test_red_flag_in_sentence_is_not_stripped(self):
        # No label colon: the words are part of the sentence, keep them.
        self.assertEqual(
            RP.with_heads_up_prefix("Red Flag on $TREV: copied promo text.", new=True),
            "Heads-up: Red Flag on $TREV: copied promo text.",
        )

    def test_already_posted_mint_keeps_notes_as_written(self):
        posted = {RF["mint"]: {"ts": 1, "fingerprint": "x"}}
        d = dict(RF, review_notes="Red Flag: pool opened today.")
        body = RP.format_entry(d, posted=posted)
        self.assertIn("\u2022 Red Flag: pool opened today.", body)
        self.assertNotIn("Heads-up:", body)




def _long_rf(i, words=90):
    """Red flag row whose entry is ~1.3K chars, so 4+ rows exceed 4096."""
    mint = f"Mint{i}" + "A" * 34 + "pump"
    note = " ".join(f"observed{i}-{k}" for k in range(words))
    return dict(RF, mint=mint, symbol=f"LONG{i}", review_notes=note, note=note)


class FlushSplit(unittest.TestCase):
    """Nov 23 2026: over-long overnight queue must post as several messages."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "research_work").mkdir()
        (self.root / "config.json").write_text(
            json.dumps({"research_publish": {"red_flags_auto": True, "quiet_hours_pt": [0, 6], "dedupe_hours": 24, "max_posts_per_day": 6}})
        )
        self.here_patch = mock.patch.object(RP, "HERE", self.root)
        self.here_patch.start()
        self.rows = [_long_rf(i) for i in range(7)]
        quiet = datetime(2026, 11, 23, 2, 40, tzinfo=RP.PT)
        RP.process(self.rows, now=quiet, force_enable=True, send=lambda t: {"ok": True, "result": {"message_id": 1}})
        self.day = datetime(2026, 11, 23, 6, 40, tzinfo=RP.PT)

    def tearDown(self):
        self.here_patch.stop()
        self.tmp.cleanup()

    def test_queue_really_is_over_limit(self):
        chosen, _ = RP.select_for_publish(self.rows)
        with self.assertRaises(ValueError):
            RP.format_red_flags_post(chosen)

    def test_over_limit_queue_splits_into_parts(self):
        sent = []

        def send(t):
            sent.append(t)
            return {"ok": True, "result": {"message_id": 100 + len(sent)}}

        plan = RP.flush_queue(now=self.day, send=send, force_enable=True)
        self.assertEqual(plan["action"], "posted")
        self.assertGreaterEqual(len(sent), 2)
        self.assertEqual(plan["message_ids"], [101 + k for k in range(len(sent))])
        for k, t in enumerate(sent, 1):
            self.assertLessEqual(len(t), 4096)
            self.assertIn(RP.DISCLAIMER, t)
            self.assertIn(f"part {k}/{len(sent)}", t.splitlines()[0])
            self.assertTrue(t.startswith(RP._cfg()["header"]))
            self.assertEqual(RP.find_full_cas(t), [])
            self.assertNotRegex(t, r"(?<![\w.])@\w")
        # every mint in exactly one part, order kept
        joined = "\n".join(sent)
        for r in self.rows:
            self.assertEqual(joined.count("CA: " + RP.short_ca(r["mint"])), 1)
        self.assertEqual(RP.read_queue(), [])
        self.assertEqual(RP.posts_today(now=self.day), len(sent))   # each part counts toward the cap
        self.assertEqual(set(RP.load_posted()), {r["mint"] for r in self.rows})

    def test_later_part_failure_keeps_unsent_in_queue(self):
        sent = []

        def send(t):
            sent.append(t)
            if len(sent) >= 2:
                return {"ok": False, "description": "Bad Request: boom"}
            return {"ok": True, "result": {"message_id": 501}}

        plan = RP.flush_queue(now=self.day, send=send, force_enable=True)
        self.assertEqual(plan["action"], "partial_send_failed")
        self.assertTrue(plan["sent_mints"])
        q_mints = [d["mint"] for item in RP.read_queue() for d in item["decisions"]]
        self.assertEqual(set(q_mints), set(plan["unsent_mints"]))
        self.assertTrue(set(q_mints).isdisjoint(plan["sent_mints"]))
        self.assertEqual(len(q_mints) + len(plan["sent_mints"]), 7)
        self.assertEqual(RP.posts_today(now=self.day), 1)
        self.assertEqual(set(RP.load_posted()), set(plan["sent_mints"]))
        # Retry posts only the remainder
        sent2 = []
        plan2 = RP.flush_queue(now=self.day, send=lambda t: sent2.append(t) or {"ok": True, "result": {"message_id": 777}}, force_enable=True)
        self.assertEqual(plan2["action"], "posted")
        self.assertEqual(set(plan2["sent_mints"]), set(q_mints))
        self.assertEqual(RP.read_queue(), [])

    def test_first_part_failure_keeps_whole_queue(self):
        before = RP.read_queue()
        plan = RP.flush_queue(now=self.day, send=lambda t: {"ok": False, "description": "x"}, force_enable=True)
        self.assertEqual(plan["action"], "send_failed")
        self.assertEqual(RP.read_queue(), before)
        self.assertEqual(RP.posts_today(now=self.day), 0)

    def test_daily_cap_counts_parts(self):
        # 5 posts already today -> only 1 part can go; rest stays queued
        for k in range(5):
            RP._append_jsonl(RP._paths()["log"], {"action": "posted", "day": "2026-11-23", "message_id": k, "mints": []})
        sent = []
        plan = RP.flush_queue(now=self.day, send=lambda t: sent.append(t) or {"ok": True, "result": {"message_id": 9}}, force_enable=True)
        self.assertEqual(len(sent), 1)
        self.assertEqual(plan["action"], "partial_daily_cap")
        q_mints = {d["mint"] for item in RP.read_queue() for d in item["decisions"]}
        self.assertEqual(q_mints, set(plan["unsent_mints"]))
        self.assertEqual(len(RP.read_queue()), 1)   # not duplicated
        self.assertEqual(RP.posts_today(now=self.day), 6)

    def test_dry_run_split_keeps_queue_and_previews(self):
        before = RP.read_queue()
        plan = RP.flush_queue(now=self.day, dry_run=True, force_enable=True)
        self.assertEqual(plan["action"], "posted")
        self.assertGreaterEqual(len(plan["previews"]), 2)
        for t in plan["previews"]:
            self.assertLessEqual(len(t), 4096)
            self.assertIn(RP.DISCLAIMER, t)
        self.assertEqual(RP.read_queue(), before)
        self.assertEqual(RP.posts_today(now=self.day), 0)

    def test_small_post_stays_single_without_part_label(self):
        chosen, _ = RP.select_for_publish([RF])
        parts = RP.pack_red_flags_posts(chosen, scanned_at_label="x")
        self.assertEqual(len(parts), 1)
        self.assertNotIn("part 1/", parts[0][1])
        self.assertEqual(parts[0][1], RP.format_red_flags_post(chosen, scanned_at_label="x"))



class Dec1PmFactLines(unittest.TestCase):
    """Dec 1 PM rules L and N: format_entry includes factual lines, never 'liar'."""

    def test_impossible_multiple_and_stepped_claims_lines(self):
        d = dict(RF)
        d["review_notes"] = ""
        d["impossible_multiple_check"] = {
            "fires": True,
            "note": (
                "Claimed 6x; the pool's highest point was 3.1x its opening value, "
                "and it was below its open when the claim was posted."
            ),
        }
        d["stepped_claims_check"] = {
            "fires": True,
            "note": "Stepped claims: one account posted 2x, then 4x, then 6x on this token within 1 minute.",
        }
        text = RP.format_entry(d)
        self.assertIn("Claimed 6x; the pool's highest point was 3.1x its opening value", text)
        self.assertIn("Stepped claims: one account posted 2x, then 4x, then 6x", text)
        self.assertNotIn("@", text)
        self.assertNotRegex(text, r"(?i)\bliar\b")

    def test_non_firing_checks_add_no_line(self):
        d = dict(RF)
        d["review_notes"] = "Something noted."
        d["impossible_multiple_check"] = {"fires": False, "note": None}
        d["stepped_claims_check"] = {"fires": False, "note": None}
        text = RP.format_entry(d)
        self.assertNotIn("Claimed", text)
        self.assertNotIn("Stepped claims", text)


if __name__ == "__main__":
    unittest.main()
