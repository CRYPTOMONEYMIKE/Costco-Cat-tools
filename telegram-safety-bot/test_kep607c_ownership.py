#!/usr/bin/env python3
"""KEP-607c: wallet ownership check (memo code) for Holder Tracker verification. Offline."""
import json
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

UID = K.HOLDER_UID
WALLET = K.WALLET
MEMO = H.MEMO_PROGRAMS[0]


def tx(signer, memo, wallet=WALLET, ok=True, bt=None):
    return {"blockTime": bt if bt is not None else T.NOW + 5, "meta": {"err": None if ok else {"x": 1}, "logMessages": []},
            "transaction": {"message": {"accountKeys": [{"pubkey": wallet, "signer": signer}],
                                        "instructions": [{"programId": MEMO, "parsed": memo}]}}}


class TestOwnership(K.TestHolderAccess):
    def setUp(self):
        super().setUp()
        H._owner_checks.clear()
        self.found = False
        self.calls = []

        def find(w, c, since):
            self.calls.append((w, c, since))
            if self.found == "raise":
                raise RuntimeError("rpc down")
            return self.found
        H.OWNERSHIP_FIND_FN = find

    def tearDown(self):
        H.OWNERSHIP_FIND_FN = None
        H.CLOCK = lambda: T.NOW
        super().tearDown()

    def start(self, B, uid=UID):
        return guided_tools.handle_private(B, self.priv(uid, "/holders " + WALLET))

    def code(self, uid=UID):
        with open(H.pending_path()) as f:
            return json.load(f)[str(uid)]["code"]

    def tap(self, B, uid=UID, chat_type="private"):
        chat = {"id": uid, "type": "private"} if chat_type == "private" else {"id": -100123, "type": "supergroup"}
        return guided_tools.on_menu_callback(B, {"id": "q", "data": "htrack:owncheck", "from": {"id": uid},
                                                 "message": {"message_id": 3, "chat": chat}})

    def test_wallet_alone_does_not_verify_and_gives_code(self):
        B = T.FakeBot()
        self.assertTrue(self.start(B))
        self.assertFalse(H.is_verified_holder(UID))
        c = self.code()
        self.assertRegex(c, r"^CCAT-[A-Z2-9]{6}$")
        last = B.sent[-1]
        self.assertIn(c, last["text"])
        self.assertIn("/holders check", last["text"])
        self.assertIn("public wallet address only", last["text"])
        self.assertIn("Never send a seed phrase or private key", last["text"])
        self.assertIn("htrack:owncheck", json.dumps(last["markup"]))
        self.assertEqual(self.board(B), [])
        self.assertEqual(self.calls, [])   # no chain lookup until the user says they sent it

    def test_same_wallet_keeps_same_code(self):
        B = T.FakeBot()
        self.start(B)
        c = self.code()
        H._holder_tries.clear()
        self.start(B)
        self.assertEqual(self.code(), c)

    def test_check_command_with_memo_verifies_and_opens_board(self):
        B = T.FakeBot()
        self.start(B)
        c = self.code()
        self.found = True
        B.sent.clear()
        self.assertTrue(guided_tools.handle_private(B, self.priv(UID, "/holders check")))
        self.assertEqual(self.calls[0][0], WALLET)
        self.assertEqual(self.calls[0][1], c)
        self.assertTrue(H.is_verified_holder(UID))
        self.assertEqual(len(self.board(B)), 1)
        self.assertNotIn("htrack:grp", json.dumps(self.board(B)[0]["markup"]))

    def test_i_sent_it_button_verifies(self):
        B = T.FakeBot()
        self.start(B)
        self.found = True
        self.assertTrue(self.tap(B))
        self.assertTrue(H.is_verified_holder(UID))
        self.assertEqual(len(self.board(B)), 1)

    def test_i_sent_it_in_group_refused(self):
        B = T.FakeBot()
        self.start(B)
        self.found = True
        self.tap(B, chat_type="supergroup")
        self.assertFalse(H.is_verified_holder(UID))
        self.assertEqual(self.calls, [])

    def test_memo_not_found_does_not_verify(self):
        B = T.FakeBot()
        self.start(B)
        guided_tools.handle_private(B, self.priv(UID, "/holders check"))
        self.assertFalse(H.is_verified_holder(UID))
        self.assertIn("couldn't find", B.sent[-1]["text"])

    def test_rpc_failure_keeps_code_and_says_busy(self):
        B = T.FakeBot()
        self.start(B)
        c = self.code()
        self.found = "raise"
        guided_tools.handle_private(B, self.priv(UID, "/holders check"))
        self.assertFalse(H.is_verified_holder(UID))
        self.assertIn("busy", B.sent[-1]["text"])
        self.assertEqual(self.code(), c)

    def test_expired_code_refused(self):
        B = T.FakeBot()
        self.start(B)
        self.found = True
        H.CLOCK = lambda: T.NOW + H.OWNER_CODE_TTL + 1
        guided_tools.handle_private(B, self.priv(UID, "/holders check"))
        self.assertFalse(H.is_verified_holder(UID))
        self.assertIn("expired", B.sent[-1]["text"])
        self.assertEqual(self.calls, [])

    def test_check_without_pending(self):
        B = T.FakeBot()
        self.assertTrue(guided_tools.handle_private(B, self.priv(UID, "/holders check")))
        self.assertIn("no pending wallet check", B.sent[-1]["text"])

    def test_below_minimum_never_gets_code(self):
        B = T.FakeBot()
        guided_tools.handle_private(B, self.priv(UID, "/holders " + T.W["B"]))
        self.assertFalse(os.path.exists(H.pending_path()) and str(UID) in json.load(open(H.pending_path())))

    def test_sold_before_check_not_verified(self):
        B = T.FakeBot()
        self.start(B)
        self.found = True
        self.bal[WALLET] = 0.0
        guided_tools.handle_private(B, self.priv(UID, "/holders check"))
        self.assertFalse(H.is_verified_holder(UID))

    def test_other_user_cannot_use_code(self):
        B = T.FakeBot()
        self.start(B)
        self.found = True
        guided_tools.handle_private(B, self.priv(UID + 1, "/holders check"))
        self.assertFalse(H.is_verified_holder(UID + 1))
        self.assertFalse(H.is_verified_holder(UID))

    def test_already_verified_holder_unchanged(self):
        B = T.FakeBot()
        with H._io_lock:
            H._atomic_write(H.holders_path(), {str(UID): {"wallet": WALLET, "checked_at": T.NOW}})
        self.assertTrue(guided_tools.handle_private(B, self.priv(UID, "/holders")))
        self.assertEqual(len(self.board(B)), 1)

    def test_memo_parser_requires_signer_and_code(self):
        code = "CCAT-ABC234"
        saved = H.rpc

        def fake_rpc(table):
            def f(method, params, tries=3):
                if method == "getSignaturesForAddress":
                    return [{"signature": k, "err": None, "blockTime": T.NOW + 5} for k in table]
                return table[params[0]]
            return f
        try:
            H.rpc = fake_rpc({"a": tx(True, "pay " + code)})
            self.assertTrue(H.find_ownership_memo(WALLET, code, T.NOW))
            H.rpc = fake_rpc({"a": tx(False, code)})
            self.assertFalse(H.find_ownership_memo(WALLET, code, T.NOW))
            H.rpc = fake_rpc({"a": tx(True, "CCAT-OTHER1")})
            self.assertFalse(H.find_ownership_memo(WALLET, code, T.NOW))
            H.rpc = fake_rpc({"a": tx(True, code, ok=False)})
            self.assertFalse(H.find_ownership_memo(WALLET, code, T.NOW))
            H.rpc = fake_rpc({"a": tx(True, code, bt=T.NOW - 3600)})
            self.assertFalse(H.find_ownership_memo(WALLET, code, T.NOW))
            H.rpc = fake_rpc({"a": tx(True, code, wallet=T.W["B"])})
            self.assertFalse(H.find_ownership_memo(WALLET, code, T.NOW))
            logtx = tx(True, "x")
            logtx["transaction"]["message"]["instructions"] = []
            logtx["meta"]["logMessages"] = ['Program log: Memo (len 11): "%s"' % code]
            H.rpc = fake_rpc({"a": logtx})
            self.assertTrue(H.find_ownership_memo(WALLET, code, T.NOW))
        finally:
            H.rpc = saved


if __name__ == "__main__":
    unittest.main(verbosity=2)
