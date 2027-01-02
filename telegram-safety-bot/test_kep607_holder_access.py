#!/usr/bin/env python3
"""KEP-607: verified $CCAT holders can open the Holder & Big-Buy Tracker (read-only). Offline."""
import json
import os
import sys
import unittest

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_holder_tracker_tg as T  # noqa: E402
import holder_tracker_tg as H  # noqa: E402
import guided_tools  # noqa: E402

HOLDER_UID = 7
WALLET = T.W["A"]
CREATOR = T.CREATOR


class TestHolderAccess(T.Base):
    def setUp(self):
        super().setUp()
        H._holder_tries.clear()
        self.bal = {WALLET: 5_000_000.0, CREATOR: 20_000_000.0, T.W["B"]: 10.0}
        self.calls_bal = []

        def bal(w):
            self.calls_bal.append(w)
            return self.bal.get(w, 0.0)
        H.HOLDER_BALANCE_FN = bal
        import bag_watch_tg
        self._bw_cfg = bag_watch_tg.CFG_PATH
        bag_watch_tg.CFG_PATH = H.CFG_PATH
        H.run_snapshot(force=True)

    def tearDown(self):
        import bag_watch_tg
        bag_watch_tg.CFG_PATH = self._bw_cfg
        H.HOLDER_BALANCE_FN = None

    def priv(self, uid, text):
        return {"from": {"id": uid}, "chat": {"id": uid, "type": "private"}, "text": text, "message_id": 5}

    def dm(self, B, uid, text):
        cmd = text.lstrip("/").split()[0].split("@")[0].lower()
        rest = text.split(None, 1)[1] if len(text.split(None, 1)) > 1 else ""
        return guided_tools.handle_private(B, self.priv(uid, text)), cmd, rest

    def verify(self, B, uid=HOLDER_UID, wallet=WALLET):
        # KEP-607c: balance check, then the ownership memo check (/holders check) completes verification.
        r = guided_tools.handle_private(B, self.priv(uid, "/holders " + wallet))
        if H.OWNERSHIP_CHECK and not H.is_verified_holder(uid) and os.path.exists(H.pending_path()):
            with open(H.pending_path()) as f:
                pend = json.load(f)
            if str(uid) in pend:
                H.OWNERSHIP_FIND_FN = lambda w, c, since: True
                H._owner_checks.clear()
                try:
                    guided_tools.handle_private(B, self.priv(uid, "/holders check"))
                finally:
                    H.OWNERSHIP_FIND_FN = None
        return r

    def board(self, B):
        return [s for s in B.sent if "Top 20" in s["text"]]

    def test_unverified_plain_holders_still_unhandled(self):
        B = T.FakeBot()
        self.assertFalse(guided_tools.handle_private(B, self.priv(HOLDER_UID, "/holders")))
        self.assertFalse(H.run(B, self.msg(uid=HOLDER_UID), "", True))
        self.assertEqual(B.sent, [])

    def test_holder_verifies_with_public_wallet_and_sees_readonly_board(self):
        B = T.FakeBot()
        self.assertTrue(self.verify(B))
        self.assertTrue(any("Verified" in s["text"] for s in B.sent))
        boards = self.board(B)
        self.assertEqual(len(boards), 1)
        text, kb = boards[0]["text"], json.dumps(boards[0]["markup"])
        self.assertIn("Holders: 5 wallets", text)
        self.assertIn("verified $CCAT holders", text)
        self.assertNotIn("Admins only", text)
        self.assertIn("htrack:trades", kb)
        self.assertIn("htrack:refresh", kb)
        for bad in ("htrack:thr", "htrack:dig", "htrack:grp", "Group alerts", "DM digest", "Alert level"):
            self.assertNotIn(bad, kb)
        self.assertNotIn(WALLET, json.dumps(B.sent))   # the holder's own wallet is not echoed
        with open(H.holders_path()) as f:
            self.assertEqual(json.load(f)[str(HOLDER_UID)]["wallet"], WALLET)

    def test_verified_holder_plain_holders_and_bigbuys(self):
        B = T.FakeBot()
        self.verify(B)
        B.sent.clear()
        self.assertTrue(guided_tools.handle_private(B, self.priv(HOLDER_UID, "/holders")))
        self.assertEqual(len(self.board(B)), 1)
        self.assertTrue(guided_tools.handle_private(B, self.priv(HOLDER_UID, "/bigbuys")))
        self.assertIn("big trades", B.sent[-1]["text"])
        self.assertNotIn("htrack:grp", json.dumps(B.sent[-1]["markup"]))

    def test_wallet_below_minimum_or_unknown_is_refused(self):
        B = T.FakeBot()
        self.assertTrue(self.verify(B, wallet=T.W["B"]))
        self.assertIn("holder perk", B.sent[-1]["text"])
        self.assertEqual(self.board(B), [])
        self.assertFalse(H.is_verified_holder(HOLDER_UID))
        H._holder_tries.clear()
        self.bal[T.W["C"]] = None
        self.verify(B, wallet=T.W["C"])
        self.assertIn("couldn't check", B.sent[-1]["text"])
        self.assertFalse(H.is_verified_holder(HOLDER_UID))

    def test_creator_wallet_and_pools_never_verify(self):
        B = T.FakeBot()
        self.verify(B, wallet=CREATOR)
        self.assertIn("creator wallet", B.sent[-1]["text"])
        self.assertFalse(H.is_verified_holder(HOLDER_UID))
        self.assertNotIn(CREATOR, self.calls_bal)
        H._holder_tries.clear()
        self.verify(B, wallet=T.VAULT)
        self.assertFalse(H.is_verified_holder(HOLDER_UID))
        self.assertEqual(self.board(B), [])

    def test_non_wallet_text_gets_help_not_board(self):
        B = T.FakeBot()
        self.assertTrue(guided_tools.handle_private(B, self.priv(HOLDER_UID, "/holders hello")))
        self.assertIn("PUBLIC Solana wallet", B.sent[-1]["text"])
        self.assertEqual(self.board(B), [])

    def test_holder_cannot_change_admin_settings_or_group_alerts(self):
        B = T.FakeBot()
        self.verify(B)
        before = H.threshold()
        guided_tools.handle_private(B, self.priv(HOLDER_UID, "/holders threshold 5000"))
        self.assertEqual(H.threshold(), before)
        self.assertIn("Only admins", B.sent[-1]["text"])
        for data in ("htrack:grp", "htrack:grp:on", "htrack:dig", "htrack:thr", "htrack:thr:5000"):
            H.on_callback(B, self.cb(data, uid=HOLDER_UID))
            self.assertIn("Only admins", B.acts[-1][2].get("text", ""))
        st = H.load_state()
        self.assertFalse(st["group_alerts"])
        self.assertFalse(st["digest"].get(str(HOLDER_UID)))
        self.assertEqual(H.threshold(), before)
        H.on_callback(B, self.cb("htrack:trades", uid=HOLDER_UID))
        edit = [a for a in B.acts if a[0] == "editMessageText"][-1]
        self.assertIn("big trades", edit[2]["text"])
        self.assertNotIn("htrack:grp", json.dumps(edit[2]["reply_markup"]))
        self.assertNotIn("Admins only", edit[2]["text"])

    def test_unverified_and_other_users_callbacks_refused(self):
        B = T.FakeBot()
        self.verify(B)
        H.on_callback(B, self.cb("htrack:home", uid=8))
        self.assertIn("verified $CCAT holders", B.acts[-1][2].get("text", ""))
        H.on_callback(B, self.cb("htrack:grp:on", uid=8))
        self.assertFalse(H.load_state()["group_alerts"])
        H.on_callback(B, self.cb("htrack:home", uid=HOLDER_UID, chat="supergroup"))
        self.assertIn("private chat", B.acts[-1][2].get("text", ""))

    def test_admin_keeps_full_controls(self):
        B = T.FakeBot()
        self.assertTrue(H.run(B, self.msg(), "", True))
        kb = json.dumps(B.sent[-1]["markup"])
        for k in ("htrack:thr", "htrack:dig", "htrack:grp"):
            self.assertIn(k, kb)
        self.assertIn("Admins only", B.sent[-1]["text"])
        H.on_callback(B, self.cb("htrack:grp:on"))
        self.assertTrue(H.load_state()["group_alerts"])
        H.on_callback(B, self.cb("htrack:grp:off"))
        self.assertFalse(H.load_state()["group_alerts"])

    def test_group_plain_holders_unknown_for_unverified_and_private_hint_for_verified(self):
        B = T.FakeBot()
        g = {"from": {"id": HOLDER_UID}, "chat": {"id": -100123, "type": "supergroup"}, "text": "/holders",
             "message_id": 3}
        self.assertFalse(guided_tools.on_command(B, {}, g, "holders", ""))
        self.verify(B)
        B.sent.clear()
        self.assertTrue(guided_tools.on_command(B, {}, g, "holders", ""))
        self.assertIn("private chat", B.sent[-1]["text"])
        self.assertEqual(self.board(B), [])

    def test_recheck_removes_holder_who_sold(self):
        B = T.FakeBot()
        self.verify(B)
        self.assertTrue(H.is_verified_holder(HOLDER_UID))
        self.bal[WALLET] = 0.0
        H.CLOCK = lambda: T.NOW + H.HOLDER_RECHECK_SECONDS + 1
        try:
            self.assertFalse(H.is_verified_holder(HOLDER_UID))
        finally:
            H.CLOCK = lambda: T.NOW

    def test_mode_off_blocks_holders(self):
        B = T.FakeBot()
        self.verify(B)
        self.conf["holder_tracker"]["mode"] = "off"
        self.write_cfg()
        self.assertFalse(H.is_verified_holder(HOLDER_UID))
        self.assertFalse(guided_tools.handle_private(B, self.priv(HOLDER_UID, "/holders")))

    def test_rate_limit_on_verify(self):
        B = T.FakeBot()
        self.verify(B, wallet=T.W["B"])
        n = len(self.calls_bal)
        self.verify(B, wallet=T.W["B"])
        self.assertIn("One check at a time", B.sent[-1]["text"])
        self.assertEqual(len(self.calls_bal), n)

    def test_mapping_file_not_shown_to_holders(self):
        B = T.FakeBot()
        self.verify(B)
        self.verify(B, uid=9, wallet=WALLET)
        guided_tools.handle_private(B, self.priv(HOLDER_UID, "/holders"))
        dump = json.dumps(B.sent)
        self.assertNotIn(WALLET, dump)
        self.assertNotIn("verified_holders", dump)


if __name__ == "__main__":
    unittest.main(verbosity=2)
