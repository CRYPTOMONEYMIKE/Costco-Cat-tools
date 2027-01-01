#!/usr/bin/env python3
"""Token Page Trainer (/tokenpage) tests. Offline, dry-run, temp config, network blocked, live market mocked."""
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

import token_page_trainer_tg as T  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="token_page_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
T.TAP_GAP_SECONDS = 0.0
try:   # L10: fall back to the verified mint when there is no deployed-style config next to the tests
    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as _f:
        LIVE_CFG = json.load(_f)
except (OSError, ValueError):
    LIVE_CFG = {}
CA = LIVE_CFG.get("contract_address") or T.FALLBACK_CA
SEED = ("abandon ability able about above absent absorb abstract absurd abuse access accident "
        "account accuse achieve acid")
MK = {"price_usd": 7.0e-06, "liquidity_usd": 7138.0, "quote_symbol": "COST", "price_change_h24": 1.5, "fee_pct": 2.0}


def set_mode(m, **extra):
    p = os.path.join(_TEST_DIR, "cfg_%s.json" % m)
    sec = {"mode": m}
    sec.update(extra)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"token_page_trainer": sec, "contract_address": CA}, f)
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


def msg(uid=7, text="/tokenpage", chat_type="private"):
    return {"message_id": 99, "text": text, "from": {"id": uid, "first_name": "Tess"},
            "chat": {"id": uid if chat_type == "private" else -100123, "type": chat_type}}


def play(B, uid, mod, correct=True):
    """Play a module by tapping the shown buttons; returns the final screen."""
    tap(B, uid, "tpage:m:" + mod)
    tap(B, uid, "tpage:s:%s:0:0" % mod)
    for i in range(T.steps_of(mod)):
        st = T.get_step(mod, i, MK if (mod == "live" and i == 0) else None)
        pick = st["ans"] if correct else (st["ans"] + 1) % 3
        _t, kb = last(B)
        a = [d for d in datas(kb) if d.startswith("tpage:a:%s:%d:%d:" % (mod, i, pick))]
        if len(a) != 1:
            raise AssertionError((mod, i, datas(kb)))
        tap(B, uid, a[0])
        _t, kb = last(B)
        nxt = [d for d in datas(kb) if d.startswith(("tpage:s:%s:%d:" % (mod, i + 1), "tpage:d:%s:" % mod))]
        if len(nxt) != 1:
            raise AssertionError((mod, i, datas(kb)))
        tap(B, uid, nxt[0])
    return last(B)


class Base(unittest.TestCase):
    def setUp(self):
        set_mode("admins")
        T.MARKET_IMPL = lambda: dict(MK)
        T._last_tap.clear()
        T._group_user_hits.clear()
        T._group_chat_hits.clear()


class TestContent(Base):
    def test_modules_shape(self):
        self.assertEqual(T.ORDER, ("dex", "solscan", "swap", "live"))
        self.assertEqual([T.steps_of(m) for m in T.ORDER], [7, 6, 6, 2])
        for mod in ("dex", "solscan", "swap"):
            for st in T.MODULES[mod]["steps"]:
                self.assertEqual(len(st["opts"]), 3)
                self.assertIn(st["ans"], (0, 1, 2))
                self.assertTrue(st["q"].endswith(("?", "...")), st["t"])
                self.assertGreaterEqual(len(st["why"]), 40)
                callouts = sum(1 for ln in st["mock"] for c in T.C if c in ln)
                self.assertEqual(callouts, len(st["notes"]), st["t"])

    def test_answers_spread(self):
        allans = [st["ans"] for mod in ("dex", "solscan", "swap") for st in T.MODULES[mod]["steps"]]
        for k in (0, 1, 2):
            self.assertGreaterEqual(allans.count(k), 5)

    def test_spread_keeps_right_answer(self):
        m = {"x": {"steps": [{"opts": ["a", "RIGHT", "c"], "ans": 1}, {"opts": ["RIGHT", "b", "c"], "ans": 0},
                             {"opts": ["a", "b", "RIGHT"], "ans": 2}]}}
        T._spread(m)
        for k, st in enumerate(m["x"]["steps"]):
            self.assertEqual(st["ans"], T.ANSWER_ORDER[k])
            self.assertEqual(st["opts"][st["ans"]], "RIGHT")
            self.assertEqual(len(set(st["opts"])), 3)

    def test_every_screen_fits(self):
        screens = [T.home_screen()] + [T.module_screen(m) for m in T.ORDER]
        for mod in T.ORDER:
            for i in range(T.steps_of(mod)):
                screens.append(T.step_screen(mod, i, i, MK))
                screens.append(T.step_screen(mod, i, 0, None))
                for p in range(3):
                    text, kb, _n = T.feedback_screen(mod, i, p, i, MK)
                    screens.append((text, kb))
            for sc in range(T.steps_of(mod) + 1):
                screens.append(T.done_screen(mod, sc))
        for text, kb in screens:
            self.assertLess(len(text), 4096)
            for b in buttons(kb):
                self.assertLessEqual(len(b["text"]), 64)
                self.assertLessEqual(len(b["callback_data"].encode()), 64)
                self.assertTrue(T._CB_RE.match(b["callback_data"]), b["callback_data"])

    def test_no_links_in_text(self):
        for mod in T.ORDER:
            for i in range(T.steps_of(mod)):
                self.assertNotIn("http", T.step_screen(mod, i, 0, MK)[0])


class TestLive(Base):
    def test_live_card_uses_market(self):
        text, _kb = T.step_screen("live", 0, 0, MK)
        self.assertIn("LIVE (", text)
        self.assertIn("CCAT / COST", text)
        self.assertIn("$7.1K", text)
        self.assertIn("$7.0K", text)
        self.assertIn("Pool fee  2.00%", text)
        self.assertIn(CA[:4] + "..." + CA[-4:], text)

    def test_live_fallback(self):
        text, _kb = T.step_screen("live", 0, 0, None)
        self.assertIn("EXAMPLE numbers", text)
        self.assertIn("CCAT / COST", text)

    def test_market_errors_and_off(self):
        def boom():
            raise RuntimeError("down")
        T.MARKET_IMPL = boom
        self.assertIsNone(T.market())
        T.MARKET_IMPL = lambda: {"price_usd": None}
        self.assertIsNone(T.market())
        T.MARKET_IMPL = lambda: dict(MK)
        set_mode("admins", live=False)
        self.assertIsNone(T.market())

    def test_market_only_fetched_for_live_step0(self):
        calls = []
        T.MARKET_IMPL = lambda: calls.append(1) or dict(MK)
        B = FakeB()
        tap(B, 7, "tpage:s:dex:0:0")
        tap(B, 7, "tpage:s:live:1:0")
        self.assertEqual(calls, [])
        tap(B, 7, "tpage:s:live:0:0")
        self.assertEqual(calls, [1])

    def test_fakes(self):
        f = T.fakes(CA)
        self.assertEqual(len(f), 2)
        for a in f:
            self.assertEqual(len(a), len(CA))
            self.assertEqual(a[:4], CA[:4])
            self.assertEqual(a[-4:], CA[-4:])
            self.assertNotEqual(a, CA)
            self.assertTrue(all(ch in T.B58 for ch in a))
            d = T.fake_display(a)   # M1: displayed broken up, marked, and never a usable address
            self.assertIn("-FAKE-", d)
            self.assertIn(" ", d)
            self.assertFalse(re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", d.replace(" ", "")))

    def test_ca_options_daily_order(self):
        seen = set()
        for d in range(1, 15):
            shown, right = T.ca_options(CA, "2026-12-%02d" % d)
            self.assertEqual(shown[right], CA)
            self.assertEqual(len(set(shown)), 3)
            seen.add(right)
        self.assertEqual(seen, {0, 1, 2})
        st = T.live_step(1, day="2026-12-05")
        self.assertIn(CA, st["why"])

    def test_official_ca_from_config(self):
        self.assertEqual(T.official_ca(), CA)
        p = os.path.join(_TEST_DIR, "bad.json")
        with open(p, "w") as f:
            json.dump({"contract_address": "not a ca"}, f)
        T.CFG_PATH = p
        self.assertEqual(T.official_ca(), T.FALLBACK_CA)


class TestFlow(Base):
    def test_home_from_command(self):
        B = FakeB()
        self.assertTrue(T.run(B, msg(), "", True))
        self.assertEqual(datas(B.sent[-1]["markup"]), ["tpage:m:" + m for m in T.ORDER])

    def test_play_all_modules_perfect(self):
        for mod in T.ORDER:
            B = FakeB()
            text, kb = play(B, 7, mod, correct=True)
            n = T.steps_of(mod)
            self.assertIn("Practice score: %d/%d" % (n, n), text)
            self.assertIn("Token Page Pro", text)
            self.assertNotIn("tpage:s:%s:0:0" % mod, datas(kb))
            self.assertTrue(any(a == "tokenpage_module_done" and k["score"] == n for a, k in B.logs))

    def test_play_all_wrong(self):
        B = FakeB()
        text, kb = play(B, 7, "dex", correct=False)
        self.assertIn("Practice score: 0/7", text)
        self.assertIn("Keep practising", text)
        self.assertIn("tpage:s:dex:0:0", datas(kb))
        self.assertIn("tpage:m:solscan", datas(kb))

    def test_feedback_texts(self):
        B = FakeB()
        st = T.get_step("dex", 0)
        tap(B, 7, "tpage:a:dex:0:%d:0" % st["ans"])
        self.assertIn("Correct", last(B)[0])
        self.assertEqual(B.toasts()[-1], "\u2705")
        tap(B, 7, "tpage:a:dex:0:%d:0" % ((st["ans"] + 1) % 3))
        self.assertIn("Not quite", last(B)[0])
        self.assertIn(st["opts"][st["ans"]], last(B)[0])
        self.assertIn("tpage:s:dex:0:0", datas(last(B)[1]))

    def test_back_button(self):
        B = FakeB()
        tap(B, 7, "tpage:s:solscan:3:2")
        self.assertIn("Step 4 of 6", last(B)[0])
        self.assertIn("tpage:s:solscan:2:2", datas(last(B)[1]))

    def test_tampered(self):
        B = FakeB()
        for d in ("tpage:s:dex:7:0", "tpage:s:dex:2:3", "tpage:a:dex:9:0:0", "tpage:a:dex:1:0:5", "tpage:d:live:3",
                  "tpage:s:foo:0:0", "tpage:a:dex:0:3:0", "tpage:zzz", "plchk:go", "tpage:s:live:2:0"):
            tap(B, 7, d)
            self.assertIn("expired", B.toasts()[-1] or "", d)
        self.assertEqual(B.screens(), [])

    def test_done_clamps(self):
        self.assertIn("Practice score: 2/2", T.done_screen("live", 2)[0])
        self.assertIn("Practice score: 0/6", T.done_screen("swap", -3)[0])

    def test_double_tap(self):
        T.TAP_GAP_SECONDS = 5.0
        try:
            B = FakeB()
            tap(B, 7, "tpage:home")
            n = len(B.screens())
            tap(B, 7, "tpage:home")
            self.assertEqual(len(B.screens()), n)
        finally:
            T.TAP_GAP_SECONDS = 0.0

    def test_stateless(self):
        d = os.path.join(HERE, "data")
        before = set(os.listdir(d)) if os.path.isdir(d) else set()
        B = FakeB()
        play(B, 7, "swap")
        after = set(os.listdir(d)) if os.path.isdir(d) else set()
        self.assertEqual(before, after)
        self.assertNotIn("Tess", json.dumps(B.logs))


class TestAccess(Base):
    def test_modes(self):
        set_mode("off")
        self.assertFalse(T.handles("tokenpage"))
        self.assertFalse(T.run(FakeB(), msg(), "", True))
        set_mode("admins")
        self.assertTrue(T.handles("tokenpage"))
        self.assertTrue(T.handles("pagetrainer"))
        self.assertFalse(T.is_on())
        set_mode("public")
        self.assertTrue(T.is_on())
        set_mode("nope")
        self.assertEqual(T.mode(), "off")

    def test_non_admin(self):
        B = FakeB(admin=False)
        self.assertFalse(T.run(B, msg(), "", True))
        tap(B, 7, "tpage:home")
        self.assertIn("switched off", B.toasts()[-1])
        set_mode("public")
        self.assertTrue(T.run(B, msg(), "", True))

    def test_group_button_only(self):
        B = FakeB()
        with mock.patch.object(T, "_schedule_group_delete") as sd:
            self.assertTrue(T.run(B, msg(chat_type="supergroup"), "", False))
            self.assertTrue(sd.called)
        self.assertEqual(buttons(B.sent[0]["markup"])[0]["url"], T.deep_link())
        with mock.patch.object(T, "_schedule_group_delete"):
            T.run(B, msg(chat_type="supergroup"), "", False)
            T.run(B, msg(uid=8, chat_type="supergroup"), "", False)
        self.assertEqual(len(B.sent), 1)

    def test_group_tap_opens_private(self):
        B = FakeB()
        tap(B, 7, "tpage:home", chat_type="supergroup")
        self.assertEqual(B.acts[-1][2].get("url"), T.deep_link())

    def test_cfg_clamps(self):
        set_mode("admins", group_chat_cooldown_seconds="x", group_delete_seconds=-5)
        c = T.cfg()
        self.assertEqual(c["group_chat_cooldown_seconds"], 60.0)
        self.assertEqual(c["group_delete_seconds"], 0.0)
        self.assertTrue(c["live"])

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
            self.assertTrue(T.run(B, msg(text="/tokenpage " + SEED, chat_type="private" if private else "supergroup"),
                                  SEED, private))
            self.assertTrue(any(m == "deleteMessage" for m, _w, _p in B.acts))
            self.assertNotIn("abandon", json.dumps(B.sent) + json.dumps(B.acts) + json.dumps(B.logs))

    def test_seed_refused_non_admin_guided(self):
        import guided_tools as G
        B = FakeB(admin=False)
        self.assertTrue(G.on_command(B, {}, msg(text="/tokenpage " + SEED, chat_type="supergroup"), "tokenpage", SEED))
        self.assertNotIn("abandon", json.dumps(B.sent))

    def test_redact_and_mod(self):
        self.assertEqual(T.redact_for_log("/tokenpage " + SEED), "/tokenpage [input not logged]")
        self.assertIsNone(T.redact_for_log("/tokenpage"))
        self.assertIsNone(T.redact_for_log("/tokenpagex y"))
        self.assertFalse(T.mod_input_ok("x"))
        self.assertTrue(T._secret("[" + ",".join(["12"] * 64) + "]"))
        self.assertFalse(T._secret("dex"))


class TestIntegration(Base):
    def test_registered(self):
        import guided_tools as G
        self.assertIn("token_page_trainer_tg", G.TOOL_MODULES)
        self.assertEqual(G.KNOWN_COMMANDS.get("token_page_trainer_tg"), ("tokenpage", "pagetrainer"))
        self.assertTrue(G.owns_callback("tokenpage:open"))
        self.assertTrue(G.owns_callback("tpage:home"))

    def test_guided_routes(self):
        import guided_tools as G
        B = FakeB()
        G.on_menu_callback(B, cb(7, "tpage:m:dex"))
        self.assertIn("Read a DEX chart page", last(B)[0])

    def test_no_clash(self):
        import guided_tools as G
        for name, cmds in G.KNOWN_COMMANDS.items():
            if name != "token_page_trainer_tg":
                self.assertFalse(set(cmds) & set(T.COMMANDS), name)
        for t in G.tools():
            if t.__name__ != "token_page_trainer_tg":
                self.assertNotEqual(getattr(t, "CALLBACK_PREFIX", None), T.CALLBACK_PREFIX)
                self.assertNotEqual(t.KEY, T.KEY)

    def test_live_config(self):
        self.assertEqual(LIVE_CFG.get("token_page_trainer", {}).get("mode"), "public")  # public since Dec 30 2026 3:21 PM PT

    def test_menu_hide(self):
        import free_tools_menu as M
        T.CFG_PATH = os.path.join(HERE, "config.json")
        old = getattr(M.VIEWER, "info", None)
        try:
            M.VIEWER.info = {"private": True, "admin": True}
            self.assertFalse(M._hide_admins_only_token_page_trainer())
            # public since Dec 30 2026 3:21 PM PT: button shows for everyone
            M.VIEWER.info = {"private": False, "admin": True}
            self.assertFalse(M._hide_admins_only_token_page_trainer())
            M.VIEWER.info = {"private": True, "admin": False}
            self.assertFalse(M._hide_admins_only_token_page_trainer())
        finally:
            M.VIEWER.info = old



# ---------------- v2 review fixes (Kepler #2, Dec 30 2026) ----------------
import io  # noqa: E402
import contextlib  # noqa: E402
import time as _time  # noqa: E402

B58_RUN = re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,}")


def all_texts():
    out = [T.home_screen()[0]] + [T.module_screen(m)[0] for m in T.ORDER]
    for mod in T.ORDER:
        for i in range(T.steps_of(mod)):
            for mk in (MK, None):
                out.append(T.step_screen(mod, i, i, mk)[0])
                for p in range(3):
                    out.append(T.feedback_screen(mod, i, p, i, mk)[0])
        for sc in range(T.steps_of(mod) + 1):
            out.append(T.done_screen(mod, sc)[0])
    return out


class TestV2Fakes(Base):
    def test_fake_lines_labelled_and_broken(self):
        for d in range(1, 20):
            st = T.live_step(1, day="2026-12-%02d" % d)
            fake_lines = [ln for ln in st["mock"] if "FAKE - do not use" in ln]
            self.assertEqual(len(fake_lines), 2)
            for ln in fake_lines:
                self.assertIsNone(B58_RUN.search(ln), ln)
                self.assertIn("-FAKE-", ln)
                self.assertNotIn("\u0060", ln)
            real = [ln for ln in st["mock"] if CA in ln]
            self.assertEqual(len(real), 1)
        text = T.step_screen("live", 1, 0)[0]
        self.assertNotIn("\u0060", text)
        self.assertIsNone(re.search(r"(?m)^\u2460 Two are FAKE", text))
        self.assertIn("\u2022 Two are FAKE", text)

    def test_no_fake_contiguous_anywhere(self):
        fakes = T.fakes(CA)
        for text in all_texts():
            for f in fakes:
                self.assertNotIn(f, text)

    def test_reveal_button(self):
        B = FakeB()
        tap(B, 7, "tpage:s:live:1:0")
        v = [d for d in datas(last(B)[1]) if d.startswith("tpage:v:")]
        self.assertEqual(len(v), 1)
        tap(B, 7, v[0])
        self.assertIn(CA, last(B)[0])
        back = [d for d in datas(last(B)[1]) if d.startswith("tpage:s:live:1:")]
        self.assertEqual(len(back), 1)
        tap(B, 7, back[0])
        self.assertIn("Spot the official", last(B)[0])

    def test_drill_day_encoded(self):
        code_old = T.day_code("2026-12-05")
        self.assertEqual(T.day_from_code(code_old), "2026-12-05")
        shown, right = T.ca_options(CA, "2026-12-05")
        B = FakeB()
        tap(B, 7, "tpage:a:live:1:%d:0:%s" % (right, code_old))
        self.assertIn("Correct", last(B)[0])
        tap(B, 7, "tpage:a:live:1:%d:0:%s" % ((right + 1) % 3, code_old))
        self.assertIn("Not quite", last(B)[0])
        tap(B, 7, "tpage:s:live:1:0:%s" % code_old)
        self.assertIn(shown[0][:4], last(B)[0])
        for d in datas(last(B)[1]):
            if d.startswith("tpage:a:"):
                self.assertTrue(d.endswith(":" + code_old), d)


class TestV2Callbacks(Base):
    def test_unicode_digits_and_newline_rejected(self):
        B = FakeB()
        for d in ("tpage:s:dex:\u0662:1", "tpage:d:dex:7\n", "tpage:a:dex:0:1:0\n", "tpage:home\n",
                  "tpage:s:dex:-1:0", "tpage:v:live:1:0:zz!!"):
            tap(B, 7, d)
            self.assertIn("expired", B.toasts()[-1] or "", repr(d))
        self.assertEqual(B.screens(), [])

    def test_every_generated_button_matches(self):
        for mod in T.ORDER:
            for i in range(T.steps_of(mod)):
                for _t, kb in (T.step_screen(mod, i, 0),):
                    for d in datas(kb):
                        self.assertIsNotNone(T._CB_RE.fullmatch(d), d)
                for p in range(3):
                    for d in datas(T.feedback_screen(mod, i, p, 0)[1]):
                        self.assertIsNotNone(T._CB_RE.fullmatch(d), d)

    def test_done_reveal_ok(self):
        B = FakeB()
        tap(B, 7, "tpage:d:live:2")
        self.assertIn("Practice score: 2/2", last(B)[0])


class TestV2Market(Base):
    def test_bad_values_fall_back(self):
        for bad in (float("nan"), float("inf"), -1, "-1", "abc", True, 0, "0", [1], {"a": 1}, "1e999"):
            T.MARKET_IMPL = lambda bad=bad: dict(MK, price_usd=bad)
            self.assertIsNone(T.market(), repr(bad))
            mk, status = T.market_info()
            self.assertEqual(status, "unavailable")

    def test_numeric_strings_ok(self):
        T.MARKET_IMPL = lambda: dict(MK, price_usd="0.000007", liquidity_usd="7138")
        mk = T.market()
        self.assertAlmostEqual(mk["price_usd"], 7e-6)
        text = T.step_screen("live", 0, 0, mk)[0]
        self.assertIn("$7.0K", text)
        self.assertNotIn("000000000000", text)

    def test_bad_optional_fields(self):
        T.MARKET_IMPL = lambda: dict(MK, liquidity_usd="lots", fee_pct="x", price_change_h24=float("nan"),
                                     quote_symbol=None)
        mk = T.market()
        self.assertIsNone(mk["liquidity_usd"])
        text = T.step_screen("live", 0, 0, mk)[0]
        self.assertIn("LIQUIDITY  ?", text)
        self.assertIn("Pool fee  ?", text)
        self.assertIn("CCAT / ?", text)
        self.assertNotIn("nan", text)
        self.assertIn("unknown right now", text)
        T.MARKET_IMPL = lambda: dict(MK, liquidity_usd=-5)
        self.assertIsNone(T.market()["liquidity_usd"])

    def test_paused_and_sol_quote(self):
        text = T.step_screen("live", 0, 0, dict(MK, paused=True))[0]
        self.assertIn("PAUSED", text)
        text = T.step_screen("live", 0, 0, dict(MK, quote_symbol="SOL"))[0]
        self.assertIn("CCAT / SOL", text)
        self.assertNotIn("not SOL", text)
        self.assertNotIn("Meteora", text)
        self.assertIn("directly against SOL", text)

    def test_live_off_label(self):
        set_mode("admins", live=False)
        mk, status = T.market_info()
        self.assertEqual(status, "off")
        B = FakeB()
        tap(B, 7, "tpage:s:live:0:0")
        self.assertIn("turned off", last(B)[0])
        self.assertNotIn("unavailable", last(B)[0])

    def test_live_string_false(self):
        set_mode("admins", live="false")
        self.assertFalse(T.cfg()["live"])
        set_mode("admins", live="true")
        self.assertTrue(T.cfg()["live"])

    def test_nan_config(self):
        set_mode("admins", group_user_cooldown_seconds=float("nan"), group_chat_cooldown_seconds=float("inf"))
        c = T.cfg()
        self.assertEqual(c["group_user_cooldown_seconds"], 60.0)
        self.assertEqual(c["group_chat_cooldown_seconds"], 60.0)

    def test_stale_label(self):
        text = T.step_screen("live", 0, 0, dict(MK, _age=3600.0), status="stale")[0]
        self.assertIn("STALE", text)
        self.assertIn("Updated 60 min ago", text)
        text = T.step_screen("live", 0, 0, dict(MK, fetched_at=_time.time() - 125))[0]
        self.assertIn("LIVE (", text)
        T.MARKET_IMPL = lambda: dict(MK, fetched_at=_time.time() - 125)
        mk, status = T.market_info()
        self.assertEqual(status, "live")
        self.assertIn("Updated 2 min ago", T.step_screen("live", 0, 0, mk, status=status)[0])
        T.MARKET_IMPL = lambda: dict(MK, fetched_at=_time.time() - 5000)
        mk, status = T.market_info()
        self.assertEqual(status, "stale")

    def test_deadline(self):
        def slow():
            _time.sleep(2.0)
            return dict(MK)
        T.MARKET_IMPL = slow
        old = T.MARKET_DEADLINE_SECONDS
        T.MARKET_DEADLINE_SECONDS = 0.2
        try:
            t0 = _time.monotonic()
            mk, status = T.market_info()
            self.assertLess(_time.monotonic() - t0, 1.0)
            self.assertIsNone(mk)
        finally:
            T.MARKET_DEADLINE_SECONDS = old

    def test_answer_uses_shown_snapshot_without_refetch(self):
        calls = []
        T.MARKET_IMPL = lambda: calls.append(1) or dict(MK)
        B = FakeB()
        tap(B, 7, "tpage:s:live:0:0")
        self.assertEqual(len(calls), 1)
        T.MARKET_IMPL = lambda: calls.append(1) or dict(MK, quote_symbol="SOL")
        a = [d for d in datas(last(B)[1]) if d.startswith("tpage:a:live:0:1:")][0]
        tap(B, 7, a)
        self.assertEqual(len(calls), 1)
        self.assertIn("through COST", last(B)[0])
        methods = [m for m, _w, _p in B.acts]
        self.assertLess(methods.index("answerCallbackQuery"), methods.index("editMessageText"))

    def test_unverified_ca_hides_claims(self):
        p = os.path.join(_TEST_DIR, "otherca.json")
        with open(p, "w") as f:
            json.dump({"token_page_trainer": {"mode": "admins"},
                       "contract_address": "So11111111111111111111111111111111111111112"}, f)
        T.CFG_PATH = p
        text = T.step_screen("live", 0, 0, MK)[0]
        self.assertNotIn("Nobody can mint more", text)
        self.assertNotIn("mint + freeze authority: none", text)


class TestV2Wording(Base):
    def test_banned_copy(self):
        blob = "\n".join(all_texts()).lower()
        for bad in ("doxxed", "doxed", "no hidden unlocks", "copycat is always unverified", "is a few bots"):
            self.assertNotIn(bad, blob, bad)
        self.assertIn("market cap matches fdv", blob)
        self.assertIn("burn instruction", blob)
        self.assertIn("transfer hook", blob)
        self.assertIn("base network fee", blob)

    def test_practice_badge(self):
        self.assertIn("Practice score", T.done_screen("dex", 7)[0])

    def test_answer_positions_not_cyclic(self):
        ans = [st["ans"] for mod in ("dex", "solscan", "swap") for st in T.MODULES[mod]["steps"]]
        self.assertNotEqual(ans[:6], [0, 1, 2, 0, 1, 2])
        for k in (0, 1, 2):
            self.assertGreaterEqual(ans.count(k), 5)

    def test_screens_fit_utf16(self):
        for text in all_texts():
            self.assertLess(len(text.encode("utf-16-le")) // 2, 4096)


class TestV2FloodAndEdits(Base):
    def test_alternating_flood_dropped(self):
        T.TAP_GAP_SECONDS = 5.0
        try:
            B = FakeB()
            tap(B, 7, "tpage:home")
            tap(B, 7, "tpage:m:dex")
            tap(B, 7, "tpage:home")
            self.assertEqual(len(B.screens()), 1)
            self.assertIsNone(B.toasts()[-1])
        finally:
            T.TAP_GAP_SECONDS = 0.0

    def test_dm_start_cooldown(self):
        T.TAP_GAP_SECONDS = 5.0
        try:
            B = FakeB()
            T.run(B, msg(), "", True)
            T.run(B, msg(), "", True)
            self.assertEqual(len(B.sent), 1)
        finally:
            T.TAP_GAP_SECONDS = 0.0

    def _edit_result(self, result):
        class B2(FakeB):
            def act(self, method, why, **p):
                self.acts.append((method, why, p))
                if method == "editMessageText":
                    return dict(result)
                return {"ok": True, "result": {"message_id": 5}}
        return B2()

    def test_429_no_new_message(self):
        B = self._edit_result({"ok": False, "error_code": 429, "description": "Too Many Requests: retry after 1",
                               "parameters": {"retry_after": 0}})
        tap(B, 7, "tpage:home")
        self.assertEqual(B.sent, [])
        self.assertEqual(sum(1 for m, _w, _p in B.acts if m == "editMessageText"), 2)

    def test_gone_sends_new(self):
        B = self._edit_result({"ok": False, "error_code": 400, "description": "Bad Request: message to edit not found"})
        tap(B, 7, "tpage:home")
        self.assertEqual(len(B.sent), 1)

    def test_other_edit_failure_no_new(self):
        B = self._edit_result({"ok": False, "error_code": 400, "description": "Bad Request: message is too long"})
        tap(B, 7, "tpage:home")
        self.assertEqual(B.sent, [])


class TestV2Secrets(Base):
    def test_warning_mentions_stolen_and_survives_delete_failure(self):
        import guided_base as GB
        B = FakeB()
        with mock.patch.object(GB, "delete", side_effect=RuntimeError("boom")):
            self.assertTrue(T.run(B, msg(text="/tokenpage " + SEED), SEED, True))
        blob = json.dumps(B.sent)
        self.assertIn("treat it as stolen", blob)
        self.assertIn("new wallet", blob)
        self.assertNotIn("abandon", blob)

    def test_every_argument_refused(self):
        B = FakeB()
        T.run(B, msg(text="/tokenpage dex"), "dex", True)
        self.assertEqual(len(B.sent), 1)
        self.assertIn("doesn't need anything typed", B.sent[0]["text"])
        self.assertNotIn(" dex", B.sent[0]["text"])

    def test_detector_failure_conservative(self):
        with mock.patch.dict(sys.modules, {"guided_tools": None}):
            self.assertTrue(T._secret("hello there friend"))
            self.assertFalse(T._secret("dex"))

    def test_non_admin_secret_dm_ignored(self):
        B = FakeB(admin=False)
        self.assertFalse(T.run(B, msg(text="/tokenpage " + SEED), SEED, True))
        self.assertEqual(B.sent, [])

    def test_seed_not_in_stderr(self):
        B = FakeB()
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            T.run(B, msg(text="/tokenpage " + SEED), SEED, True)
            with mock.patch.dict(sys.modules, {"bip39_ratio": None}):
                T.run(B, msg(text="/tokenpage " + SEED), SEED, True)
        self.assertNotIn("abandon", buf.getvalue())
        self.assertNotIn("abandon", json.dumps(B.logs))

    def test_now_public(self):
        # public since Dec 30 2026 3:21 PM PT (Mike)
        self.assertEqual(LIVE_CFG.get("token_page_trainer", {}).get("mode", "admins"), "public")
        self.assertFalse(T.is_on())  # this test's temp config is admins-only


class TestV2GroupDelete(Base):
    def test_timer_checks_result(self):
        class B2(FakeB):
            def act(self, method, why, **p):
                self.acts.append((method, why, p))
                return {"ok": False, "description": "Bad Request: message to delete not found"}
        B = B2()
        buf = io.StringIO()
        with mock.patch.object(T, "_bot_module", return_value=None), contextlib.redirect_stderr(buf):
            t = T._schedule_group_delete(B, -5, 77, 0.01)
            t.join(2)
        self.assertIn("not confirmed", buf.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
