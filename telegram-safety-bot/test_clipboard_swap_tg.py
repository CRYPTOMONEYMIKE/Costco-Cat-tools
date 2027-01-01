#!/usr/bin/env python3
"""Clipboard Swap Warning (/clipboard) tests. Offline, dry-run, temp state, no network."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import contextlib
import io
import json
import sys
import time
import unittest
from unittest import mock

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
import bot  # noqa: E402
import atexit  # noqa: E402
import shutil  # noqa: E402
import clipboard_swap_tg as C  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="clipboard_swap_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")

C.SYNC = True






class Unit(unittest.TestCase):
    def setUp(self):
        C.COOL.clear()

    def test_usage_when_empty(self):
        self.assertIn("Clipboard-swap malware", C.answer(""))

    def test_protect(self):
        t = C.answer("protect")
        self.assertIn("Before you send", t)
        self.assertIn("whole pasted address", t)

    def test_happened_alias(self):
        self.assertIn("If you already sent", C.answer("sent"))

    def test_bad_input(self):
        self.assertIn("signs, protect, or happened", C.answer("nope"))

    def test_live_mode_public_and_never_exempt(self):
        self.assertEqual(C.mode(), "public")
        self.assertFalse(C.MOD_EXEMPT)
        self.assertFalse(C.mod_input_ok("1 2"))


@contextlib.contextmanager
def with_mode(value):
    path = os.path.join(_TEST_DIR, "mode_config.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"clipboard_swap": {"mode": value, "user_cooldown_seconds": 10}}, f)
    C.COOL.clear()
    with mock.patch.object(C, "CFG_PATH", path):
        yield
    C.COOL.clear()


_uid = [996000]


def send_msg(text, private=False, privileged=False):
    _uid[0] += 1
    uid = _uid[0]
    acts, sent = [], []
    m = {"message_id": uid, "from": {"id": uid, "first_name": "t"},
         "chat": {"id": uid if private else bot.CHAT_ID, "type": "private" if private else "supergroup"},
         "text": text, "date": int(time.time())}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    with mock.patch.object(bot, "is_privileged", return_value=privileged), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why)) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api")) or {"ok": True, "result": {}}):
        bot.process({}, {"update_id": uid, "message": m})
    return acts, sent


class Integration(unittest.TestCase):
    def setUp(self):
        C.COOL.clear()

    def test_admin_command_answers(self):
        acts, sent = send_msg("/clipboard protect", privileged=True, private=True)
        self.assertTrue(any("Clipboard Swap Warning" in t for _, t in sent), sent)

    def test_non_admin_gets_nothing_in_admins_mode(self):
        with with_mode("admins"):
            acts, sent = send_msg("/clipboard protect", private=True)
            self.assertFalse(any("Clipboard Swap Warning" in t for _, t in sent), sent)

    def test_pasted_secret_deleted_not_echoed(self):
        seed = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        for priv in (True, False):
            acts, sent = send_msg("/clipboard " + seed, privileged=priv, private=True)
            self.assertTrue(any("STOP" in t for _, t in sent), (priv, sent))
            self.assertFalse(any("abandon" in t for _, t in sent), sent)

    def test_menu_button_admins_only(self):
        import free_tools_menu as M
        with with_mode("admins"):
            self._check_admin_menu(M)

    def _check_admin_menu(self, M):
        for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
            self.assertNotIn("clipboard:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
        texts = [b.get("text") for _c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                 if b.get("callback_data") == "clipboard:open"]
        self.assertEqual(texts, ["\U0001F4CB Clipboard Swap Warning"], texts)


    def test_public_non_admin_private_topics(self):
        self.assertEqual(C.mode(), "public")
        for topic in ("signs", "protect", "happened"):
            with self.subTest(topic=topic):
                acts, sent = send_msg("/" + C.COMMANDS[0] + " " + topic, private=True)
                self.assertTrue(any(t == C.answer(topic) for _, t in sent), sent)
        acts, sent = send_msg("/" + C.COMMANDS[0], private=True)
        self.assertTrue(any(C.USAGE in t for _, t in sent), sent)

    def test_public_menu_and_off_mode(self):
        import free_tools_menu as M
        for v in ({"private": False, "admin": True}, {"private": True, "admin": False},
                  {"private": False, "admin": False}, {"private": True, "admin": True}):
            matches = [b for _c, _l, btns in M.grouped(v) for b in btns if b.get("callback_data") == C.KEY + ":open"]
            self.assertEqual(matches, [C.MENU_BUTTON], v)
        with with_mode("off"):
            acts, sent = send_msg("/" + C.COMMANDS[0] + " protect", private=True)
            self.assertFalse(any(C.MENU_BUTTON["text"].split(" ", 1)[1] in t for _, t in sent), sent)
            buttons = [b.get("callback_data") for _c, _l, btns in M.grouped({"private": True, "admin": False}) for b in btns]
            self.assertNotIn(C.KEY + ":open", buttons)

    def test_punctuation_and_first_word(self):
        for topic in ("signs", "protect", "happened"):
            expected = C.answer(topic)
            self.assertIn(C.CASES[topic][0], expected)
            for value in (topic.upper() + "!", topic + " please", '"' + topic + '"', "(" + topic + ")",
                          topic + ", please.", "..." + topic + "？"):
                with self.subTest(value=value):
                    self.assertEqual(C.answer(value), expected)
        for alias, topic in C.ALIASES.items():
            self.assertEqual(C.answer(alias + "! please"), C.answer(topic))
        for value in ("!!!", "nope signs", "unknown please"):
            self.assertIn("signs, protect, or happened", C.answer(value))
        self.assertEqual(C.answer("   "), C.USAGE)
        acts, sent = send_msg("/" + C.COMMANDS[0] + " SIGNS!", private=True)
        self.assertTrue(any(t == C.answer("signs") for _, t in sent), sent)

    def test_error_message(self):
        with mock.patch.object(C, "answer", side_effect=RuntimeError("test")), \
                mock.patch.object(C.GB, "send") as send:
            C._work(mock.Mock(), {}, "signs", True)
        text = send.call_args[0][2]
        self.assertIn("I couldn't show that right now. Please try again.", text)
        self.assertNotIn("check right now", text)

    def test_secret_fallback_when_guard_import_fails(self):
        key = "0x" + "1" * 64
        seed = "abandon " * 11 + "about"
        long_words = " ".join(["qzx"] * 12)
        with mock.patch.dict(sys.modules, {"dm_secret_guard": None}), contextlib.redirect_stderr(io.StringIO()):
            self.assertTrue(C._pasted_secret(key))
            self.assertTrue(C._pasted_secret(seed))
            # Fix check v3 M1: a plain 12-word count is no longer treated as a seed; only BIP39-like phrases are.
            self.assertFalse(C._pasted_secret(long_words))
            for topic in ("signs", "SIGNS!", "signs please", "protect", "happened"):
                self.assertFalse(C._pasted_secret(topic), topic)
            with mock.patch.object(C.GB, "delete") as delete, mock.patch.object(C.GB, "send") as send, \
                    mock.patch.object(C, "answer") as answer:
                C.run(mock.Mock(), {"from": {"id": 123456}}, "signs " + key, True)
                delete.assert_called_once()
                answer.assert_not_called()
                self.assertIn("STOP", send.call_args[0][2])
                self.assertNotIn(key, send.call_args[0][2])
            with mock.patch.dict(sys.modules, {"samedev": None, "samedev.secret_guard": None}):
                # Fix check v3 M1: a plain 12-word count is no longer treated as a seed; only BIP39-like phrases are.
                self.assertFalse(C._pasted_secret(long_words))
                self.assertFalse(C._pasted_secret("signs"))
        acts, sent = send_msg("/" + C.COMMANDS[0] + " signs " + seed.strip(), private=True)
        self.assertTrue(any("STOP" in t for _, t in sent), sent)
        self.assertFalse(any("abandon" in t for _, t in sent), sent)

    def test_log_redaction_only_for_own_command(self):
        cmd = "/" + C.COMMANDS[0]
        seed = "abandon " * 11 + "about"
        self.assertIsNone(C.redact_for_log("hello world"))
        self.assertIsNone(C.redact_for_log(seed))
        self.assertIsNone(C.redact_for_log(cmd))
        self.assertIsNone(C.redact_for_log(cmd + "," + seed))
        self.assertEqual(C.redact_for_log(cmd + " signs"), cmd + " [input not logged]")

    def test_updated_guidance(self):
        for topic in ("signs", "protect", "happened"):
            text = C.answer(topic)
            self.assertTrue(text.startswith(C.ICON + " "))
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)
        self.assertIn("Send a small test amount first when you can, and confirm it arrived at the right address before sending the rest.", C.answer("protect"))
        happened = C.answer("happened")
        self.assertIn("Crypto sends usually cannot be reversed.", happened)
        self.assertIn("If you sent it from an exchange, contact that exchange's support only through its official app or site.", happened)

if __name__ == "__main__":
    unittest.main(verbosity=2)
