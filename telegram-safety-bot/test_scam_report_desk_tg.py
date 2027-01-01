#!/usr/bin/env python3
"""Scam Report Desk (/scamdesk, /reportscam, /isitscam, /scamqueue) tests. Offline, dry-run, temp state file.

Unit tests use a fake bot object; Integration tests drive the real bot.process() with Telegram calls mocked."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import sys  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from unittest import mock  # noqa: E402

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
import requests  # noqa: E402


def _blocked(*a, **k):
    raise RuntimeError("network blocked in test")


requests.sessions.Session.request = _blocked
import urllib.request  # noqa: E402
urllib.request.urlopen = _blocked
import atexit  # noqa: E402
import shutil  # noqa: E402

import dm_waiting  # noqa: E402
import scam_report_desk_tg as S  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="scam_desk_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
S.STATE_PATH = os.path.join(_TEST_DIR, "scam_desk.json")
S.TAP_GAP_SECONDS = 0.0
REAL_CFG = S.cfg
CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
SOL2 = "So11111111111111111111111111111111111111112"
SEED = ("abandon ability able about above absent absorb abstract absurd abuse access accident")


def test_cfg(**over):
    c = REAL_CFG()
    c.update({"mode": "public", "lookup_gap_seconds": 0, "min_seconds_between_reports": 0, "notify_gap_seconds": 0})
    c.update(over)
    return lambda: c


class FakeB:
    def __init__(self, admin=True, admins=(9001, 9002)):
        self.admin = admin
        self.admins = list(admins)
        self.acts, self.sent, self.logs = [], [], []

    def act(self, method, why, **p):
        self.acts.append((method, why, p))
        return {"ok": True, "result": {"message_id": 5}}

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "why": why, "chat_id": chat_id, "markup": reply_markup})
        return {"ok": True, "result": {"message_id": 6}}

    def is_privileged(self, msg):
        if callable(self.admin):
            return self.admin((msg.get("from") or {}).get("id"))
        return self.admin

    def admin_ids(self):
        return set(self.admins)

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def msg_thread(self, msg):
        return None

    def screen(self):
        for meth, _why, p in reversed(self.acts):
            if meth == "editMessageText":
                return p["text"], p.get("reply_markup")
        return None, None


_uid = [700000]


def new_uid():
    _uid[0] += 1
    return _uid[0]


def cb(uid, data, chat_type="private"):
    return {"id": "cb%d" % uid, "data": data, "from": {"id": uid, "first_name": "Tess", "username": "tess_secret_name"},
            "message": {"message_id": 50, "chat": {"id": uid, "type": chat_type}}}


def dm(uid, text):
    return {"message_id": 77, "from": {"id": uid, "first_name": "Tess", "username": "tess_secret_name"},
            "chat": {"id": uid, "type": "private"}, "text": text, "date": int(time.time())}


def buttons(markup):
    return [b.get("callback_data") or b.get("url") for row in (markup or {}).get("inline_keyboard", []) for b in row]


def answer(B, uid, text):
    """What guided_tools does when the member answers a desk prompt."""
    if not dm_waiting.take(uid, S.KEY):
        raise AssertionError("desk was not waiting for this member")
    try:
        return S.run(B, dm(uid, text), text, True)
    finally:
        dm_waiting.end_take(uid)


def report(B, uid, sub, target, reason="air", note=None):
    S.on_callback(B, cb(uid, "srd:rep"))
    S.on_callback(B, cb(uid, "srd:t:" + sub))
    answer(B, uid, target)
    S.on_callback(B, cb(uid, "srd:r:" + reason))
    if note is None:
        S.on_callback(B, cb(uid, "srd:skip"))
    else:
        answer(B, uid, note)
    S.on_callback(B, cb(uid, "srd:sub"))
    return B.screen()[0]


class Base(unittest.TestCase):
    def setUp(self):
        for p in (S.STATE_PATH, S.STATE_PATH + ".bak"):
            if os.path.exists(p):
                os.unlink(p)
        import glob as _g
        for p in _g.glob(S.STATE_PATH + ".corrupt-*"):
            os.unlink(p)
        S._broken["copied"] = None
        S._lookups.clear()
        S._last_tap.clear()
        self.p = mock.patch.object(S, "cfg", test_cfg())
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def state(self):
        return S._read()


class Parse(Base):
    def test_addresses(self):
        self.assertEqual(S.parse_target(CA), {"kind": "address", "chain": "sol", "key": CA})
        self.assertEqual(S.parse_target("0x" + "AB" * 20)["key"], "0x" + "ab" * 20)
        self.assertEqual(S.parse_target("https://etherscan.io/address/0x" + "ab" * 20)["key"], "0x" + "ab" * 20)
        self.assertEqual(S.parse_target("https://solscan.io/token/" + CA)["key"], CA)
        self.assertIn("error", S.parse_target("1" * 40 + "O"))

    def test_handles_and_social_links(self):
        self.assertEqual(S.parse_target("@Fake_Support")["key"], "fake_support")
        self.assertEqual(S.parse_target("https://t.me/Fake_Support")["kind"], "handle")
        self.assertEqual(S.parse_target("x.com/scammer123")["key"], "scammer123")
        self.assertIn("error", S.parse_target("https://t.me/+AbCdEf123"))
        self.assertIn("error", S.parse_target("https://t.me/joinchat"))

    def test_domains(self):
        t = S.parse_target("https://claim.evil-airdrop.xyz/connect?x=1")
        self.assertEqual((t["kind"], t["key"], t["host"]), ("domain", "evil-airdrop.xyz", "claim.evil-airdrop.xyz"))
        self.assertEqual(S.parse_target("www.scam.com")["key"], "scam.com")
        self.assertEqual(S.parse_target("phantom-claim.vercel.app")["key"], "phantom-claim.vercel.app")
        self.assertEqual(S.parse_target("c0stcocat\u3002com")["key"], "c0stcocat.com")
        self.assertTrue(S.parse_target("xn--e1awd7f.com")["key"].startswith("xn--"))
        self.assertIn("error", S.parse_target("two things.com"))
        self.assertIn("error", S.parse_target("ftp://x.com"))
        self.assertIn("error", S.parse_target(""))
        self.assertIn("error", S.parse_target("a" * 400 + ".com"))


class Lookup(Base):
    def look(self, raw, admin=False):
        B = FakeB(admin=admin)
        text, kb = S.do_lookup(B, new_uid(), raw, admin)
        return text, kb

    def test_official(self):
        for raw in (CA, "costcocat.com", "https://www.costcocat.com/x", "@early4lph4", "@CostcopussycatCCAT_bot"):
            text, kb = self.look(raw)
            self.assertIn("\u2705 This is", text, raw)
            self.assertNotIn("srd:rl", buttons(kb), raw)

    def test_lookalikes_are_red(self):
        for raw in ("c0stcocat.com", "pumpp.fun", "phantom-wallet-verify.com", "@earIy4lph4"):   # L2: weak handle look-alikes are yellow
            text, kb = self.look(raw)
            self.assertIn("LIKELY SCAM", text, raw)
            self.assertIn("srd:rl", buttons(kb), raw)

    def test_phishing_feed_hit(self):
        text, _kb = self.look("0-chain.com")
        self.assertIn("phishing and wallet-drainer domain list", text)

    def test_red_flag_alert(self):
        mint = next(iter(S.redflags()))
        text, _kb = self.look(mint)
        self.assertIn("Red Flag Alert", text)
        self.assertIn("LIKELY SCAM", text)

    def test_nothing_found_has_caveat(self):
        for raw in ("some-random-unknown-site-4821.com", SOL2, "@just_a_normal_person"):
            text, _kb = self.look(raw)
            self.assertIn("NOT proof it's safe", text, raw)
            self.assertNotIn("LIKELY SCAM", text, raw)

    def test_big_platform_is_yellow(self):
        text, _kb = self.look("https://google.com/forms/x")
        self.assertIn("BE CAREFUL", text)
        self.assertIn("big public platform", text)

    def test_links_are_defanged(self):
        text, _kb = self.look("evil-claim-site.xyz")
        self.assertIn("evil-claim-site[.]xyz", text)
        self.assertNotIn("evil-claim-site.xyz", text)

    def test_lookup_rate_limit(self):
        with mock.patch.object(S, "cfg", test_cfg(lookup_gap_seconds=0, lookups_per_hour=2)):
            B, uid = FakeB(), new_uid()
            S.do_lookup(B, uid, "a-site.com", False)
            S.do_lookup(B, uid, "b-site.com", False)
            text, _ = S.do_lookup(B, uid, "c-site.com", False)
        self.assertIn("hourly check limit", text)
        with mock.patch.object(S, "cfg", test_cfg(lookup_gap_seconds=30)):
            uid = new_uid()
            S.do_lookup(B, uid, "a-site.com", False)
            text, _ = S.do_lookup(B, uid, "b-site.com", False)
        self.assertIn("every few seconds", text)


class ReportFlow(Base):
    def test_full_flow_approve(self):
        B = FakeB(admin=lambda u: u in (9001, 9002))
        uid = new_uid()
        text = report(B, uid, "u", "https://claim-ccat-airdrop.xyz/connect", "air", "DM'd me, see https://claim-ccat-airdrop.xyz @helper")
        self.assertIn("Report #1 sent", text)
        d = self.state()
        r = d["reports"]["1"]
        self.assertEqual((r["kind"], r["key"], r["status"], r["reporters"]), ("domain", "claim-ccat-airdrop.xyz", "pending", [uid]))
        # admins were pinged, the reporter was not
        pings = [s for s in B.sent if s["why"] == "scamdesk:notify_admin"]
        self.assertEqual(sorted(s["chat_id"] for s in pings), [9001, 9002])
        # queue screen: defanged target and note, no names
        S.on_callback(B, cb(9001, "srd:q"))
        q, kb = B.screen()
        self.assertIn("Report #1", q)
        self.assertIn("claim-ccat-airdrop[.]xyz", q)
        self.assertNotIn("claim-ccat-airdrop.xyz", q)
        self.assertNotIn("@helper", q)
        self.assertNotIn("Tess", q)
        self.assertIn("srd:ap:1", buttons(kb))
        S.on_callback(B, cb(9001, "srd:ap:1"))
        d = self.state()
        self.assertEqual(d["reports"]["1"]["status"], "approved")
        self.assertIn("claim-ccat-airdrop.xyz", d["blocklist"])
        self.assertEqual(d["rep"][str(uid)]["ok"], 1)
        self.assertTrue(any(s["chat_id"] == uid and "approved" in s["text"] for s in B.sent))
        # second admin taps the same button: no double decision
        S.on_callback(B, cb(9002, "srd:rj:1"))
        self.assertEqual(self.state()["reports"]["1"]["status"], "approved")
        # lookups now say blocklist (also for a subdomain), admins get a remove button
        text, kb = S.do_lookup(B, new_uid(), "https://www.claim-ccat-airdrop.xyz/x", False)
        self.assertIn("community blocklist", text)
        self.assertNotIn("srd:rl", buttons(kb))
        text, kb = S.do_lookup(B, 9001, "claim-ccat-airdrop.xyz", True)
        self.assertIn("srd:rm:1", buttons(kb))
        # reporting it again is refused
        text = report(B, new_uid(), "u", "claim-ccat-airdrop.xyz")
        self.assertIn("already on the community blocklist", " ".join(s["text"] for s in B.sent[-2:]))
        # remove
        S.on_callback(B, cb(9001, "srd:rmy:1"))
        self.assertNotIn("claim-ccat-airdrop.xyz", self.state()["blocklist"])
        self.assertFalse([x for x in B.logs if x[0] == "scamdesk_error"], B.logs)

    def test_privacy_only_ids(self):
        B = FakeB()
        report(B, new_uid(), "h", "@fake_ccat_helpdesk", "sup")
        with open(S.STATE_PATH, encoding="utf-8") as f:
            raw = f.read()
        self.assertNotIn("Tess", raw)
        self.assertNotIn("tess_secret_name", raw)
        self.assertEqual(oct(os.stat(S.STATE_PATH).st_mode & 0o777), "0o600")

    def test_dedupe_and_repeat(self):
        B = FakeB(admin=False)
        a, b = new_uid(), new_uid()
        report(B, a, "w", SOL2, "drn")
        text = report(B, b, "w", SOL2, "sup", "he took my sol")
        self.assertIn("added your report to #1", text)
        text = report(B, b, "w", SOL2, "sup")
        self.assertIn("already reported this one", text)
        r = self.state()["reports"]["1"]
        self.assertEqual(r["reporters"], [a, b])
        self.assertEqual(sorted(r["reasons"]), ["drn", "sup"])
        self.assertEqual(len(self.state()["reports"]), 1)

    def test_official_and_big_platform_not_reportable(self):
        B = FakeB(admin=False)
        for sub, tgt in (("c", CA), ("u", "costcocat.com"), ("h", "@early4lph4"), ("u", "google.com"), ("u", "pump.fun")):
            uid = new_uid()
            S.on_callback(B, cb(uid, "srd:t:" + sub))
            answer(B, uid, tgt)
            self.assertTrue(B.sent[-1]["why"] == "private:scamdesk:not_reportable", (tgt, B.sent[-1]))
        self.assertEqual(self.state()["reports"], {})

    def test_daily_limit_and_gap(self):
        B = FakeB(admin=False)
        uid = new_uid()
        with mock.patch.object(S, "cfg", test_cfg(max_reports_per_day=2)):
            report(B, uid, "u", "scam-one.xyz")
            report(B, uid, "u", "scam-two.xyz")
            text = report(B, uid, "u", "scam-three.xyz")
        self.assertIn("today's report limit (2)", text)
        uid = new_uid()
        with mock.patch.object(S, "cfg", test_cfg(min_seconds_between_reports=120)):
            report(B, uid, "u", "scam-four.xyz")
            text = report(B, uid, "u", "scam-five.xyz")
        self.assertIn("wait a minute", text)

    def test_queue_cap(self):
        B = FakeB(admin=False)
        with mock.patch.object(S, "cfg", test_cfg(max_pending=1)):
            report(B, new_uid(), "u", "scam-a.xyz")
            text = report(B, new_uid(), "u", "scam-b.xyz")
        self.assertIn("queue is full", text)

    def test_reject_block_and_reputation(self):
        B = FakeB(admin=lambda u: u == 9001)
        uid = new_uid()
        report(B, uid, "u", "not-a-scam-really.com")
        S.on_callback(B, cb(9001, "srd:bk:1"))
        d = self.state()
        self.assertEqual(d["reports"]["1"]["status"], "rejected")
        self.assertTrue(d["rep"][str(uid)]["blocked"])
        self.assertTrue(any(s["chat_id"] == uid and "didn't add it" in s["text"] for s in B.sent))
        text = report(B, uid, "u", "another-one.com")
        self.assertIn("Reporting is switched off", text)

    def test_trust_levels(self):
        self.assertEqual(S.trust({"ok": 3, "rej": 1}), "trusted")
        self.assertEqual(S.trust({"ok": 0, "rej": 3}), "low")
        self.assertEqual(S.trust({}), "new")
        self.assertEqual(S.trust({"ok": 1, "rej": 1}), "new")   # N1: regular also needs desk age
        self.assertEqual(S.trust({"ok": 1, "rej": 1, "since": time.time() - 8 * 86400}), "normal")
        self.assertEqual(S.trust({"ok": 9, "blocked": True}), "blocked")

    def test_low_trust_limit(self):
        B = FakeB(admin=False)
        uid = new_uid()
        S._tx(lambda d: S._rep(d, uid).update({"rej": 4}))
        report(B, uid, "u", "low-1.xyz")
        text = report(B, uid, "u", "low-2.xyz")
        self.assertIn("today's report limit (1)", text)

    def test_need_more_info_round_trip(self):
        B = FakeB(admin=lambda u: u == 9001)
        uid = new_uid()
        report(B, uid, "h", "@fake_admin_ccat", "sup")
        S.on_callback(B, cb(9001, "srd:mi:1"))
        self.assertEqual(self.state()["reports"]["1"]["status"], "needs_info")
        ask = [s for s in B.sent if s["chat_id"] == uid and s["why"] == "scamdesk:notify_more_info"]
        self.assertTrue(ask and "srd:info:1" in buttons(ask[0]["markup"]))
        self.assertIn("Never send your seed phrase", ask[0]["text"])
        S.on_callback(B, cb(uid, "srd:info:1"))
        answer(B, uid, "He messaged me in the group pretending to be an admin")
        r = self.state()["reports"]["1"]
        self.assertEqual(r["status"], "pending")
        self.assertIn("pretending to be an admin", r["notes"][-1]["text"])
        # someone else can't add info
        S.on_callback(B, cb(new_uid(), "srd:info:1"))
        self.assertIn("isn't waiting", B.acts[-1][2].get("text", ""))

    def test_non_admin_cannot_decide(self):
        B = FakeB(admin=False)
        uid = new_uid()
        report(B, uid, "u", "scam-x.xyz")
        S.on_callback(B, cb(uid, "srd:ap:1"))
        self.assertEqual(B.acts[-1][2].get("text"), "Admins only.")
        self.assertEqual(self.state()["reports"]["1"]["status"], "pending")
        S.on_callback(B, cb(uid, "srd:q"))
        self.assertEqual(B.acts[-1][2].get("text"), "Admins only.")

    def test_expired_form_buttons(self):
        B = FakeB(admin=False)
        uid = new_uid()
        S.on_callback(B, cb(uid, "srd:r:air"))
        self.assertIn("expired", B.acts[-1][2].get("text", ""))
        S.on_callback(B, cb(uid, "srd:sub"))
        self.assertIn("expired", B.acts[-1][2].get("text", ""))
        S.on_callback(B, cb(uid, "srd:zz"))
        self.assertIn("expired", B.acts[-1][2].get("text", ""))

    def test_bad_target_retries_then_stops(self):
        B = FakeB(admin=False)
        uid = new_uid()
        S.on_callback(B, cb(uid, "srd:t:w"))
        answer(B, uid, "hello there")
        answer(B, uid, "nope nope")
        answer(B, uid, "still no")
        self.assertIn("Let's stop here", B.sent[-1]["text"])
        self.assertIsNone(dm_waiting.current(uid))

    def test_note_is_trimmed_and_cleaned(self):
        B = FakeB(admin=False)
        uid = new_uid()
        with mock.patch.object(S, "cfg", test_cfg(note_max_chars=20)):
            report(B, uid, "u", "trim-me.xyz", "oth", "x" * 50 + "\u202e")
        note = self.state()["reports"]["1"]["notes"][0]["text"]
        self.assertEqual(note, "x" * 20)

    def test_report_from_lookup(self):
        B = FakeB(admin=False)
        uid = new_uid()
        S.do_lookup(B, uid, "@fake_support_team", False)
        S.on_callback(B, cb(uid, "srd:rl"))
        self.assertIn("Reporting: \uFF20fake_support_team", B.screen()[0])
        S.on_callback(B, cb(uid, "srd:r:sup"))
        S.on_callback(B, cb(uid, "srd:skip"))
        S.on_callback(B, cb(uid, "srd:sub"))
        self.assertIn("Report #1 sent", B.screen()[0])


class Access(Base):
    def test_admins_mode_blocks_members(self):
        with mock.patch.object(S, "cfg", test_cfg(mode="admins")):
            B = FakeB(admin=False)
            self.assertFalse(S.run(B, dm(5, "/scamdesk"), "", True))
            S.on_callback(B, cb(5, "srd:rep"))
            self.assertIn("switched off", B.acts[-1][2].get("text", ""))
            self.assertFalse(S.handles("scamdesk") and S.allowed(B, {"id": 5}))
        with mock.patch.object(S, "cfg", test_cfg(mode="off")):
            self.assertFalse(S.handles("scamdesk"))

    def test_group_only_button(self):
        B = FakeB()
        msg = {"message_id": 3, "from": {"id": 9001}, "chat": {"id": -100, "type": "supergroup"}, "text": "/isitscam evil.com"}
        self.assertTrue(S.run(B, msg, "evil.com", False))
        self.assertEqual(len(B.sent), 1)
        urls = buttons(B.sent[0]["markup"])
        self.assertEqual(urls, ["https://t.me/CostcopussycatCCAT_bot?start=scamdesk"])
        self.assertNotIn("SCAM", B.sent[0]["text"].replace("Scam Report", ""))
        S.on_callback(B, cb(9001, "srd:home", chat_type="supergroup"))
        self.assertTrue(B.acts[-1][2].get("url", "").endswith("start=scamdesk"))

    def test_secret_refused(self):
        B = FakeB()
        self.assertTrue(S.run(B, dm(5, "/isitscam " + SEED), SEED, True))
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts))
        self.assertIn("STOP", B.sent[-1]["text"])
        self.assertFalse(os.path.exists(S.STATE_PATH) and SEED in open(S.STATE_PATH).read())

    def test_home_admin_has_queue(self):
        B = FakeB(admin=True)
        S.run(B, dm(9001, "/scamdesk"), "", True)
        self.assertIn("srd:q", buttons(B.sent[-1]["markup"]))
        B = FakeB(admin=False)
        S.run(B, dm(5, "/scamdesk"), "", True)
        self.assertNotIn("srd:q", buttons(B.sent[-1]["markup"]))
        self.assertIn("never", B.sent[-1]["text"].lower())

    def test_redact_for_log(self):
        self.assertEqual(S.redact_for_log("/isitscam evil.com"), "/isitscam [input not logged]")
        self.assertIsNone(S.redact_for_log("/isitscam"))
        self.assertIsNone(S.redact_for_log("hello"))

    def test_corrupt_state_moved_aside(self):
        with open(S.STATE_PATH, "w") as f:
            f.write("{broken")
        d = S._read()
        self.assertEqual(d["reports"], {})
        self.assertTrue(any(n.startswith("scam_desk.json.corrupt-") for n in os.listdir(_TEST_DIR)))


class Integration(unittest.TestCase):
    """Through the real bot.process(): commands, /start deep link, group command, prompts, buttons, secret guard."""

    @classmethod
    def setUpClass(cls):
        import bot
        cls.bot = bot
        for name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
            if not hasattr(bot, name):
                raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % name)
            setattr(bot, name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, name))))
        import features
        features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")

    def setUp(self):
        for p in (S.STATE_PATH, S.STATE_PATH + ".bak"):
            if os.path.exists(p):
                os.unlink(p)
        import glob as _g
        for p in _g.glob(S.STATE_PATH + ".corrupt-*"):
            os.unlink(p)
        S._broken["copied"] = None
        S._lookups.clear()
        self.p = mock.patch.object(S, "cfg", test_cfg(mode="admins"))
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def drive(self, upd, privileged):
        bot = self.bot
        acts, sent = [], []
        with mock.patch.object(bot, "is_privileged", return_value=privileged), \
                mock.patch.object(bot, "admin_ids", return_value={9001}), \
                mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_, k)) or {"ok": True}), \
                mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why, k)) or {"ok": True}), \
                mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api", k)) or {"ok": True, "result": {}}):
            bot.process({}, upd)
        return acts, sent

    def msg(self, text, uid=None, private=True, privileged=True):
        uid = uid or new_uid()
        m = {"message_id": uid, "from": {"id": uid, "first_name": "t"},
             "chat": {"id": uid if private else self.bot.CHAT_ID, "type": "private" if private else "supergroup"},
             "text": text, "date": int(time.time())}
        if text.startswith("/"):
            m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
        return self.drive({"update_id": new_uid(), "message": m}, privileged)

    def tap(self, uid, data, privileged=True):
        return self.drive({"update_id": new_uid(), "callback_query": cb(uid, data)}, privileged)

    def test_admin_dm_commands_and_start_link(self):
        for text in ("/scamdesk", "/start scamdesk"):
            _acts, sent = self.msg(text)
            self.assertTrue(any(S.NAME in t and "srd:q" in buttons(k.get("reply_markup")) for _w, t, k in sent), (text, sent))
        _acts, sent = self.msg("/scamqueue")
        self.assertTrue(any("Review queue" in t for _w, t, _k in sent), sent)

    def test_non_admin_gets_nothing_while_admins_only(self):
        _acts, sent = self.msg("/scamdesk", privileged=False)
        self.assertFalse(any(S.NAME in t for _w, t, _k in sent), sent)
        _acts, sent = self.msg("/isitscam c0stcocat.com", privileged=False)
        self.assertFalse(any("LIKELY SCAM" in t for _w, t, _k in sent), sent)

    def test_dm_isitscam(self):
        _acts, sent = self.msg("/isitscam c0stcocat.com")
        self.assertTrue(any("LIKELY SCAM" in t for _w, t, _k in sent), sent)
        uid = new_uid()
        self.msg("/isitscam", uid=uid)
        _acts, sent = self.msg("some-random-unknown-site-4821.com", uid=uid)
        self.assertTrue(any("NOT proof it's safe" in t for _w, t, _k in sent), sent)

    def test_group_command_only_button(self):
        _acts, sent = self.msg("/isitscam@CostcopussycatCCAT_bot", private=False)
        mine = [(w, t, k) for w, t, k in sent if w == "command:/scamdesk:group"]
        self.assertEqual(len(mine), 1, sent)
        self.assertEqual(buttons(mine[0][2].get("reply_markup")), ["https://t.me/CostcopussycatCCAT_bot?start=scamdesk"])

    def test_full_report_through_bot(self):
        uid = new_uid()
        self.tap(uid, "srd:rep")
        self.tap(uid, "srd:t:u")
        self.msg("https://ccat-airdrop-claim.xyz/connect", uid=uid)
        self.tap(uid, "srd:r:air")
        _acts, sent = self.msg("saw it in a DM from a fake admin", uid=uid)
        self.assertTrue(any("Ready to send?" in t for _w, t, _k in sent), sent)
        acts, sent = self.tap(uid, "srd:sub")
        self.assertTrue(any(a[0] == "editMessageText" and "Report #1 sent" in a[2]["text"] for a in acts), acts)
        self.assertTrue(any(k.get("chat_id") == 9001 and w == "scamdesk:notify_admin" for w, _t, k in sent), sent)
        acts, sent = self.tap(9001, "srd:ap:1")
        self.assertIn("ccat-airdrop-claim.xyz", S._read()["blocklist"])
        self.assertFalse([a for a in acts if "scamdesk_error" in str(a)], acts)
        _acts, sent = self.msg("/isitscam ccat-airdrop-claim.xyz")
        self.assertTrue(any("community blocklist" in t for _w, t, _k in sent), sent)

    def test_seed_phrase_as_note_is_deleted_not_stored(self):
        uid = new_uid()
        self.tap(uid, "srd:t:h")
        self.msg("@fake_helper_bot", uid=uid)
        self.tap(uid, "srd:r:sup")
        acts, sent = self.msg(SEED, uid=uid)
        self.assertTrue(any("STOP" in t for _w, t, _k in sent), sent)
        self.assertFalse(any("Ready to send?" in t for _w, t, _k in sent), sent)
        with open(S.STATE_PATH, encoding="utf-8") as f:
            self.assertNotIn("abandon ability", f.read())

    def test_menu_button_admins_only_private(self):
        import free_tools_menu as M
        for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
            self.assertNotIn("scamdesk:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
        found = [(c, b.get("text")) for c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                 if b.get("callback_data") == "scamdesk:open"]
        self.assertEqual(found, [("safety", "\U0001F6A8 Scam Report Desk")], found)

    def test_menu_open_button_deep_links(self):
        acts, _sent = self.tap(new_uid(), "scamdesk:open")
        self.assertTrue(any(a[0] == "answerCallbackQuery" and a[2].get("url", "").endswith("start=scamdesk") for a in acts), acts)


# ======================= Kepler #2 review fixes (Dec 30 2026) =======================
import glob as _glob  # noqa: E402

DEV_W = "GPSn5yrQYnXfpWBi4jNLPkihzE92SuJtick6uL2o12a7"


def put_report(rid, target, reporters, status="pending", kind=None, notes=None, **extra):
    t = S.parse_target(target)
    if "error" in t:
        raise AssertionError(t)

    def f(d):
        r = {"id": rid, "kind": kind or t["kind"], "sub": "u", "key": t["key"], "host": t.get("host"),
             "reasons": ["air"], "notes": notes or [], "reporters": list(reporters), "status": status,
             "created": time.time(), "updated": time.time()}
        r.update(extra)
        d["reports"][str(rid)] = r
        d["next_id"] = max(int(d.get("next_id", 1)), rid + 1)
    S._tx(f)


def screen_rid(B):
    _t, kb = B.screen()
    for b in buttons(kb):
        if b and b.startswith("srd:ap:"):
            return int(b.split(":")[2])
    return None


class ReviewFixes(Base):
    ADMIN = 9001

    def adminB(self):
        return FakeB(admin=lambda u: u == self.ADMIN)

    # ---- M1 ----
    def test_m1_needs_info_stays_reachable_in_queue(self):
        B = self.adminB()
        for i, tgt in enumerate(("mi-a.xyz", "mi-b.xyz", "mi-c.xyz"), start=1):
            put_report(i, tgt, [new_uid()])
        S.on_callback(B, cb(self.ADMIN, "srd:mi:1"))
        self.assertEqual(self.state()["reports"]["1"]["status"], "needs_info")
        S.on_callback(B, cb(self.ADMIN, "srd:q"))
        seen = []
        for _ in range(3):
            rid = screen_rid(B)
            seen.append(rid)
            S.on_callback(B, cb(self.ADMIN, "srd:nx:%d" % rid))
        self.assertEqual(sorted(seen), [1, 2, 3])
        # the needs_info report can still be decided
        S.on_callback(B, cb(self.ADMIN, "srd:rj:1"))
        self.assertEqual(self.state()["reports"]["1"]["status"], "rejected")

    def test_m1_needs_info_times_out_back_to_pending(self):
        put_report(1, "mi-timeout.xyz", [new_uid()], status="needs_info", info_asked=time.time() - 73 * 3600)
        put_report(2, "mi-fresh.xyz", [new_uid()], status="needs_info", info_asked=time.time() - 3600)
        d = S._read()
        self.assertEqual(d["reports"]["1"]["status"], "pending")
        self.assertTrue(d["reports"]["1"].get("info_timed_out"))
        self.assertEqual(d["reports"]["2"]["status"], "needs_info")

    def test_m1_joiner_of_needs_info_gets_add_info(self):
        B = FakeB(admin=False)
        a, b = new_uid(), new_uid()
        put_report(1, "mi-join.xyz", [a], status="needs_info", info_asked=time.time())
        text = report(B, b, "u", "mi-join.xyz", "air")
        self.assertIn("added your report to #1", text)
        self.assertIn("srd:info:1", buttons(B.screen()[1]))
        self.assertEqual(self.state()["reports"]["1"]["status"], "needs_info")
        c = new_uid()
        report(B, c, "u", "mi-join.xyz", "air", "here is the tx link")
        self.assertEqual(self.state()["reports"]["1"]["status"], "pending")

    # ---- M2 ----
    def test_m2_next_visits_every_report(self):
        B = self.adminB()
        for i in range(1, 5):
            put_report(i, "nx-%d.xyz" % i, [new_uid()])
        S.on_callback(B, cb(self.ADMIN, "srd:q"))
        seen = [screen_rid(B)]
        for _ in range(5):
            S.on_callback(B, cb(self.ADMIN, "srd:nx:%d" % seen[-1]))
            seen.append(screen_rid(B))
        self.assertEqual(seen, [1, 2, 3, 4, 1, 2])

    # ---- M3 ----
    def test_m3_protected_never_approved_and_official_wins(self):
        B = self.adminB()
        with mock.patch.object(S, "cfg", test_cfg(protected_addresses=[DEV_W])):
            for i, tgt in enumerate((CA, "costcocat.com", "@early4lph4", DEV_W, "google.com", "vercel.app"), start=1):
                put_report(i, tgt, [new_uid()])
                S.on_callback(B, cb(self.ADMIN, "srd:ap:%d" % i))
                d = self.state()
                self.assertEqual(d["reports"][str(i)]["status"], "pending", tgt)
                self.assertEqual(d["blocklist"], {}, tgt)
                self.assertIn("Not approved", " ".join(str(p.get("text", "")) for _m, _w, p in B.acts[-3:]) + B.screen()[0], tgt)
            # an old blocklist entry on the official contract (e.g. filed before protection) never makes it a scam
            def f(d):
                d["blocklist"][CA] = {"id": 99, "kind": "address", "key": CA, "reasons": ["rug"], "added": time.time()}
            S._tx(f)
            text, verdict, off, _bl = S.lookup_text(S._read(), S.parse_target(CA), S.cfg())
            self.assertEqual(verdict, "official")
            self.assertNotIn("LIKELY SCAM", text)
            self.assertIn("hacked, contact an admin", text)

    # ---- M4 ----
    def test_m4_single_pending_report_not_public(self):
        a, b, tr = new_uid(), new_uid(), new_uid()
        put_report(1, "pending-one.xyz", [a])
        t = S.parse_target("pending-one.xyz")
        text, verdict, _o, _b = S.lookup_text(S._read(), t, S.cfg())
        self.assertNotIn("waiting for admin review", text)
        self.assertEqual(verdict, "none")
        text, _v, _o, _b = S.lookup_text(S._read(), t, S.cfg(), admin=True)
        self.assertIn("waiting for admin review", text)
        # two reporters, none trusted: still not public
        put_report(2, "pending-two.xyz", [a, b])
        _t, verdict, _o, _b = S.lookup_text(S._read(), S.parse_target("pending-two.xyz"), S.cfg())
        self.assertEqual(verdict, "none")
        # two reporters including a trusted one: public caution
        S._tx(lambda d: S._rep(d, tr).update({"ok": 3}))
        put_report(3, "pending-three.xyz", [a, tr])
        text, verdict, _o, _b = S.lookup_text(S._read(), S.parse_target("pending-three.xyz"), S.cfg())
        self.assertEqual(verdict, "yellow")
        self.assertIn("2 member reports waiting", text)

    def test_m4_protected_wallets_from_config(self):
        with mock.patch.object(S, "cfg", test_cfg(protected_addresses=[DEV_W])):
            text, kb = S.do_lookup(FakeB(admin=False), new_uid(), DEV_W, False)
            self.assertIn("official Costco Cat wallet", text)
            self.assertNotIn("srd:rl", buttons(kb))
            why = S._check_reportable(S.parse_target(DEV_W), S.cfg(), S._read())
            self.assertIn("official Costco Cat wallet", why)

    # ---- M5 ----
    def test_m5_silent_joiners_get_no_credit(self):
        B = self.adminB()
        a, b, c = new_uid(), new_uid(), new_uid()
        report(B, a, "u", "farm-me.xyz")
        report(B, b, "u", "farm-me.xyz")
        report(B, c, "u", "farm-me.xyz", "air", "I saw it in a DM too")
        S.on_callback(B, cb(self.ADMIN, "srd:ap:1"))
        rep = self.state()["rep"]
        self.assertEqual(rep[str(a)]["ok"], 1)
        self.assertEqual(rep.get(str(b), {}).get("ok", 0), 0)
        self.assertEqual(rep[str(c)]["ok"], 1)
        self.assertEqual(S.trust(rep.get(str(b))), "new")

    # ---- L1 ----
    def test_l1_bare_shared_roots_refused(self):
        for root in ("vercel.app", "github.io", "netlify.app", "pages.dev"):
            why = S._check_reportable(S.parse_target(root), S.cfg(), S._read())
            self.assertTrue(why and "shared hosting" in why, (root, why))
        self.assertIsNone(S._check_reportable(S.parse_target("fake-claim.vercel.app"), S.cfg(), S._read()))
        def f(d):
            d["blocklist"]["vercel.app"] = {"id": 5, "kind": "domain", "key": "vercel.app", "added": time.time()}
        S._tx(f)
        self.assertIsNone(S._blocklist_hit(S._read(), S.parse_target("innocent-site.vercel.app")))
        self.assertIsNotNone(S._blocklist_hit(S._read(), S.parse_target("vercel.app")))

    # ---- L2 ----
    def test_l2_weak_handle_lookalike_is_yellow(self):
        for raw in ("@costcopussycat_fan", "@early4lph4_support"):
            text, _kb = S.do_lookup(FakeB(admin=False), new_uid(), raw, False)
            self.assertNotIn("LIKELY SCAM", text, raw)
            self.assertIn("BE CAREFUL", text, raw)
        text, _kb = S.do_lookup(FakeB(admin=False), new_uid(), "@earIy4lph4", False)
        self.assertIn("LIKELY SCAM", text)

    # ---- L3 ----
    def test_l3_block_only_with_single_reporter(self):
        B = self.adminB()
        a, b = new_uid(), new_uid()
        put_report(1, "multi-rep.xyz", [a, b])
        S.on_callback(B, cb(self.ADMIN, "srd:q"))
        self.assertNotIn("srd:bk:1", buttons(B.screen()[1]))
        S.on_callback(B, cb(self.ADMIN, "srd:bk:1"))
        d = self.state()
        self.assertEqual(d["reports"]["1"]["status"], "pending")
        self.assertFalse(d["rep"].get(str(a), {}).get("blocked", False))
        put_report(2, "single-rep.xyz", [b])
        S.on_callback(B, cb(self.ADMIN, "srd:bk:2"))
        self.assertTrue(self.state()["rep"][str(b)]["blocked"])

    # ---- L4 ----
    def test_l4_kind_mismatch_never_matches(self):
        def f(d):
            d["blocklist"]["same_name_x"] = {"id": 7, "kind": "handle", "key": "same_name_x", "added": time.time()}
        S._tx(f)
        self.assertIsNone(S._blocklist_hit(S._read(), {"kind": "domain", "key": "same_name_x"}))
        self.assertIsNotNone(S._blocklist_hit(S._read(), {"kind": "handle", "key": "same_name_x"}))
        put_report(1, "@kind_test_name", [new_uid()])
        self.assertIsNone(S._open_report(S._read(), "kind_test_name", "domain"))
        self.assertIsNotNone(S._open_report(S._read(), "kind_test_name", "handle"))

    # ---- L5 ----
    def test_l5_evm_redflag_case_insensitive(self):
        addr = "0x" + "ab" * 20
        checksummed = "0x" + "Ab" * 20
        with mock.patch.object(S, "redflags", lambda: {checksummed: {"symbol": "EVIL", "ts": time.time()}}):
            text, _kb = S.do_lookup(FakeB(admin=False), new_uid(), addr, False)
        self.assertIn("Red Flag Alert", text)

    # ---- L6 ----
    def test_l6_corrupt_state_restores_backup_or_refuses_writes(self):
        put_report(1, "keep-me.xyz", [new_uid()])
        S.on_callback(self.adminB(), cb(self.ADMIN, "srd:ap:1"))
        put_report(2, "keep-two.xyz", [new_uid()])   # forces a second save so a .bak exists
        self.assertTrue(os.path.exists(S.STATE_PATH + ".bak"))
        with open(S.STATE_PATH, "w") as f:
            f.write("{broken")
        d = S._read()
        self.assertTrue(os.path.exists(S.STATE_PATH), "corrupt file must not be moved away")
        self.assertTrue(_glob.glob(S.STATE_PATH + ".corrupt-*"))
        self.assertIn("keep-me.xyz", d["blocklist"])
        S._tx(lambda dd: dd["meta"].update({"x": 1}))
        self.assertIn("keep-me.xyz", S._read()["blocklist"])
        # no backup: writes refused, file untouched
        for p in _glob.glob(S.STATE_PATH + "*"):
            os.unlink(p)
        with open(S.STATE_PATH, "w") as f:
            f.write("{broken again")
        with self.assertRaises(S.StateUnavailable):
            S._tx(lambda dd: dd["blocklist"].clear())
        with open(S.STATE_PATH) as f:
            self.assertEqual(f.read(), "{broken again")
        text, _kb = S.do_lookup(FakeB(admin=False), new_uid(), "some-random-unknown-site-4821.com", False)
        self.assertIn("NOT proof it's safe", text)

    # ---- L7 ----
    def test_l7_defang_tg_and_unicode_tld(self):
        self.assertNotIn("tg://", S.defang("tg://resolve?domain=evil"))
        self.assertIn("[.]", S.defang("scam.\u0440\u0444"))
        self.assertIn("[.]", S.defang("evil.com"))

    # ---- L8 ----
    def test_l8_stale_form_ignored_after_cancel(self):
        B = FakeB(admin=False)
        uid = new_uid()
        S.on_callback(B, cb(uid, "srd:t:u"))
        answer(B, uid, "stale-note.xyz")
        S.on_callback(B, cb(uid, "srd:r:air"))
        self.assertEqual(S._form(S._read(), uid)[0], "note")
        dm_waiting.clear(uid)   # what /cancel does
        n = len(B.sent)
        self.assertTrue(S.run(B, dm(uid, ""), "", True))   # N2: the menu open shows home
        self.assertEqual(len(B.sent), n + 1)
        self.assertIn(S.NAME, B.sent[-1]["text"])
        self.assertIsNone(S._form(S._read(), uid)[0])
        self.assertEqual(self.state()["reports"], {})

    # ---- L9 ----
    def test_l9_need_more_info_not_repeated(self):
        B = self.adminB()
        uid = new_uid()
        put_report(1, "mi-twice.xyz", [uid])
        S.on_callback(B, cb(self.ADMIN, "srd:mi:1"))
        S.on_callback(B, cb(9001, "srd:mi:1"))
        asks = [s for s in B.sent if s["why"] == "scamdesk:notify_more_info"]
        self.assertEqual(len(asks), 1)
        S.on_callback(B, cb(self.ADMIN, "srd:q"))
        self.assertNotIn("srd:mi:1", buttons(B.screen()[1]))

    # ---- L10 ----
    def test_l10_last_lookup_cleared(self):
        B = FakeB(admin=False)
        uid = new_uid()
        S.do_lookup(B, uid, "last-lookup.xyz", False)
        self.assertIn("last", self.state()["users"][str(uid)])
        S.on_callback(B, cb(uid, "srd:rl"))
        self.assertNotIn("last", self.state()["users"][str(uid)])
        uid2 = new_uid()
        S.do_lookup(B, uid2, "last-lookup2.xyz", False)
        def f(d):
            d["users"][str(uid2)]["last"]["t"] = time.time() - 700
        S._tx(f)
        self.assertNotIn("last", S._read()["users"][str(uid2)])

    # ---- L11 ----
    def test_l11_new_reporter_cap_and_expiry(self):
        B = FakeB(admin=False)
        with mock.patch.object(S, "cfg", test_cfg(new_reporter_pending_cap=2)):
            report(B, new_uid(), "u", "cap-a.xyz")
            report(B, new_uid(), "u", "cap-b.xyz")
            text = report(B, new_uid(), "u", "cap-c.xyz")
            self.assertIn("new reporters", text)
            trusted = new_uid()
            S._tx(lambda d: S._rep(d, trusted).update({"ok": 3}))
            text = report(B, trusted, "u", "cap-d.xyz")
            self.assertIn("Report #", text)
        put_report(50, "old-pending.xyz", [new_uid()], created=time.time() - 31 * 86400)
        self.assertEqual(S._read()["reports"]["50"]["status"], "rejected")
        self.assertTrue(S._read()["reports"]["50"].get("expired"))

    # ---- L13 ----
    def test_l13_social_post_links_and_dexscreener_note(self):
        for raw in ("https://x.com/somescammer/status/1234567890", "x.com/somescammer/status/1234567890",
                    "https://twitter.com/somescammer/status/123", "https://t.me/somescammer/55"):
            self.assertEqual(S.parse_target(raw), {"kind": "handle", "key": "somescammer"}, raw)
        self.assertEqual(S.parse_target("https://pump.fun/coin/" + CA).get("key"), CA)
        text, _kb = S.do_lookup(FakeB(admin=False), new_uid(), "https://dexscreener.com/solana/" + SOL2, False)
        self.assertIn("trading pair", text)

    # ---- L14 ----
    def test_l14_self_approval_logged(self):
        B = self.adminB()
        put_report(1, "self-approve.xyz", [self.ADMIN])
        S.on_callback(B, cb(self.ADMIN, "srd:ap:1"))
        self.assertTrue(self.state()["reports"]["1"].get("self_approved"))
        self.assertTrue(any(a == "scamdesk_decision" and kw.get("self_approved") for a, kw in B.logs), B.logs)

    # ---- scamqueue stays admin-only in public mode ----
    def test_scamqueue_admin_only_public(self):
        B = FakeB(admin=False)
        put_report(1, "queue-secret.xyz", [new_uid()])
        S.run(B, dm(new_uid(), "/scamqueue"), "", True)
        self.assertIn("admins only", B.sent[-1]["text"])
        self.assertNotIn("queue-secret", B.sent[-1]["text"])


class PublicIntegration(Integration):
    def setUp(self):
        super().setUp()
        self.p.stop()
        self.p = mock.patch.object(S, "cfg", test_cfg(mode="public"))
        self.p.start()

    def test_admin_dm_commands_and_start_link(self):
        pass

    def test_non_admin_gets_nothing_while_admins_only(self):
        pass

    def test_dm_isitscam(self):
        pass

    def test_group_command_only_button(self):
        pass

    def test_full_report_through_bot(self):
        pass

    def test_seed_phrase_as_note_is_deleted_not_stored(self):
        pass

    def test_menu_button_admins_only_private(self):
        pass

    def test_menu_open_button_deep_links(self):
        pass

    def test_public_member_reports_and_checks(self):
        uid = new_uid()
        _acts, sent = self.msg("/scamdesk", uid=uid, privileged=False)
        self.assertTrue(any(S.NAME in t for _w, t, _k in sent), sent)
        self.assertFalse(any("srd:q" in buttons(k.get("reply_markup")) for _w, t, k in sent), sent)
        _acts, sent = self.msg("/isitscam c0stcocat.com", uid=uid, privileged=False)
        self.assertTrue(any("LIKELY SCAM" in t for _w, t, _k in sent), sent)
        self.tap(uid, "srd:t:u", privileged=False)
        self.msg("public-member-report.xyz", uid=uid, privileged=False)
        self.tap(uid, "srd:r:air", privileged=False)
        self.tap(uid, "srd:skip", privileged=False)
        _acts, sent = self.tap(uid, "srd:sub", privileged=False)
        self.assertIn("public-member-report.xyz", S._read()["reports"]["1"]["key"])
        _acts, sent = self.msg("/scamqueue", uid=uid, privileged=False)
        self.assertTrue(any("admins only" in t for _w, t, _k in sent), sent)
        self.assertFalse(any("Review queue:" in t for _w, t, _k in sent), sent)
        acts, _sent = self.tap(uid, "srd:ap:1", privileged=False)
        self.assertEqual(S._read()["reports"]["1"]["status"], "pending")

    def test_l12_menu_button_once_in_public(self):
        import free_tools_menu as M
        for v in ({"private": True, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
            n = sum(1 for _c, _l, btns in M.grouped(v) for b in btns if b.get("callback_data") == "scamdesk:open")
            self.assertEqual(n, 1, v)



# ======================= Kepler #2 v2 fix check (Dec 30 2026) =======================
class FixCheckV2(Base):
    ADMIN = 9001

    def test_n1_rejection_does_not_escape_new_reporter_cap(self):
        B = FakeB(admin=lambda u: u == self.ADMIN)
        u1 = new_uid()
        with mock.patch.object(S, "cfg", test_cfg(new_reporter_pending_cap=2)):
            report(B, u1, "u", "n1-junk.xyz")
            report(B, new_uid(), "u", "n1-other.xyz")
            S.on_callback(B, cb(self.ADMIN, "srd:rj:1"))
            rp = self.state()["rep"][str(u1)]
            self.assertEqual(rp["rej"], 1)
            self.assertEqual(S.trust(rp), "new")
            for tgt in ("n1-c.xyz", "n1-d.xyz", "n1-e.xyz"):
                text = report(B, u1, "u", tgt)
            self.assertIn("new reporters", text)
            open_n = sum(1 for r in self.state()["reports"].values() if r["status"] in ("pending", "needs_info"))
            self.assertEqual(open_n, 2)

    def test_n1_regular_needs_approval_and_age(self):
        old = time.time() - 8 * 86400
        self.assertEqual(S.trust({"ok": 0, "rej": 1, "since": old}), "new")
        self.assertEqual(S.trust({"ok": 0, "rej": 2, "since": old}), "new")
        self.assertEqual(S.trust({"ok": 1, "rej": 0, "since": time.time()}), "new")      # approved but too new
        self.assertEqual(S.trust({"ok": 1, "rej": 0}), "new")                           # no desk age recorded
        self.assertEqual(S.trust({"ok": 1, "rej": 1, "since": old}), "normal")
        self.assertEqual(S.trust({"ok": 2, "since": old}), "normal")
        self.assertEqual(S.trust({"ok": 3, "since": time.time()}), "trusted")
        # since is recorded on the first report
        B = FakeB(admin=False)
        uid = new_uid()
        report(B, uid, "u", "n1-since.xyz")
        self.assertGreater(self.state()["rep"][str(uid)].get("since", 0), 0)

    def test_n2_menu_open_after_stale_form_shows_home(self):
        B = FakeB(admin=False)
        for stop in ("reason", "confirm", "cancel"):
            uid = new_uid()
            S.on_callback(B, cb(uid, "srd:t:u"))
            answer(B, uid, "n2-%s.xyz" % stop)
            if stop in ("confirm", "cancel"):
                S.on_callback(B, cb(uid, "srd:r:air"))
            if stop == "confirm":
                S.on_callback(B, cb(uid, "srd:skip"))
            if stop == "cancel":
                dm_waiting.clear(uid)
            self.assertIsNotNone(S._form(S._read(), uid)[0], stop)
            n = len(B.sent)
            self.assertTrue(S.run(B, dm(uid, ""), "", True), stop)
            self.assertEqual(len(B.sent), n + 1, stop)
            self.assertIn(S.NAME, B.sent[-1]["text"], stop)
            self.assertIsNone(S._form(S._read(), uid)[0], stop)
        # stray non-empty text with a stale form is still not taken by the desk
        uid = new_uid()
        S.on_callback(B, cb(uid, "srd:t:u"))
        answer(B, uid, "n2-stray.xyz")
        dm_waiting.clear(uid)
        n = len(B.sent)
        self.assertFalse(S.run(B, dm(uid, "hello there"), "hello there", True))
        self.assertEqual(len(B.sent), n)

    def test_n3_corrupt_state_copied_once(self):
        import glob
        with open(S.STATE_PATH, "w") as f:
            f.write("{broken")
        S._read()
        time.sleep(1.1)
        S._read()
        S._read()
        copies = glob.glob(S.STATE_PATH + ".corrupt-*")
        self.assertEqual(len(copies), 1, copies)
        # a different corruption later gets its own single copy
        time.sleep(0.01)
        with open(S.STATE_PATH, "w") as f:
            f.write("{broken differently!!")
        S._read()
        S._read()
        self.assertEqual(len(glob.glob(S.STATE_PATH + ".corrupt-*")), 2)

    def test_n4_timeout_banner_cleared(self):
        B = FakeB(admin=lambda u: u == self.ADMIN)
        uid = new_uid()
        put_report(1, "n4-a.xyz", [uid], status="needs_info", info_asked=time.time() - 73 * 3600)
        self.assertTrue(S._read()["reports"]["1"].get("info_timed_out"))
        S.on_callback(B, cb(self.ADMIN, "srd:mi:1"))
        self.assertFalse(S._read()["reports"]["1"].get("info_timed_out"))
        S._tx(lambda d: d["reports"]["1"].update({"info_timed_out": True}))
        self.assertTrue(S.add_info(uid, 1, "more details", S.cfg()))
        r = S._read()["reports"]["1"]
        self.assertEqual(r["status"], "pending")
        self.assertFalse(r.get("info_timed_out"))
        text, _kb = S.queue_screen(S._read(), S.cfg())
        self.assertNotIn("no reply came in time", text)
        # joiner note path
        put_report(2, "n4-b.xyz", [uid], status="needs_info", info_asked=time.time(), info_timed_out=True)
        report(B, new_uid(), "u", "n4-b.xyz", "air", "joiner note")
        r = S._read()["reports"]["2"]
        self.assertEqual(r["status"], "pending")
        self.assertFalse(r.get("info_timed_out"))



# ======================= Kepler #2 v3 fix check (Dec 30 2026) =======================
class FixCheckV3(Base):
    def test_n5_config_read_once_per_pass(self):
        B = FakeB(admin=lambda u: u == 9001)
        for i in range(1, 21):
            put_report(i, "n5-%d.xyz" % i, [new_uid()])
        calls = []
        real = S.cfg
        current = real()

        def counting():
            calls.append(1)
            return dict(current)
        with mock.patch.object(S, "cfg", counting):
            d = S._read()
            calls.clear()
            S._queue(d, current)
            S.queue_screen(d, current)
            S.pending_is_public(d, {"reporters": [1, 2]}, current)
            self.assertEqual(len(calls), 0, "queue/screen/public check reread config")
            uid = new_uid()
            S.submit(B, uid, {"kind": "domain", "key": "n5-new.xyz", "host": "n5-new.xyz", "sub": "u", "reason": "air"})
            self.assertLessEqual(len(calls), 3, len(calls))
            self.assertIn("n5-new.xyz", [r["key"] for r in S._read()["reports"].values()])

    def test_n6_missing_since_backfilled_from_earliest_report(self):
        old_uid, recent_uid, gone_uid, gone_new = new_uid(), new_uid(), new_uid(), new_uid()
        put_report(1, "n6-a.xyz", [old_uid], status="approved", created=time.time() - 20 * 86400)
        put_report(2, "n6-b.xyz", [old_uid], status="approved", created=time.time() - 3 * 86400)
        put_report(3, "n6-c.xyz", [recent_uid], status="approved", created=time.time() - 2 * 86400)

        def f(d):
            d["rep"][str(old_uid)] = {"ok": 2, "rej": 0, "blocked": False, "sent": []}
            d["rep"][str(recent_uid)] = {"ok": 1, "rej": 0, "blocked": False, "sent": []}
            d["rep"][str(gone_uid)] = {"ok": 1, "rej": 0, "blocked": False, "sent": []}
            d["rep"][str(gone_new)] = {"ok": 0, "rej": 1, "blocked": False, "sent": []}
        S._tx(f)
        # simulate pre-v3 records: drop since directly on disk
        import json
        with open(S.STATE_PATH) as fh:
            raw = json.load(fh)
        for k in (old_uid, recent_uid, gone_uid, gone_new):
            raw["rep"][str(k)].pop("since", None)
        with open(S.STATE_PATH, "w") as fh:
            json.dump(raw, fh)
        rep = S._read()["rep"]
        self.assertEqual(S.trust(rep[str(old_uid)]), "normal")
        self.assertAlmostEqual(rep[str(old_uid)]["since"], self.state()["reports"]["1"]["created"], delta=1)
        self.assertEqual(S.trust(rep[str(recent_uid)]), "new")
        self.assertEqual(S.trust(rep[str(gone_uid)]), "normal")
        self.assertEqual(S.trust(rep[str(gone_new)]), "new")
        self.assertNotIn("since", rep[str(gone_new)])
        # the backfill is saved
        with open(S.STATE_PATH) as fh:
            self.assertIn("since", json.load(fh)["rep"][str(old_uid)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
