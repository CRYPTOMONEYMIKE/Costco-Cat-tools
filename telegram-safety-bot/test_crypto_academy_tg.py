#!/usr/bin/env python3
"""Crypto Safety Academy (/cryptoacademy) tests. Offline, dry-run, temp progress file, no network.

Unit tests use a fake bot object; Integration tests drive the real bot.process() with Telegram calls mocked."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import json  # noqa: E402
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

import crypto_academy_content as CC  # noqa: E402
import crypto_academy_tg as A  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="crypto_academy_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
A.STATE_PATH = os.path.join(_TEST_DIR, "academy_progress.json")
A.TAP_GAP_SECONDS = 0.0
LIVE_CFG = json.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))


class FakeB:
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
        """Every text the member saw, in order (edits and new messages)."""
        out = []
        for meth, _why, p in self.acts:
            if meth == "editMessageText":
                out.append((p["text"], p.get("reply_markup")))
        return out


def cb(uid, data, chat_type="private", cid=None):
    return {"id": "cb%d" % uid, "data": data, "from": {"id": uid, "first_name": "Tess"},
            "message": {"message_id": 50, "chat": {"id": cid or uid, "type": chat_type}}}


def tap(B, uid, data):
    A.on_callback(B, cb(uid, data))
    return B.acts[-1] if B.acts else None


def last_screen(B):
    s = B.screens()
    return s[-1] if s else (None, None)


def buttons(markup):
    return [b for row in (markup or {}).get("inline_keyboard", []) for b in row]


def with_mode(m):
    return mock.patch.object(A, "cfg", return_value={"mode": m, "min_correct": 2})


_uid = [770000]


def new_uid():
    _uid[0] += 1
    return _uid[0]


class Content(unittest.TestCase):
    def test_shape(self):
        self.assertEqual(len(CC.LESSONS), 12)
        self.assertEqual([x["n"] for x in CC.LESSONS], list(range(1, 13)))
        for x in CC.LESSONS:
            self.assertEqual(len(x["quiz"]), 3, x["n"])
            self.assertLessEqual(len(x["short"]), 22, x["short"])
            self.assertLess(len(x["body"]), 1300, x["n"])
            for q in x["quiz"]:
                self.assertEqual(len(q["options"]), 4, q["q"])
                self.assertEqual(len(set(q["options"])), 4, q["q"])
                self.assertIn(q["answer"], range(4))
                self.assertTrue(q["explain"].strip())
        self.assertEqual(len(CC.GOLDEN_RULES), 10)

    def test_more_links_are_real_learn_topics(self):
        topics = set(LIVE_CFG.get("lessons", {}))
        for x in CC.LESSONS:
            for k in x["more"]:
                self.assertIn(k, topics, (x["n"], k))

    def test_no_seed_request_or_risky_advice(self):
        blob = json.dumps(CC.LESSONS).lower()
        for bad in ("send us your", "enter your seed", "dm me"):
            self.assertNotIn(bad, blob)

    def test_shuffle_keeps_right_answer_and_spreads_it(self):
        pos = []
        for x in CC.LESSONS:
            for qi, q in enumerate(x["quiz"]):
                text, opts, right, _ex = A.question(x["n"], qi)
                self.assertEqual(opts[right], q["options"][q["answer"]])
                self.assertEqual(sorted(opts), sorted(q["options"]))
                pos.append(right)
        self.assertGreaterEqual(len(set(pos)), 4, pos)
        self.assertLess(max(pos.count(i) for i in range(4)), 18, pos)

    def test_screens_fit_telegram(self):
        u = A._new_user()
        u["done"] = {str(i): 3 for i in range(1, 13)}
        u["cert"] = {"id": "CCAT-ACAD-TEST", "at": 0, "score": 36}
        screens = [A.home_screen(u, "x" * 80), A.list_screen(u)]
        for n in range(1, 13):
            screens.append(A.lesson_screen(u, n))
            for qi in range(3):
                screens.append(A.question_screen(n, qi, 0))
                for p in range(4):
                    screens.append(A.feedback_screen(n, qi, p))
            screens += [A.result_screen(u, n, 3, True), A.result_screen(u, n, 1, False)]
        for text, kb in screens:
            self.assertLess(len(text), 4096)
            for b in buttons(kb):
                self.assertLessEqual(len(b["text"]), 40, b["text"])
                if "callback_data" in b:
                    self.assertLessEqual(len(b["callback_data"].encode()), 64)
                    self.assertTrue(A._CB_RE.match(b["callback_data"]), b["callback_data"])
        self.assertLess(len(A.certificate_text(u, "Tess")), 4096)


class Flow(unittest.TestCase):
    def test_full_course_run_through_and_certificate(self):
        uid, B = new_uid(), FakeB()
        with with_mode("admins"):
            msg = {"message_id": 1, "from": {"id": uid, "first_name": "Tess"}, "chat": {"id": uid, "type": "private"}}
            self.assertTrue(A.run(B, msg, "", True))
            self.assertIn("Progress: 0/12", B.sent[-1]["text"])
            self.assertIn("cacad:l:1", [b.get("callback_data") for b in buttons(B.sent[-1]["markup"])])
            for n in range(1, 13):
                tap(B, uid, "cacad:l:%d" % n)
                self.assertIn("Lesson %d of 12" % n, last_screen(B)[0])
                tap(B, uid, "cacad:q:%d" % n)
                for qi in range(3):
                    self.assertIn("Question %d of 3" % (qi + 1), last_screen(B)[0])
                    right = A.question(n, qi)[2]
                    tap(B, uid, "cacad:a:%d:%d:%d" % (n, qi, right))
                    self.assertIn("Correct!", last_screen(B)[0])
                    tap(B, uid, "cacad:nx:%d:%d" % (n, qi))
                self.assertIn("Lesson %d passed" % n, last_screen(B)[0])
            u = A.get_user(uid)
            self.assertEqual(len(u["done"]), 12)
            self.assertEqual(A.total_score(u), 36)
            self.assertTrue(u["cert"]["id"].startswith("CCAT-ACAD-"))
            certs = [s for s in B.sent if s["why"] == "academy:certificate"]
            self.assertEqual(len(certs), 1)
            self.assertIn("Tess", certs[0]["text"])
            self.assertIn("Score: 36/36", certs[0]["text"])
            self.assertIn("CERTIFICATE OF COMPLETION", certs[0]["text"])
            tap(B, uid, "cacad:cert")
            self.assertEqual(len([s for s in B.sent if s["why"] == "academy:certificate"]), 2)
            tap(B, uid, "cacad:home")
            self.assertIn("finished the whole course", last_screen(B)[0])
            # every callback got exactly one answer
            answers = [a for a in B.acts if a[0] == "answerCallbackQuery"]
            edits = [a for a in B.acts if a[0] == "editMessageText"]
            self.assertEqual(len(answers), 12 * 8 + 2)
            self.assertEqual(len(edits), 12 * 8 + 1)

    def test_fail_then_retry_and_partial_pass(self):
        uid, B = new_uid(), FakeB()
        with with_mode("admins"):
            tap(B, uid, "cacad:q:1")
            for qi in range(3):
                wrong = (A.question(1, qi)[2] + 1) % 4
                tap(B, uid, "cacad:a:1:%d:%d" % (qi, wrong))
                self.assertIn("Not quite. The answer is", last_screen(B)[0])
                tap(B, uid, "cacad:nx:1:%d" % qi)
            self.assertIn("0/3", last_screen(B)[0])
            self.assertIn("You need 2 of 3", last_screen(B)[0])
            self.assertEqual(A.get_user(uid)["done"], {})
            tap(B, uid, "cacad:q:1")
            for qi, ok in enumerate((True, False, True)):
                att = A.quiz_attempt(A.get_user(uid).get("quiz"))
                right = A.question(1, qi, att)[2]   # L6: retry uses its own order
                tap(B, uid, "cacad:a:1:%d:%d:%d" % (qi, att, right if ok else (right + 1) % 4))
                tap(B, uid, "cacad:nx:1:%d:%d" % (qi, att))
            self.assertIn("Lesson 1 passed", last_screen(B)[0])
            self.assertEqual(A.get_user(uid)["done"], {"1": 2})

    def test_locked_lessons_and_quizzes(self):
        uid, B = new_uid(), FakeB()
        with with_mode("admins"):
            A.on_callback(B, cb(uid, "cacad:l:5"))
            self.assertEqual(B.acts[-1][0], "answerCallbackQuery")
            self.assertIn("Pass Lesson 1 first", B.acts[-1][2].get("text", ""))
            A.on_callback(B, cb(uid, "cacad:q:3"))
            self.assertIn("earlier lessons", B.acts[-1][2].get("text", ""))
            self.assertFalse(B.screens())

    def test_duplicate_and_stale_answers(self):
        uid, B = new_uid(), FakeB()
        with with_mode("admins"):
            tap(B, uid, "cacad:q:1")
            r = A.question(1, 0)[2]
            tap(B, uid, "cacad:a:1:0:%d" % r)
            tap(B, uid, "cacad:a:1:0:%d" % ((r + 1) % 4))   # double tap on another letter
            self.assertIn("Already answered", B.acts[-1][2].get("text", ""))
            self.assertEqual(A.get_user(uid)["quiz"]["ok"], 1)
            tap(B, uid, "cacad:a:1:2:0")   # a question that isn't open
            self.assertIn("closed", [a for a in B.acts if a[0] == "answerCallbackQuery"][-1][2].get("text", ""))
            tap(B, uid, "cacad:nx:1:0")
            tap(B, uid, "cacad:nx:1:0")   # repeated next
            self.assertEqual(A.get_user(uid)["quiz"]["qi"], 1)

    def test_resume_mid_quiz_after_restart(self):
        uid, B = new_uid(), FakeB()
        with with_mode("admins"):
            tap(B, uid, "cacad:q:1")
            tap(B, uid, "cacad:a:1:0:%d" % A.question(1, 0)[2])
            tap(B, uid, "cacad:nx:1:0")
            # simulate a bot restart: memory gone, file kept
            A._last_tap.clear()
            B2 = FakeB()
            msg = {"message_id": 2, "from": {"id": uid, "first_name": "Tess"}, "chat": {"id": uid, "type": "private"}}
            A.run(B2, msg, "", True)
            self.assertIn("Lesson 1 quiz (question 2 of 3)", B2.sent[-1]["text"])
            labels = [b["text"] for b in buttons(B2.sent[-1]["markup"])]
            self.assertIn("\u25B6\uFE0F Resume the quiz", labels)
            self.assertFalse([x for x in labels if "Continue" in x or "Start Lesson" in x], labels)
            tap(B2, uid, "cacad:q:1")
            self.assertIn("Question 2 of 3", last_screen(B2)[0])
            # answered but not moved on: resume shows the feedback again, score unchanged
            tap(B2, uid, "cacad:a:1:1:%d" % A.question(1, 1)[2])
            tap(B2, uid, "cacad:home")
            tap(B2, uid, "cacad:q:1")
            self.assertIn("Correct!", last_screen(B2)[0])
            self.assertEqual(A.get_user(uid)["quiz"]["ok"], 2)

    def test_reset_keeps_certificate(self):
        uid, B = new_uid(), FakeB()
        with with_mode("admins"):
            def _all(u):
                u["done"] = {str(i): 3 for i in range(1, 13)}
                u["cert"] = {"id": "CCAT-ACAD-X", "at": 1, "score": 36}
            A.update_user(uid, _all)
            tap(B, uid, "cacad:reset")
            self.assertIn("Start the course over?", last_screen(B)[0])
            tap(B, uid, "cacad:resetyes")
            u = A.get_user(uid)
            self.assertEqual(u["done"], {})
            self.assertEqual(u["cert"]["id"], "CCAT-ACAD-X")
            self.assertIn("Progress: 0/12", last_screen(B)[0])

    def test_progress_saved_privately(self):
        uid, B = new_uid(), FakeB()
        with with_mode("admins"):
            tap(B, uid, "cacad:q:1")
        raw = open(A.STATE_PATH, encoding="utf-8").read()
        self.assertNotIn("Tess", raw)
        self.assertEqual(os.stat(A.STATE_PATH).st_mode & 0o777, 0o600)
        self.assertIn(str(uid), json.loads(raw)["users"])

    def test_corrupt_file_moved_aside(self):
        path = A.STATE_PATH
        try:
            A.STATE_PATH = os.path.join(_TEST_DIR, "corrupt.json")
            with open(A.STATE_PATH, "w") as f:
                f.write("{not json")
            self.assertEqual(A.get_user(1)["done"], {})
            self.assertTrue(any(x.startswith("corrupt.json.corrupt-") for x in os.listdir(_TEST_DIR)))
        finally:
            A.STATE_PATH = path

    def test_bad_values_in_file_are_cleaned(self):
        u = A._clean_user({"done": {"1": 3, "99": 3, "x": 1, "2": 7}, "quiz": {"n": 40, "qi": 0, "ok": 0}})
        self.assertEqual(u["done"], {"1": 3})
        self.assertIsNone(u["quiz"])


class Access(unittest.TestCase):
    def test_off_and_admins_only(self):
        uid = new_uid()
        with with_mode("off"):
            B = FakeB(admin=True)
            A.on_callback(B, cb(uid, "cacad:home"))
            self.assertIn("switched off", B.acts[-1][2].get("text", ""))
            self.assertFalse(A.run(B, {"from": {"id": uid}, "chat": {"id": uid, "type": "private"}}, "", True))
        with with_mode("admins"):
            B = FakeB(admin=False)
            A.on_callback(B, cb(uid, "cacad:l:1"))
            self.assertIn("switched off", B.acts[-1][2].get("text", ""))
            self.assertFalse(B.screens())
            self.assertFalse(A.run(B, {"from": {"id": uid}, "chat": {"id": uid, "type": "private"}}, "", True))
        with with_mode("public"):
            B = FakeB(admin=False)
            A.on_callback(B, cb(uid, "cacad:l:1"))
            self.assertIn("Lesson 1 of 12", last_screen(B)[0])

    def test_group_gets_only_a_private_chat_button(self):
        uid, B = new_uid(), FakeB()
        with with_mode("admins"):
            msg = {"message_id": 9, "from": {"id": uid}, "chat": {"id": -100, "type": "supergroup"}}
            self.assertTrue(A.run(B, msg, "", False))
            self.assertEqual(len(B.sent), 1)
            b = buttons(B.sent[0]["markup"])
            self.assertEqual(b[0]["url"], "https://t.me/CostcopussycatCCAT_bot?start=cryptoacademy")
            A.on_callback(B, cb(uid, "cacad:home", chat_type="supergroup", cid=-100))
            self.assertEqual(B.acts[-1][2].get("url"), A.deep_link())
            self.assertFalse(B.screens())

    def test_unknown_callback(self):
        B = FakeB()
        with with_mode("admins"):
            A.on_callback(B, cb(new_uid(), "cacad:a:1:0:9"))
            self.assertIn("expired", B.acts[-1][2].get("text", ""))
            A.on_callback(B, cb(new_uid(), "cacad:l:999"))
            self.assertIn("expired", B.acts[-1][2].get("text", ""))

    def test_secret_paste_refused(self):
        seed = " ".join(["abandon"] * 11 + ["about"])   # public BIP39 test vector, not a real wallet
        B = FakeB()
        with with_mode("admins"):
            uid = new_uid()
            A.run(B, {"message_id": 3, "from": {"id": uid}, "chat": {"id": uid, "type": "private"}}, seed, True)
        self.assertTrue(any("STOP" in s["text"] for s in B.sent))
        self.assertFalse(any("abandon" in s["text"] for s in B.sent))
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts))

    def test_redact_for_log(self):
        self.assertIsNone(A.redact_for_log("hello"))
        self.assertIsNone(A.redact_for_log("/cryptoacademy"))
        self.assertEqual(A.redact_for_log("/cryptoacademy my words"), "/cryptoacademy [input not logged]")

    def test_edit_failure_falls_back_to_new_message(self):
        uid = new_uid()

        class Fails(FakeB):
            def act(self, method, why, **p):
                self.acts.append((method, why, p))
                if method == "editMessageText":
                    return {"ok": False, "description": "Bad Request: message to edit not found"}
                return {"ok": True}
        B = Fails()
        with with_mode("admins"):
            A.on_callback(B, cb(uid, "cacad:l:1"))
        self.assertIn("Lesson 1 of 12", B.sent[-1]["text"])

    def test_live_config_mode(self):
        if "crypto_academy" in LIVE_CFG:
            self.assertIn(LIVE_CFG["crypto_academy"]["mode"], ("admins", "public"))


def _registered():
    import guided_tools
    return "crypto_academy_tg" in guided_tools.TOOL_MODULES


@unittest.skipUnless(_registered(), "not registered in guided_tools yet")
class Integration(unittest.TestCase):
    """Through the real bot.process(): commands, /start deep link, menu button, lesson buttons."""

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

    def drive(self, upd, privileged):
        bot = self.bot
        acts, sent = [], []
        with mock.patch.object(bot, "is_privileged", return_value=privileged), \
                mock.patch.object(A, "cfg", return_value={"mode": "admins", "min_correct": 2}), \
                mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_, k)) or {"ok": True}), \
                mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why, k)) or {"ok": True}), \
                mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api", k)) or {"ok": True, "result": {}}):
            bot.process({}, upd)
        return acts, sent

    def msg(self, text, private=True, privileged=True):
        uid = new_uid()
        m = {"message_id": uid, "from": {"id": uid, "first_name": "t"},
             "chat": {"id": uid if private else self.bot.CHAT_ID, "type": "private" if private else "supergroup"},
             "text": text, "date": int(time.time()),
             "entities": [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]}
        return self.drive({"update_id": uid, "message": m}, privileged)

    def test_admin_dm_command_and_start_link(self):
        for text in ("/cryptoacademy", "/start cryptoacademy", "/safetycourse"):
            acts, sent = self.msg(text)
            self.assertTrue(any("Crypto Safety Academy" in t and "Progress: 0/12" in t for _w, t, _k in sent), (text, sent))

    def test_non_admin_gets_no_academy(self):
        acts, sent = self.msg("/cryptoacademy", privileged=False)
        self.assertFalse(any("Progress: 0/12" in t for _w, t, _k in sent), sent)

    def test_group_command_gives_dm_button(self):
        _reset_group_cooldowns()   # earlier tests may have used the group chat within the cooldown
        acts, sent = self.msg("/cryptoacademy", private=False)
        self.assertTrue(any("private chat" in t for _w, t, _k in sent), sent)

    def test_lesson_button_routes_through_bot(self):
        uid = new_uid()
        acts, sent = self.drive({"update_id": uid, "callback_query": cb(uid, "cacad:l:1")}, True)
        edits = [a for a in acts if a[0] == "editMessageText"]
        self.assertTrue(edits and "Lesson 1 of 12" in edits[-1][2]["text"], acts)
        acts, sent = self.drive({"update_id": uid + 1, "callback_query": cb(uid, "cacad:l:1")}, False)
        self.assertFalse([a for a in acts if a[0] == "editMessageText"], acts)

    def test_menu_open_button_deep_links(self):
        uid = new_uid()
        acts, sent = self.drive({"update_id": uid, "callback_query": cb(uid, "cryptoacademy:open")}, True)
        self.assertTrue(any(a[0] == "answerCallbackQuery" and a[2].get("url", "").endswith("start=cryptoacademy") for a in acts), acts)

    def test_menu_button_admins_only_private(self):
        import free_tools_menu as M
        with mock.patch.object(A, "cfg", return_value={"mode": "admins", "min_correct": 2}):
            for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
                self.assertNotIn("cryptoacademy:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
            found = [(c, b.get("text")) for c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                     if b.get("callback_data") == "cryptoacademy:open"]
        self.assertEqual(found, [("learn", "\U0001F393 Crypto Safety Academy")], found)



# ======================= Kepler #2 review fixes (Dec 30 2026) =======================
def _att(uid):
    qz = A.get_user(uid).get("quiz") or {}
    return A.quiz_attempt(qz)


def _answer_right(B, uid, n, qi, correct=True):
    right = A.question(n, qi, _att(uid))[2]
    tap(B, uid, "cacad:a:%d:%d:%d:%d" % (n, qi, _att(uid), right if correct else (right + 1) % 4))


def _group_msg(uid, chat_id=-100, text="/cryptoacademy"):
    return {"message_id": 9, "from": {"id": uid}, "chat": {"id": chat_id, "type": "supergroup"}, "text": text}


def _reset_group_cooldowns():
    A._group_user_hits.clear()
    A._group_chat_hits.clear()


class ReviewFixes(unittest.TestCase):
    # ---- M1: group cooldown ----
    def test_m1_group_per_user_cooldown(self):
        _reset_group_cooldowns()
        uid, B = new_uid(), FakeB()
        with with_mode("public"):
            self.assertTrue(A.run(B, _group_msg(uid), "", False))
            self.assertEqual(len(B.sent), 1)
            self.assertTrue(A.run(B, _group_msg(uid, text="/safetycourse"), "", False))
            self.assertEqual(len(B.sent), 1, "same member repeating in the same chat must be on cooldown")
        self.assertIn("academy_group_cooldown", [a for a, _k in B.logs])

    def test_m1_group_per_chat_cooldown(self):
        _reset_group_cooldowns()
        B = FakeB()
        with with_mode("public"):
            A.run(B, _group_msg(new_uid()), "", False)
            A.run(B, _group_msg(new_uid()), "", False)   # different member, same chat
            self.assertEqual(len(B.sent), 1, "a second member in the same chat within the chat cooldown is skipped")
            A.run(B, _group_msg(new_uid(), chat_id=-200), "", False)   # another chat is independent
            self.assertEqual(len(B.sent), 2)

    def test_m1_cooldown_expires_and_is_configurable(self):
        _reset_group_cooldowns()
        uid = new_uid()
        self.assertFalse(A.group_cooldown_hit(-100, uid, now=1000.0))
        self.assertTrue(A.group_cooldown_hit(-100, uid, now=1030.0))
        self.assertTrue(A.group_cooldown_hit(-100, uid + 1, now=1059.0))
        self.assertFalse(A.group_cooldown_hit(-100, uid + 1, now=1061.0))
        self.assertTrue(A.group_cooldown_hit(-100, uid, now=1062.0))   # chat cooldown restarted at 1061
        self.assertFalse(A.group_cooldown_hit(-100, uid, now=1122.0))
        c = A.cfg()
        self.assertEqual((c["group_user_cooldown_seconds"], c["group_chat_cooldown_seconds"], c["group_delete_seconds"]),
                         (60, 60, 120))

    def test_m1_group_button_auto_deletes(self):
        _reset_group_cooldowns()
        uid, B = new_uid(), FakeB()
        started = []

        class FakeTimer:
            def __init__(self, secs, fn):
                self.secs, self.fn, self.daemon = secs, fn, False

            def start(self):
                started.append(self)
        with with_mode("public"), mock.patch.object(A.threading, "Timer", FakeTimer):
            A.run(B, _group_msg(uid), "", False)
        self.assertEqual(len(started), 1)
        self.assertEqual(started[0].secs, 120.0)
        self.assertTrue(started[0].daemon)
        started[0].fn()
        dels = [a for a in B.acts if a[0] == "deleteMessage"]
        self.assertEqual(len(dels), 1)
        self.assertEqual((dels[0][2]["chat_id"], dels[0][2]["message_id"]), (-100, 6))
        # the reply itself is still only the private-chat button
        self.assertEqual(buttons(B.sent[0]["markup"])[0]["url"], A.deep_link())

    def test_m1_private_chat_not_limited_by_group_cooldown(self):
        _reset_group_cooldowns()
        uid, B = new_uid(), FakeB()
        with with_mode("public"):
            for _ in range(3):
                A.run(B, {"message_id": 1, "from": {"id": uid}, "chat": {"id": uid, "type": "private"}}, "", True)
        self.assertEqual(len(B.sent), 3)

    # ---- L1-L4: lesson wording ----
    def test_l1_no_unsourced_superlative(self):
        body = CC.LESSONS[3]["body"]
        self.assertNotIn("#1 way", body)
        self.assertIn("One of the most common ways people lose crypto in Telegram groups", body)

    def test_l2_seed_phrase_restore_note(self):
        body = CC.LESSONS[1]["body"]
        self.assertIn("Never type it into a website, a form, a bot or a DM.", body)
        self.assertIn("The only place it ever goes is your own wallet app, downloaded from the official source, when you restore.", body)

    def test_l3_solana_delegate_note(self):
        body = CC.LESSONS[4]["body"]
        self.assertIn("On Ethereum-style chains this is a token approval. On Solana it can be a delegate", body)
        self.assertIn("most drains happen in the transaction itself", body)

    def test_l4_holders_step_wording(self):
        body = CC.LESSONS[11]["body"]
        self.assertIn("4. Holders: how much do the top 10 own, not counting the LP pool? Any single big wallet?", body)
        self.assertNotIn("top 10 not counting pools?", body)

    # ---- L5: certificate schedule line ----
    def test_l5_certificate_schedule_still_current(self):
        u = A._new_user()
        txt = A.certificate_text(u, "Tess")
        self.assertIn("the weekday Cat Safety Quiz and the 11 AM PT Crypto Class", txt)
        try:
            import class_mode
            self.assertEqual(class_mode.class_time(), "11:00 AM PT")
        except ImportError:
            pass

    # ---- L6: shuffle ----
    def test_l6_answer_positions_balanced_each_attempt(self):
        from collections import Counter
        for att in range(8):
            c = Counter()
            for x in CC.LESSONS:
                for qi, q in enumerate(x["quiz"]):
                    _t, opts, right, _e = A.question(x["n"], qi, att)
                    self.assertEqual(opts[right], q["options"][q["answer"]])
                    self.assertEqual(sorted(opts), sorted(q["options"]))
                    c[right] += 1
            self.assertLessEqual(max(c[i] for i in range(4)), 12, (att, c))
            self.assertGreaterEqual(min(c[i] for i in range(4)), 5, (att, c))

    def test_l6_retry_changes_option_order(self):
        changed = 0
        for x in CC.LESSONS:
            for qi in range(3):
                if A.question(x["n"], qi, 0)[2] != A.question(x["n"], qi, 1)[2]:
                    changed += 1
        self.assertGreaterEqual(changed, 18, changed)

    def test_l6_retry_uses_next_attempt_and_survives_resume(self):
        uid, B = new_uid(), FakeB()
        with with_mode("public"):
            tap(B, uid, "cacad:q:1")
            self.assertEqual(_att(uid), 0)
            for qi in range(3):
                _answer_right(B, uid, 1, qi, correct=False)
                tap(B, uid, "cacad:nx:1:%d:%d" % (qi, _att(uid)))
            tap(B, uid, "cacad:q:1")   # retry
            u = A.get_user(uid)
            self.assertEqual(_att(uid), 1)
            self.assertEqual(u["tries"], {"1": 2})
            shown = last_screen(B)[0]
            for i, o in enumerate(A.question(1, 0, 1)[1]):
                self.assertIn("%s) %s" % (A.LETTERS[i], o), shown)
            tap(B, uid, "cacad:q:1")   # resume same attempt, no new try counted
            self.assertEqual(_att(uid), 1)
            self.assertEqual(A.get_user(uid)["tries"], {"1": 2})
            _answer_right(B, uid, 1, 0)   # scored against attempt 1 order
            self.assertIn("Correct!", last_screen(B)[0])

    # ---- L7 ----
    def test_l7_other_lesson_quiz_is_kept(self):
        uid, B = new_uid(), FakeB()
        with with_mode("public"):
            tap(B, uid, "cacad:q:1")
            _answer_right(B, uid, 1, 0)
            tap(B, uid, "cacad:nx:1:0:%d" % _att(uid))
            for qi in (1, 2):
                _answer_right(B, uid, 1, qi)
                tap(B, uid, "cacad:nx:1:%d:%d" % (qi, _att(uid)))
            tap(B, uid, "cacad:q:1")
            _answer_right(B, uid, 1, 0)   # mid-quiz on lesson 1 (retake), question 1 answered
            before = A.get_user(uid)["quiz"]
            screens_before = len(B.screens())
            A.on_callback(B, cb(uid, "cacad:q:2"))   # try to start lesson 2 quiz? lesson 2 unlocked after passing 1
            self.assertIn("still in the Lesson 1 quiz", B.acts[-1][2].get("text", ""))
            self.assertEqual(A.get_user(uid)["quiz"], before)
            self.assertEqual(len(B.screens()), screens_before)

    # ---- L8 ----
    def test_l8_no_per_user_lock_dict(self):
        self.assertFalse(hasattr(A, "_user_locks"))
        self.assertFalse(hasattr(A, "_user_lock"))

    def test_l8_concurrent_taps_stay_consistent(self):
        import threading as th
        uid, B = new_uid(), FakeB()
        with with_mode("public"):
            tap(B, uid, "cacad:q:1")
            right = A.question(1, 0, _att(uid))[2]
            ts = [th.Thread(target=A.on_callback, args=(B, cb(uid, "cacad:a:1:0:%d" % right))) for _ in range(8)]
            for t_ in ts:
                t_.start()
            for t_ in ts:
                t_.join()
        self.assertEqual(A.get_user(uid)["quiz"]["ok"], 1)

    def test_l8_certificate_button_cooldown(self):
        uid, B = new_uid(), FakeB()
        with with_mode("public"):
            def _all(u):
                u["done"] = {str(i): 3 for i in range(1, 13)}
                u["cert"] = {"id": "CCAT-ACAD-X", "at": 1, "score": 36}
            A.update_user(uid, _all)
            tap(B, uid, "cacad:cert")
            tap(B, uid, "cacad:cert")
            tap(B, uid, "cacad:cert")
            self.assertEqual(len([s for s in B.sent if s["why"] == "academy:certificate"]), 1)
            self.assertIn("just sent", B.acts[-1][2].get("text", ""))
            A._cert_sent[uid] -= A.CERT_GAP_SECONDS + 1
            tap(B, uid, "cacad:cert")
            self.assertEqual(len([s for s in B.sent if s["why"] == "academy:certificate"]), 2)

    # ---- L9 ----
    def test_l9_delete_my_academy_data(self):
        uid, other, B = new_uid(), new_uid(), FakeB()
        with with_mode("public"):
            def _all(u):
                u["done"] = {str(i): 3 for i in range(1, 13)}
                u["cert"] = {"id": "CCAT-ACAD-X", "at": 1, "score": 36}
            A.update_user(uid, _all)
            A.update_user(other, lambda u: u["done"].update({"1": 3}))
            tap(B, uid, "cacad:home")
            self.assertIn("cacad:delete", [b.get("callback_data") for b in buttons(last_screen(B)[1])])
            tap(B, uid, "cacad:delete")
            self.assertIn("Delete your academy data?", last_screen(B)[0])
            self.assertIn(str(uid), json.load(open(A.STATE_PATH))["users"])   # asking doesn't delete
            tap(B, uid, "cacad:deleteyes")
            users = json.load(open(A.STATE_PATH))["users"]
            self.assertNotIn(str(uid), users)
            self.assertIn(str(other), users)
            self.assertIn("Progress: 0/12", last_screen(B)[0])
            self.assertNotIn("cacad:cert", [b.get("callback_data") for b in buttons(last_screen(B)[1])])
        self.assertIn("academy_data_deleted", [a for a, _k in B.logs])

    def test_l9_new_member_has_no_delete_button(self):
        _t, kb = A.home_screen(A._new_user(), "Tess")
        self.assertNotIn("cacad:delete", [b.get("callback_data") for b in buttons(kb)])

    def test_l9_corrupt_file_writes_admin_log(self):
        path = A.STATE_PATH
        try:
            A.STATE_PATH = os.path.join(_TEST_DIR, "corrupt_logged.json")
            with open(A.STATE_PATH, "w") as f:
                f.write("{not json")
            with mock.patch.object(A, "_admin_log") as lg:
                A.get_user(1)
            self.assertEqual(lg.call_args[0][0], "academy_progress_corrupt")
        finally:
            A.STATE_PATH = path


# ======================= Kepler #2 v2 fix-check (Dec 30 2026) =======================
class FixCheckV3(unittest.TestCase):
    # ---- M1: never import bot a second time ----
    def test_v3_m1_source_never_imports_bot(self):
        src = open(A.__file__, encoding="utf-8").read()
        self.assertNotRegex(src, r"(?m)^\s*import bot\b")
        self.assertNotRegex(src, r"(?m)^\s*from bot\b")

    def test_v3_m1_logs_via_main_when_bot_runs_as_script(self):
        import types
        # Simulate the live process: bot.py is loaded as __main__, and "bot" is not in sys.modules.
        fake_main = types.ModuleType("__main__")
        calls = []
        fake_main.log = lambda action, **kw: calls.append(action)
        fake_main.process = lambda *a, **k: None
        fake_main.CHAT_ID = -100
        saved_bot = sys.modules.pop("bot", None)
        saved_main = sys.modules["__main__"]
        sys.modules["__main__"] = fake_main
        path = A.STATE_PATH
        try:
            self.assertIs(A._bot_module(), fake_main)
            A.STATE_PATH = os.path.join(_TEST_DIR, "v3_corrupt_main.json")
            with open(A.STATE_PATH, "w") as f:
                f.write("{not json")
            A.get_user(1)
            self.assertIn("academy_progress_corrupt", calls)
            self.assertNotIn("bot", sys.modules, "the admin log imported bot as a second module")
        finally:
            A.STATE_PATH = path
            sys.modules["__main__"] = saved_main
            if saved_bot is not None:
                sys.modules["bot"] = saved_bot

    def test_v3_m1_no_bot_module_falls_back_to_stderr(self):
        with mock.patch.object(A, "_bot_module", return_value=None), mock.patch.object(A.sys.stderr, "write") as w:
            A._admin_log("academy_progress_corrupt", error="X")
        self.assertTrue(w.called)

    # ---- L1: old attempt buttons are closed ----
    def test_v3_l1_buttons_carry_attempt(self):
        _t, kb = A.question_screen(1, 0, 0, 2)
        data = [b["callback_data"] for b in buttons(kb) if b["callback_data"].startswith("cacad:a:")]
        self.assertEqual(data, ["cacad:a:1:0:2:%d" % i for i in range(4)])
        _t, kb = A.feedback_screen(1, 0, 0, 2)
        self.assertEqual(buttons(kb)[0]["callback_data"], "cacad:nx:1:0:2")
        for d in data + ["cacad:nx:1:0:2", "cacad:a:1:0:0", "cacad:nx:1:0"]:
            self.assertTrue(A._CB_RE.match(d), d)
            self.assertLessEqual(len(d.encode()), 64)

    def test_v3_l1_old_attempt_answer_and_next_are_closed(self):
        uid, B = new_uid(), FakeB()
        with with_mode("public"):
            tap(B, uid, "cacad:q:1")
            old_right = A.question(1, 0, 0)[2]
            for qi in range(3):   # fail attempt 0
                _answer_right(B, uid, 1, qi, correct=False)
                tap(B, uid, "cacad:nx:1:%d:%d" % (qi, _att(uid)))
            tap(B, uid, "cacad:q:1")   # retake = attempt 1
            self.assertEqual(_att(uid), 1)
            before = dict(A.get_user(uid)["quiz"])
            # old attempt-0 answer button tapped during the retake
            A.on_callback(B, cb(uid, "cacad:a:1:0:0:%d" % old_right))
            self.assertIn("closed", [a for a in B.acts if a[0] == "answerCallbackQuery"][-1][2].get("text", ""))
            self.assertEqual(A.get_user(uid)["quiz"], before)
            # old-format button (no attempt) also counts as attempt 0
            A.on_callback(B, cb(uid, "cacad:a:1:0:%d" % old_right))
            self.assertIn("closed", [a for a in B.acts if a[0] == "answerCallbackQuery"][-1][2].get("text", ""))
            self.assertEqual(A.get_user(uid)["quiz"], before)
            # current attempt works
            _answer_right(B, uid, 1, 0)
            self.assertIsNotNone(A.get_user(uid)["quiz"]["picked"])
            # old attempt-0 next button does not advance the retake
            before = dict(A.get_user(uid)["quiz"])
            A.on_callback(B, cb(uid, "cacad:nx:1:0:0"))
            self.assertIn("Already done", B.acts[-1][2].get("text", ""))
            self.assertEqual(A.get_user(uid)["quiz"], before)
            tap(B, uid, "cacad:nx:1:0:1")
            self.assertEqual(A.get_user(uid)["quiz"]["qi"], 1)

    # ---- L2: stale taps after delete don't recreate a record ----
    def test_v3_l2_stale_tap_after_delete_leaves_no_stub(self):
        uid, B = new_uid(), FakeB()
        with with_mode("public"):
            tap(B, uid, "cacad:q:1")
            _answer_right(B, uid, 1, 0)
            tap(B, uid, "cacad:delete")
            tap(B, uid, "cacad:deleteyes")
            self.assertNotIn(str(uid), json.load(open(A.STATE_PATH))["users"])
            raw_before = open(A.STATE_PATH, encoding="utf-8").read()
            tap(B, uid, "cacad:a:1:0:0:1")      # stale answer
            tap(B, uid, "cacad:nx:1:0:0")       # stale next
            tap(B, uid, "cacad:a:1:0:1")        # stale old-format answer
            self.assertNotIn(str(uid), json.load(open(A.STATE_PATH))["users"])
            self.assertEqual(open(A.STATE_PATH, encoding="utf-8").read(), raw_before)
            # a real action still creates the record
            tap(B, uid, "cacad:q:1")
            self.assertIn(str(uid), json.load(open(A.STATE_PATH))["users"])

    def test_v3_l2_update_user_no_save_sentinel(self):
        uid = new_uid()
        A.update_user(uid, lambda u: A._NO_SAVE)
        self.assertNotIn(str(uid), json.load(open(A.STATE_PATH))["users"])

    # ---- L3: group button delete survives a restart ----
    def test_v3_l3_group_delete_queued_in_pending_deletes(self):
        import bot
        _reset_group_cooldowns()
        old_mod = bot.MOD_PATH
        bot.MOD_PATH = os.path.join(_TEST_DIR, "v3_mod_state.json")
        try:
            if os.path.exists(bot.MOD_PATH):
                os.remove(bot.MOD_PATH)
            uid, B = new_uid(), FakeB()
            started = []

            class FakeTimer:
                def __init__(self, secs, fn):
                    self.daemon = False

                def start(self):
                    started.append(1)
            with with_mode("public"), mock.patch.object(A.threading, "Timer", FakeTimer):
                A.run(B, _group_msg(uid, chat_id=bot.CHAT_ID), "", False)
            self.assertEqual(len(B.sent), 1)
            self.assertEqual(started, [], "should use the saved pending-deletes list, not an in-memory timer")
            pd = json.load(open(bot.MOD_PATH))["pending_deletes"]
            mine = [p for p in pd if p["message_id"] == 6]
            self.assertEqual(len(mine), 1, pd)
            self.assertAlmostEqual(mine[0]["at"] - time.time(), 120, delta=10)
            # "restart": the queue is on disk, so a fresh read still has it
            self.assertIn(6, [p["message_id"] for p in json.load(open(bot.MOD_PATH))["pending_deletes"]])
        finally:
            bot.MOD_PATH = old_mod

    def test_v3_l3_other_chat_falls_back_to_timer(self):
        import bot
        started = []

        class FakeTimer:
            def __init__(self, secs, fn):
                self.daemon = False

            def start(self):
                started.append(1)
        queued = []
        with mock.patch.object(bot, "schedule_delete", side_effect=lambda *a: queued.append(a)), \
                mock.patch.object(A.threading, "Timer", FakeTimer):
            A._schedule_group_delete(FakeB(), bot.CHAT_ID - 12345, 77, 120)
        self.assertEqual(queued, [])
        self.assertEqual(started, [1])

if __name__ == "__main__":
    unittest.main(verbosity=2)
