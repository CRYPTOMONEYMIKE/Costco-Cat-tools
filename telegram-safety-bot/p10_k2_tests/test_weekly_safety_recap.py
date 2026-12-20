"""Unit tests for the Phase 10B Weekly Safety Recap generator."""
import ast
import datetime as dt
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from weekly_safety_recap import (build_weekly_recap, check_drafts, compute_metrics, count_emojis, find_banned_words,
                                 format_telegram_draft, format_x_draft, redact_secrets, resolve_window,
                                 x_weighted_length)
from weekly_safety_recap import parsers as P
from weekly_safety_recap.cli import main as cli_main

PT = ZoneInfo("America/Vancouver")
REAL_BOT = "/workspace/phase9a-review-2026-12-19/phase9a_complete/bot_source"
CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
SOL_WALLET = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
EVM = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"

# Fixed "now": Sat Dec 19 2026 10:00 PM PT
NOW = dt.datetime(2026, 12, 19, 22, 0, tzinfo=PT).timestamp()


def ts_pt(day, hour=12, minute=0, month=12):
    return dt.datetime(2026, month, day, hour, minute, tzinfo=PT).timestamp()


def stamp(day, hour=12, minute=0, zone="PST", month=12):
    return "2026-%02d-%02d %02d:%02d:00 %s" % (month, day, hour, minute, zone)


def action(ts, act, **kw):
    d = {"ts": ts, "dry_run": kw.pop("dry_run", False), "action": act}
    d.update(kw)
    return json.dumps(d)


def reply(ts, cmd, text, where="command", card=False, act="sendMessage"):
    key = "caption" if act.endswith("Photo") else "text"
    return action(ts, act, why="%s:/%s%s" % (where, cmd, ":card" if card else ""), params={"chat_id": 1, key: text})


def recent(epoch, text, outcome="command", edited=False):
    return json.dumps({"message_id": 20, "thread_id": None, "date": int(epoch), "edited": edited, "user_id": 7206961939,
                       "username": None, "first_name": "Member", "admin": False, "text": text,
                       "reply_to_message_id": None, "outcome": outcome})


def redflag(epoch, mint="JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN", triggers=("severe_liq_drop",)):
    return json.dumps({"mint": mint, "symbol": "TKN", "triggers": list(triggers), "liq_drop_pct": 50.0,
                       "before": {}, "after": {}, "rugcheck_flags": [], "timestamp_pt": "Dec 19, 9:56 PM PT",
                       "timestamp_epoch": int(epoch), "status": "pending_review", "source": "watch_bot_v2"})


class TmpDir(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="recap_test_")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def write(self, name, lines):
        p = os.path.join(self.d, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + ("\n" if lines else ""))
        return p

    def build(self, **kw):
        kw.setdefault("now_ts", NOW)
        return build_weekly_recap(log_dir=self.d, **kw)


# ---------------------------------------------------------------- time parsing
class TestTimeParsing(unittest.TestCase):
    def test_bot_stamp_with_zone(self):
        self.assertEqual(P.parse_time("2026-12-19 21:57:06 MST"), dt.datetime(2026, 12, 19, 21, 57, 6, tzinfo=dt.timezone(dt.timedelta(hours=-7))).timestamp())
        # PST is UTC-8; Vancouver has been on permanent UTC-7 since Nov 2026, so compare with a fixed offset.
        self.assertEqual(P.parse_time("2026-12-19 21:57:06 PST"), dt.datetime(2026, 12, 19, 21, 57, 6, tzinfo=dt.timezone(dt.timedelta(hours=-8))).timestamp())
        self.assertEqual(P.parse_time("2026-12-19 21:57:06 PDT"), P.parse_time("2026-12-19 21:57:06 MST"))

    def test_no_zone_is_pt(self):
        self.assertEqual(P.parse_time("2026-12-19 21:57:06"), P.parse_time("2026-12-19 21:57:06 MST"))

    def test_epoch_and_iso(self):
        self.assertEqual(P.parse_time(1797742579), 1797742579.0)
        self.assertEqual(P.parse_time("1797742579"), 1797742579.0)
        self.assertEqual(P.parse_time(1797742579000), 1797742579.0)
        self.assertEqual(P.parse_time("2026-12-20T05:57:06Z"), P.parse_time("2026-12-19 21:57:06 PST"))
        self.assertEqual(P.parse_time("2026-12-19T21:57:06-08:00"), P.parse_time("2026-12-19 21:57:06 PST"))

    def test_bad_time(self):
        for bad in [None, "", "yesterday", "2026-13-40 99:99:99", True, {}]:
            self.assertIsNone(P.parse_time(bad), bad)

    def test_pt_label(self):
        self.assertIsNotNone(P._parse_pt_label("Dec 19, 9:56 PM PT", year=2026))


# ---------------------------------------------------------------- verdicts
class TestVerdicts(unittest.TestCase):
    def test_scan_card_caption(self):
        self.assertEqual(P.level_from_text("🛡️ $CCAT [SOLANA] · Safety Score: 100/100 (LOOKS CLEAN) · costcocat.com"), "green")
        self.assertEqual(P.level_from_text("Safety Score: 65/100 (MIXED SIGNALS)"), "yellow")
        self.assertEqual(P.level_from_text("Safety Score: 45/100 (ELEVATED CAUTION)"), "red")
        self.assertEqual(P.level_from_text("Safety Score: 20/100 (HIGH CAUTION)"), "red")

    def test_scan_text_header(self):
        self.assertEqual(P.level_from_text("🛡️ Full Safety Report: $X 🐾\n📊 Safety Score: 87/100 — 🟢 Strong Safety…"), "green")

    def test_badges(self):
        self.assertEqual(P.level_from_text("🔎 EVM Safety Check\n🔴 Status: HIGH RISK / DANGER"), "red")
        self.assertEqual(P.level_from_text("🟡 Status: CAUTION / PARTIAL DATA"), "yellow")
        self.assertEqual(P.level_from_text("🟢 Status: LOWER RISK"), "green")
        self.assertIsNone(P.level_from_text("🧾 Caller Receipt · someone · costcocat.com"))

    def test_generic_levels(self):
        self.assertEqual(P.level_from_value("HIGH"), "red")
        self.assertEqual(P.level_from_value("MEDIUM"), "yellow")
        self.assertEqual(P.level_from_value("LOW"), "green")

    def test_targets(self):
        t = P.extract_targets("/scan %s and /wrapped %s and /evm %s" % (CCAT, SOL_WALLET, EVM))
        self.assertIn(CCAT, t)
        self.assertIn(SOL_WALLET, t)
        self.assertIn(EVM.lower(), t)


# ---------------------------------------------------------------- real bot formats
class TestRealFormats(TmpDir):
    def test_actions_log_records(self):
        st = P.ParseStats()
        e = P.parse_actions_record(json.loads(action(stamp(18), "scan_cmd", where="private", user_id=1)), st)
        self.assertEqual((e.kind, e.command), ("cmd", "scan"))
        e = P.parse_actions_record(json.loads(action(stamp(18), "p8c_cmd", cmd="tx", where="private")), st)
        self.assertEqual(e.command, "tx")
        e = P.parse_actions_record(json.loads(reply(stamp(18), "scan", "🛡️ $X [SOLANA] · Safety Score: 30/100 (HIGH CAUTION)", act="WOULD_sendPhoto", card=True)), st)
        self.assertEqual((e.kind, e.command, e.level, e.sub), ("reply", "scan", "red", "card"))
        e = P.parse_actions_record(json.loads(action(stamp(18), "red_flag_watch_queued", mint=CCAT, triggers=["severe_liq_drop"])), st)
        self.assertEqual((e.kind, e.level), ("redflag", "red"))

    def test_dry_run_skipped_by_default(self):
        st = P.ParseStats()
        rec = json.loads(action(stamp(18), "scan_cmd", dry_run=True))
        self.assertIsNone(P.parse_actions_record(rec, st))
        self.assertEqual(st.dry_run_skipped, 1)
        self.assertIsNotNone(P.parse_actions_record(rec, st, include_dry_run=True))

    def test_recent_jsonl(self):
        e = P.parse_recent_record(json.loads(recent(ts_pt(18), "/scan " + CCAT)))
        self.assertEqual(e.command, "scan")
        self.assertEqual(e.targets, [CCAT])
        self.assertIsNone(P.parse_recent_record(json.loads(recent(ts_pt(18), "gm everyone"))))
        self.assertIsNone(P.parse_recent_record(json.loads(recent(ts_pt(18), "/scan x", edited=True))))
        e = P.parse_recent_record(json.loads(recent(ts_pt(18), "/tx@CostcoCatBot abc")))
        self.assertEqual(e.command, "tx")

    def test_redflag_queue(self):
        e = P.parse_redflag_record(json.loads(redflag(ts_pt(18), triggers=("severe_liq_drop", "mint_auth_changed"))))
        self.assertEqual(e.categories, ["Big liquidity drop", "Mint authority changed"])
        self.assertEqual(e.level, "red")

    def test_detect_kind(self):
        self.assertEqual(P.detect_kind("actions.log", []), "actions")
        self.assertEqual(P.detect_kind("recent.jsonl", []), "recent")
        self.assertEqual(P.detect_kind("red_flags_watch_queue.jsonl", []), "redflags")
        self.assertEqual(P.detect_kind("x.jsonl", [recent(1, "/scan")]), "recent")

    @unittest.skipUnless(os.path.isdir(REAL_BOT), "real bot snapshot not on this box")
    def test_real_bot_snapshot(self):
        out = build_weekly_recap(log_dir=REAL_BOT, include_dry_run=True, now_ts=NOW)
        m = out["metrics"]
        self.assertEqual(m["lines_skipped"], 0)
        self.assertEqual(m["by_command"].get("scan"), 6)
        self.assertEqual(m["red_flags_queued"], 3)
        self.assertEqual(m["green_lower_risk"], 6)
        self.assertEqual(out["problems"], [])
        out2 = build_weekly_recap(log_dir=REAL_BOT, now_ts=NOW)
        self.assertEqual(out2["metrics"]["dry_run_skipped"], 93)


# ---------------------------------------------------------------- generic fallbacks
class TestGenericFormats(TmpDir):
    def test_generic_jsonl(self):
        p = self.write("custom.jsonl", [
            json.dumps({"timestamp": "2026-12-18T10:00:00-08:00", "command": "/evm", "verdict": "red", "address": EVM, "flags": ["honeypot"]}),
            json.dumps({"ts": ts_pt(18), "tool": "tx", "status": "yellow"}),
            json.dumps({"time": "2026-12-18 12:00:00", "cmd": "wrapped", "risk_label": "LOW", "wallet": SOL_WALLET}),
        ])
        m = compute_metrics({"extra": [p]}, now_ts=NOW)
        self.assertEqual(m["total_checks"], 3)
        self.assertEqual((m["red_verdicts"], m["yellow_cautions"], m["green_lower_risk"]), (1, 1, 1))
        self.assertEqual(m["unique_targets"], 2)

    def test_json_array(self):
        p = self.write("arr.json", [])
        with open(p, "w") as f:
            json.dump([{"ts": ts_pt(18), "command": "scan", "verdict": "green"}, {"ts": ts_pt(18), "command": "scan", "verdict": "red"}], f)
        m = compute_metrics({"extra": [p]}, now_ts=NOW)
        self.assertEqual(m["total_checks"], 2)
        self.assertEqual(m["red_verdicts"], 1)

    def test_pipe_delimited(self):
        p = self.write("export.txt", [
            "2026-12-18 10:00:00 PST | /scan | red | %s | honeypot" % CCAT,
            "2026-12-18 11:00:00 PST | /tx | yellow |",
            "2026-12-18 12:00:00 PST | evm | green | %s" % EVM,
            "2026-12-18 12:30:00 PST | redflags | red | %s | liquidity" % SOL_WALLET,
        ])
        m = compute_metrics({"extra": [p]}, now_ts=NOW)
        self.assertEqual(m["total_checks"], 3)
        self.assertEqual(m["red_flags_queued"], 1)
        self.assertEqual((m["red_verdicts"], m["yellow_cautions"], m["green_lower_risk"]), (1, 1, 1))
        self.assertEqual(m["lines_skipped"], 0)

    def test_plain_text(self):
        p = self.write("plain.log", [
            "2026-12-18 10:00:00 PST /scan done 🔴 HIGH RISK honeypot",
            "2026-12-18 10:05:00 PST /pegs 🟢 healthy",
        ])
        m = compute_metrics({"extra": [p]}, now_ts=NOW)
        self.assertEqual(m["total_checks"], 2)
        self.assertEqual(m["red_verdicts"], 1)
        self.assertEqual(m["green_lower_risk"], 1)


# ---------------------------------------------------------------- date windows
class TestWindows(TmpDir):
    def setUp(self):
        super().setUp()
        self.write("recent.jsonl", [recent(ts_pt(d), "/scan " + CCAT) for d in (5, 11, 12, 13, 18, 19)]
                   + [recent(ts_pt(20), "/scan " + CCAT)])

    def test_days(self):
        m = compute_metrics({"recent": os.path.join(self.d, "recent.jsonl")}, days=7, now_ts=NOW)
        self.assertEqual(m["total_checks"], 3)  # 13, 18, 19 (window starts Dec 12 10 PM PT); nothing from the future (20)

    def test_since_until_inclusive(self):
        m = compute_metrics({"recent": os.path.join(self.d, "recent.jsonl")}, since="2026-12-11", until="2026-12-13", now_ts=NOW)
        self.assertEqual(m["total_checks"], 3)
        self.assertEqual(m["window_label"], "Dec 11, 2026 to Dec 13, 2026 (PT)")

    def test_since_only_and_until_only(self):
        p = os.path.join(self.d, "recent.jsonl")
        self.assertEqual(compute_metrics({"recent": p}, since="2026-12-18", now_ts=NOW)["total_checks"], 2)
        self.assertEqual(compute_metrics({"recent": p}, until="2026-12-12", days=3, now_ts=NOW)["total_checks"], 2)

    def test_bad_dates(self):
        with self.assertRaises(ValueError):
            resolve_window(since="12/01/2026")
        with self.assertRaises(ValueError):
            resolve_window(since="2026-12-15", until="2026-12-10")

    def test_mst_stamp_boundary(self):
        # Bot stamps carry the box zone (MST = UTC-7 = Vancouver PT). 23:30 PST Dec 12 = 00:30 MST Dec 13 = Dec 13 PT.
        self.write("actions.log", [action("2026-12-13 00:30:00 MST", "scan_cmd"),
                                  action("2026-12-12 23:30:00 PST", "scan_cmd"),
                                  action("2026-12-12 23:30:00 MST", "scan_cmd")])
        p = os.path.join(self.d, "actions.log")
        self.assertEqual(compute_metrics({"actions": p}, since="2026-12-12", until="2026-12-12", now_ts=NOW)["total_checks"], 1)
        self.assertEqual(compute_metrics({"actions": p}, since="2026-12-13", until="2026-12-13", now_ts=NOW)["total_checks"], 2)


# ---------------------------------------------------------------- counting
class TestCounting(TmpDir):
    def test_no_double_count_cmd_and_reply(self):
        self.write("actions.log", [
            action(stamp(18), "scan_cmd", where="private"),
            reply(stamp(18), "scan", "🛡️ $X [SOLANA] · Safety Score: 90/100 (LOOKS CLEAN)", where="private", act="sendPhoto"),
            reply(stamp(18, 13), "scan", "🛡️ $Y [SOLANA] · Safety Score: 30/100 (HIGH CAUTION)", card=True, act="sendPhoto"),
            action(stamp(18, 13), "scan_card_fallback", error="x"),
            reply(stamp(18, 13), "scan", "🛡️ Full Safety Report: $Y 🐾\n📊 Safety Score: 30/100 — 🔴 Extreme Risk Signals"),
            action(stamp(18, 14), "p8c_cmd", cmd="fees", where="private"),
            reply(stamp(18, 14), "fees", "⛽ Fees", where="private"),
            reply(stamp(18, 15), "tx", "🔎 Tx check 🟡 Status: PARTIAL"),
            reply(stamp(18, 16), "wrapped", "🎁 Wrapped 🟢 Grade A"),
            reply(stamp(18, 17), "evm", "🔎 EVM 🟡 Status: CAUTION"),
            reply(stamp(18, 18), "pegs", "💵 🟢 Status: HEALTHY"),
            reply(stamp(18, 19), "funding", "⚡ 🟡 Status: CROWDED"),
        ])
        self.write("recent.jsonl", [recent(ts_pt(18), "/scan " + CCAT)])
        m = self.build()["metrics"]
        self.assertEqual(m["by_command"]["scan"], 2)
        self.assertEqual(m["by_command"]["fees"], 1)
        self.assertEqual(m["total_checks"], 8)
        self.assertEqual(m["count_source"], "actions.log")
        self.assertEqual(m["red_verdicts"], 1)
        self.assertEqual(m["green_lower_risk"], 3)
        self.assertEqual(m["yellow_cautions"], 3)

    def test_recent_fallback_when_actions_missing(self):
        self.write("recent.jsonl", [recent(ts_pt(18), "/scan " + CCAT), recent(ts_pt(18), "/wrapped " + SOL_WALLET),
                                    recent(ts_pt(18), "/help")])
        m = self.build()["metrics"]
        self.assertEqual(m["count_source"], "recent.jsonl")
        self.assertEqual(m["total_checks"], 2)
        self.assertIn("actions.log", m["files_missing"])

    def test_redflags_not_double_counted_with_actions(self):
        self.write("actions.log", [action(stamp(18), "red_flag_watch_queued", mint=CCAT, triggers=["severe_liq_drop"])])
        self.write("red_flags_watch_queue.jsonl", [redflag(ts_pt(18))])
        m = self.build()["metrics"]
        self.assertEqual(m["red_flags_queued"], 1)

    def test_redflags_from_actions_when_queue_missing(self):
        self.write("actions.log", [action(stamp(18), "red_flag_watch_queued", mint=CCAT, triggers=["severe_liq_drop"])])
        m = self.build()["metrics"]
        self.assertEqual(m["red_flags_queued"], 1)
        self.assertEqual(m["high_risk_caught"], 1)

    def test_top_categories(self):
        self.write("red_flags_watch_queue.jsonl", [redflag(ts_pt(18), triggers=("severe_liq_drop", "mint_auth_changed")),
                                                  redflag(ts_pt(17), triggers=("severe_liq_drop",))])
        self.write("actions.log", [reply(stamp(18), "evm", "🔎 EVM 🔴 honeypot can't sell")])
        m = self.build()["metrics"]
        self.assertEqual(m["top_categories"][0], ("Big liquidity drop", 2))


# ---------------------------------------------------------------- edge cases
class TestEdgeCases(TmpDir):
    def test_missing_files(self):
        out = self.build()
        m = out["metrics"]
        self.assertTrue(m["quiet"])
        self.assertEqual(len(m["files_missing"]), 3)
        self.assertIn("quiet week", out["telegram"])
        self.assertEqual(out["problems"], [])

    def test_missing_log_dir(self):
        out = build_weekly_recap(log_dir=os.path.join(self.d, "nope"), now_ts=NOW)
        self.assertTrue(out["metrics"]["quiet"])

    def test_empty_files_quiet_week_honest(self):
        self.write("actions.log", [])
        self.write("recent.jsonl", [])
        out = self.build()
        self.assertTrue(out["metrics"]["quiet"])
        self.assertIn("zero", out["telegram"])
        self.assertIn("No safety checks were logged", out["x"]["main"])
        self.assertNotRegex(out["telegram"], r"Safety checks run: [1-9]")

    def test_only_dry_run_is_quiet(self):
        self.write("actions.log", [action(stamp(18), "scan_cmd", dry_run=True)])
        out = self.build()
        self.assertTrue(out["metrics"]["quiet"])
        self.assertEqual(out["metrics"]["dry_run_skipped"], 1)
        self.assertIn("Dry-run test entries left out: 1", out["telegram"])

    def test_malformed_lines_skipped(self):
        self.write("actions.log", [
            action(stamp(18), "scan_cmd"),
            "{not json",
            "[1, 2, 3]",
            "garbage text line",
            json.dumps({"action": "scan_cmd"}),  # no time
            "",
            action(stamp(18), "scan_cmd"),
            '{"ts": "2026-12-18 12:00:00 PST", "action": ',
        ])
        self.write("recent.jsonl", ["{bad", recent(ts_pt(18), "/scan " + CCAT)])
        self.write("red_flags_watch_queue.jsonl", ["nope", redflag(ts_pt(18))])
        out = self.build()
        m = out["metrics"]
        self.assertEqual(m["lines_skipped"], 6)
        self.assertEqual(m["lines_no_time"], 1)
        self.assertEqual(m["by_command"]["scan"], 2)
        self.assertEqual(m["red_flags_queued"], 1)

    def test_binary_garbage_does_not_crash(self):
        with open(os.path.join(self.d, "actions.log"), "wb") as f:
            f.write(b"\xff\xfe\x00\x01\n" + action(stamp(18), "scan_cmd").encode() + b"\n")
        m = self.build()["metrics"]
        self.assertEqual(m["by_command"]["scan"], 1)
        self.assertEqual(m["lines_skipped"], 1)


# ---------------------------------------------------------------- secrets
class TestSecrets(TmpDir):
    SEED = "abandon ability able about above absent absorb abstract absurd abuse access accident"
    HEXKEY = "0x" + "a1b2c3d4" * 8
    SOLKEY = "5" + "Kq9x" * 21 + "abc"   # 88 base58 chars
    TGTOKEN = "123456789:" + "AAH" + "x" * 32

    def test_redact_secrets(self):
        for s in [self.SEED, self.HEXKEY, self.SOLKEY, self.TGTOKEN, "private_key=abc123", "seed phrase: hello",
                  "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi"]:
            r = redact_secrets("note " + s + " end")
            self.assertIn("[redacted]", r, s)
            self.assertNotIn(s, r, s)

    def test_public_addresses_kept_for_counting(self):
        s = "/scan %s /evm %s" % (CCAT, EVM)
        self.assertEqual(redact_secrets(s), s)

    def test_secrets_never_in_drafts(self):
        self.write("recent.jsonl", [
            recent(ts_pt(18), "/scan " + self.SEED),
            recent(ts_pt(18), "/wrapped " + self.HEXKEY),
            recent(ts_pt(18), self.TGTOKEN),
            recent(ts_pt(18), "/scan " + CCAT),
        ])
        self.write("actions.log", [reply(stamp(18), "scan", "🛡️ scanned " + self.SOLKEY + " 🟢 LOOKS CLEAN")])
        p = self.write("generic.jsonl", [json.dumps({"ts": ts_pt(18), "command": "scan", "verdict": "red",
                                                     "category": "honeypot " + self.HEXKEY, "mint": self.SEED})])
        out = self.build(extra=[p])
        blob = out["telegram"] + out["x"]["main"] + out["x"]["reply"] + json.dumps(out["metrics"])
        for s in [self.SEED, self.HEXKEY, self.SOLKEY, self.TGTOKEN, CCAT]:
            self.assertNotIn(s, blob, s)
        self.assertEqual(out["problems"], [])


# ---------------------------------------------------------------- drafts
class TestDrafts(TmpDir):
    def sample(self):
        self.write("actions.log", [
            reply(stamp(18), "scan", "🛡️ $A [SOLANA] · Safety Score: 30/100 (HIGH CAUTION) · honeypot", act="sendPhoto"),
            reply(stamp(18), "scan", "🛡️ $B [SOLANA] · Safety Score: 95/100 (LOOKS CLEAN)", act="sendPhoto"),
            reply(stamp(17), "tx", "🔎 Tx 🟡 CAUTION hidden approval"),
            reply(stamp(17), "evm", "🔎 EVM 🔴 HIGH RISK tax"),
        ])
        self.write("red_flags_watch_queue.jsonl", [redflag(ts_pt(16))])
        return self.build()

    def test_telegram_layout(self):
        out = self.sample()
        tg = out["telegram"]
        top, _, rest = tg.partition("── Technical Stats Breakdown ──")
        self.assertIn("Safety checks run: 4", top)
        self.assertIn("High-risk traps caught: 3", top)
        self.assertIn("By command/tool", rest)
        self.assertIn("Not financial advice (NFA)", tg)
        self.assertIn("👍", tg)
        self.assertIn("(PT)", top)

    def test_x_main_limit_and_emojis(self):
        out = self.sample()
        x = out["x"]
        self.assertLessEqual(x["main_length"], 280)
        self.assertGreaterEqual(count_emojis(x["main"]), 3)
        self.assertNotIn("@", x["main"] + x["reply"])
        self.assertIn("NFA", x["main"])
        self.assertIn("Technical breakdown", x["reply"])

    def test_x_limit_with_huge_numbers(self):
        m = self.sample()["metrics"]
        m.update(total_checks=123456789012, high_risk_caught=987654321098, yellow_cautions=555555555555)
        x = format_x_draft(m)
        self.assertLessEqual(x["main_length"], 280)

    def test_x_weighted_length_counts_emoji_as_two(self):
        self.assertEqual(x_weighted_length("abc"), 3)
        self.assertEqual(x_weighted_length("🛡️"), 2)
        self.assertEqual(x_weighted_length("🟢"), 2)

    def test_voice_rules_all_drafts(self):
        outs = [self.sample()]
        shutil.rmtree(self.d)
        os.makedirs(self.d)
        outs.append(self.build())
        for o in outs:
            for t in (o["telegram"], o["x"]["main"], o["x"]["reply"]):
                self.assertEqual(find_banned_words(t), [], t)
                self.assertGreaterEqual(count_emojis(t), 3, t)
                self.assertIn("NFA", t)

    def test_check_drafts_catches_problems(self):
        bad = check_drafts("scam 😀", {"main": "@hi", "reply": "x", "main_length": 300})
        self.assertTrue(len(bad) >= 3)

    def test_banned_words_in_source_literals(self):
        pkg = os.path.join(ROOT, "weekly_safety_recap")
        for fn in os.listdir(pkg):
            if not fn.endswith(".py") or fn == "redact.py":
                continue
            with open(os.path.join(pkg, fn), encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    self.assertEqual(find_banned_words(node.value), [], (fn, node.value[:60]))

    def test_stdlib_only(self):
        allowed = set(sys.stdlib_module_names)
        pkg = os.path.join(ROOT, "weekly_safety_recap")
        for fn in os.listdir(pkg):
            if not fn.endswith(".py"):
                continue
            with open(os.path.join(pkg, fn), encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        self.assertIn(a.name.split(".")[0], allowed, (fn, a.name))
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    self.assertIn((node.module or "").split(".")[0], allowed, (fn, node.module))


# ---------------------------------------------------------------- CLI
class TestCLI(TmpDir):
    def run_cli(self, *args):
        with mock.patch("sys.stdout", new_callable=io.StringIO) as out, mock.patch("sys.stderr", new_callable=io.StringIO) as err:
            rc = cli_main(list(args))
        return rc, out.getvalue(), err.getvalue()

    def test_cli_text(self):
        self.write("recent.jsonl", [recent(ts_pt(18), "/scan " + CCAT)])
        rc, out, err = self.run_cli("--log-dir", self.d, "--since", "2026-12-13", "--until", "2026-12-19")
        self.assertEqual(rc, 0, err)
        self.assertIn("TELEGRAM WEEKLY RECAP DRAFT", out)
        self.assertIn("X WEEKLY RECAP DRAFT", out)
        self.assertIn("Safety checks run: 1", out)

    def test_cli_json_and_out_dir(self):
        self.write("recent.jsonl", [recent(ts_pt(18), "/scan " + CCAT)])
        od = os.path.join(self.d, "out")
        rc, out, err = self.run_cli("--log-dir", self.d, "--days", "3650", "--json", "--out-dir", od)
        self.assertEqual(rc, 0, err)
        data = json.loads(out)
        self.assertEqual(data["metrics"]["total_checks"], 1)
        for fn in ("telegram_draft.txt", "x_draft.txt", "metrics.json"):
            self.assertTrue(os.path.exists(os.path.join(od, fn)))

    def test_cli_bad_date(self):
        rc, out, err = self.run_cli("--log-dir", self.d, "--since", "bad")
        self.assertEqual(rc, 2)
        self.assertIn("YYYY-MM-DD", err)

    def test_cli_module_subprocess_missing_dir(self):
        r = subprocess.run([sys.executable, "-m", "weekly_safety_recap", "--log-dir", os.path.join(self.d, "missing")],
                           cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("quiet week", r.stdout)


if __name__ == "__main__":
    unittest.main()
