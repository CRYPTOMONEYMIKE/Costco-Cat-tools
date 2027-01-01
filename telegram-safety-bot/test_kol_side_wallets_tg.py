#!/usr/bin/env python3
"""KOL Side-Wallet Finder Telegram wiring tests. Offline; bot paths redirected to temp files."""
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("BAG_WATCH_DB", os.path.join(tempfile.mkdtemp(prefix="bwtest_"), "bw.sqlite"))
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
import kol_side_wallets_tg as K  # noqa: E402

# P8-L6: a moderation case can write points; keep that out of the live points.json.
import features as _features_for_points  # noqa: E402
if not hasattr(_features_for_points, "POINTS_PATH"):
    raise SystemExit("test setup: features.POINTS_PATH is missing, refusing to run against live files")
_features_for_points.POINTS_PATH = os.path.join(tempfile.mkdtemp(prefix="points_test_"), "points.json")


K.SYNC = True
CFG = dict(K.DEFAULTS, mode="admins")
K.cfg = lambda: dict(CFG)
K.CACHE_DIR = tempfile.mkdtemp(prefix="kol_cache_")
SEED = " ".join(["abandon"] * 11 + ["about"])


class FakeBot:
    DRY_RUN = True

    def __init__(self, admin=True):
        self.sent, self.logs, self.admin = [], [], admin

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append(text)
        return {"ok": True}

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def is_privileged(self, msg):
        return self.admin

    def msg_thread(self, msg):
        return None


def dm(uid, text):
    return {"message_id": 5, "from": {"id": uid}, "chat": {"id": uid, "type": "private"}, "text": text}


class T(unittest.TestCase):
    def setUp(self):
        CFG["mode"] = "admins"
        CFG["daily_cap"] = 100
        K.COOL.clear()
        K._hold_until[0] = 0
        K.RUN_FN = lambda text, show: "RESULT show_spam=%s" % show
        try:
            os.remove(K._daily_path())
        except OSError:
            pass

    def test_admin_gets_result(self):
        b = FakeBot(True)
        self.assertTrue(K.run(b, dm(1, "/sidewallets gake"), "gake", True))
        self.assertIn("RESULT", b.sent[-1])

    def test_non_admin_ignored(self):
        b = FakeBot(False)
        self.assertFalse(K.run(b, dm(2, "/sidewallets gake"), "gake", True))
        self.assertEqual(b.sent, [])

    def test_show_all(self):
        b = FakeBot(True)
        K.run(b, dm(3, "/sidewallets_all gake"), "gake", True)
        self.assertIn("show_spam=True", b.sent[-1])

    def test_secret_refused_not_logged(self):
        b = FakeBot(True)
        K.run(b, dm(4, SEED), SEED, True)
        self.assertIn("STOP", b.sent[-1])
        self.assertNotIn("abandon", " ".join(b.sent))
        self.assertNotIn("abandon", repr(b.logs))
        self.assertIn("kol_side_wallets_secret", repr(b.logs))

    def test_one_at_a_time(self):
        K._lookup_lock.acquire()
        try:
            b = FakeBot(True)
            K.run(b, dm(5, "gake"), "gake", True)
            self.assertIn("Another side-wallet lookup", b.sent[-1])
        finally:
            K._lookup_lock.release()

    def test_daily_cap(self):
        CFG["daily_cap"] = 1
        b = FakeBot(True)
        K.run(b, dm(6, "gake"), "gake", True)
        self.assertIn("RESULT", b.sent[-1])
        b = FakeBot(True)
        K.run(b, dm(7, "gake"), "gake", True)
        self.assertIn("limit is reached", b.sent[-1])

    def test_timeout_holds_lock(self):
        CFG["lookup_timeout_seconds"] = 0.2

        def slow(text, show):
            time.sleep(1)
            return "late"
        K.RUN_FN = slow
        b = FakeBot(True)
        K.run(b, dm(8, "gake"), "gake", True)
        self.assertIn("took too long", b.sent[-1])
        self.assertGreater(K._hold_until[0], time.time())
        CFG["lookup_timeout_seconds"] = 90
        K._hold_until[0] = 0

    def test_vancouver_december_offset(self):
        from datetime import datetime
        d = datetime(2026, 12, 29, 12, tzinfo=K.PT)
        self.assertEqual(d.utcoffset().total_seconds(), -7 * 3600)


class ThroughBot(unittest.TestCase):
    def setUp(self):
        import bot
        self.bot = bot
        self.saved = {}
        td = tempfile.mkdtemp(prefix="kol_bot_")
        for name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH"):
            if hasattr(bot, name):
                self.saved[name] = getattr(bot, name)
                setattr(bot, name, os.path.join(td, os.path.basename(getattr(bot, name))))

    def tearDown(self):
        for n, v in self.saved.items():
            setattr(self.bot, n, v)

    def test_group_admin_command_plain(self):
        bot = self.bot
        sent = []
        m = {"message_id": 9, "from": {"id": 1, "first_name": "a"}, "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
             "text": "/sidewallets gake", "date": int(time.time()),
             "entities": [{"type": "bot_command", "offset": 0, "length": 12}]}
        with mock.patch.object(K, "mode", return_value="admins"), mock.patch.object(K, "SYNC", True), \
                mock.patch.object(K, "RUN_FN", lambda text, show: "side wallet leads, not proof"), \
                mock.patch.object(bot, "is_privileged", return_value=True), \
                mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((t_, k)) or {"ok": True}), \
                mock.patch.object(bot, "act", return_value={"ok": True}):
            K.COOL.clear()
            bot.process({}, {"update_id": 91, "message": m})
        self.assertTrue(any("leads" in s for s, _ in sent), sent)



class IntegrationReview(unittest.TestCase):
    def setUp(self):
        CFG["mode"] = "admins"
        CFG["daily_cap"] = 100
        CFG["lookup_timeout_seconds"] = 90
        K.COOL.clear()
        K._hold_until[0] = 0
        K._all_waiting.clear()
        K.RUN_FN = lambda text, show: "RESULT show_spam=%s" % show
        if K._lookup_lock.locked():
            K._lookup_lock.release()
        try:
            os.remove(K._daily_path())
        except OSError:
            pass

    def test_bad_timeout_releases_lock(self):
        CFG["lookup_timeout_seconds"] = "1m"
        b = FakeBot(True)
        K.run(b, dm(31, "gake"), "gake", True)
        self.assertFalse(K._lookup_lock.locked())
        self.assertIn("RESULT", b.sent[-1])

    def test_failed_thread_start_releases_lock(self):
        K.SYNC = False
        try:
            with mock.patch.object(K.threading, "Thread", side_effect=RuntimeError("can't start")):
                b = FakeBot(True)
                K.run(b, dm(32, "gake"), "gake", True)
        finally:
            K.SYNC = True
        self.assertFalse(K._lookup_lock.locked())

    def test_admin_cooldown_applies(self):
        b = FakeBot(True)
        K.run(b, dm(33, "/sidewallets gake"), "gake", True)
        self.assertIn("RESULT", b.sent[-1])
        b = FakeBot(True)
        K.run(b, dm(33, "/sidewallets gake"), "gake", True)
        self.assertIn("One lookup at a time", b.sent[-1])

    def test_dm_prompt_keeps_all_intent(self):
        import bot
        import guided_tools
        td = tempfile.mkdtemp(prefix="kol_all_")
        saved = {n: getattr(bot, n) for n in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH")}
        for n, v in saved.items():
            setattr(bot, n, os.path.join(td, os.path.basename(v)))
        sent = []
        try:
            with mock.patch.object(K, "mode", return_value="admins"), mock.patch.object(K, "SYNC", True), \
                    mock.patch.object(bot, "is_privileged", return_value=True), \
                    mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append(t_) or {"ok": True}), \
                    mock.patch.object(bot, "act", return_value={"ok": True}), \
                    mock.patch.object(bot, "api", return_value={"ok": True, "result": {}}):
                bot.process({}, {"update_id": 501, "message": dm(3434, "/sidewallets_all")})
                bot.process({}, {"update_id": 502, "message": dm(3434, "gake")})
        finally:
            for n, v in saved.items():
                setattr(bot, n, v)
            shutil.rmtree(td, True)
        self.assertTrue(any("show_spam=True" in s for s in sent), sent)


class Pass6Prompt(unittest.TestCase):
    """P5-L6: a cooldown or busy reply keeps the /sidewallets_all DM prompt and its hidden-token intent."""
    def run_seq(self, uid, steps):
        import bot
        import dm_waiting
        td = tempfile.mkdtemp(prefix="kol_l6_")
        saved = {n: getattr(bot, n) for n in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH")}
        for n, v in saved.items():
            setattr(bot, n, os.path.join(td, os.path.basename(v)))
        out = []
        try:
            with mock.patch.object(K, "mode", return_value="admins"), mock.patch.object(K, "SYNC", True), \
                    mock.patch.object(bot, "is_privileged", return_value=True), \
                    mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: out.append(t_) or {"ok": True}), \
                    mock.patch.object(bot, "act", return_value={"ok": True}), \
                    mock.patch.object(bot, "api", return_value={"ok": True, "result": {}}):
                for text, before in steps:
                    if before:
                        before()
                    bot.process({}, {"update_id": uid, "message": dm(uid, text)})
                    out.append(("waiting", dm_waiting.current(uid)))
        finally:
            for n, v in saved.items():
                setattr(bot, n, v)
            shutil.rmtree(td, True)
        return out

    def setUp(self):
        CFG["mode"] = "admins"
        CFG["daily_cap"] = 100
        K.COOL.clear()
        K._hold_until[0] = 0
        K._all_waiting.clear()
        K.RUN_FN = lambda text, show: "RESULT show_spam=%s" % show
        if K._lookup_lock.locked():
            K._lookup_lock.release()
        try:
            os.remove(K._daily_path())
        except OSError:
            pass

    def test_cooldown_keeps_prompt_and_all_intent(self):
        uid = 830001
        out = self.run_seq(uid, [("/sidewallets gake", None), ("/sidewallets_all", None), ("gake", None),
                                 ("gake", K.COOL.clear)])
        self.assertIn(("waiting", "sidewallets"), out, out)
        texts = [x for x in out if isinstance(x, str)]
        self.assertTrue(any("One lookup at a time" in t for t in texts), out)
        self.assertIn("show_spam=True", texts[-1], out)

    def test_busy_keeps_prompt(self):
        uid = 830002
        def busy():
            K._lookup_lock.acquire()
        out = self.run_seq(uid, [("/sidewallets_all", None), ("gake", busy)])
        K._lookup_lock.release()
        self.assertIn("Another side-wallet lookup", " ".join(x for x in out if isinstance(x, str)), out)
        self.assertEqual(out[-1], ("waiting", "sidewallets"), out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
