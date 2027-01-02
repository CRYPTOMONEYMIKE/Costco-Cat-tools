#!/usr/bin/env python3
"""Daily Cat Streak (/streak) tests. Offline, dry-run, temp state file, no network.

Unit tests use a fake bot object; Integration tests go through guided_tools and the real bot.process() with Telegram
calls mocked."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import json  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from datetime import date, datetime, timezone  # noqa: E402
from unittest import mock  # noqa: E402

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if os.path.isdir("/workspace/telegram") and "/workspace/telegram" not in sys.path:
    sys.path.append("/workspace/telegram")   # shared helpers (guided_base, dm_secret_guard) when run from staging
import requests  # noqa: E402


def _blocked(*a, **k):
    raise RuntimeError("network blocked in test")


requests.sessions.Session.request = _blocked
import urllib.request  # noqa: E402
urllib.request.urlopen = _blocked
import atexit  # noqa: E402
import shutil  # noqa: E402

import daily_streak_tg as D  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="streak_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
D.STATE_PATH = os.path.join(_TEST_DIR, "daily_streak.json")
D.TAP_GAP_SECONDS = 0.0
SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
PRIVKEY = "4Z7cXSyeFR8wNGMVXUE1TwtKn5D5Vu7FzEv69dokLv7KrQk7h6pu4LF8ZRR9yQBhc7uSM6RTTZtU1fmaxiNrxXrs"
_uid = [920000000]


def new_uid():
    _uid[0] += 1
    return _uid[0]


def ts(y, m, d, h=12):
    """Unix time for a Pacific-time noon (PST, UTC-8) on the given date."""
    return datetime(y, m, d, h + 8, 0, tzinfo=timezone.utc).timestamp()


class FakeB:
    def __init__(self, admin=True, edit_res=None):
        self.admin = admin
        self.acts, self.sent, self.logs = [], [], []
        self.CHAT_ID = -100
        self.edit_res = edit_res

    def act(self, method, why, **p):
        self.acts.append((method, why, p))
        if method == "editMessageText" and self.edit_res is not None:
            return self.edit_res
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

    def screens(self):
        return [a[2]["text"] for a in self.acts if a[0] == "editMessageText"]

    def toasts(self):
        return [a[2].get("text") for a in self.acts if a[0] == "answerCallbackQuery"]

    def all_text(self):
        return "\n".join(self.screens() + [s["text"] for s in self.sent] + [str(t) for t in self.toasts()])


def cb(uid, data, private=True, first="Alice", username="alice_real"):
    return {"id": "c%d" % uid, "from": {"id": uid, "first_name": first, "username": username}, "data": data,
            "message": {"message_id": 77, "chat": {"id": uid if private else -100, "type": "private" if private else "supergroup"}}}


def msg(uid, text, private=True):
    return {"message_id": 500 + uid % 1000, "from": {"id": uid, "first_name": "Alice", "username": "alice_real"},
            "chat": {"id": uid if private else -100, "type": "private" if private else "supergroup"}, "text": text}


class Base(unittest.TestCase):
    MODE = "admins"

    def setUp(self):
        self.p = mock.patch.object(D, "cfg", return_value=dict(D.DEFAULTS, mode=self.MODE))
        self.p.start()
        self.clock = [ts(2026, 12, 30)]
        self.t = mock.patch.object(D, "_now", side_effect=lambda: self.clock[0])
        self.t.start()
        D._group_last.clear()
        D._board_last.clear()
        D._group_chat_last.clear()
        D._last_tap.clear()
        for name in os.listdir(_TEST_DIR):
            if name.startswith("daily_streak.json"):
                os.remove(os.path.join(_TEST_DIR, name))

    def tearDown(self):
        self.p.stop()
        self.t.stop()

    def right_pos(self, uid, qi):
        u = D.get_user(uid)
        t = u["today"]
        q = D.QUESTIONS[D.day_questions(D._parse_day(t["day"]))[qi]]
        return D.option_order(t["salt"], qi).index(q["a"]), t["aid"]

    def play_day(self, B, uid, right=(True, True, True)):
        D.on_callback(B, cb(uid, "dcs:play"))
        for qi in range(D.PER_DAY):
            pos, aid = self.right_pos(uid, qi)
            if not right[qi]:
                pos = (pos + 1) % 4
            D.on_callback(B, cb(uid, "dcs:a:%d:%d:%s" % (qi, pos, aid)))
            if qi < D.PER_DAY - 1:
                D.on_callback(B, cb(uid, "dcs:next"))
        return D.get_user(uid)


class Bank(unittest.TestCase):
    def test_bank_shape(self):
        self.assertEqual(len(D.QUESTIONS), 96)
        seen = set()
        for q in D.QUESTIONS:
            self.assertEqual(len(q["o"]), 4, q)
            self.assertEqual(len(set(q["o"])), 4, q)
            self.assertIn(q["a"], range(4))
            self.assertTrue(q["e"].strip() and q["q"].strip())
            self.assertNotIn(q["q"], seen)
            seen.add(q["q"])
            self.assertLess(len(q["q"]) + sum(len(o) for o in q["o"]), 900)

    def test_answers_not_always_first(self):
        spread = {q["a"] for q in D.QUESTIONS}
        self.assertEqual(spread, {0, 1, 2})

    def test_ccat_facts_match_config(self):
        with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        self.assertEqual(cfg.get("contract_address"), "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH")
        supply = [q for q in D.QUESTIONS if q["q"].startswith("How many $CCAT")][0]
        self.assertEqual(supply["o"][supply["a"]], "1,000,000,000")
        pool = [q for q in D.QUESTIONS if "pool is priced" in q["q"]][0]
        self.assertEqual(pool["o"][pool["a"]], "COST")

    def test_no_contract_address_or_links_in_bank(self):
        blob = json.dumps(D.QUESTIONS)
        self.assertNotIn("http", blob)
        self.assertNotIn("EYwSS8", blob)

    def test_daily_set_deterministic_and_cycles_whole_bank(self):
        d0 = date(2026, 12, 30)
        self.assertEqual(D.day_questions(d0), D.day_questions(d0))
        cycle = len(D.QUESTIONS) // D.PER_DAY
        start = (d0.toordinal() // cycle) * cycle   # first day of d0's cycle
        allq = []
        for i in range(cycle):
            allq += D.day_questions(date.fromordinal(start + i))
        self.assertEqual(sorted(allq), list(range(len(D.QUESTIONS))))
        self.assertNotEqual(D.day_questions(d0), D.day_questions(date(2026, 12, 31)))

    def test_option_order_is_permutation(self):
        for salt in range(50):
            for qi in range(3):
                self.assertEqual(sorted(D.option_order(salt, qi)), [0, 1, 2, 3])


class Time(unittest.TestCase):
    def test_pacific_day_boundary(self):
        tz = D.TZ or timezone.utc
        before = datetime(2026, 12, 30, 23, 59, tzinfo=tz).timestamp()   # 11:59 PM Pacific Dec 30
        after = datetime(2026, 12, 31, 0, 0, tzinfo=tz).timestamp()      # midnight Pacific Dec 31
        self.assertEqual(after - before, 60)
        self.assertEqual(D.today(datetime(2026, 12, 31, 6, 0, tzinfo=timezone.utc).timestamp()), date(2026, 12, 30))
        self.assertEqual(D.today(before), date(2026, 12, 30))
        self.assertEqual(D.today(after), date(2026, 12, 31))

    def test_week_resets_monday(self):
        self.assertEqual(D.week_key(date(2027, 1, 3)), D.week_key(date(2026, 12, 28)))   # Sun vs Mon same week
        self.assertNotEqual(D.week_key(date(2027, 1, 4)), D.week_key(date(2027, 1, 3)))


class Rules(unittest.TestCase):
    def u(self):
        return D._clean_user(None)

    def test_first_and_consecutive(self):
        u = self.u()
        p1, _ = D.complete_day(u, date(2026, 12, 1), 3)
        self.assertEqual((u["streak"], p1), (1, 30 + 5 + 1))
        D.complete_day(u, date(2026, 12, 2), 0)
        self.assertEqual(u["streak"], 2)
        self.assertEqual(u["days"], 2)

    def test_same_day_is_idempotent(self):
        u = self.u()
        D.complete_day(u, date(2026, 12, 1), 3)
        pts, notes = D.complete_day(u, date(2026, 12, 1), 3)
        self.assertEqual((pts, notes, u["streak"], u["days"]), (0, [], 1, 1))

    def test_miss_without_freeze_resets(self):
        u = self.u()
        for i in range(1, 4):
            D.complete_day(u, date(2026, 12, i), 1)
        _p, notes = D.complete_day(u, date(2026, 12, 6), 1)
        self.assertEqual(u["streak"], 1)
        self.assertEqual(u["best"], 3)
        self.assertTrue(any("ended" in n for n in notes))

    def test_freeze_earned_at_7_and_covers_one_day(self):
        u = self.u()
        for i in range(1, 8):
            _p, notes = D.complete_day(u, date(2026, 12, i), 3)
        self.assertEqual((u["streak"], u["freezes"]), (7, 1))
        self.assertTrue(any("freeze" in n for n in notes))
        self.assertIn("Cart Pusher", u["badges"])
        _p, notes = D.complete_day(u, date(2026, 12, 9), 3)   # missed Dec 8
        self.assertEqual((u["streak"], u["freezes"]), (8, 0))
        self.assertTrue(any("used" in n for n in notes))

    def test_two_missed_days_need_two_freezes(self):
        u = self.u()
        u.update(streak=10, last_day="2026-12-10", freezes=1)
        D.complete_day(u, date(2026, 12, 13), 3)
        self.assertEqual((u["streak"], u["freezes"]), (1, 1))
        u.update(streak=10, last_day="2026-12-10", freezes=2)
        D.complete_day(u, date(2026, 12, 13), 3)
        self.assertEqual((u["streak"], u["freezes"]), (11, 0))

    def test_freeze_cap(self):
        u = self.u()
        u.update(streak=13, last_day="2026-12-13", freezes=2)
        D.complete_day(u, date(2026, 12, 14), 3)
        self.assertEqual((u["streak"], u["freezes"]), (14, 2))

    def test_streak_bonus_capped(self):
        u = self.u()
        u.update(streak=40, last_day="2026-12-13")
        pts, _ = D.complete_day(u, date(2026, 12, 14), 2)
        self.assertEqual(pts, 20 + 5 + 10)

    def test_badges_once_each(self):
        u = self.u()
        u.update(streak=99, last_day="2026-12-13")
        D.complete_day(u, date(2026, 12, 14), 0)
        self.assertEqual(len(u["badges"]), 6)
        D.complete_day(u, date(2026, 12, 15), 0)
        self.assertEqual(len(u["badges"]), 6)

    def test_week_points_and_history_trim(self):
        u = self.u()
        d = date(2026, 11, 1)
        for i in range(0, 60, 7):
            D.complete_day(u, date.fromordinal(d.toordinal() + i), 1)
        self.assertLessEqual(len(u["week"]), D.WEEKS_KEPT)
        self.assertEqual(u["total"], sum([16] * 9))

    def test_clock_going_back_never_crashes(self):
        u = self.u()
        u.update(streak=5, last_day="2026-12-20")
        D.complete_day(u, date(2026, 12, 19), 3)
        self.assertEqual(u["streak"], 1)

    def test_live_streak(self):
        u = self.u()
        u.update(streak=5, last_day="2026-12-10", freezes=1)
        self.assertEqual(D.live_streak(u, date(2026, 12, 11)), 5)
        self.assertEqual(D.live_streak(u, date(2026, 12, 12)), 5)   # 1 missed day, 1 freeze
        self.assertEqual(D.live_streak(u, date(2026, 12, 13)), 0)

    def test_clean_user_garbage(self):
        bad = {"streak": "x", "freezes": 99, "week": {"zz": 5, "2026-W52": -3}, "badges": ["Hacker", "Kitten"],
               "today": {"day": "2026-12-30", "ans": [9], "aid": "zz", "salt": 1}, "last_day": "nope", "hidden": 1}
        u = D._clean_user(bad)
        self.assertEqual((u["streak"], u["freezes"], u["last_day"], u["today"]), (0, D.FREEZE_MAX, None, None))
        self.assertEqual(u["week"], {"2026-W52": 0})
        self.assertEqual(u["badges"], ["Kitten"])
        self.assertTrue(D._clean_user(None)["streak"] == 0 and D._clean_user([1])["best"] == 0)

    def test_nickname_has_no_user_data(self):
        u = self.u()
        n = D.nickname(u)
        self.assertRegex(n, r"^[A-Za-z]+ [A-Za-z ]+ Cat #\d\d$")
        self.assertEqual(D.nickname(dict(u)), n)


class Flow(Base):
    def test_full_day(self):
        B, uid = FakeB(), new_uid()
        u = self.play_day(B, uid)
        self.assertEqual((u["streak"], u["last_day"], u["today"]["right"]), (1, "2026-12-30", 3))
        self.assertEqual(u["week"][D.week_key(date(2026, 12, 30))], 36)
        self.assertIn("Checked in for today", B.screens()[-1])
        self.assertIn("Question 1 of 3", B.screens()[0])

    def test_wrong_answers_still_check_in(self):
        B, uid = FakeB(), new_uid()
        u = self.play_day(B, uid, right=(False, True, False))
        self.assertEqual((u["streak"], u["today"]["right"], u["total"]), (1, 1, 10 + 5 + 1))
        self.assertIn("Not quite", "\n".join(B.screens()))

    def test_cannot_answer_twice_or_replay(self):
        B, uid = FakeB(), new_uid()
        D.on_callback(B, cb(uid, "dcs:play"))
        pos, aid = self.right_pos(uid, 0)
        D.on_callback(B, cb(uid, "dcs:a:0:%d:%s" % (pos, aid)))
        D.on_callback(B, cb(uid, "dcs:a:0:%d:%s" % ((pos + 1) % 4, aid)))
        self.assertEqual(D.get_user(uid)["today"]["ans"].__len__(), 1)
        self.assertIn("You already answered that one.", B.toasts())
        D.on_callback(B, cb(uid, "dcs:a:2:0:%s" % aid))   # skipping ahead is refused
        self.assertEqual(len(D.get_user(uid)["today"]["ans"]), 1)

    def test_done_for_today_and_next_day(self):
        B, uid = FakeB(), new_uid()
        self.play_day(B, uid)
        D.on_callback(B, cb(uid, "dcs:play"))
        self.assertIn("You're done for today. Come back tomorrow!", B.toasts())
        self.clock[0] = ts(2026, 12, 31)
        u = self.play_day(B, uid)
        self.assertEqual(u["streak"], 2)

    def test_round_left_open_over_midnight_is_stale(self):
        B, uid = FakeB(), new_uid()
        D.on_callback(B, cb(uid, "dcs:play"))
        pos, aid = self.right_pos(uid, 0)
        self.clock[0] = ts(2026, 12, 31)
        D.on_callback(B, cb(uid, "dcs:a:0:%d:%s" % (pos, aid)))
        self.assertTrue(any("another day" in str(t) for t in B.toasts()))
        self.assertEqual(D.get_user(uid)["today"]["ans"], [])

    def test_wrong_aid_is_stale(self):
        B, uid = FakeB(), new_uid()
        D.on_callback(B, cb(uid, "dcs:play"))
        D.on_callback(B, cb(uid, "dcs:a:0:0:abcdef"))
        self.assertEqual(D.get_user(uid)["today"]["ans"], [])

    def test_resume_mid_round(self):
        B, uid = FakeB(), new_uid()
        D.on_callback(B, cb(uid, "dcs:play"))
        pos, aid = self.right_pos(uid, 0)
        D.on_callback(B, cb(uid, "dcs:a:0:%d:%s" % (pos, aid)))
        D.on_callback(B, cb(uid, "dcs:home"))
        self.assertIn("1 of 3 into today's", B.screens()[-1])
        D.on_callback(B, cb(uid, "dcs:play"))
        self.assertIn("Question 2 of 3", B.screens()[-1])

    def test_bad_callback_data(self):
        B, uid = FakeB(), new_uid()
        for data in ("dcs:a:5:0:abcdef", "dcs:a:0:9:abcdef", "dcs:nope", "dcs:a:0:0:ABCDEF", "dcs:" + "x" * 80):
            D.on_callback(B, cb(uid, data))
        self.assertEqual(B.screens(), [])
        self.assertTrue(all("expired" in str(t) for t in B.toasts()))

    def test_fast_double_tap_edits_once(self):
        B, uid = FakeB(), new_uid()
        with mock.patch.object(D, "TAP_GAP_SECONDS", 5.0):
            D.on_callback(B, cb(uid, "dcs:how"))
            D.on_callback(B, cb(uid, "dcs:how"))
        self.assertEqual(len(B.screens()), 1)

    def test_concurrent_answers_record_once(self):
        B, uid = FakeB(), new_uid()
        D.on_callback(B, cb(uid, "dcs:play"))
        pos, aid = self.right_pos(uid, 0)
        ths = [threading.Thread(target=D.on_callback, args=(FakeB(), cb(uid, "dcs:a:0:%d:%s" % ((pos + i) % 4, aid))))
               for i in range(6)]
        [t.start() for t in ths]
        [t.join() for t in ths]
        self.assertEqual(len(D.get_user(uid)["today"]["ans"]), 1)

    def test_edit_gone_sends_new_but_429_does_not(self):
        B, uid = FakeB(edit_res={"ok": False, "description": "Bad Request: message to edit not found"}), new_uid()
        D.on_callback(B, cb(uid, "dcs:how"))
        self.assertEqual(len(B.sent), 1)
        B2 = FakeB(edit_res={"ok": False, "description": "Too Many Requests: retry after 5"})
        D.on_callback(B2, cb(new_uid(), "dcs:how"))
        self.assertEqual(B2.sent, [])

    def test_nick_hide_show_and_reset(self):
        B, uid = FakeB(), new_uid()
        self.play_day(B, uid)
        n0 = D.nickname(D.get_user(uid))
        D.on_callback(B, cb(uid, "dcs:nick"))
        D.on_callback(B, cb(uid, "dcs:hide"))
        u = D.get_user(uid)
        self.assertTrue(u["hidden"])
        self.assertIsInstance(n0, str)
        D.on_callback(B, cb(uid, "dcs:show"))
        self.assertFalse(D.get_user(uid)["hidden"])
        D.on_callback(B, cb(uid, "dcs:reset"))
        self.assertIn(str(uid), D._load()["users"])
        D.on_callback(B, cb(uid, "dcs:resetyes"))
        self.assertNotIn(str(uid), D._load()["users"])

    def test_state_file_has_no_names_and_is_private(self):
        B, uid = FakeB(), new_uid()
        self.play_day(B, uid)
        with open(D.STATE_PATH, encoding="utf-8") as f:
            raw = f.read()
        self.assertNotIn("Alice", raw)
        self.assertNotIn("alice_real", raw)
        self.assertEqual(os.stat(D.STATE_PATH).st_mode & 0o777, 0o600)

    def test_corrupt_state_moved_aside(self):
        with open(D.STATE_PATH, "w") as f:
            f.write("{not json")
        self.assertEqual(D.get_user(new_uid())["streak"], 0)
        self.assertTrue([n for n in os.listdir(_TEST_DIR) if ".corrupt-" in n])

    def test_prune_old_rows(self):
        d = {"users": {"1": {"updated": int(self.clock[0]) - 200 * 86400}, "2": {"updated": int(self.clock[0])}, "3": "x"}}
        self.assertEqual(D._prune(d, int(self.clock[0])), 2)
        self.assertEqual(list(d["users"]), ["2"])

    def test_group_callback_opens_private(self):
        B, uid = FakeB(), new_uid()
        D.on_callback(B, cb(uid, "dcs:play", private=False))
        self.assertEqual(B.screens(), [])
        self.assertTrue(B.acts[-1][2]["url"].endswith("start=streak"))


class Access(Base):
    def test_non_admin_blocked_while_admins(self):
        B, uid = FakeB(admin=False), new_uid()
        self.assertFalse(D.run(B, msg(uid, "/streak"), "", True))
        D.on_callback(B, cb(uid, "dcs:play"))
        self.assertEqual(B.screens(), [])
        self.assertIn("switched off", str(B.toasts()))
        self.assertFalse(os.path.exists(D.STATE_PATH) and str(uid) in D._load()["users"])

    def test_off_mode(self):
        with mock.patch.object(D, "cfg", return_value={"mode": "off"}):
            self.assertFalse(D.handles("streak"))
            self.assertFalse(D.run(FakeB(), msg(new_uid(), "/streak"), "", True))
        with mock.patch.object(D, "cfg", return_value={"mode": "typo"}):
            self.assertEqual(D.mode(), "off")

    def test_public_mode_lets_members_in(self):
        with mock.patch.object(D, "cfg", return_value=dict(D.DEFAULTS, mode="public")):
            B = FakeB(admin=False)
            self.assertTrue(D.run(B, msg(new_uid(), "/streak"), "", True))
            self.assertIn("Daily Cat Streak", B.sent[-1]["text"])


class Group(Base):
    def test_group_streak_gives_one_dm_button_with_cooldown(self):
        B, uid = FakeB(), new_uid()
        self.assertTrue(D.run(B, msg(uid, "/streak", private=False), "", False))
        self.assertTrue(D.run(B, msg(uid, "/streak", private=False), "", False))
        self.assertEqual(len(B.sent), 1)
        self.assertTrue(B.sent[0]["markup"]["inline_keyboard"][0][0]["url"].endswith("start=streak"))

    def test_group_board_rate_limited_per_user_and_group(self):
        B = FakeB()
        a, b = new_uid(), new_uid()
        D.run(B, msg(a, "/streakboard", private=False), "", False)
        D.run(B, msg(a, "/streakboard", private=False), "", False)
        D.run(B, msg(b, "/streakboard", private=False), "", False)
        self.assertEqual(len(B.sent), 1)
        for _ in range(20):
            D.run(B, msg(new_uid(), "/streakboard", private=False), "", False)
        self.assertEqual(len(B.sent), 1)

    def test_group_board_shows_only_nicknames(self):
        B = FakeB()
        players = [new_uid() for _ in range(7)]
        for i, p in enumerate(players):
            self.play_day(B, p, right=(True, i % 2 == 0, True))
        hidden = players[0]
        D.update_user(hidden, lambda u: u.update(hidden=True))
        G = FakeB()
        D.run(G, msg(players[1], "/streakboard", private=False), "", False)
        text = G.sent[0]["text"]
        self.assertNotIn("Alice", text)
        self.assertNotIn("alice", text)
        for p in players:
            self.assertNotIn(str(p), text)
        self.assertNotIn(D.nickname(D.get_user(hidden)), text)
        self.assertEqual(text.count(" pts "), D.GROUP_BOARD_SIZE)

    def test_dm_board_shows_own_rank_even_when_hidden(self):
        B, uid = FakeB(), new_uid()
        self.play_day(B, uid)
        D.update_user(uid, lambda u: u.update(hidden=True))
        D.run(B, msg(uid, "/streakboard"), "", True)
        self.assertIn("(hidden from the board)", B.sent[-1]["text"])
        self.assertIn("You: ", B.sent[-1]["text"])

    def test_empty_board(self):
        self.assertIn("Nobody's on the board yet", D.board_text(5, group=True))


class Secrets(Base):
    def check(self, private, payload):
        B, uid = FakeB(), new_uid()
        m = msg(uid, "/streak " + payload, private=private)
        self.assertTrue(D.run(B, m, payload, private))
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts) or any(l[0] == "WOULD_deleteMessage" for l in B.logs))
        self.assertIn("STOP", B.all_text())
        self.assertNotIn(payload, B.all_text())
        self.assertNotIn(payload[:20], json.dumps(B.logs))

    def test_seed_phrase_group_and_dm(self):
        self.check(False, SEED)
        self.check(True, SEED)

    def test_private_key(self):
        self.check(False, PRIVKEY)
        self.check(True, PRIVKEY)

    def test_secret_refused_even_for_non_admin_via_pasted_secret(self):
        self.assertTrue(D._pasted_secret(SEED))
        self.assertFalse(D._pasted_secret("hello there"))

    def test_redact_for_log(self):
        self.assertEqual(D.redact_for_log("/streak " + SEED), "/streak [input not logged]")
        self.assertEqual(D.redact_for_log("/streakboard@CostcopussycatCCAT_bot x"), "/streakboard [input not logged]")
        self.assertIsNone(D.redact_for_log("/streak"))
        self.assertIsNone(D.redact_for_log("/scan abc"))
        self.assertFalse(D.mod_input_ok("anything"))


class Integration(Base):
    """Through guided_tools (as deployed) and the real bot.process()."""

    @classmethod
    def setUpClass(cls):
        import guided_tools
        if "daily_streak_tg" not in guided_tools.TOOL_MODULES:
            raise unittest.SkipTest("not registered in guided_tools yet")
        cls.G = guided_tools

    def test_registered_and_routed(self):
        G = self.G
        self.assertTrue(G.handles("streak") and G.handles("dailycat") and G.handles("streakboard"))
        self.assertTrue(G.owns_callback("dcs:play") and G.owns_callback("streak:open"))
        self.assertIn("daily_streak_tg", G.KNOWN_COMMANDS)

    def test_private_command_and_start_link(self):
        for text in ("/streak", "/start streak", "/dailycat"):
            B, uid = FakeB(), new_uid()
            self.assertTrue(self.G.handle_private(B, msg(uid, text)), text)
            self.assertTrue(any("Daily Cat Streak" in s["text"] and "trivia" in s["text"] for s in B.sent), (text, B.sent))

    def test_menu_button_deep_links(self):
        B, uid = FakeB(), new_uid()
        c = cb(uid, "streak:open")
        self.G.on_menu_callback(B, c)
        self.assertTrue(any(a[2].get("url", "").endswith("start=streak") for a in B.acts if a[0] == "answerCallbackQuery"))

    def test_group_command_via_router(self):
        B, uid = FakeB(), new_uid()
        self.assertTrue(self.G.on_command(B, {}, msg(uid, "/streak", private=False), "streak", ""))
        B2 = FakeB(admin=False)
        self.assertFalse(self.G.on_command(B2, {}, msg(new_uid(), "/streak", private=False), "streak", ""))

    def test_group_secret_from_non_admin_still_deleted(self):
        B = FakeB(admin=False)
        res = self.G.on_command(B, {}, msg(new_uid(), "/streak " + SEED, private=False), "streak", SEED)
        self.assertTrue(res)
        self.assertNotIn(SEED, B.all_text())

    def test_bot_process_dm(self):
        import bot
        for name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
            if not hasattr(bot, name):
                raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % name)
            setattr(bot, name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, name))))
        import features
        features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")
        uid = new_uid()
        sent, acts = [], []
        m = {"message_id": uid, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"},
             "text": "/streak", "date": int(time.time()), "entities": [{"type": "bot_command", "offset": 0, "length": 7}]}
        with mock.patch.object(bot, "is_privileged", return_value=True), \
                mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_, k)) or {"ok": True}), \
                mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why, k)) or {"ok": True}), \
                mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api", k)) or {"ok": True, "result": {}}):
            bot.process({}, {"update_id": uid, "message": m})
            self.assertTrue(any("Today's 3 trivia questions" in t for _w, t, _k in sent), sent)
            bot.process({}, {"update_id": uid + 1, "callback_query": cb(uid, "dcs:play")})
        self.assertTrue(any(a[0] == "editMessageText" and "Question 1 of 3" in a[2]["text"] for a in acts), acts)

    def test_menu_shows_button_only_to_admin_in_dm(self):
        import free_tools_menu as M
        if "daily_streak_tg" not in open(M.__file__, encoding="utf-8").read():
            self.skipTest("menu not registered yet")
        self.assertIn("streak", [k for cid, _l, keys in M.CATEGORIES for k in keys])


# ---------- Kepler #2 review fixes (Dec 30 2026): 3 Medium + 8 Low, plus the daylight-time fallback ----------
def _state_files():
    return sorted(n for n in os.listdir(_TEST_DIR) if n.startswith("daily_streak.json"))


class ReviewMedium1GroupCooldown(Base):
    def test_group_streak_has_chat_wide_limit(self):
        B = FakeB()
        for _ in range(20):
            D.run(B, msg(new_uid(), "/streak", private=False), "", False)
        self.assertEqual(len(B.sent), 1)
        with mock.patch.object(D.time, "monotonic", return_value=time.monotonic() + 21):
            D.run(B, msg(new_uid(), "/dailycat", private=False), "", False)
        self.assertEqual(len(B.sent), 2)

    def test_group_streak_limit_is_per_chat(self):
        B = FakeB()
        m1 = msg(new_uid(), "/streak", private=False)
        m2 = msg(new_uid(), "/streak", private=False)
        m2["chat"] = {"id": -200, "type": "supergroup"}
        D.run(B, m1, "", False)
        D.run(B, m2, "", False)
        self.assertEqual(len(B.sent), 2)

    def test_group_streak_cooldown_configurable_and_clamped(self):
        with mock.patch.object(D, "cfg", return_value=dict(D.DEFAULTS, mode="admins", group_cooldown_seconds=0)):
            B = FakeB()
            D.run(B, msg(new_uid(), "/streak", private=False), "", False)
            D.run(B, msg(new_uid(), "/streak", private=False), "", False)
            self.assertEqual(len(B.sent), 2)
        with mock.patch.object(D, "cfg", return_value=dict(D.DEFAULTS, group_cooldown_seconds="junk")):
            self.assertEqual(D._cooldown("group_cooldown_seconds", 20), 20.0)

    def test_dm_streak_not_limited_by_group_cooldown(self):
        B = FakeB()
        D.run(B, msg(new_uid(), "/streak", private=False), "", False)
        D.run(B, msg(new_uid(), "/streak"), "", True)
        D.run(B, msg(new_uid(), "/streak"), "", True)
        self.assertEqual(len(B.sent), 3)


class ReviewMedium2Rotation(unittest.TestCase):
    def test_bank_doubled_and_divisible(self):
        self.assertGreaterEqual(len(D.QUESTIONS), 96)
        self.assertEqual(len(D.QUESTIONS) % D.PER_DAY, 0)

    def test_new_questions_are_well_formed(self):
        for q in D.QUESTIONS[48:]:
            self.assertEqual(len(q["o"]), 4, q)
            self.assertEqual(len(set(q["o"])), 4, q)
            self.assertIn(q["a"], range(4))
            self.assertTrue(q["e"].strip())
        blob = json.dumps(D.QUESTIONS).lower()
        self.assertNotIn("doxxed", blob)
        self.assertNotIn("zero minimum", blob)
        self.assertNotIn("http", blob)

    def test_same_set_does_not_repeat_next_cycle(self):
        cycle = len(D.QUESTIONS) // D.PER_DAY
        d0 = date(2026, 12, 30)
        same = 0
        for i in range(cycle * 3):
            d = date.fromordinal(d0.toordinal() + i)
            nxt = date.fromordinal(d.toordinal() + cycle)
            if sorted(D.day_questions(d)) == sorted(D.day_questions(nxt)):
                same += 1
        self.assertEqual(same, 0)

    def test_question_repeats_only_once_per_cycle(self):
        cycle = len(D.QUESTIONS) // D.PER_DAY
        self.assertGreaterEqual(cycle, 32)
        start = 739000 - (739000 % cycle)
        for c in range(4):
            seen = []
            for i in range(cycle):
                seen += D.day_questions(date.fromordinal(start + c * cycle + i))
            self.assertEqual(sorted(seen), list(range(len(D.QUESTIONS))))

    def test_rotation_deterministic(self):
        d = date(2027, 3, 5)
        self.assertEqual(D.day_questions(d), D.day_questions(d))
        self.assertEqual(len(set(D.day_questions(d))), D.PER_DAY)


class ReviewMedium3Storage(Base):
    def _saved(self):
        B, uid = FakeB(), new_uid()
        self.play_day(B, uid)
        self.play_day(B, new_uid())
        return uid

    def test_backup_written_and_private(self):
        self._saved()
        D.update_user(new_uid(), lambda u: u)
        self.assertTrue(os.path.exists(D.STATE_PATH + ".bak"))
        self.assertEqual(os.stat(D.STATE_PATH + ".bak").st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(D.STATE_PATH).st_mode & 0o777, 0o600)
        self.assertFalse([n for n in _state_files() if n.startswith(".daily_streak_")])

    def test_permission_error_never_wipes_or_moves_file(self):
        uid = self._saved()
        with open(D.STATE_PATH, "rb") as f:
            before = f.read()
        with mock.patch("builtins.open", side_effect=PermissionError("denied")):
            with self.assertRaises(PermissionError):
                D.get_user(uid)
        other = new_uid()
        with mock.patch.object(D, "_read_state", side_effect=PermissionError("denied")):
            with self.assertRaises(PermissionError):
                D.update_user(other, lambda u: u)
        with open(D.STATE_PATH, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertFalse([n for n in _state_files() if ".corrupt-" in n])
        self.assertGreaterEqual(D.get_user(uid)["streak"], 1)

    def test_real_chmod_permission_error(self):
        uid = self._saved()
        os.chmod(D.STATE_PATH, 0)
        try:
            with self.assertRaises(PermissionError):
                D.update_user(uid, lambda u: u.update(total=999))
        finally:
            os.chmod(D.STATE_PATH, 0o600)
        self.assertTrue(os.path.exists(D.STATE_PATH))
        self.assertNotEqual(D.get_user(uid)["total"], 999)
        self.assertGreaterEqual(D.get_user(uid)["streak"], 1)

    def test_tap_during_read_error_says_went_wrong_and_keeps_data(self):
        uid = self._saved()
        with open(D.STATE_PATH, "rb") as f:
            before = f.read()
        B = FakeB()
        with mock.patch.object(D, "_read_state", side_effect=OSError("io error")):
            D.on_callback(B, cb(uid, "dcs:nick"))
        self.assertIn("Something went wrong", str(B.toasts()))
        with open(D.STATE_PATH, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_corrupt_file_restores_backup(self):
        uid = self._saved()
        D.update_user(uid, lambda u: u.update(total=77))   # backup now holds the previous good copy
        with open(D.STATE_PATH + ".bak", encoding="utf-8") as f:
            bak_users = json.load(f)["users"]
        with open(D.STATE_PATH, "w") as f:
            f.write("{broken")
        users = D.all_users()
        self.assertEqual(set(users), set(bak_users))
        self.assertTrue([n for n in _state_files() if ".corrupt-" in n])
        with open(D.STATE_PATH, encoding="utf-8") as f:
            json.load(f)

    def test_missing_file_with_backup_restores(self):
        self._saved()
        D.update_user(new_uid(), lambda u: u)
        os.remove(D.STATE_PATH)
        self.assertTrue(D.all_users())

    def test_corrupt_without_backup_starts_empty_and_keeps_copy(self):
        with open(D.STATE_PATH, "w") as f:
            f.write("[]")
        self.assertEqual(D.all_users(), {})
        self.assertTrue([n for n in _state_files() if ".corrupt-" in n])

    def test_bad_utf8_counts_as_corrupt_not_crash(self):
        with open(D.STATE_PATH, "wb") as f:
            f.write(b"\xff\xfe\x00")
        self.assertEqual(D.all_users(), {})


class ReviewLows(Base):
    def test_board_group_block_does_not_stamp_user(self):
        B = FakeB()
        a, b = new_uid(), new_uid()
        D.run(B, msg(a, "/streakboard", private=False), "", False)
        self.assertEqual(len(B.sent), 1)
        D.run(B, msg(b, "/streakboard", private=False), "", False)   # blocked by the group limit
        self.assertEqual(len(B.sent), 1)
        self.assertNotIn(("board", b), D._group_last)
        with mock.patch.object(D.time, "monotonic", return_value=time.monotonic() + 601):
            D.run(B, msg(b, "/streakboard", private=False), "", False)
        self.assertEqual(len(B.sent), 2)

    def test_board_limit_is_per_chat(self):
        B = FakeB()
        m1 = msg(new_uid(), "/streakboard", private=False)
        m2 = msg(new_uid(), "/streakboard", private=False)
        m2["chat"] = {"id": -300, "type": "supergroup"}
        D.run(B, m1, "", False)
        D.run(B, m2, "", False)
        self.assertEqual(len(B.sent), 2)
        self.assertEqual(set(D._board_last), {-100, -300})

    def test_dm_rank_ignores_hidden_members(self):
        B = FakeB()
        top, hidden, me = new_uid(), new_uid(), new_uid()
        self.play_day(B, top)
        self.play_day(B, hidden)
        self.play_day(B, me, right=(True, False, False))
        D.update_user(top, lambda u: u.update(total=0))
        D.update_user(hidden, lambda u: u.update(hidden=True))
        rows = D.board_rows(D.all_users())
        order = [r[0] for r in rows]
        if order.index(str(hidden)) > order.index(str(me)):
            D.update_user(hidden, lambda u: u.update(hidden=False))
            self.skipTest("hidden member not ranked above me")
        text = D.board_text(10, uid=me)
        shown = [r for r in rows if not r[1].get("hidden")]
        pos = [r[0] for r in shown].index(str(me)) + 1
        self.assertIn("#%d of %d" % (pos, len(shown)), text)
        h = D.board_text(10, uid=hidden)
        self.assertIn("(hidden from the board)", h)
        self.assertNotIn(" of ", h.split("You: ")[1])

    def test_nicknames_unique_on_create_and_reroll(self):
        ids = [new_uid() for _ in range(40)]
        for uid in ids:
            D.update_user(uid, lambda u: u)
        users = D.all_users()
        first = ids[0]
        target = D.nickname(users[str(ids[1])])
        # force a colliding roll: every randbelow returns ids[1]'s nick
        with mock.patch.object(D.secrets, "randbelow", side_effect=[users[str(ids[1])]["nick"], users[str(ids[1])]["nick"]]
                               + list(range(5, 5000))):
            D.update_user(first, lambda u: u.update(nick=users[str(ids[1])]["nick"]))
        names = [D.nickname(u) for u in D.all_users().values()]
        self.assertEqual(len(names), len(set(names)))
        self.assertNotEqual(D.nickname(D.get_user(first)), target)

    def test_new_user_gets_unused_nickname(self):
        a = new_uid()
        D.update_user(a, lambda u: u)
        taken = D.get_user(a)["nick"]
        b = new_uid()
        rolls = iter([taken, taken])
        with mock.patch.object(D.secrets, "randbelow", side_effect=lambda n: next(rolls, 12345 + n % 7)):
            D.update_user(b, lambda u: u)
        self.assertNotEqual(D.nickname(D.get_user(a)), D.nickname(D.get_user(b)))
        names = [D.nickname(u) for u in D.all_users().values()]
        self.assertEqual(len(names), len(set(names)))

    def test_corrupt_copies_pruned_after_30_days(self):
        old = D.STATE_PATH + ".corrupt-%d" % int(time.time() - 31 * 86400)
        new = D.STATE_PATH + ".corrupt-%d" % int(time.time() - 2 * 86400)
        for pth in (old, new):
            with open(pth, "w") as f:
                f.write("{}")
        D.update_user(new_uid(), lambda u: u)
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(new))

    def test_delete_removes_user_from_backup_and_corrupt_copies(self):
        B, uid = FakeB(), new_uid()
        self.play_day(B, uid)
        D.update_user(uid, lambda u: u.update(total=5))
        cp = D.STATE_PATH + ".corrupt-%d" % int(time.time())
        with open(D.STATE_PATH, encoding="utf-8") as f:
            data = f.read()
        with open(cp, "w") as f:
            f.write(data)
        self.assertTrue(D.delete_user(uid))
        for pth in (D.STATE_PATH, D.STATE_PATH + ".bak", cp):
            if os.path.exists(pth):
                with open(pth, encoding="utf-8") as f:
                    self.assertNotIn('"%d"' % uid, f.read(), pth)

    def test_rewards_wording_mentions_trading_fees(self):
        q = [q for q in D.QUESTIONS if q["q"].startswith("What do eligible $CCAT holders")][0]
        self.assertIn("from the 2% tax and trading fees", q["e"])
        self.assertIn("not guaranteed", q["e"])

    def test_user_locks_prune_only_idle(self):
        D._user_locks.clear()
        D._user_lock_used.clear()
        held = D._user_lock(1)
        held.acquire()
        try:
            for i in range(2, 5003):
                D._user_lock(i)
            old = time.monotonic() - D.LOCK_IDLE_SECONDS - 5
            for k in list(D._user_lock_used):
                D._user_lock_used[k] = old
            recent = D._user_lock(2)
            D._user_lock(99999)
            self.assertIs(D._user_locks.get(1), held)       # held lock kept even if idle
            self.assertIs(D._user_locks.get(2), recent)     # recently used lock kept
            self.assertNotIn(3, D._user_locks)              # idle unused lock dropped
        finally:
            held.release()
            D._user_locks.clear()
            D._user_lock_used.clear()

    def test_active_locks_not_cleared_when_all_recent(self):
        D._user_locks.clear()
        D._user_lock_used.clear()
        first = D._user_lock(1)
        for i in range(2, 5005):
            D._user_lock(i)
        self.assertIs(D._user_locks.get(1), first)
        D._user_locks.clear()
        D._user_lock_used.clear()

    def test_board_ties_newest_last_day_first(self):
        d = date(2026, 12, 30)
        wk = D.week_key(d)
        mk = lambda last: {"week": {wk: 30}, "streak": 2, "last_day": last, "freezes": 0}
        users = {"1": mk("2026-12-27"), "2": mk("2026-12-30"), "3": mk("2026-12-29")}
        with mock.patch.object(D, "today", return_value=d):
            order = [r[0] for r in D.board_rows(users, wk)]
        self.assertEqual(order, ["2", "3", "1"])


class ReviewDaylightFallback(unittest.TestCase):
    def test_fallback_matches_zoneinfo(self):
        if D.TZ is None:
            self.skipTest("no zoneinfo")
        t = datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp()
        end = datetime(2028, 1, 1, tzinfo=timezone.utc).timestamp()
        while t < end:
            self.assertEqual(D._pacific_fallback(t).replace(tzinfo=None),
                             datetime.fromtimestamp(t, D.TZ).replace(tzinfo=None), t)
            t += 1800


if __name__ == "__main__":
    unittest.main(verbosity=1)
