#!/usr/bin/env python3
"""Menu + router wiring for the $CCAT Holder & Big-Buy Tracker: admin-only button, Holders category, command routing."""
import os
import sys
import unittest

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if "/workspace/telegram" not in sys.path:
    sys.path.insert(1, "/workspace/telegram")
import free_tools_menu as FTM  # noqa: E402
import guided_tools  # noqa: E402
import holder_tracker_tg as H  # noqa: E402


def keys_in(cats):
    return {cid: [b.get("callback_data") for b in btns] for cid, _l, btns in cats}


class TestMenu(unittest.TestCase):
    def setUp(self):
        H.CFG_PATH = os.path.join(HERE, "config.json")
        self.assertEqual(H.mode(), "admins")

    def view(self, private, admin):
        FTM.VIEWER.info = {"private": private, "admin": admin}
        try:
            return keys_in(FTM.grouped())
        finally:
            FTM.VIEWER.info = None

    def test_admin_private_sees_button_in_holders(self):
        k = self.view(True, True)
        self.assertIn("holdertrack:open", k.get("holders", []))
        self.assertNotIn("holdertrack:open", k.get("more", []))

    def test_shown_for_members_and_in_group(self):
        # KEP-607b: the button is shown to everyone; tapping it gives non-holders the unlock prompt.
        for private, admin in ((True, False), (False, True), (False, False), (True, True)):
            k = self.view(private, admin)
            self.assertIn("holdertrack:open", k.get("holders", []), (private, admin))

    def test_hidden_when_off(self):
        import json
        c = json.load(open(H.CFG_PATH))
        c["holder_tracker"]["mode"] = "off"
        import tempfile
        fd, path = tempfile.mkstemp(suffix=".json")
        with open(path, "w") as f:
            json.dump(c, f)
        old = H.CFG_PATH
        H.CFG_PATH = path
        try:
            for private, admin in ((True, False), (False, False), (True, True)):
                k = self.view(private, admin)
                self.assertFalse(any("holdertrack:open" in v for v in k.values()), (private, admin))
        finally:
            H.CFG_PATH = old
            os.unlink(path)

    def test_router_knows_commands(self):
        self.assertIn("holder_tracker_tg", guided_tools.TOOL_MODULES)
        self.assertEqual(guided_tools.KNOWN_COMMANDS["holder_tracker_tg"], ("holders", "bigbuys", "holdertracker"))
        self.assertTrue(guided_tools.handles("holders"))
        self.assertTrue(guided_tools.handles("bigbuys"))
        self.assertTrue(guided_tools.owns_callback("htrack:home"))
        self.assertTrue(guided_tools.owns_callback("holdertrack:open"))
        self.assertFalse(any(r == [H.MENU_BUTTON] for r in guided_tools.menu_rows()))   # never on the public list


class FakeBot:
    DRY_RUN = False
    CHAT_ID = -100123

    def __init__(self):
        self.sent, self.acts, self.logs = [], [], []

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append(text)
        return {"ok": True}

    def act(self, method, why, **p):
        self.acts.append(method)
        return {"ok": True}

    def log(self, action, **kw):
        self.logs.append(action)

    def is_privileged(self, msg):
        return False

    def msg_thread(self, msg):
        return None


class TestM1GroupSecret(unittest.TestCase):
    def test_non_admin_group_secret_after_holders_is_deleted(self):
        H.CFG_PATH = os.path.join(HERE, "config.json")
        B = FakeBot()
        words = "abandon ability able about above absent absorb abstract absurd abuse access accident"
        msg = {"from": {"id": 77}, "chat": {"id": -100123, "type": "supergroup"}, "message_id": 3,
               "text": "/holders " + words}
        self.assertTrue(guided_tools.on_command(B, {}, msg, "holders", words))
        self.assertIn("deleteMessage", B.acts)
        self.assertIn("STOP", B.sent[-1])
        self.assertFalse(guided_tools.on_command(B, {}, dict(msg, text="/holders"), "holders", ""))   # plain: unknown


if __name__ == "__main__":
    unittest.main(verbosity=1)
