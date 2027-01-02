#!/usr/bin/env python3
"""KEP-607b: the Holder Tracker button in /tools is shown to everyone; verified holders and admins get the board,
unverified users get the unlock prompt. Offline."""
import os
import sys
import unittest

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_holder_tracker_tg as T  # noqa: E402
import test_kep607_holder_access as K  # noqa: E402
import holder_tracker_tg as H  # noqa: E402
import guided_tools  # noqa: E402
import free_tools_menu as FTM  # noqa: E402

HOLDER_UID = K.HOLDER_UID
OTHER_UID = 55
ADMIN_UID = 1
LINK = "https://t.me/%s?start=holdertrack" % guided_tools.BOT_USERNAME


def cb(uid, chat_type):
    chat = {"id": uid, "type": "private"} if chat_type == "private" else {"id": -100123, "type": "supergroup"}
    return {"id": "q1", "data": "holdertrack:open", "from": {"id": uid},
            "message": {"message_id": 9, "chat": chat}}


class TestButton(K.TestHolderAccess):
    def keys(self, private, admin):
        FTM.VIEWER.info = {"private": private, "admin": admin}
        try:
            return [b.get("callback_data") for _c, _l, btns in FTM.grouped() for b in btns]
        finally:
            FTM.VIEWER.info = None

    def urls(self, B):
        return [b.get("url") for s in B.sent for row in ((s.get("markup") or {}).get("inline_keyboard") or [])
                for b in row if b.get("url")]

    def test_button_visible_to_everyone(self):
        for private, admin in ((True, True), (True, False), (False, True), (False, False)):
            self.assertIn("holdertrack:open", self.keys(private, admin), (private, admin))

    def test_unverified_tap_in_dm_gets_unlock_prompt(self):
        B = T.FakeBot()
        self.assertTrue(guided_tools.on_menu_callback(B, cb(OTHER_UID, "private")))
        self.assertEqual(len(B.sent), 1)
        t = B.sent[0]["text"]
        self.assertIn("/holders <your public wallet>", t)
        self.assertIn("private chat", t)
        self.assertIn("1,000,000 $CCAT", t)
        self.assertIn("public wallet address only", t)
        self.assertIn("Never send a seed phrase or private key", t)
        self.assertNotIn("Top 20", t)
        self.assertIn(LINK, self.urls(B))
        self.assertEqual(B.sent[0]["chat_id"], OTHER_UID)

    def test_unverified_tap_in_group_gets_unlock_prompt(self):
        B = T.FakeBot()
        self.assertTrue(guided_tools.on_menu_callback(B, cb(OTHER_UID, "supergroup")))
        self.assertEqual(len(B.sent), 1)
        self.assertIn("/holders <your public wallet>", B.sent[0]["text"])
        self.assertEqual(B.sent[0]["chat_id"], -100123)
        self.assertIn(LINK, self.urls(B))
        self.assertEqual(self.board(B), [])

    def test_verified_holder_tap_in_dm_opens_readonly_board(self):
        B = T.FakeBot()
        self.verify(B)
        B.sent.clear()
        self.assertTrue(guided_tools.on_menu_callback(B, cb(HOLDER_UID, "private")))
        b = self.board(B)
        self.assertEqual(len(b), 1)
        data = [x.get("callback_data") for row in b[0]["markup"]["inline_keyboard"] for x in row]
        self.assertFalse(any(d in ("htrack:thr", "htrack:dig", "htrack:grp") for d in data), data)

    def test_verified_holder_tap_in_group_never_posts_board(self):
        B = T.FakeBot()
        self.verify(B)
        B.sent.clear()
        self.assertTrue(guided_tools.on_menu_callback(B, cb(HOLDER_UID, "supergroup")))
        self.assertEqual(self.board(B), [])
        self.assertTrue(any(a[0] == "answerCallbackQuery" for a in B.acts))

    def test_admin_tap_in_dm_opens_admin_board(self):
        B = T.FakeBot()
        self.assertTrue(guided_tools.on_menu_callback(B, cb(ADMIN_UID, "private")))
        b = self.board(B)
        self.assertEqual(len(b), 1)
        data = [x.get("callback_data") for row in b[0]["markup"]["inline_keyboard"] for x in row]
        self.assertIn("htrack:grp", data)

    def test_deep_link_start_for_unverified_and_holder(self):
        B = T.FakeBot()
        self.assertTrue(guided_tools.handle_private(B, self.priv(OTHER_UID, "/start holdertrack")))
        self.assertIn("/holders <your public wallet>", B.sent[-1]["text"])
        self.assertEqual(self.board(B), [])
        self.verify(B)
        B.sent.clear()
        self.assertTrue(guided_tools.handle_private(B, self.priv(HOLDER_UID, "/start holdertrack")))
        self.assertEqual(len(self.board(B)), 1)

    def test_other_tools_menu_tap_unchanged(self):
        B = T.FakeBot()
        guided_tools.on_menu_callback(B, dict(cb(OTHER_UID, "private"), data="radar:open"))
        self.assertFalse(any("/holders <your public wallet>" in s["text"] for s in B.sent))

    def test_mode_off_button_hidden_and_tap_off(self):
        self.conf["holder_tracker"]["mode"] = "off"
        self.write_cfg()
        self.assertNotIn("holdertrack:open", self.keys(True, False))
        B = T.FakeBot()
        guided_tools.on_menu_callback(B, cb(OTHER_UID, "private"))
        self.assertFalse(any("/holders <your public wallet>" in s["text"] for s in B.sent))

    def test_minimum_and_group_alerts_unchanged(self):
        self.assertEqual(H._min_ccat(), 1000000.0)
        self.assertFalse(H.load_state().get("group_alerts"))
        self.assertEqual(H.mode(), "admins")


if __name__ == "__main__":
    unittest.main(verbosity=2)
