#!/usr/bin/env python3
"""Security Checkup (/checkup) tests. Offline, dry-run, temp store and temp config, network blocked."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import json  # noqa: E402
import stat  # noqa: E402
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

import security_checkup_tg as S  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="security_checkup_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
S.STATE_PATH = os.path.join(_TEST_DIR, "security_checkup.json")
S.TAP_GAP_SECONDS = 0.0
with open(os.path.join(HERE, "config.json"), encoding="utf-8") as _f:
    LIVE_CFG = json.load(_f)
SEED = ("abandon ability able about above absent absorb abstract absurd abuse access accident "
        "account accuse achieve acid")
ALL_YES = {k: "y" for k in S.IDS}


def set_mode(m, **extra):
    p = os.path.join(_TEST_DIR, "cfg_%s.json" % m)
    sec = {"mode": m}
    sec.update(extra)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"security_checkup": sec}, f)
    S.CFG_PATH = p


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
        return {"ok": True, "result": {"message_id": 50}}  # same id as cb(): the tap is on the screen the bot sent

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
    return S.on_callback(B, cb(uid, data, chat_type))


def last(B):
    s = B.screens()
    return s[-1] if s else (None, None)


def buttons(markup):
    return [b for row in (markup or {}).get("inline_keyboard", []) for b in row]


def datas(markup):
    return [b.get("callback_data") for b in buttons(markup)]


def answer_all(B, uid, answers):
    tap(B, uid, "secup:go")
    for k, iid in enumerate(S.IDS):
        tap(B, uid, "secup:a:%d:%s" % (k, answers[iid]))


def msg(uid=7, text="/checkup", chat_type="private"):
    return {"message_id": 99, "text": text, "from": {"id": uid, "first_name": "Tess"},
            "chat": {"id": uid if chat_type == "private" else -100123, "type": chat_type}}


class Base(unittest.TestCase):
    def setUp(self):
        set_mode("admins")
        if os.path.exists(S.STATE_PATH):
            os.remove(S.STATE_PATH)
        S._last_tap.clear()
        S._group_user_hits.clear()
        S._group_chat_hits.clear()
        S._share_sent.clear()


class TestContent(Base):
    def test_items_shape(self):
        self.assertEqual(S.TOTAL, 18)
        self.assertEqual(len(set(S.IDS)), S.TOTAL)
        for it in S.ITEMS:
            self.assertIn(it["area"], S.AREA_BY_ID)
            self.assertIn(it["w"], (5, 7, 10))
            self.assertTrue(it["q"].endswith("?") or it["q"].endswith(".)"), it["id"])
            self.assertGreaterEqual(len(it["fix"]), 3, it["id"])
            self.assertTrue(all(isinstance(s, str) and len(s) > 20 for s in it["fix"]))
            self.assertLessEqual(len(it["short"]), 48)
        for aid, _i, _t in S.AREAS:
            self.assertGreaterEqual(len([i for i in S.ITEMS if i["area"] == aid]), 4)

    def test_never_asks_for_secrets(self):
        for it in S.ITEMS:
            low = (it["q"]).lower()
            for bad in ("type your", "paste your", "send me", "enter your seed", "share your phrase"):
                self.assertNotIn(bad, low, it["id"])

    def test_only_exchange_allows_na(self):
        self.assertEqual([i["id"] for i in S.ITEMS if i["na"]], ["exchange_2fa"])

    def test_every_screen_fits_and_callbacks_short(self):
        u = S._new_user()
        u["a"] = {k: "n" for k in S.IDS}
        screens = [S.home_screen(u, "Tess"), S.results_screen(u), S.fixes_screen(u)]
        screens += [S.question_screen(u, k) for k in range(S.TOTAL)]
        screens += [S.fix_screen(u, k) for k in range(S.TOTAL)]
        u2 = S._new_user()
        screens += [S.home_screen(u2), S.question_screen(u2, 0)]
        for text, kb in screens:
            self.assertLess(len(text), 4096)
            for b in buttons(kb):
                self.assertLessEqual(len(b["text"]), 64)
                if "callback_data" in b:
                    self.assertLessEqual(len(b["callback_data"].encode()), 64)
                    self.assertTrue(S._CB_RE.match(b["callback_data"]), b["callback_data"])

    def test_footer_and_no_links_except_deeplink(self):
        u = S._new_user()
        u["a"] = dict(ALL_YES)
        text, _kb = S.results_screen(u)
        self.assertIn(S.FOOTER, text)
        self.assertNotIn("http", text)


class TestScoring(Base):
    def test_all_yes_all_no(self):
        self.assertEqual(S.score(ALL_YES), 100)
        self.assertEqual(S.grade(100)[0], "A")
        self.assertEqual(S.score({k: "n" for k in S.IDS}), 0)
        self.assertEqual(S.grade(0)[0], "F")
        self.assertEqual(S.score({k: "u" for k in S.IDS}), 0)

    def test_weighting(self):
        total = sum(i["w"] for i in S.ITEMS)
        a = dict(ALL_YES)
        a["tg_2sv"] = "n"
        self.assertEqual(S.score(a), round(100.0 * (total - 10) / total))
        a = dict(ALL_YES)
        a["approvals"] = "n"
        self.assertEqual(S.score(a), round(100.0 * (total - 5) / total))

    def test_na_excluded(self):
        a = {k: "n" for k in S.IDS}
        a["exchange_2fa"] = "x"
        self.assertEqual(S.score(a), 0)
        a = dict(ALL_YES)
        a["exchange_2fa"] = "x"
        self.assertEqual(S.score(a), 100)
        areas = {x[0]: x for x in S.area_scores(a)}
        total_acc = sum(i["w"] for i in S.ITEMS if i["area"] == "accounts")
        self.assertEqual(areas["accounts"][4], total_acc - 10)

    def test_grades(self):
        self.assertEqual([S.grade(x)[0] for x in (95, 90, 89, 75, 74, 60, 59, 40, 39, 0)],
                         ["A", "A", "B", "B", "C", "C", "D", "D", "F", "F"])

    def test_gaps_order(self):
        a = dict(ALL_YES)
        a.update({"approvals": "n", "tg_2sv": "u", "email_secure": "n", "seed_offline": "n"})
        self.assertEqual([i["id"] for i in S.gaps(a)], ["seed_offline", "tg_2sv", "email_secure", "approvals"])

    def test_urgent(self):
        a = dict(ALL_YES)
        self.assertFalse(S.urgent(a))
        a["seed_never_typed"] = "n"
        self.assertTrue(S.urgent(a))
        u = S._new_user()
        u["a"] = a
        text, kb = S.results_screen(u)
        self.assertIn("URGENT", text)
        self.assertEqual(datas(kb)[0], "secup:fx:%d" % S.IDS.index("seed_never_typed"))

    def test_next_unanswered(self):
        self.assertEqual(S.next_unanswered({}), 0)
        a = {S.IDS[0]: "y", S.IDS[1]: "n"}
        self.assertEqual(S.next_unanswered(a), 2)
        a = {k: "y" for k in S.IDS[1:]}
        self.assertEqual(S.next_unanswered(a, 5), 0)
        self.assertIsNone(S.next_unanswered(ALL_YES))


class TestFlow(Base):
    def test_full_run(self):
        B = FakeB()
        S.run(B, msg(), "", True)
        self.assertIn("Start the checkup", json.dumps(B.sent[-1]["markup"]))
        answers = dict(ALL_YES)
        answers.update({"tg_2sv": "n", "carrier_pin": "u", "exchange_2fa": "x"})
        answer_all(B, 7, answers)
        text, kb = last(B)
        self.assertIn("Your Security Checkup", text)
        self.assertIn("Score: %d/100" % S.score(answers), text)
        self.assertIn("Telegram Two-Step Verification on", text)
        self.assertIn("secup:fx:%d" % S.IDS.index("tg_2sv"), datas(kb))
        self.assertTrue(any(a == "checkup_complete" for a, _k in B.logs))
        u = S.get_user(7)
        self.assertEqual(len(u["hist"]), 1)
        self.assertIsNotNone(u["done_at"])
        self.assertEqual(u["a"], answers)

    def test_question_screens_progress(self):
        B = FakeB()
        tap(B, 7, "secup:go")
        text, kb = last(B)
        self.assertIn("Question 1 of 18", text)
        self.assertNotIn("secup:q:-1", datas(kb))
        tap(B, 7, "secup:a:0:y")
        text, kb = last(B)
        self.assertIn("Question 2 of 18", text)
        self.assertIn("secup:q:0", datas(kb))
        exch = S.IDS.index("exchange_2fa")
        text, kb = S.question_screen(S.get_user(7), exch)
        self.assertIn("secup:a:%d:x" % exch, datas(kb))
        text, kb = S.question_screen(S.get_user(7), 0)
        self.assertNotIn("secup:a:0:x", datas(kb))
        self.assertIn("Your answer: Yes", text)

    def test_resume(self):
        B = FakeB()
        tap(B, 7, "secup:go")
        for k in range(5):
            tap(B, 7, "secup:a:%d:y" % k)
        S.run(B, msg(), "", True)
        self.assertIn("question 6 of 18", B.sent[-1]["text"])
        self.assertIn("secup:q:5", datas(B.sent[-1]["markup"]))
        tap(B, 7, "secup:go")
        self.assertIn("Question 6 of 18", last(B)[0])

    def test_back_and_change_after_complete(self):
        B = FakeB()
        answer_all(B, 7, ALL_YES)
        self.assertIn("100/100", last(B)[0])
        tap(B, 7, "secup:q:3")
        tap(B, 7, "secup:a:3:n")
        text, _kb = last(B)
        self.assertIn("Your Security Checkup", text)
        self.assertLess(S.score(S.get_user(7)["a"]), 100)
        self.assertEqual(len(S.get_user(7)["hist"]), 1)

    def test_fix_flow(self):
        B = FakeB()
        a = dict(ALL_YES)
        a["tg_2sv"] = "n"
        answer_all(B, 7, a)
        k = S.IDS.index("tg_2sv")
        tap(B, 7, "secup:fx:%d" % k)
        text, kb = last(B)
        self.assertIn("Two-Step Verification > Set Password", text)
        self.assertIn("secup:ok:%d" % k, datas(kb))
        before = S.score(S.get_user(7)["a"])
        tap(B, 7, "secup:ok:%d" % k)
        self.assertIn("Score %d \u2192 100" % before, B.toasts()[-1])
        u = S.get_user(7)
        self.assertEqual(u["fixed"], ["tg_2sv"])
        self.assertEqual(S.score(u["a"]), 100)
        self.assertIn("Up %d points" % (100 - before), last(B)[0])
        tap(B, 7, "secup:ok:%d" % k)
        self.assertEqual(B.toasts()[-1], "Already marked as fixed")
        tap(B, 7, "secup:fx:%d" % k)
        self.assertIn("covered", last(B)[0])
        self.assertNotIn("secup:ok:%d" % k, datas(last(B)[1]))

    def test_unsure_fix_text(self):
        B = FakeB()
        a = dict(ALL_YES)
        a["carrier_pin"] = "u"
        answer_all(B, 7, a)
        tap(B, 7, "secup:fx:%d" % S.IDS.index("carrier_pin"))
        self.assertIn("Not sure?", last(B)[0])

    def test_changing_fixed_back_to_no_unfixes(self):
        B = FakeB()
        a = dict(ALL_YES)
        a["tg_2sv"] = "n"
        answer_all(B, 7, a)
        k = S.IDS.index("tg_2sv")
        tap(B, 7, "secup:ok:%d" % k)
        tap(B, 7, "secup:a:%d:n" % k)
        self.assertEqual(S.get_user(7)["fixed"], [])

    def test_fixes_list(self):
        B = FakeB()
        answer_all(B, 7, {k: "n" for k in S.IDS})
        text, kb = last(B)
        self.assertIn("All 18 fixes", json.dumps(kb, ensure_ascii=False))
        tap(B, 7, "secup:fixes")
        text, kb = last(B)
        self.assertIn("All fixes (18)", text)
        self.assertEqual(len([d for d in datas(kb) if d.startswith("secup:fx:")]), 18)

    def test_results_before_complete_redirects(self):
        B = FakeB()
        tap(B, 7, "secup:go")
        tap(B, 7, "secup:a:0:y")
        for data in ("secup:res", "secup:fixes", "secup:share"):
            tap(B, 7, data)
            self.assertEqual(B.toasts()[-1], "Finish the questions first.")
        tap(B, 7, "secup:fx:3")
        self.assertIn("expired", B.toasts()[-1])
        tap(B, 7, "secup:ok:3")
        self.assertEqual(B.toasts()[-1], "Already marked as fixed")
        self.assertNotIn("fixed", json.dumps(S.get_user(7)["fixed"]))

    def test_bad_inputs(self):
        B = FakeB()
        for data in ("secup:a:0:x", "secup:a:99:y", "secup:q:99", "secup:fx:99", "secup:ok:99", "secup:zz",
                     "secup:a:0:q", "cacad:home", "secup:q:1x"):
            tap(B, 7, data)
            self.assertIn("expired", B.toasts()[-1] or "", data)
        self.assertFalse(S.has_record(7))

    def test_share(self):
        B = FakeB()
        a = dict(ALL_YES)
        a["tg_2sv"] = "n"
        answer_all(B, 7, a)
        tap(B, 7, "secup:share")
        text = B.sent[-1]["text"]
        self.assertIn("I scored %d/100" % S.score(a), text)
        self.assertIn("t.me/CostcopussycatCCAT_bot?start=checkup", text)
        self.assertNotIn("Telegram Two-Step", text)
        self.assertNotIn("Tess", text)
        n = len(B.sent)
        tap(B, 7, "secup:share")
        self.assertEqual(len(B.sent), n)
        self.assertIn("Already sent", B.toasts()[-1])

    def test_redo_keeps_history(self):
        B = FakeB()
        answer_all(B, 7, ALL_YES)
        tap(B, 7, "secup:redo")
        self.assertIn("Start the checkup over?", last(B)[0])
        tap(B, 7, "secup:redoyes")
        u = S.get_user(7)
        self.assertEqual(u["a"], {})
        self.assertEqual(len(u["hist"]), 1)
        self.assertIn("Question 1 of 18", last(B)[0])
        answer_all(B, 7, {k: "n" for k in S.IDS})
        self.assertIn("Down 100 points", last(B)[0])
        self.assertEqual(len(S.get_user(7)["hist"]), 2)

    def test_delete(self):
        B = FakeB()
        answer_all(B, 7, ALL_YES)
        self.assertTrue(S.has_record(7))
        S.run(B, msg(), "", True)
        self.assertIn("secup:del", datas(B.sent[-1]["markup"]))
        tap(B, 7, "secup:del")
        tap(B, 7, "secup:delyes")
        self.assertFalse(S.has_record(7))
        self.assertEqual(B.toasts()[-1], "Deleted")
        tap(B, 7, "secup:delyes")
        self.assertEqual(B.toasts()[-1], "Nothing saved")

    def test_stale_taps_never_create_records(self):
        B = FakeB()
        for data in ("secup:home", "secup:res", "secup:fixes", "secup:ok:0", "secup:redoyes", "secup:delyes",
                     "secup:go", "secup:q:3", "secup:share", "secup:redo", "secup:del"):
            tap(B, 8, data)
        self.assertFalse(S.has_record(8))

    def test_double_tap_ignored(self):
        S.TAP_GAP_SECONDS = 5.0
        try:
            B = FakeB()
            tap(B, 7, "secup:go")
            tap(B, 7, "secup:a:0:n")
            n = len(B.screens())
            tap(B, 7, "secup:a:0:n")
            self.assertEqual(len(B.screens()), n)
        finally:
            S.TAP_GAP_SECONDS = 0.0

    def test_users_isolated(self):
        B = FakeB()
        answer_all(B, 7, ALL_YES)
        answer_all(B, 9, {k: "n" for k in S.IDS})
        self.assertEqual(S.score(S.get_user(7)["a"]), 100)
        self.assertEqual(S.score(S.get_user(9)["a"]), 0)


class TestAccess(Base):
    def test_modes(self):
        set_mode("off")
        self.assertFalse(S.handles("checkup"))
        self.assertFalse(S.run(FakeB(), msg(), "", True))
        set_mode("admins")
        self.assertTrue(S.handles("checkup"))
        self.assertTrue(S.handles("securitycheckup"))
        self.assertFalse(S.handles("cryptoacademy"))
        self.assertFalse(S.is_on())
        set_mode("public")
        self.assertTrue(S.is_on())
        set_mode("bogus")
        self.assertEqual(S.mode(), "off")

    def test_non_admin_blocked_while_admins(self):
        B = FakeB(admin=False)
        self.assertFalse(S.run(B, msg(), "", True))
        tap(B, 7, "secup:go")
        self.assertIn("switched off", B.toasts()[-1])
        self.assertFalse(S.has_record(7))
        set_mode("public")
        self.assertTrue(S.run(B, msg(), "", True))

    def test_group_reply_is_button_only(self):
        B = FakeB()
        with mock.patch.object(S, "_schedule_group_delete") as sd:
            self.assertTrue(S.run(B, msg(chat_type="supergroup"), "", False))
            self.assertTrue(sd.called)
        self.assertEqual(len(B.sent), 1)
        mk = B.sent[0]["markup"]
        self.assertEqual(buttons(mk)[0]["url"], S.deep_link())
        self.assertNotIn("callback_data", buttons(mk)[0])
        with mock.patch.object(S, "_schedule_group_delete"):
            S.run(B, msg(chat_type="supergroup"), "", False)
            S.run(B, msg(uid=8, chat_type="supergroup"), "", False)
        self.assertEqual(len(B.sent), 1)
        self.assertTrue(any(a == "checkup_group_cooldown" for a, _k in B.logs))

    def test_group_cooldown_config(self):
        set_mode("admins", group_user_cooldown_seconds=0, group_chat_cooldown_seconds=0)
        self.assertFalse(S.group_cooldown_hit(1, 2, now=100.0))
        self.assertFalse(S.group_cooldown_hit(1, 2, now=100.1))
        set_mode("admins", group_user_cooldown_seconds="junk")
        self.assertEqual(S.cfg()["group_user_cooldown_seconds"], 60.0)
        set_mode("admins", group_delete_seconds=999999)
        self.assertEqual(S.cfg()["group_delete_seconds"], 3600.0)

    def test_group_tap_opens_private(self):
        B = FakeB()
        tap(B, 7, "secup:go", chat_type="supergroup")
        meth, _w, p = B.acts[-1]
        self.assertEqual(meth, "answerCallbackQuery")
        self.assertEqual(p.get("url"), S.deep_link())
        self.assertFalse(S.has_record(7))

    def test_group_delete_timer_fallback(self):
        started = []

        class FakeTimer:
            def __init__(self, secs, fn):
                self.daemon = False

            def start(self):
                started.append(1)
        with mock.patch.object(S, "_bot_module", return_value=None), mock.patch.object(S.threading, "Timer", FakeTimer):
            S._schedule_group_delete(FakeB(), -5, 77, 120)
        self.assertEqual(started, [1])
        self.assertIsNone(S._schedule_group_delete(FakeB(), -5, 77, 0))


class TestSecrets(Base):
    def test_seed_after_command_deleted_not_echoed(self):
        for private in (True, False):
            B = FakeB()
            m = msg(text="/checkup " + SEED, chat_type="private" if private else "supergroup")
            self.assertTrue(S.run(B, m, SEED, private))
            self.assertTrue(any(meth == "deleteMessage" for meth, _w, _p in B.acts), B.acts)
            blob = json.dumps(B.sent) + json.dumps(B.acts) + json.dumps(B.logs)
            self.assertNotIn("abandon", blob)
            self.assertNotIn("absorb", blob)
            self.assertTrue(any(a == "checkup_secret_refused" for a, _k in B.logs))

    def test_seed_refused_even_for_non_admin_via_guided(self):
        import guided_tools as G
        B = FakeB(admin=False)
        m = msg(text="/checkup " + SEED, chat_type="supergroup")
        res = G.on_command(B, {}, m, "checkup", SEED)
        self.assertTrue(res)
        self.assertNotIn("abandon", json.dumps(B.sent))

    def test_private_key_refused(self):
        key = "5" + "K" * 20 + "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ123456789abcdefgh"
        self.assertTrue(S._secret(key[:88]))
        self.assertTrue(S._secret("[" + ",".join(["12"] * 64) + "]"))

    def test_normal_text_not_secret(self):
        for s in ("", "hello", "how do I turn on two step verification on telegram please help me out", "start"):
            self.assertFalse(S._secret(s), s)

    def test_redact_for_log(self):
        self.assertEqual(S.redact_for_log("/checkup " + SEED), "/checkup [input not logged]")
        self.assertEqual(S.redact_for_log("/SecurityCheckup@CostcopussycatCCAT_bot x"), "/securitycheckup [input not logged]")
        self.assertIsNone(S.redact_for_log("/checkup"))
        self.assertIsNone(S.redact_for_log("/checkupx foo"))
        self.assertIsNone(S.redact_for_log("hello"))
        self.assertFalse(S.mod_input_ok("anything"))


class TestStore(Base):
    def test_store_private_and_minimal(self):
        B = FakeB()
        answer_all(B, 7, ALL_YES)
        with open(S.STATE_PATH, encoding="utf-8") as f:
            raw = f.read()
        self.assertNotIn("Tess", raw)
        self.assertEqual(stat.S_IMODE(os.stat(S.STATE_PATH).st_mode), 0o600)
        u = json.loads(raw)["users"]["7"]
        self.assertEqual(set(u), {"a", "fixed", "started", "updated", "done_at", "hist"})

    def test_corrupt_store_moved_aside(self):
        # Updated for Kepler #2 M3: a corrupt store is COPIED aside and reads raise, nothing is moved or overwritten.
        with open(S.STATE_PATH, "w") as f:
            f.write("{not json")
        with self.assertRaises(S.StoreCorrupt):
            S.get_user(7)
        self.assertTrue(os.path.exists(S.STATE_PATH))
        self.assertTrue(any(n.startswith("security_checkup.json.corrupt-") for n in os.listdir(_TEST_DIR)))
        for n in os.listdir(_TEST_DIR):
            if ".corrupt-" in n:
                os.remove(os.path.join(_TEST_DIR, n))

    def test_clean_user_drops_junk(self):
        u = S._clean_user({"a": {"tg_2sv": "y", "seed_offline": "x", "bogus": "y", "app_lock": "maybe"},
                           "fixed": ["tg_2sv", "tg_2sv", "nope"], "hist": [[1, 50], [2, 500], ["x", 1], [3, True]],
                           "done_at": True})
        self.assertEqual(u["a"], {"tg_2sv": "y"})
        self.assertEqual(u["fixed"], ["tg_2sv"])
        self.assertEqual(u["hist"], [[1, 50]])
        self.assertIsNone(u["done_at"])
        self.assertEqual(S._clean_user("junk")["a"], {})

    def test_history_capped(self):
        B = FakeB()
        for _ in range(S.HISTORY_KEEP + 3):
            answer_all(B, 7, ALL_YES)
            tap(B, 7, "secup:redoyes")
        self.assertEqual(len(S.get_user(7)["hist"]), S.HISTORY_KEEP)


class TestIntegration(Base):
    def test_registered_in_guided_tools(self):
        import guided_tools as G
        self.assertIn("security_checkup_tg", G.TOOL_MODULES)
        self.assertEqual(G.KNOWN_COMMANDS.get("security_checkup_tg"), ("checkup", "securitycheckup"))
        self.assertTrue(G.owns_callback("checkup:open"))
        self.assertTrue(G.owns_callback("secup:home"))
        self.assertFalse(G.owns_callback("secupx:home"))

    def test_guided_routes_prefix_callbacks(self):
        import guided_tools as G
        B = FakeB()
        G.on_menu_callback(B, cb(7, "secup:go"))
        self.assertIn("Question 1 of 18", last(B)[0])

    def test_no_command_clash(self):
        import guided_tools as G
        for name, cmds in G.KNOWN_COMMANDS.items():
            if name != "security_checkup_tg":
                self.assertFalse(set(cmds) & set(S.COMMANDS), name)
        others = [t for t in G.tools() if t.__name__ != "security_checkup_tg"]
        for t in others:
            self.assertFalse(set(t.COMMANDS) & set(S.COMMANDS), t.__name__)
            self.assertNotEqual(getattr(t, "CALLBACK_PREFIX", None), S.CALLBACK_PREFIX)
            self.assertNotEqual(t.KEY, S.KEY)

    def test_live_config_section_admins(self):
        sec = LIVE_CFG.get("security_checkup")
        self.assertIsInstance(sec, dict)
        self.assertEqual(sec.get("mode"), "public")  # public since Dec 30 2026 3:21 PM PT

    def test_menu_hides_button_for_non_admins(self):
        import free_tools_menu as M
        S.CFG_PATH = os.path.join(HERE, "config.json")
        self.assertTrue(hasattr(M, "_hide_admins_only_security_checkup"))
        old = getattr(M.VIEWER, "info", None)
        try:
            M.VIEWER.info = {"private": True, "admin": True}
            self.assertFalse(M._hide_admins_only_security_checkup())
            # public since Dec 30 2026 3:21 PM PT: button shows for everyone
            M.VIEWER.info = {"private": False, "admin": True}
            self.assertFalse(M._hide_admins_only_security_checkup())
            M.VIEWER.info = {"private": True, "admin": False}
            self.assertFalse(M._hide_admins_only_security_checkup())
        finally:
            M.VIEWER.info = old
        with open(os.path.join(HERE, "free_tools_menu.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn('"checkup:open"', src)
        self.assertIn('"newhere", "firstbuy"', src)



def cb_mid(uid, data, mid):
    c = cb(uid, data)
    c["message"]["message_id"] = mid
    return c


def corrupt_copies():
    return sorted(n for n in os.listdir(_TEST_DIR) if n.startswith("security_checkup.json.corrupt-"))


def clear_corrupt():
    for n in corrupt_copies():
        os.remove(os.path.join(_TEST_DIR, n))


class TestKepler2Fixes(Base):
    def setUp(self):
        super().setUp()
        clear_corrupt()
        S._screens.clear()

    def tearDown(self):
        clear_corrupt()

    # ---- M1 ----
    def test_m1_seed_typed_caps_grade_at_f(self):
        a = dict(ALL_YES)
        a["seed_never_typed"] = "n"
        self.assertEqual(S.score(a), 92)
        self.assertEqual(S.final_score(a), 39)
        u = S._new_user()
        u["a"] = a
        text, _kb = S.results_screen(u)
        self.assertIn("Score: 39/100 \u00B7 Grade F", text)
        self.assertNotIn("Grade A", text)
        self.assertNotIn("Excellent", text)
        self.assertIn("Capped: fix #1 first", text)
        self.assertIn("URGENT", text)
        home, _ = S.home_screen(u)
        self.assertIn("Your score: 39/100 (grade F)", home)
        self.assertIn("(grade F)", S.share_text(u))
        self.assertNotIn("grade A", S.share_text(u))

    def test_m1_seed_offline_no_caps_at_d(self):
        a = dict(ALL_YES)
        a["seed_offline"] = "n"
        self.assertEqual(S.final_score(a), 59)
        u = S._new_user()
        u["a"] = a
        text, _ = S.results_screen(u)
        self.assertIn("Grade D", text)
        self.assertIn("Capped: fix #1 first", text)

    def test_m1_both_seed_problems_use_stricter_cap(self):
        a = dict(ALL_YES)
        a["seed_offline"] = "n"
        a["seed_never_typed"] = "n"
        self.assertEqual(S.final_score(a), 39)

    def test_m1_low_raw_score_not_raised_and_no_cap_note_when_clean(self):
        a = {k: "n" for k in S.IDS}
        self.assertEqual(S.final_score(a), 0)
        u = S._new_user()
        u["a"] = dict(ALL_YES)
        text, _ = S.results_screen(u)
        self.assertIn("Grade A", text)
        self.assertNotIn("Capped", text)
        a = dict(ALL_YES)
        a["approvals"] = "n"
        self.assertEqual(S.final_score(a), S.score(a))

    def test_m1_cap_lifts_after_fix(self):
        B = FakeB()
        a = dict(ALL_YES)
        a["seed_never_typed"] = "n"
        answer_all(B, 7, a)
        self.assertIn("Grade F", last(B)[0])
        tap(B, 7, "secup:ok:%d" % S.IDS.index("seed_never_typed"))
        self.assertIn("Score 39 \u2192 100", B.toasts()[-1])
        self.assertIn("Grade A", last(B)[0])
        self.assertEqual(S.get_user(7)["hist"][-1][1], 100)

    # ---- M2 ----
    def test_m2_seed_question_is_plain_with_plain_buttons(self):
        k = S.IDS.index("seed_never_typed")
        it = S.ITEMS[k]
        self.assertTrue(it["q"].startswith("Have you EVER typed"))
        self.assertNotIn("NEVER", it["q"])
        u = S._new_user()
        _text, kb = S.question_screen(u, k)
        labels = {b["callback_data"]: b["text"] for b in buttons(kb)}
        self.assertIn("No, never", labels["secup:a:%d:y" % k])
        self.assertIn("Yes, I have", labels["secup:a:%d:n" % k])
        _t, kb0 = S.question_screen(u, 0)
        self.assertIn("Yes", [b["text"] for b in buttons(kb0)][0])
        u["a"]["seed_never_typed"] = "n"
        text, _ = S.question_screen(u, k)
        self.assertIn("Your answer: Yes, I have", text)

    def test_m2_yes_i_have_is_stored_as_unsafe(self):
        B = FakeB()
        k = S.IDS.index("seed_never_typed")
        S.run(B, msg(), "", True)
        tap(B, 7, "secup:a:%d:n" % k)   # "Yes, I have"
        self.assertEqual(S.get_user(7)["a"]["seed_never_typed"], "n")
        a = dict(ALL_YES)
        a["seed_never_typed"] = "n"
        B2 = FakeB()
        answer_all(B2, 9, a)
        self.assertIn("URGENT", last(B2)[0])

    def test_m2_not_sure_gets_softer_alert_and_d_cap(self):
        a = dict(ALL_YES)
        a["seed_never_typed"] = "u"
        self.assertFalse(S.urgent(a))
        self.assertTrue(S.seed_unsure(a))
        self.assertEqual(S.final_score(a), 59)
        u = S._new_user()
        u["a"] = a
        text, _ = S.results_screen(u)
        self.assertIn("Check this soon", text)
        self.assertNotIn("URGENT", text)
        self.assertIn("Grade D", text)

    # ---- M3 ----
    def test_m3_corrupt_store_copied_not_moved_and_writes_refused(self):
        B = FakeB()
        answer_all(B, 7, ALL_YES)
        answer_all(B, 9, ALL_YES)
        with open(S.STATE_PATH, "rb") as f:
            good = f.read()
        with open(S.STATE_PATH, "w") as f:
            f.write("{not json")
        with self.assertRaises(S.StoreCorrupt):
            S.get_user(7)
        self.assertTrue(os.path.exists(S.STATE_PATH))
        with open(S.STATE_PATH) as f:
            self.assertEqual(f.read(), "{not json")
        self.assertEqual(len(corrupt_copies()), 1)
        with open(os.path.join(_TEST_DIR, corrupt_copies()[0])) as f:
            self.assertEqual(f.read(), "{not json")
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(_TEST_DIR, corrupt_copies()[0])).st_mode), 0o600)
        S.get_user_safe = None
        with self.assertRaises(S.StoreCorrupt):
            S.update_user(7, lambda u: True)
        with self.assertRaises(S.StoreCorrupt):
            S.delete_user(7)
        with self.assertRaises(S.StoreCorrupt):
            S.has_record(7)
        with open(S.STATE_PATH) as f:
            self.assertEqual(f.read(), "{not json")
        self.assertEqual(len(corrupt_copies()), 1)   # same content: not copied again
        tap(B, 7, "secup:a:0:y")
        self.assertIn("Something went wrong", B.toasts()[-1])
        S.run(B, msg(), "", True)
        self.assertIn("Nothing was changed", B.sent[-1]["text"])
        with open(S.STATE_PATH) as f:
            self.assertEqual(f.read(), "{not json")
        with open(S.STATE_PATH, "wb") as f:
            f.write(good)
        self.assertEqual(S.get_user(9)["a"], ALL_YES)   # everyone is back once repaired

    def test_m3_bad_shape_is_corrupt(self):
        for blob in ("[1, 2]", '{"users": []}', '"text"'):
            clear_corrupt()
            with open(S.STATE_PATH, "w") as f:
                f.write(blob)
            with self.assertRaises(S.StoreCorrupt):
                S.update_user(7, lambda u: True)
            with open(S.STATE_PATH) as f:
                self.assertEqual(f.read(), blob)

    def test_m3_read_oserror_reraised_and_nothing_moved(self):
        B = FakeB()
        answer_all(B, 7, ALL_YES)
        with open(S.STATE_PATH, "rb") as f:
            good = f.read()
        with mock.patch("builtins.open", side_effect=PermissionError("denied")):
            with self.assertRaises(PermissionError):
                S._load()
        real_open = open

        def guarded(path, *a, **k):
            if str(path) == S.STATE_PATH and (not a or "r" in str(a[0])):
                raise PermissionError("denied")
            return real_open(path, *a, **k)
        with mock.patch("builtins.open", side_effect=guarded):
            with self.assertRaises(PermissionError):
                S.update_user(9, lambda u: u["a"].update({"tg_2sv": "y"}))
            tap(B, 7, "secup:home")
            self.assertIn("Something went wrong", B.toasts()[-1])
        self.assertTrue(os.path.exists(S.STATE_PATH))
        with open(S.STATE_PATH, "rb") as f:
            self.assertEqual(f.read(), good)
        self.assertEqual(corrupt_copies(), [])

    def test_m3_missing_store_is_empty(self):
        self.assertFalse(os.path.exists(S.STATE_PATH))
        self.assertEqual(S.get_user(7)["a"], {})

    # ---- M4 ----
    def test_m4_canadian_carriers_in_pin_fix(self):
        fix = " ".join(S.BY_ID["carrier_pin"]["fix"])
        for name in ("Rogers", "Bell", "TELUS", "Freedom Mobile", "Fido", "Koodo", "Virgin Plus", "Canada"):
            self.assertIn(name, fix)
        self.assertIn("My profile > Edit next to Personal Identification number (PIN)", fix)
        self.assertIn("SIM Protection", fix)
        self.assertIn("Port Out Protection", fix)
        self.assertIn("port-out", fix)

    # ---- L1 ----
    def test_l1_secret_checked_before_allowed_in_run(self):
        B = FakeB(admin=False)
        m = msg(text="/checkup " + SEED)
        self.assertTrue(S.run(B, m, SEED, True))
        self.assertTrue(any(meth == "deleteMessage" for meth, _w, _p in B.acts))
        self.assertTrue(any(a == "checkup_secret_refused" for a, _k in B.logs))
        self.assertNotIn("abandon", json.dumps(B.sent) + json.dumps(B.acts))
        set_mode("off")
        B = FakeB()
        self.assertTrue(S.run(B, msg(text="/checkup " + SEED), SEED, True))
        self.assertTrue(any(a == "checkup_secret_refused" for a, _k in B.logs))

    # ---- L2 ----
    def test_l2_old_answer_tap_after_delete_does_not_recreate(self):
        B = FakeB()
        S.run(B, msg(), "", True)
        tap(B, 7, "secup:a:0:y")
        answer_all_rest = None
        tap(B, 7, "secup:del")
        tap(B, 7, "secup:delyes")
        self.assertFalse(S.has_record(7))
        self.assertIn("clear the chat", last(B)[0])
        S.on_callback(B, cb_mid(7, "secup:a:3:y", 12))   # old screen
        self.assertFalse(S.has_record(7))
        self.assertIn("old", B.toasts()[-1])
        tap(B, 7, "secup:go")   # start fresh on the current screen
        tap(B, 7, "secup:a:0:y")
        self.assertTrue(S.has_record(7))
        self.assertIsNone(answer_all_rest)

    def test_l2_first_answer_allowed_after_restart(self):
        B = FakeB()
        S.run(B, msg(), "", True)
        S._screens.clear()   # bot restarted: nothing remembered
        S.on_callback(B, cb_mid(7, "secup:a:0:y", 50))
        self.assertEqual(S.get_user(7)["a"], {S.IDS[0]: "y"})

    def test_l2_delete_confirm_mentions_old_screens(self):
        B = FakeB()
        answer_all(B, 7, ALL_YES)
        tap(B, 7, "secup:del")
        self.assertIn("clear the chat", last(B)[0])

    # ---- L3 ----
    def test_l3_corrupt_copies_purged_after_7_days(self):
        old = os.path.join(_TEST_DIR, "security_checkup.json.corrupt-1")
        new = os.path.join(_TEST_DIR, "security_checkup.json.corrupt-2")
        for p in (old, new):
            with open(p, "w") as f:
                f.write("x")
        os.utime(old, (time.time() - 8 * 86400, time.time() - 8 * 86400))
        self.assertEqual(S.purge_corrupt_copies(), 1)
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(new))

    def test_l3_delete_my_data_scrubs_readable_corrupt_copies(self):
        B = FakeB()
        answer_all(B, 7, ALL_YES)
        answer_all(B, 9, ALL_YES)
        cp = os.path.join(_TEST_DIR, "security_checkup.json.corrupt-5")
        with open(S.STATE_PATH) as f:
            d = json.load(f)
        with open(cp, "w") as f:
            json.dump(d, f)
        tap(B, 7, "secup:delyes")
        with open(cp) as f:
            left = json.load(f)["users"]
        self.assertNotIn("7", left)
        self.assertIn("9", left)

    # ---- L4 ----
    def test_l4_change_after_finish_compares_with_latest_result(self):
        B = FakeB()
        answer_all(B, 7, ALL_YES)            # hist [100]
        tap(B, 7, "secup:redoyes")
        a = dict(ALL_YES)
        a["tg_2sv"] = "n"
        answer_all(B, 7, a)                  # hist [100, lower]
        low = S.final_score(a)
        tap(B, 7, "secup:q:%d" % S.IDS.index("tg_2sv"))
        tap(B, 7, "secup:a:%d:y" % S.IDS.index("tg_2sv"))   # back to 100, no new hist entry
        text = last(B)[0]
        self.assertEqual(len(S.get_user(7)["hist"]), 2)
        self.assertIn("Up %d points" % (100 - low), text)
        self.assertNotIn("since your last result" if low == 100 else "Down", text)

    # ---- L5 ----
    def test_l5_seed_typed_fix_button_label(self):
        B = FakeB()
        a = dict(ALL_YES)
        a["seed_never_typed"] = "n"
        answer_all(B, 7, a)
        k = S.IDS.index("seed_never_typed")
        tap(B, 7, "secup:fx:%d" % k)
        labels = [b["text"] for b in buttons(last(B)[1])]
        self.assertTrue(any("moved everything to a new wallet" in x for x in labels), labels)
        tap(B, 7, "secup:fx:%d" % S.IDS.index("tg_2sv"))

    # ---- L6 ----
    def test_l6_group_delete_not_shorter_than_cooldown(self):
        set_mode("admins", group_delete_seconds=10, group_user_cooldown_seconds=60, group_chat_cooldown_seconds=30)
        self.assertEqual(S.cfg()["group_delete_seconds"], 60.0)
        set_mode("admins", group_delete_seconds=0)
        self.assertEqual(S.cfg()["group_delete_seconds"], 0.0)
        set_mode("admins", group_delete_seconds=120)
        self.assertEqual(S.cfg()["group_delete_seconds"], 120.0)

    # ---- L7 ----
    def test_l7_non_admin_seed_via_guided_is_deleted(self):
        import guided_tools as G
        B = FakeB(admin=False)
        m = msg(text="/checkup " + SEED, chat_type="supergroup")
        self.assertTrue(G.on_command(B, {}, m, "checkup", SEED))
        dels = [p for meth, _w, p in B.acts if meth == "deleteMessage"]
        self.assertTrue(dels, B.acts)
        self.assertIn(99, [p.get("message_id") for p in dels])
        self.assertNotIn("abandon", json.dumps(B.sent) + json.dumps(B.acts))

    # ---- L8 ----
    def test_l8_no_duplicate_menu_button(self):
        import free_tools_menu as M
        import guided_tools as G
        old_cfg = S.CFG_PATH
        old_view = getattr(M.VIEWER, "info", None)
        try:
            for mode in ("admins", "public"):
                set_mode(mode)
                self.assertLessEqual(sum(1 for row in G.menu_rows() for b in row
                                         if b.get("callback_data") == "checkup:open"), 1)
                for admin in (True, False):
                    for private in (True, False):
                        M.VIEWER.info = {"private": private, "admin": admin}
                        n = json.dumps(M.category_markup("learn")).count('"checkup:open"')
                        self.assertLessEqual(n, 1, (mode, admin, private))
                        if mode == "admins" and not (admin and private):
                            self.assertEqual(n, 0, (mode, admin, private))
                        else:
                            self.assertEqual(n, 1, (mode, admin, private))
        finally:
            S.CFG_PATH = old_cfg
            M.VIEWER.info = old_view

    # ---- L9 ----
    def test_l9_tap_paths_wording(self):
        fixes = {k: " ".join(v["fix"]) for k, v in S.BY_ID.items()}
        self.assertIn("tap their name at the top > \u22EE (More) > Block User", fixes["no_dm_support"])
        self.assertIn("Phantom / Phantom Technologies, Inc.", fixes["official_app"])
        self.assertIn("Solrise Research Ltd", fixes["official_app"])
        self.assertIn("How you sign in to Google", fixes["email_secure"])
        self.assertIn("Manage how I sign in", fixes["email_secure"])
        self.assertIn("General management > Passwords, passkeys and autofill", fixes["password_manager"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
