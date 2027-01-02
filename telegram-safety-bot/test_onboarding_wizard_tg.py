#!/usr/bin/env python3
"""New Member Onboarding Wizard (/newhere) tests. Offline, dry-run, temp progress file, no network.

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

import onboarding_wizard_tg as W  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="onboarding_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
W.STATE_PATH = os.path.join(_TEST_DIR, "onboarding_progress.json")
W.TAP_GAP_SECONDS = 0.0
with open(os.path.join(HERE, "config.json"), encoding="utf-8") as _f:
    LIVE_CFG = json.load(_f)
LIVE_CA = LIVE_CFG["contract_address"]
_uid = [910000000]


def new_uid():
    _uid[0] += 1
    return _uid[0]


class FakeB:
    def __init__(self, admin=True, ca=None, cfg=None):
        self.admin = admin
        self.acts, self.sent, self.logs = [], [], []
        self.CA = LIVE_CA if ca is None else ca
        self.CFG = LIVE_CFG if cfg is None else cfg
        self.CHAT_ID = -100

    def act(self, method, why, **p):
        self.acts.append((method, why, p))
        return {"ok": True, "result": {"message_id": 5}}

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "why": why, "chat_id": chat_id, "markup": reply_markup})
        return {"ok": True, "result": {"message_id": 6}}

    def msg_thread(self, msg):
        return None

    def is_privileged(self, msg):
        return self.admin

    def log(self, action, **kw):
        self.logs.append((action, kw))


def cb(uid, data, private=True):
    return {"id": "c%d" % uid, "from": {"id": uid, "first_name": "t"}, "data": data,
            "message": {"message_id": 77, "chat": {"id": uid if private else -100, "type": "private" if private else "supergroup"}}}


def dm(uid, text="/newhere"):
    return {"message_id": 1, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"}, "text": text}


def last_text(B):
    edits = [a for a in B.acts if a[0] == "editMessageText"]
    if edits:
        return edits[-1][2]["text"], edits[-1][2]["reply_markup"]
    return B.sent[-1]["text"], B.sent[-1]["markup"]


def pos_of(uid, step, qi, original):
    """Display position of an original option index under the stored (shuffled) order."""
    qz = W.get_user(uid).get("quiz") or {}
    return W.quiz_order(qz, step, qi).index(original)


def right_pos(uid, step, qi):
    return pos_of(uid, step, qi, W.QUIZZES[step][qi]["answer"])


def wrong_pos(uid, step, qi):
    return pos_of(uid, step, qi, (W.QUIZZES[step][qi]["answer"] + 1) % len(W.QUIZZES[step][qi]["options"]))


def aid_of(uid):
    return (W.get_user(uid).get("quiz") or {}).get("aid")


def ans(uid, step, qi, pos):
    """Answer callback bound to the current shuffle id (N1)."""
    return "onb:a:%d:%d:%d:%s" % (step, qi, pos, aid_of(uid))


def datas(markup):
    return [b.get("callback_data") for row in markup["inline_keyboard"] for b in row if b.get("callback_data")]


ADMINS = {"mode": "admins"}


class Unit(unittest.TestCase):
    def setUp(self):
        self.p = mock.patch.object(W, "cfg", return_value=dict(ADMINS))
        self.p.start()
        self.addCleanup(self.p.stop)

    def tap(self, B, uid, data, private=True):
        B.acts.clear()
        self.assertTrue(W.on_callback(B, cb(uid, data, private)))
        return last_text(B)

    def test_mode_gate(self):
        with mock.patch.object(W, "cfg", return_value={"mode": "off"}):
            self.assertFalse(W.handles("newhere"))
            self.assertFalse(W.run(FakeB(), dm(new_uid()), "", True))
        self.assertTrue(W.handles("newhere") and W.handles("onboard"))
        self.assertFalse(W.run(FakeB(admin=False), dm(new_uid()), "", True))   # admins-only: members get nothing
        with mock.patch.object(W, "cfg", return_value={"mode": "bogus"}):
            self.assertEqual(W.mode(), "off")

    def test_home_then_full_walk_with_quizzes(self):
        B, uid = FakeB(), new_uid()
        self.assertTrue(W.run(B, dm(uid), "", True))
        self.assertIn("6 short steps", B.sent[-1]["text"])
        self.assertEqual(datas(B.sent[-1]["markup"]), ["onb:start"])
        t, k = self.tap(B, uid, "onb:start")
        self.assertIn("Step 1 of 6", t)
        self.assertIn("community meme coin on the Solana blockchain", t)
        self.assertIn("Mint and freeze authority are both disabled", t)
        self.assertEqual(datas(k)[-3:], ["onb:home", "onb:sk:1", "onb:nx:1"])
        t, k = self.tap(B, uid, "onb:nx:1")
        self.assertIn("Step 2 of 6", t)
        self.assertIn("Never share it", t)
        self.assertIn("onb:q:2", datas(k))
        t, k = self.tap(B, uid, "onb:nx:2")   # Next on a checkpoint step starts the checkpoint
        self.assertIn("question 1 of 2", t)
        t, k = self.tap(B, uid, ans(uid, 2, 0, right_pos(uid, 2, 0)))
        self.assertIn("Right", t)
        t, k = self.tap(B, uid, "onb:qn:2:0:%s" % aid_of(uid))
        self.assertIn("question 2 of 2", t)
        t, k = self.tap(B, uid, ans(uid, 2, 1, right_pos(uid, 2, 1)))
        self.assertIn("Checkpoint passed", t)
        self.assertEqual(datas(k), ["onb:go:3"])
        self.assertIn(2, W.get_user(uid)["done"])
        t, k = self.tap(B, uid, "onb:go:3")
        self.assertIn("Step 3 of 6", t)
        self.assertIn("pick Solana (SOL)", t)
        t, k = self.tap(B, uid, "onb:nx:3")
        self.assertIn("Step 4 of 6", t)
        self.assertIn(LIVE_CA, t)
        t, k = self.tap(B, uid, "onb:nx:4")
        t, k = self.tap(B, uid, ans(uid, 4, 0, right_pos(uid, 4, 0)))
        self.assertIn("Checkpoint passed", t)
        t, k = self.tap(B, uid, "onb:go:5")
        self.assertIn("Admins never DM first", t)
        t, k = self.tap(B, uid, "onb:nx:5")
        self.assertIn("Step 6 of 6", t)
        self.assertIn("onb:rules", datas(k))
        t, k = self.tap(B, uid, "onb:nx:6")
        self.assertIn("starter checklist", t)
        u = W.get_user(uid)
        self.assertEqual(u["done"], [1, 2, 3, 4, 5, 6])
        self.assertTrue(u["finished"])
        self.assertEqual(t.count("\u2705 "), 7)   # 6 steps + title

    def test_wrong_answer_restarts_checkpoint(self):
        B, uid = FakeB(), new_uid()
        self.tap(B, uid, "onb:q:2")
        t, k = self.tap(B, uid, ans(uid, 2, 0, wrong_pos(uid, 2, 0)))
        self.assertIn("Not quite", t)
        self.assertEqual(datas(k), ["onb:rq:2", "onb:go:2"])
        self.assertNotIn(2, W.get_user(uid)["done"])
        t, k = self.tap(B, uid, "onb:rq:2")
        self.assertIn("question 1 of 2", t)
        t, k = self.tap(B, uid, ans(uid, 2, 1, 1))   # out-of-order answer is stale
        self.assertNotIn(2, W.get_user(uid)["done"])

    def test_skip_back_and_resume(self):
        B, uid = FakeB(), new_uid()
        self.tap(B, uid, "onb:start")
        self.tap(B, uid, "onb:sk:1")
        t, _k = self.tap(B, uid, "onb:sk:2")
        self.assertIn("Step 3 of 6", t)
        u = W.get_user(uid)
        self.assertEqual((u["skipped"], u["done"], u["step"]), ([1, 2], [], 3))
        t, _k = self.tap(B, uid, "onb:bk:3")
        self.assertIn("Step 2 of 6", t)
        B.sent.clear()
        W.run(B, dm(uid), "", True)   # resume
        self.assertIn("Pick up at Step 2", B.sent[-1]["text"])
        self.assertIn("onb:go:2", datas(B.sent[-1]["markup"]))
        t, _k = self.tap(B, uid, "onb:check")
        self.assertIn("skipped", t)
        with mock.patch.object(W, "_tool_allowed", return_value=False):
            t, _k = self.tap(B, uid, "onb:check")
        self.assertNotIn("/cryptoacademy", t)
        with mock.patch.object(W, "_tool_allowed", return_value=True):
            t, _k = self.tap(B, uid, "onb:check")
        self.assertIn("/cryptoacademy", t)

    def test_resume_mid_checkpoint(self):
        B, uid = FakeB(), new_uid()
        self.tap(B, uid, "onb:q:2")
        self.tap(B, uid, ans(uid, 2, 0, right_pos(uid, 2, 0)))
        B.sent.clear()
        W.run(B, dm(uid), "", True)
        self.assertIn("Resume the checkpoint", json.dumps(B.sent[-1]["markup"]))
        t, _k = self.tap(B, uid, "onb:q:2")
        self.assertIn("Right", t)   # already answered question 1, shows its feedback again

    def test_ca_comes_from_bot_constant_only(self):
        with open(W.__file__, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn(LIVE_CA, src)   # never hardcoded
        B, uid = FakeB(), new_uid()
        t, k = self.tap(B, uid, "onb:go:4")
        self.assertIn(LIVE_CA, t)
        copy = [b for row in k["inline_keyboard"] for b in row if "copy_text" in b]
        self.assertEqual(copy[0]["copy_text"]["text"], LIVE_CA)
        urls = [b.get("url") for row in k["inline_keyboard"] for b in row if b.get("url")]
        self.assertIn(LIVE_CFG["embercurve_url"], urls)
        self.assertTrue(LIVE_CFG["embercurve_url"].endswith(LIVE_CA))
        # a different constant on the bot wins, and an EmberCurve link for another CA is never shown
        other = "So11111111111111111111111111111111111111112"
        B2 = FakeB(ca=other)
        t, k = self.tap(B2, new_uid(), "onb:go:4")
        self.assertIn(other, t)
        self.assertNotIn(LIVE_CA, t)
        self.assertNotIn("embercurve.fun", json.dumps(k))
        B3 = FakeB(ca="not-a-ca", cfg={"contract_address": "bad"})
        t, k = self.tap(B3, new_uid(), "onb:go:4")
        self.assertIn("/ca", t)
        self.assertNotIn("copy_text", json.dumps(k))

    def test_tool_links_are_mode_aware(self):
        B, uid = FakeB(), new_uid()
        with mock.patch.object(W, "_tool_allowed", return_value=True):
            t, _k = self.tap(B, uid, "onb:go:5")
        for c in ("/cryptoacademy", "/isitscam", "/safescan", "/walletcheck"):
            self.assertIn(c, t)
        with mock.patch.object(W, "_tool_allowed", return_value=False):
            t, _k = self.tap(B, uid, "onb:go:5")
            self.assertNotIn("/walletcheck", t)
            self.assertIn("/learn dms", t)
            t, _k = self.tap(B, uid, "onb:go:4")
            self.assertIn("/learn slippage", t)
            self.assertNotIn("/slippagecalc", t)
            t, _k = self.tap(B, uid, "onb:go:3")
            self.assertNotIn("/depositcheck -", t)

    def test_deposit_tips_reused(self):
        import deposit_check_tg as DC
        B, uid = FakeB(), new_uid()
        t, _k = self.tap(B, uid, "onb:go:3")
        self.assertIn(DC.COINS["sol"][1], t)
        for item in DC.CHECKLIST:
            self.assertIn(item, t)

    def test_rules_screen_uses_live_rules(self):
        B, uid = FakeB(), new_uid()
        t, k = self.tap(B, uid, "onb:rules")
        self.assertEqual(t, LIVE_CFG["text"]["rules"])   # N4: config text.rules itself is fixed
        self.assertNotIn("is a impersonator", t)
        self.assertEqual(datas(k), ["onb:go:6"])

    def test_group_command_only_button(self):
        B = FakeB()
        m = {"message_id": 3, "from": {"id": 5}, "chat": {"id": -100, "type": "supergroup"}, "text": "/newhere"}
        with mock.patch("guided_base.send", side_effect=lambda B_, msg, text, private, why, reply=True, markup=None:
                        B_.sent.append({"text": text, "why": why, "markup": markup})):
            self.assertTrue(W.run(B, m, "", False))
        self.assertEqual(len(B.sent), 1)
        mk = B.sent[0]["markup"]["inline_keyboard"]
        self.assertEqual(len(mk), 1)
        self.assertEqual(mk[0][0]["url"], "https://t.me/CostcopussycatCCAT_bot?start=newhere")
        self.assertNotIn(LIVE_CA, B.sent[0]["text"])

    def test_group_button_tap_opens_dm(self):
        B, uid = FakeB(), new_uid()
        W.on_callback(B, cb(uid, "onb:start", private=False))
        self.assertEqual(B.acts[-1][0], "answerCallbackQuery")
        self.assertTrue(B.acts[-1][2]["url"].endswith("start=newhere"))
        self.assertFalse([a for a in B.acts if a[0] == "editMessageText"])

    def test_non_admin_taps_refused_and_bad_data(self):
        B, uid = FakeB(admin=False), new_uid()
        W.on_callback(B, cb(uid, "onb:start"))
        self.assertIn("switched off", B.acts[-1][2].get("text", ""))
        B = FakeB()
        for bad in ("onb:go:7", "onb:a:2:9:0", "onb:x", "onb:go:1;rm"):
            B.acts.clear()
            W.on_callback(B, cb(uid, bad))
            self.assertIn("expired", B.acts[-1][2].get("text", ""), bad)
        B.acts.clear()
        W.on_callback(B, cb(uid, "onb:a:4:0:5"))   # out of range option
        self.assertIn("expired", B.acts[-1][2].get("text", ""))

    def test_store_holds_user_id_only(self):
        B, uid = FakeB(), new_uid()
        W.on_callback(B, cb(uid, "onb:start"))
        with open(W.STATE_PATH, encoding="utf-8") as f:
            d = json.load(f)
        u = d["users"][str(uid)]
        self.assertEqual(set(u), {"step", "done", "skipped", "quiz", "finished", "started", "updated"})
        self.assertNotIn("first_name", json.dumps(d))
        self.assertEqual(oct(os.stat(W.STATE_PATH).st_mode & 0o777), "0o600")

    def test_corrupt_store_moved_aside(self):
        with open(W.STATE_PATH, "w", encoding="utf-8") as f:
            f.write("{not json")
        self.assertEqual(W.get_user(1)["step"], 0)
        self.assertTrue(any(n.startswith("onboarding_progress.json.corrupt-") for n in os.listdir(_TEST_DIR)))

    def test_clean_user_rejects_junk(self):
        u = W._clean_user({"step": 99, "done": [1, "x", 9, 2], "skipped": [2, 3], "quiz": {"s": 3, "qi": 0}})
        self.assertEqual((u["step"], u["done"], u["skipped"], u["quiz"]), (0, [1, 2], [3], None))

    def test_secret_in_command_refused(self):
        B = FakeB()
        words = " ".join(["abandon"] * 11 + ["about"])
        with mock.patch("guided_base.delete") as d, mock.patch("guided_base.send") as s:
            self.assertTrue(W.run(B, dm(new_uid()), words, True))
            self.assertTrue(d.called and s.called)
        self.assertEqual(W.redact_for_log("/newhere " + words), "/newhere [input not logged]")
        self.assertIsNone(W.redact_for_log("/newhere"))

    def test_reset(self):
        B, uid = FakeB(), new_uid()
        self.tap(B, uid, "onb:start")
        self.tap(B, uid, "onb:nx:1")
        self.tap(B, uid, "onb:reset")
        t, k = self.tap(B, uid, "onb:resetyes")
        self.assertIn("6 short steps", t)
        self.assertEqual(W.get_user(uid)["done"], [])

    def test_texts_fit_telegram(self):
        B = FakeB()
        with mock.patch.object(W, "_tool_allowed", return_value=True):
            u = W._new_user()
            for s in range(1, 7):
                t, k = W.step_screen(B, {}, u, s)
                self.assertLess(len(t), 4000, s)
                for d in datas(k):
                    self.assertLessEqual(len(d.encode()), 64)
                    self.assertTrue(W._CB_RE.match(d), d)
        for s, qs in W.QUIZZES.items():
            for qi in range(len(qs)):
                for d in datas(W.question_screen(s, qi)[1]):
                    self.assertTrue(W._CB_RE.match(d), d)

    def test_welcome_markup_only_when_public(self):
        self.assertIsNone(W.welcome_markup())
        with mock.patch.object(W, "cfg", return_value={"mode": "public"}):
            mk = W.welcome_markup()
        self.assertTrue(mk["inline_keyboard"][0][0]["url"].endswith("start=newhere"))


    # ---------- Kepler #2 v1 review fixes (Dec 30 2026) ----------
    def test_m2_rewards_eligibility_wording(self):
        t, _k = W.step_screen(FakeB(), {}, W._new_user(), 1)
        self.assertIn("top 2,000", t)
        self.assertIn("at least 0.005% of supply (50,000 $CCAT)", t)
        self.assertIn("creator wallet is excluded", t)
        self.assertIn("not guaranteed", t)
        self.assertNotIn("Holding $CCAT earns $COST token rewards automatically", t)

    def test_l2_options_shuffled_and_order_stored(self):
        B, uid = FakeB(), new_uid()
        seen = set()
        for _ in range(40):
            self.tap(B, uid, "onb:q:2")
            qz = W.get_user(uid)["quiz"]
            order = qz["order"]
            self.assertEqual(sorted(order), [0, 1, 2, 3])
            seen.add(tuple(order))
            t, k = last_text(B) if B.acts else (B.sent[-1]["text"], B.sent[-1]["markup"])
            opts = W.QUIZZES[2][0]["options"]
            for i, o in enumerate(order):
                self.assertIn("%s. %s" % ("ABCD"[i], opts[o]), t)
            # answering the display position of the right option is right, whatever the order
            t, _k = self.tap(B, uid, ans(uid, 2, 0, order.index(0)))
            self.assertIn("Right", t)
            W.delete_user(uid)
        self.assertGreater(len(seen), 1, "options never changed order")

    def test_l2_wrong_answer_does_not_reveal_answer(self):
        B, uid = FakeB(), new_uid()
        self.tap(B, uid, "onb:q:4")
        order = W.get_user(uid)["quiz"]["order"]
        t, k = self.tap(B, uid, ans(uid, 4, 0, wrong_pos(uid, 4, 0)))
        self.assertIn("Not quite", t)
        self.assertNotIn("Answer:", t)
        self.assertNotIn(W.QUIZZES[4][0]["options"][2], t)
        self.assertEqual(datas(k)[0], "onb:rq:4")
        self.tap(B, uid, "onb:rq:4")
        qz = W.get_user(uid)["quiz"]
        self.assertEqual((qz["qi"], qz["picked"]), (0, None))
        self.assertEqual(sorted(qz["order"]), [0, 1, 2, 3])
        self.assertEqual(len(order), 4)

    def test_l2_resume_keeps_same_order(self):
        B, uid = FakeB(), new_uid()
        self.tap(B, uid, "onb:q:2")
        order = W.get_user(uid)["quiz"]["order"]
        t, _k = self.tap(B, uid, "onb:q:2")   # resume
        for i, o in enumerate(order):
            self.assertIn("%s. %s" % ("ABCD"[i], W.QUIZZES[2][0]["options"][o]), t)
        self.assertEqual(W.get_user(uid)["quiz"]["order"], order)

    def test_l2_old_rows_without_order_use_original_order(self):
        u = W._clean_user({"quiz": {"s": 2, "qi": 0, "picked": None}})
        self.assertNotIn("order", u["quiz"])
        self.assertEqual(W.quiz_order(u["quiz"], 2, 0), [0, 1, 2, 3])
        u = W._clean_user({"quiz": {"s": 2, "qi": 0, "picked": None, "order": [1, 1, 2, 3]}})
        self.assertNotIn("order", u["quiz"])

    def test_l3_reset_deletes_row_and_old_rows_pruned(self):
        B, uid = FakeB(), new_uid()
        self.tap(B, uid, "onb:start")
        self.tap(B, uid, "onb:resetyes")
        with open(W.STATE_PATH, encoding="utf-8") as f:
            d = json.load(f)
        self.assertNotIn(str(uid), d["users"])
        old, fresh = new_uid(), new_uid()
        now = int(time.time())
        d = {"version": 1, "users": {str(old): dict(W._new_user(), updated=now - 91 * 86400),
                                     str(fresh): dict(W._new_user(), updated=now - 10 * 86400)}}
        with open(W.STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(d, f)
        W.update_user(new_uid(), lambda u: None)
        with open(W.STATE_PATH, encoding="utf-8") as f:
            d = json.load(f)
        self.assertNotIn(str(old), d["users"])
        self.assertIn(str(fresh), d["users"])

    def test_l5_l7_l8_step3_wording(self):
        t, _k = W.step_screen(FakeB(), {}, W._new_user(), 3)
        numbered = t.split("Deposit Network Check tips:")[0]
        self.assertNotIn("check the whole thing", numbered)
        self.assertNotIn("small test amount first", numbered)
        self.assertIn("check the whole address", t)      # still in the tips
        self.assertIn("small test amount first", t)
        self.assertIn("refundable if you later close that token account", t)
        self.assertNotIn("You need SOL (Solana's coin) to buy $CCAT", t)
        self.assertIn("priced in COST", t)
        self.assertIn("swap some SOL for COST first", t)

    def test_l6_finished_with_skips_points_to_first_skipped(self):
        B, uid = FakeB(), new_uid()
        self.tap(B, uid, "onb:start")
        self.tap(B, uid, "onb:sk:1")
        for s in (2, 3, 5):
            self.tap(B, uid, "onb:go:%d" % s)
            self.tap(B, uid, "onb:sk:%d" % s) if s == 3 else None
        W.update_user(uid, lambda u: (u.update(done=[2, 4, 5, 6], skipped=[1, 3], step=0, finished=True, quiz=None)))
        B.sent.clear()
        W.run(B, dm(uid), "", True)
        t, k = B.sent[-1]["text"], B.sent[-1]["markup"]
        self.assertNotIn("You've been through every step", t)
        self.assertIn("Skipped: Step 1", t)
        self.assertIn("onb:go:1", datas(k))
        W.update_user(uid, lambda u: (u.update(done=[1, 2, 3, 4, 5, 6], skipped=[], step=0, finished=True)))
        B.sent.clear()
        W.run(B, dm(uid), "", True)
        self.assertIn("You've been through every step", B.sent[-1]["text"])

    def test_l8_ca_command_shows_same_embercurve_link(self):
        self.assertIn(LIVE_CFG["embercurve_url"], LIVE_CFG["text"]["ca"])
        t, _k = W.step_screen(FakeB(), {}, W._new_user(), 4)
        self.assertIn("(same link as /ca): " + LIVE_CFG["embercurve_url"], t)

    def test_l9_edit_failure_only_falls_back_when_message_gone(self):
        for desc, fallback in (("Bad Request: message to edit not found", True),
                               ("Bad Request: message can't be edited", True),
                               ("Too Many Requests: retry after 5", False),
                               ("Bad Request: message is too long", False)):
            B, uid = FakeB(), new_uid()
            B.act = lambda meth, why, _d=desc, **p: {"ok": False, "description": _d} if meth == "editMessageText" else {"ok": True}
            W.on_callback(B, cb(uid, "onb:start"))
            self.assertEqual(bool(B.sent), fallback, desc)
        B, uid = FakeB(), new_uid()
        def boom(meth, why, **p):
            raise RuntimeError("network")
        B.act = boom
        W.on_callback(B, cb(uid, "onb:start"))
        self.assertFalse(B.sent)

    def test_l1_group_cooldown(self):
        W._group_last.clear()
        B, uid = FakeB(), new_uid()
        m = {"message_id": 3, "from": {"id": uid}, "chat": {"id": -100, "type": "supergroup"}, "text": "/newhere"}
        with mock.patch("guided_base.send", side_effect=lambda B_, msg, text, private, why, reply=True, markup=None:
                        B_.sent.append({"text": text, "why": why, "markup": markup})):
            W.run(B, m, "", False)
            W.run(B, m, "", False)
            W.run(B, m, "", False)
        self.assertEqual(len(B.sent), 1)
        self.assertEqual(W.group_cooldown_seconds(), 20.0)
        W._group_last.clear()



    # ---------- Kepler #2 v2 fix check: new Lows (Dec 30 2026) ----------
    def test_n1_answer_buttons_carry_shuffle_id(self):
        B, uid = FakeB(), new_uid()
        t, k = self.tap(B, uid, "onb:q:2")
        aid = aid_of(uid)
        self.assertTrue(aid and W._AID_RE.match(aid))
        btns = [d for d in datas(k) if d.startswith("onb:a:")]
        self.assertEqual(len(btns), 4)
        for d in btns:
            self.assertTrue(d.endswith(":" + aid), d)
            self.assertLessEqual(len(d.encode()), 64)

    def test_n1_old_question_message_not_scored_against_new_shuffle(self):
        B, uid = FakeB(), new_uid()
        self.tap(B, uid, "onb:q:4")
        old_aid = aid_of(uid)
        old_right = right_pos(uid, 4, 0)
        # wrong answer on the current message, then retry -> new shuffle with a new id
        self.tap(B, uid, ans(uid, 4, 0, wrong_pos(uid, 4, 0)))
        self.tap(B, uid, "onb:rq:4")
        new_aid = aid_of(uid)
        self.assertNotEqual(old_aid, new_aid)
        before = W.get_user(uid)
        B.acts.clear()
        W.on_callback(B, cb(uid, "onb:a:4:0:%d:%s" % (old_right, old_aid)))   # tap on the OLD message
        self.assertIn("expired", B.acts[-1][2].get("text", ""))
        self.assertFalse([a for a in B.acts if a[0] == "editMessageText"])
        after = W.get_user(uid)
        self.assertEqual(after["quiz"], before["quiz"])
        self.assertNotIn(4, after["done"])
        # old-format buttons (no shuffle id) are refused too
        B.acts.clear()
        W.on_callback(B, cb(uid, "onb:a:4:0:%d" % right_pos(uid, 4, 0)))
        self.assertIn("expired", B.acts[-1][2].get("text", ""))
        self.assertIsNone(W.get_user(uid)["quiz"].get("picked"))
        # the current message still works
        t, _k = self.tap(B, uid, ans(uid, 4, 0, right_pos(uid, 4, 0)))
        self.assertIn("Checkpoint passed", t)

    def test_n1_old_next_question_button_refused(self):
        B, uid = FakeB(), new_uid()
        self.tap(B, uid, "onb:q:2")
        self.tap(B, uid, ans(uid, 2, 0, right_pos(uid, 2, 0)))
        aid1 = aid_of(uid)
        t, k = last_text(B)
        self.assertIn("onb:qn:2:0:" + aid1, datas(k))
        self.tap(B, uid, "onb:qn:2:0:" + aid1)
        self.assertEqual(W.get_user(uid)["quiz"]["qi"], 1)
        self.assertNotEqual(aid_of(uid), aid1)
        # go back and answer question 1 again? instead simulate an old feedback message's Next button
        W.update_user(uid, lambda u: u["quiz"].update(qi=0, picked=0))
        B.acts.clear()
        W.on_callback(B, cb(uid, "onb:qn:2:0:" + aid1))
        self.assertIn("expired", B.acts[-1][2].get("text", ""))
        self.assertEqual(W.get_user(uid)["quiz"]["qi"], 0)

    def test_n1_resume_keeps_shuffle_id(self):
        B, uid = FakeB(), new_uid()
        self.tap(B, uid, "onb:q:2")
        aid = aid_of(uid)
        _t, k = self.tap(B, uid, "onb:q:2")
        self.assertEqual(aid_of(uid), aid)
        self.assertTrue(all(d.endswith(":" + aid) for d in datas(k) if d.startswith("onb:a:")))

    def test_n2_empty_edit_result_does_not_stack(self):
        for empty in (None, {}, ""):
            B, uid = FakeB(), new_uid()
            B.act = lambda meth, why, _e=empty, **p: _e if meth == "editMessageText" else {"ok": True}
            W.on_callback(B, cb(uid, "onb:start"))
            self.assertFalse(B.sent, repr(empty))
        B, uid = FakeB(), new_uid()
        B.act = lambda meth, why, **p: {"ok": False, "description": "Bad Request: message to edit not found"} if meth == "editMessageText" else {"ok": True}
        W.on_callback(B, cb(uid, "onb:start"))
        self.assertTrue(B.sent)

    def test_n3_step3_says_pool_is_priced_in_cost(self):
        t, _k = W.step_screen(FakeB(), {}, W._new_user(), 3)
        self.assertIn("priced in COST", t)
        self.assertIn("not SOL", t)
        self.assertIn("keep some SOL for fees", t)
        self.assertNotIn("and to trade", t)

    def test_n4_rules_fixed_in_config(self):
        import json as _j
        live = _j.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
        self.assertNotIn("is a impersonator", live["text"]["rules"])
        self.assertIn("is an impersonator", live["text"]["rules"])
        with open(W.__file__, encoding="utf-8") as f:
            self.assertNotIn("is a impersonator", f.read())

    def test_live_config_mode(self):
        if "onboarding_wizard" in LIVE_CFG:
            self.assertIn(LIVE_CFG["onboarding_wizard"]["mode"], ("admins", "public"))


def _registered():
    import guided_tools
    return "onboarding_wizard_tg" in guided_tools.TOOL_MODULES


@unittest.skipUnless(_registered(), "not registered in guided_tools yet")
class Integration(unittest.TestCase):
    """Through the real bot.process(): commands, /start deep link, menu button, wizard buttons, welcome."""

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

    def drive(self, upd, privileged, mode="admins"):
        bot = self.bot
        acts, sent = [], []
        with mock.patch.object(bot, "is_privileged", return_value=privileged), \
                mock.patch.object(W, "cfg", return_value={"mode": mode}), \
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

    def test_bot_ca_constant_is_config(self):
        self.assertEqual(self.bot.CA, LIVE_CA)

    def test_admin_dm_command_and_start_link(self):
        for text in ("/newhere", "/start newhere", "/onboard"):
            acts, sent = self.msg(text)
            self.assertTrue(any("6 short steps" in t for _w, t, _k in sent), (text, sent))

    def test_non_admin_gets_nothing(self):
        acts, sent = self.msg("/newhere", privileged=False)
        self.assertFalse(any("6 short steps" in t for _w, t, _k in sent), sent)

    def test_group_command_gives_dm_button(self):
        acts, sent = self.msg("/newhere", private=False)
        hits = [(t, k) for _w, t, k in sent if "starter guide" in t]
        self.assertEqual(len(hits), 1, sent)
        self.assertTrue(hits[0][1]["reply_markup"]["inline_keyboard"][0][0]["url"].endswith("start=newhere"))

    def test_step_buttons_route_through_bot(self):
        uid = new_uid()
        acts, sent = self.drive({"update_id": uid, "callback_query": cb(uid, "onb:go:4")}, True)
        edits = [a for a in acts if a[0] == "editMessageText"]
        self.assertTrue(edits and "Step 4 of 6" in edits[-1][2]["text"] and LIVE_CA in edits[-1][2]["text"], acts)
        acts, sent = self.drive({"update_id": uid + 1, "callback_query": cb(uid, "onb:go:4")}, False)
        self.assertFalse([a for a in acts if a[0] == "editMessageText"], acts)

    def test_menu_open_button_deep_links(self):
        uid = new_uid()
        acts, sent = self.drive({"update_id": uid, "callback_query": cb(uid, "newhere:open")}, True)
        self.assertTrue(any(a[0] == "answerCallbackQuery" and a[2].get("url", "").endswith("start=newhere") for a in acts), acts)

    def test_menu_button_admins_only_private(self):
        import free_tools_menu as M
        with mock.patch.object(W, "cfg", return_value={"mode": "admins"}):
            for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
                self.assertNotIn("newhere:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
            found = [(c, b.get("text")) for c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                     if b.get("callback_data") == "newhere:open"]
        self.assertEqual(found, [("learn", "\U0001F44B New here? Start")], found)

    def test_welcome_button_only_when_public(self):
        bot = self.bot
        for mode, expect in (("admins", False), ("public", True)):
            sent = []
            with mock.patch.object(W, "cfg", return_value={"mode": mode}), \
                    mock.patch.object(bot, "send", side_effect=lambda t_, why, _s=sent, **k: _s.append((why, t_, k)) or {"ok": True, "result": {"message_id": 9}}), \
                    mock.patch.object(bot, "act", return_value={"ok": True}), \
                    mock.patch.object(bot, "schedule_delete", return_value=None):
                bot.welcome({"last_welcome": None}, [{"id": new_uid(), "first_name": "Ann"}])
            w = [x for x in sent if x[0] == "welcome"]
            self.assertEqual(len(w), 1)
            mk = w[0][2].get("reply_markup")
            self.assertEqual(bool(mk), expect, (mode, w))
            if expect:
                self.assertTrue(mk["inline_keyboard"][0][0]["url"].endswith("start=newhere"))


    def test_m3_welcome_through_real_send(self):
        """M3: bot.welcome -> the real bot.send(); only bot.act (the Telegram call) is mocked."""
        bot = self.bot
        for mode, expect in (("admins", False), ("off", False), ("public", True)):
            calls = []
            with mock.patch.object(W, "cfg", return_value={"mode": mode}), \
                    mock.patch.object(bot, "act", side_effect=lambda meth, why, _c=calls, **k: _c.append((meth, why, k)) or {"ok": True, "result": {"message_id": 9}}), \
                    mock.patch.object(bot, "schedule_delete", return_value=None):
                bot.welcome({"last_welcome": None}, [{"id": new_uid(), "first_name": "Ann"}])
            sends = [c for c in calls if c[0] == "sendMessage" and c[1] == "welcome"]
            self.assertEqual(len(sends), 1, (mode, calls))
            p = sends[0][2]
            self.assertIn("Welcome to Costco Cat", p["text"])
            if expect:
                self.assertIn("reply_markup", p)
                self.assertTrue(p["reply_markup"]["inline_keyboard"][0][0]["url"].endswith("start=newhere"))
            else:
                self.assertNotIn("reply_markup", p, (mode, p))

    def test_public_non_admin_can_use_wizard_and_links_fall_back(self):
        uid0 = new_uid()
        m0 = {"message_id": uid0, "from": {"id": uid0, "first_name": "t"}, "chat": {"id": uid0, "type": "private"},
              "text": "/newhere", "date": int(time.time()),
              "entities": [{"type": "bot_command", "offset": 0, "length": 8}]}
        acts, sent = self.drive({"update_id": uid0, "message": m0}, False, mode="public")
        self.assertTrue(any("6 short steps" in t for _w, t, _k in sent), sent)
        uid = new_uid()
        acts, sent = self.drive({"update_id": uid, "callback_query": cb(uid, "onb:go:5")}, False, mode="public")
        edits = [a for a in acts if a[0] == "editMessageText"]
        self.assertTrue(edits and "Step 5 of 6" in edits[-1][2]["text"], acts)
        import json as _j
        live = _j.load(open(os.path.join(HERE, "config.json"), encoding="utf-8"))
        # linked tools still admins-only must not be offered to a non-admin; they fall back to /learn (or are hidden)
        keys = {"depositcheck": "deposit_check", "slippagecalc": "slippage_check", "safescan": "token_scanner",
                "cryptoacademy": "crypto_academy", "isitscam": "scam_report_desk", "walletcheck": "wallet_health"}
        hidden_with_fallback = 0
        for step, items in W.STEP_TOOLS.items():
            text, _k = W.step_screen(FakeB(admin=False), {"id": uid}, W._new_user(), step)
            for cmd, _d, fallback in items:
                if (live.get(keys[cmd]) or {}).get("mode") != "public":
                    self.assertNotIn("/" + cmd + " -", text, (step, cmd))
                    if fallback:
                        self.assertIn(fallback, text, (step, cmd))
                        hidden_with_fallback += 1
                else:
                    self.assertIn("/" + cmd + " -", text, (step, cmd))
        self.assertGreaterEqual(hidden_with_fallback, 0)



if __name__ == "__main__":
    unittest.main(verbosity=2)
