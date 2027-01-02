#!/usr/bin/env python3
"""Wallet Age / guided router review N1: every private message passes the central secret guard first. Offline."""
import os
import tempfile
os.environ.setdefault("BAG_WATCH_DB", os.path.join(tempfile.mkdtemp(prefix="bwtest_"), "bw.sqlite"))
import sys
import unittest
from unittest import mock

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
import requests  # noqa: E402

# P8-L6: a moderation case can write points; keep that out of the live points.json.
import features as _features_for_points  # noqa: E402
if not hasattr(_features_for_points, "POINTS_PATH"):
    raise SystemExit("test setup: features.POINTS_PATH is missing, refusing to run against live files")
_features_for_points.POINTS_PATH = os.path.join(tempfile.mkdtemp(prefix="points_test_"), "points.json")



def _blocked(*a, **k):
    raise RuntimeError("network blocked in test")


requests.sessions.Session.request = _blocked
import bot  # noqa: E402
import dm_waiting  # noqa: E402

# P6-L3: keep dry-run test traffic out of the bot's own actions.log and state files.
import atexit  # noqa: E402
import shutil  # noqa: E402
_TEST_DIR = tempfile.mkdtemp(prefix="dm_secret_guard_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, os.environ["BAG_WATCH_DB"].rsplit(os.sep, 1)[0], True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
for _name in [n for n in dir(dm_waiting) if n.endswith("PATH") and isinstance(getattr(dm_waiting, n), str)]:
    setattr(dm_waiting, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(dm_waiting, _name))))

SEED = " ".join(["abandon"] * 11 + ["about"])
UID = 434343


def pm(text, edited=False, caption=False):
    m = {"message_id": 9, "date": 4102444800, "from": {"id": UID, "first_name": "t"},
         "chat": {"id": UID, "type": "private"}}
    if caption:
        m["caption"] = text
        m["photo"] = [{"file_id": "x"}]
    else:
        m["text"] = text
    return {"edited_message": m} if edited else {"message": m}


class T(unittest.TestCase):
    def run_upd(self, upd, no_bagwatch=False):
        calls = []
        st = bot.load_state() if hasattr(bot, "load_state") else {}
        with mock.patch.object(bot, "act", side_effect=lambda method, why, **kw: calls.append((method, why)) or {"ok": True}), \
                mock.patch.object(bot, "send", side_effect=lambda text, why, **kw: calls.append(("send", text)) or {"ok": True}):
            if no_bagwatch:
                with mock.patch.object(bot, "bag_watch_tg", None):
                    bot.process(st, upd)
            else:
                bot.process(st, upd)
        return calls

    def deleted(self, calls):
        return any(c[0] in ("deleteMessage",) or (c[0] == "WOULD_deleteMessage") for c in calls) or \
            any("delete" in str(c[1]).lower() and c[0] != "send" for c in calls)

    def check(self, upd, no_bagwatch=False):
        calls = self.run_upd(upd, no_bagwatch)
        warned = any(c[0] == "send" and "STOP" in c[1] for c in calls)
        cancelled = any(c[0] == "send" and "Cancelled" in c[1] for c in calls)
        return calls, warned, cancelled

    def test_cancel_plus_seed_with_prompt_open(self):
        dm_waiting.set_waiting(UID, "walletage", 600)
        calls, warned, cancelled = self.check(pm("/cancel " + SEED))
        self.assertTrue(warned, calls)
        self.assertFalse(cancelled, calls)

    def test_plain_seed_without_bagwatch_module(self):
        calls, warned, _ = self.check(pm(SEED), no_bagwatch=True)
        self.assertTrue(warned, calls)

    def test_edited_seed_without_bagwatch_module(self):
        calls, warned, _ = self.check(pm(SEED, edited=True), no_bagwatch=True)
        self.assertTrue(warned, calls)

    def test_caption_seed(self):
        calls, warned, _ = self.check(pm(SEED, caption=True), no_bagwatch=True)
        self.assertTrue(warned, calls)

    def test_normal_dm_not_touched(self):
        calls, warned, _ = self.check(pm("/cancel"))
        self.assertFalse(warned, calls)


if __name__ == "__main__":
    unittest.main(verbosity=2)
