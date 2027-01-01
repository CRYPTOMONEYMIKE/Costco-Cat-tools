#!/usr/bin/env python3
"""Crypto Tax Basics (/cryptotax) tests. Offline, dry-run, temp config, network blocked."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import json  # noqa: E402
import re  # noqa: E402
import sys  # noqa: E402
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

import crypto_tax_basics_tg as T  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="crypto_tax_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
T.TAP_GAP_SECONDS = 0.0
with open(os.path.join(HERE, "config.json"), encoding="utf-8") as _f:
    LIVE_CFG = json.load(_f)
CA = LIVE_CFG["contract_address"]
SEED = ("abandon ability able about above absent absorb abstract absurd abuse access accident "
        "account accuse achieve acid")


def set_mode(m, **extra):
    p = os.path.join(_TEST_DIR, "cfg_%s.json" % m)
    sec = {"mode": m}
    sec.update(extra)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"crypto_tax_basics": sec, "contract_address": CA}, f)
    T.CFG_PATH = p


class FakeB:
    CHAT_ID = -100123

    def __init__(self, admin=True):
        self.admin = admin
        self.acts, self.sent, self.logs = [], [], []

    def act(self, method, why, **p):
        self.acts.append((method, why, p))
        return {"ok": True, "result": {"message_id": 5}}

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "why": why, "chat_id": chat_id, "markup": reply_markup})
        return {"ok": True, "result": {"message_id": 6}}

    def is_privileged(self, msg):
        return self.admin

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def msg_thread(self, msg):
        return None

    def screens(self):
        return [(p["text"], p.get("reply_markup")) for m, _w, p in self.acts if m == "editMessageText"]

    def toasts(self):
        return [p.get("text") for m, _w, p in self.acts if m == "answerCallbackQuery"]


def cb(uid, data, chat_type="private"):
    return {"id": "cb%d" % uid, "data": data, "from": {"id": uid, "first_name": "Tess"},
            "message": {"message_id": 50, "chat": {"id": uid if chat_type == "private" else -100123, "type": chat_type}}}


def tap(B, uid, data, chat_type="private"):
    return T.on_callback(B, cb(uid, data, chat_type))


def last(B):
    s = B.screens()
    return s[-1] if s else (None, None)


def buttons(markup):
    return [b for row in (markup or {}).get("inline_keyboard", []) for b in row]


def datas(markup):
    return [b.get("callback_data") for b in buttons(markup) if "callback_data" in b]


def msg(uid=7, text="/cryptotax", chat_type="private"):
    return {"message_id": 99, "text": text, "from": {"id": uid, "first_name": "Tess"},
            "chat": {"id": uid if chat_type == "private" else -100123, "type": chat_type}}


class Base(unittest.TestCase):
    def setUp(self):
        set_mode("admins")
        T._last_tap.clear()
        T._group_user_hits.clear()
        T._group_chat_hits.clear()


ALL_TEXT = None


def every_screen():
    out = [T.home_screen(), T.sources_screen(), T.quiz_done(5), T.quiz_done(0)]
    out += [T.topic_screen(t[0]) for t in T.TOPICS]
    for i in range(len(T.QUIZ)):
        out.append(T.quiz_screen(i, 0))
        for k in range(3):
            out.append(T.quiz_feedback(i, k, 0)[:2])
    return out


class TestContent(Base):
    def test_every_point_cites_cra(self):
        for tid, _icon, _title, pts in T.TOPICS:
            self.assertTrue(pts, tid)
            for text, ids in pts:
                self.assertTrue(ids, (tid, text))
                for s in ids:
                    self.assertIn(s, T.SOURCES)
        for q in T.QUIZ:
            self.assertTrue(q[3])
            for s in q[3]:
                self.assertIn(s, T.SOURCES)

    def test_sources_are_official_cra(self):
        for sid, (title, url, date) in T.SOURCES.items():
            self.assertTrue(url.startswith("https://www.canada.ca/en/revenue-agency/"), sid)
            self.assertTrue(title.startswith("CRA"), sid)
            self.assertTrue(date, sid)

    def test_all_sources_used(self):
        used = {s for t in T.TOPICS for _x, ids in t[3] for s in ids}
        self.assertEqual(used, set(T.SOURCES))

    def test_disclaimer_and_stamp_on_topic_screens(self):
        for scr in [T.home_screen(), T.sources_screen()] + [T.topic_screen(t[0]) for t in T.TOPICS]:
            self.assertIn("Education only, NOT tax advice", scr[0])
            self.assertIn("Dec 30, 2026", scr[0])
        self.assertIn("NOT tax advice", T.quiz_done(3)[0])

    def test_topic_cites_and_url_buttons(self):
        for t in T.TOPICS:
            text, kb = T.topic_screen(t[0])
            urls = [b["url"] for b in buttons(kb) if "url" in b]
            order = T._cite_order(t[3])
            self.assertEqual(urls, [T.SOURCES[s][1] for s in order])
            for n in range(1, len(order) + 1):
                self.assertIn("[%d]" % n, text)
            self.assertNotIn("[%d]" % (len(order) + 1), text)
            for s in order:
                self.assertIn(T.SOURCES[s][2], text)

    def test_key_facts_present(self):
        g = {t[0]: " ".join(p for p, _i in t[3]) for t in T.TOPICS}
        self.assertIn("wallets that you own is NOT", g["when"])
        self.assertIn("1/2", g["gain"])
        self.assertIn("$250", g["gain"])
        self.assertIn("$5,600", g["gain"])
        self.assertIn("line 15301", g["gain"])
        self.assertIn("carry them back 3 years or forward indefinitely", g["loss"])
        self.assertIn("30 days before to 30 days after", g["loss"])
        self.assertIn("6 years", g["records"])
        self.assertIn("centralized exchange", g["stake"])
        self.assertIn("consistently", g["value"])

    def test_no_unverified_topics(self):
        blob = json.dumps([t[3] for t in T.TOPICS]).lower()
        for word in ("airdrop", "defi", "stolen", "tfsa", "rrsp", "lost crypto"):
            self.assertIsNone(re.search(r"\b%s\b" % word, blob), word)

    def test_acb_example_math(self):
        avg = 4000 / 2000
        self.assertEqual(avg, 2.0)
        self.assertEqual(1500 - 500 * avg, 500)
        g = " ".join(p for p, _i in T.TOPIC_BY_ID["acb"][3])
        self.assertIn("$2.00 each", g)
        self.assertIn("gain = $500", g)

    def test_cra_example_math(self):
        self.assertEqual((4000 - 3500) / 2, 250)
        self.assertEqual((20600 - 15000) / 2, 2800)

    def test_every_screen_fits(self):
        for text, kb in every_screen():
            self.assertLess(len(text), 4000)
            for b in buttons(kb):
                self.assertLessEqual(len(b["text"]), 64)
                if "callback_data" in b:
                    self.assertLessEqual(len(b["callback_data"].encode()), 64)
                    self.assertTrue(T._CB_RE.fullmatch(b["callback_data"]), b["callback_data"])
                else:
                    self.assertTrue(b["url"].startswith("https://"))

    def test_quiz_shape(self):
        self.assertEqual(len(T.QUIZ), 5)
        answers = [q[2] for q in T.QUIZ]
        self.assertGreater(len(set(answers)), 1)
        for _q, opts, ans, _s in T.QUIZ:
            self.assertEqual(len(opts), 3)
            self.assertIn(ans, (0, 1, 2))

    def test_home_buttons(self):
        d = datas(T.home_screen()[1])
        for t in T.TOPICS:
            self.assertIn("ctax:t:" + t[0], d)
        self.assertIn("ctax:q:0:0", d)
        self.assertIn("ctax:src", d)


class TestFlow(Base):
    def test_home_from_command(self):
        B = FakeB()
        self.assertTrue(T.run(B, msg(), "", True))
        self.assertIn("Crypto Tax Basics", B.sent[-1]["text"])
        self.assertIn("ctax:t:when", datas(B.sent[-1]["markup"]))

    def test_walk_all_topics_with_next(self):
        B = FakeB()
        tap(B, 7, "ctax:t:when")
        seen = [last(B)[0].splitlines()[0]]
        while True:
            nxt = [b["callback_data"] for b in buttons(last(B)[1]) if b["text"].startswith("Next")]
            if not nxt:
                break
            tap(B, 7, nxt[0])
            seen.append(last(B)[0].splitlines()[0])
        self.assertEqual(len(seen), len(T.TOPICS))
        prev = [b for b in buttons(last(B)[1]) if b["text"].startswith("\u2B05")]
        self.assertTrue(prev)

    def test_quiz_perfect(self):
        B = FakeB()
        tap(B, 7, "ctax:q:0:0")
        for i, q in enumerate(T.QUIZ):
            a = [d for d in datas(last(B)[1]) if d.startswith("ctax:qa:%d:%d:" % (i, q[2]))]
            self.assertEqual(len(a), 1)
            tap(B, 7, a[0])
            self.assertIn("Correct", last(B)[0])
            nxt = [d for d in datas(last(B)[1]) if d.startswith(("ctax:q:", "ctax:qd:"))]
            tap(B, 7, nxt[0])
        self.assertIn("5/5", last(B)[0])
        self.assertIn(("cryptotax_quiz_done", {"score": 5, "total": 5}), B.logs)

    def test_quiz_all_wrong(self):
        B = FakeB()
        tap(B, 7, "ctax:q:0:0")
        for i, q in enumerate(T.QUIZ):
            pick = (q[2] + 1) % 3
            tap(B, 7, "ctax:qa:%d:%d:0" % (i, pick))
            self.assertIn("Not quite", last(B)[0])
            self.assertIn(q[1][q[2]], last(B)[0])
            nxt = [d for d in datas(last(B)[1]) if d.startswith(("ctax:q:", "ctax:qd:"))]
            tap(B, 7, nxt[0])
        self.assertIn("0/5", last(B)[0])

    def test_score_cannot_be_inflated(self):
        self.assertEqual(T.quiz_feedback(0, T.QUIZ[0][2], 0)[2], 1)
        self.assertEqual(T.quiz_feedback(2, T.QUIZ[2][2], 2)[2], 3)
        self.assertEqual(T.quiz_feedback(2, (T.QUIZ[2][2] + 1) % 3, 2)[2], 2)

    def test_sources_screen(self):
        B = FakeB()
        tap(B, 7, "ctax:src")
        text, kb = last(B)
        self.assertEqual(len([b for b in buttons(kb) if "url" in b]), len(T.SOURCES))
        self.assertIn("CRA page wins", text)

    def test_tampered(self):
        B = FakeB()
        for d in ("ctax:q:5:0", "ctax:q:2:3", "ctax:qa:9:0:0", "ctax:qa:1:0:5", "ctax:qa:0:3:0", "ctax:qd:6",
                  "ctax:t:foo", "ctax:zzz", "tpage:home", "ctax:home2", "ctax:qd:9"):
            tap(B, 7, d)
            self.assertIn("expired", B.toasts()[-1] or "", d)
        self.assertEqual(B.screens(), [])

    def test_quiz_done_clamps(self):
        self.assertIn("5/5", T.quiz_done(9)[0])
        self.assertIn("0/5", T.quiz_done(-3)[0])

    def test_double_tap(self):
        T.TAP_GAP_SECONDS = 5.0
        try:
            B = FakeB()
            tap(B, 7, "ctax:home")
            n = len(B.screens())
            tap(B, 7, "ctax:home")
            self.assertEqual(len(B.screens()), n)
        finally:
            T.TAP_GAP_SECONDS = 0.0

    def test_edit_fallback_send(self):
        class EB(FakeB):
            def act(self, method, why, **p):
                self.acts.append((method, why, p))
                if method == "editMessageText":
                    return {"ok": False, "description": "message can't be edited"}
                return {"ok": True}
        B = EB()
        tap(B, 7, "ctax:t:loss")
        self.assertIn("Capital losses", B.sent[-1]["text"])

    def test_links_preview_off(self):
        B = FakeB()
        tap(B, 7, "ctax:t:gain")
        p = [p for m, _w, p in B.acts if m == "editMessageText"][-1]
        self.assertEqual(p["link_preview_options"], {"is_disabled": True})

    def test_stateless(self):
        d = os.path.join(HERE, "data")
        before = set(os.listdir(d)) if os.path.isdir(d) else set()
        B = FakeB()
        for t in T.TOPICS:
            tap(B, 7, "ctax:t:" + t[0])
        tap(B, 7, "ctax:q:0:0")
        after = set(os.listdir(d)) if os.path.isdir(d) else set()
        self.assertEqual(before, after)
        self.assertNotIn("Tess", json.dumps(B.logs))


class TestAccess(Base):
    def test_modes(self):
        set_mode("off")
        self.assertFalse(T.handles("cryptotax"))
        self.assertFalse(T.run(FakeB(), msg(), "", True))
        set_mode("admins")
        self.assertTrue(T.handles("cryptotax"))
        self.assertTrue(T.handles("taxbasics"))
        self.assertFalse(T.is_on())
        set_mode("public")
        self.assertTrue(T.is_on())
        set_mode("nope")
        self.assertEqual(T.mode(), "off")

    def test_non_admin(self):
        B = FakeB(admin=False)
        self.assertFalse(T.run(B, msg(), "", True))
        tap(B, 7, "ctax:home")
        self.assertIn("switched off", B.toasts()[-1])
        set_mode("public")
        self.assertTrue(T.run(B, msg(), "", True))

    def test_group_button_only(self):
        B = FakeB()
        with mock.patch.object(T, "_schedule_group_delete") as sd:
            self.assertTrue(T.run(B, msg(chat_type="supergroup"), "", False))
            self.assertTrue(sd.called)
        self.assertEqual(buttons(B.sent[0]["markup"])[0]["url"], T.deep_link())
        self.assertIn("not tax advice", B.sent[0]["text"])
        with mock.patch.object(T, "_schedule_group_delete"):
            T.run(B, msg(chat_type="supergroup"), "", False)
            T.run(B, msg(uid=8, chat_type="supergroup"), "", False)
        self.assertEqual(len(B.sent), 1)

    def test_group_tap_opens_private(self):
        B = FakeB()
        tap(B, 7, "ctax:home", chat_type="supergroup")
        self.assertEqual(B.acts[-1][2].get("url"), T.deep_link())
        self.assertEqual(B.screens(), [])

    def test_cfg_clamps(self):
        set_mode("admins", group_chat_cooldown_seconds="x", group_delete_seconds=-5, group_user_cooldown_seconds=99999)
        c = T.cfg()
        self.assertEqual(c["group_chat_cooldown_seconds"], 60.0)
        self.assertEqual(c["group_delete_seconds"], 0.0)
        self.assertEqual(c["group_user_cooldown_seconds"], 3600.0)

    def test_cfg_missing_file(self):
        T.CFG_PATH = os.path.join(_TEST_DIR, "nope.json")
        self.assertEqual(T.mode(), "off")

    def test_timer_fallback(self):
        started = []

        class FakeTimer:
            def __init__(self, secs, fn):
                self.daemon = False

            def start(self):
                started.append(1)
        with mock.patch.object(T, "_bot_module", return_value=None), mock.patch.object(T.threading, "Timer", FakeTimer):
            T._schedule_group_delete(FakeB(), -5, 77, 120)
        self.assertEqual(started, [1])


class TestSecrets(Base):
    def test_seed_refused(self):
        for private in (True, False):
            B = FakeB()
            self.assertTrue(T.run(B, msg(text="/cryptotax " + SEED, chat_type="private" if private else "supergroup"),
                                  SEED, private))
            self.assertTrue(any(m == "deleteMessage" for m, _w, _p in B.acts))
            self.assertNotIn("abandon", json.dumps(B.sent) + json.dumps(B.acts) + json.dumps(B.logs))

    def test_seed_refused_non_admin_guided(self):
        import guided_tools as G
        B = FakeB(admin=False)
        self.assertTrue(G.on_command(B, {}, msg(text="/cryptotax " + SEED, chat_type="supergroup"), "cryptotax", SEED))
        self.assertNotIn("abandon", json.dumps(B.sent))

    def test_redact_and_mod(self):
        self.assertEqual(T.redact_for_log("/cryptotax " + SEED), "/cryptotax [input not logged]")
        self.assertEqual(T.redact_for_log("/TaxBasics@CostcopussycatCCAT_bot x"), "/taxbasics [input not logged]")
        self.assertIsNone(T.redact_for_log("/cryptotax"))
        self.assertIsNone(T.redact_for_log("/cryptotaxx y"))
        self.assertFalse(T.mod_input_ok("x"))
        self.assertTrue(T._secret("[" + ",".join(["12"] * 64) + "]"))
        self.assertFalse(T._secret("acb"))


class TestIntegration(Base):
    def test_registered(self):
        import guided_tools as G
        self.assertIn("crypto_tax_basics_tg", G.TOOL_MODULES)
        self.assertEqual(G.KNOWN_COMMANDS.get("crypto_tax_basics_tg"), ("cryptotax", "taxbasics"))
        self.assertTrue(G.owns_callback("cryptotax:open"))
        self.assertTrue(G.owns_callback("ctax:home"))

    def test_guided_routes(self):
        import guided_tools as G
        B = FakeB()
        G.on_menu_callback(B, cb(7, "ctax:t:records"))
        self.assertIn("Records to keep", last(B)[0])

    def test_no_clash(self):
        import guided_tools as G
        for name, cmds in G.KNOWN_COMMANDS.items():
            if name != "crypto_tax_basics_tg":
                self.assertFalse(set(cmds) & set(T.COMMANDS), name)
        for t in G.tools():
            if t.__name__ != "crypto_tax_basics_tg":
                self.assertNotEqual(getattr(t, "CALLBACK_PREFIX", None), T.CALLBACK_PREFIX)
                self.assertNotEqual(t.KEY, T.KEY)

    def test_live_config(self):
        self.assertEqual(LIVE_CFG.get("crypto_tax_basics", {}).get("mode"), "admins")

    def test_menu_hide(self):
        import free_tools_menu as M
        T.CFG_PATH = os.path.join(HERE, "config.json")
        old = getattr(M.VIEWER, "info", None)
        try:
            M.VIEWER.info = {"private": True, "admin": True}
            self.assertFalse(M._hide_admins_only_crypto_tax_basics())
            M.VIEWER.info = {"private": False, "admin": True}
            self.assertTrue(M._hide_admins_only_crypto_tax_basics())
            M.VIEWER.info = {"private": True, "admin": False}
            self.assertTrue(M._hide_admins_only_crypto_tax_basics())
        finally:
            M.VIEWER.info = old


class TestReviewFixesV2(Base):
    def assert_rejected(self, values):
        for d in values:
            with self.subTest(data=repr(d)):
                self.assertIsNone(T._CB_RE.match(d))
                self.assertIsNone(T._CB_RE.fullmatch(d))
                B = FakeB()
                self.assertTrue(tap(B, 7, d))
                self.assertEqual(B.toasts(), ["That button has expired. Type /cryptotax."])
                self.assertEqual(B.screens(), [])
                self.assertEqual(B.sent, [])
                self.assertEqual(B.logs, [])
                self.assertEqual(len(B.acts), 1)

    def test_l5_rejects_trailing_newline(self):
        valid = ("ctax:home", "ctax:src", "ctax:t:acb", "ctax:q:1:0", "ctax:qa:1:0:0", "ctax:qd:1")
        for d in valid:
            with self.subTest(valid=d):
                self.assertIsNotNone(T._CB_RE.fullmatch(d))
                B = FakeB()
                tap(B, 7, d)
                self.assertEqual(len(B.screens()), 1)
        self.assert_rejected([d + suffix for d in valid for suffix in ("\n", "\r\n", "\n\n")])

    def test_l6_rejects_unicode_digits(self):
        # Arabic-Indic, Extended Arabic-Indic, Devanagari and fullwidth digits.
        templates = ("ctax:q:{0}:0", "ctax:q:1:{0}", "ctax:qa:{0}:0:0",
                     "ctax:qa:1:0:{0}", "ctax:qd:{0}")
        values = [t.format(digit) for digit in ("\u0661", "\u06f1", "\u0967", "\uff11") for t in templates]
        self.assert_rejected(values)
        self.assertTrue(T._CB_RE.flags & re.ASCII)

    def test_wording_fixes(self):
        when = T.topic_screen("when")[0]
        self.assertIn("Use the value of what you received or what you gave up, whichever is easier to value", when)
        loss = T.topic_screen("loss")[0]
        self.assertIn("buys (or has the right to buy) the same or identical property", loss)
        self.assertIn("still owns it (or has the right to buy) 30 days after", loss)
        acb, kb = T.topic_screen("acb")
        self.assertIn("Each type of crypto is its own cost pool", acb)
        self.assertIn("Selling some doesn't change the average cost of the ones you keep", acb)
        self.assertIn("CRA Guide T4037 says, under 'Identical properties'", acb)
        urls = [b.get("url") for b in buttons(kb)]
        self.assertIn(T.SOURCES["t4037"][1], urls)
        self.assertIn(T.SOURCES["value"][1], urls)


if __name__ == "__main__":
    unittest.main(verbosity=2)
