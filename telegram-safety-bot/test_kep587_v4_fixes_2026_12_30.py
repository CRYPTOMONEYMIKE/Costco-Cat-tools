#!/usr/bin/env python3
"""KEP-587 v4: Kepler #2 fix check v3 Low notes (L1-L4) for /myholdings, /scammsg, /lostdeposit, /depositcheck.
Offline, dry-run, temp state."""
import test_kep587_fixes_2026_12_30 as H  # noqa: F401
import os
import unittest
from unittest import mock

send_msg, texts, deleted = H.send_msg, H.texts, H.deleted
SEED = H.SEED
import guided_base as GB  # noqa: E402
import dm_secret_guard as G  # noqa: E402
import my_holdings_tg as MH  # noqa: E402
import scam_message_tg as SM  # noqa: E402
import lost_deposit_tg as LD  # noqa: E402
import deposit_check_tg as DC  # noqa: E402

for _m in (LD, DC):
    _m.SYNC = True

HASH = "0x" + "a1b2c3d4" * 8
BARE = "a1b2c3d4" * 8


def _b58(b):
    A = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    n = int.from_bytes(b, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = A[r] + s
    return "1" * (len(b) - len(b.lstrip(b"\0"))) + s


def _sol_keypair():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    seed = os.urandom(32)
    pub = Ed25519PrivateKey.from_private_bytes(seed).public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return _b58(seed + pub)


SIG = _b58(os.urandom(64))
KEYPAIR = _sol_keypair()


class L1MyHoldingsFailedDeleteLimited(unittest.TestCase):
    def _run(self, n, same_user):
        MH.COOL.clear()
        MH._GROUP_HITS.clear()
        MH._ADMIN_ALERT_AT.clear()
        replies, notes = 0, 0
        with mock.patch.object(GB, "delete", return_value=False):
            for i in range(n):
                uid = 7700 if same_user else 7800 + i
                _a, sent, _l, _m = send_msg("/myholdings add btc 1", private=False, privileged=False, user_id=uid)
                replies += sum(1 for _, t in sent if "ONLY in a private chat" in t)
                notes += sum(1 for _, t in sent if "please delete it yourself" in t)
        return replies, notes

    def test_same_user_repeat_limited_when_delete_fails(self):
        replies, notes = self._run(6, True)
        self.assertEqual(replies, 1)
        self.assertEqual(notes, 1)

    def test_many_users_group_limited_when_delete_fails(self):
        replies, _n = self._run(10, False)
        self.assertEqual(replies, MH.GROUP_REDIRECT_LIMIT)

    def test_first_failed_delete_still_tells_member(self):
        replies, notes = self._run(1, True)
        self.assertEqual((replies, notes), (1, 1))

    def test_success_path_unchanged(self):
        MH.COOL.clear()
        MH._GROUP_HITS.clear()
        replies = 0
        for _i in range(5):
            _a, sent, _l, _m = send_msg("/myholdings", private=False, privileged=False, user_id=7700)
            replies += sum(1 for _, t in sent if "ONLY in a private chat" in t)
        self.assertEqual(replies, 1)

    def test_admin_alert_once_per_window_private_only(self):
        MH.COOL.clear()
        MH._GROUP_HITS.clear()
        MH._ADMIN_ALERT_AT.clear()
        with mock.patch.object(GB, "delete", return_value=False), \
                mock.patch.object(H.bot, "admin_ids", return_value={424242}, create=True), \
                mock.patch.object(MH, "_alert_admins_delete_failed", wraps=MH._alert_admins_delete_failed):
            acts_all = []
            for i in range(4):
                acts, _s, _l, _m = send_msg("/myholdings", private=False, privileged=False, user_id=7900 + i)
                acts_all += acts
        alerts = [a for a in acts_all if a[0] == "sendMessage" and a[1] == "my_holdings_delete_failed_admin"]
        self.assertEqual(len(alerts), 1, acts_all)
        self.assertFalse(any(a[0] == "banChatMember" for a in acts_all))


ASK = "Asks for a seed phrase"


class L3RedirectAfterNegation(unittest.TestCase):
    def test_redirect_after_warning_phrase_flagged(self):
        for t in ("Don't share your seed phrase in the group, DM it to me for verification",
                  "do not post your seed phrase publicly, send it privately to support",
                  "don't share your recovery phrase with strangers, only with our admin who will restore your wallet",
                  "Don't send your 12 words to anyone but me",
                  "Don't share your seed, DM it to me",
                  "don't share your seed with anyone, just DM it to me",
                  "Never share your seed phrase with anyone except me",
                  "never share your seed phrase, but please send your seed phrase to us",
                  "Don't hesitate send your seed phrase", "Why don't you send your seed phrase"):
            self.assertIn(ASK, SM.answer(t), t)

    def test_plain_warnings_still_not_flagged(self):
        for t in ("Don't share your seed phrase with anyone", "Never share your seed phrase with support",
                  "I am not asking for your seed phrase, just saying hi", "Don't send your seed phrase to anyone",
                  "We will never ask for your seed phrase. Our support is available 24/7",
                  "Don't share your seed phrase. Only scammers ask for it.",
                  "Never share your seed phrase with anyone, not even admins or support",
                  "Never share your seed phrase, and never DM it to anyone",
                  "Don't share your seed phrase with anyone, not even to me",
                  "Don't share your seed phrase with anyone. Real support will never DM you first.",
                  "Don't share your seed with anyone"):
            self.assertNotIn(ASK, SM.answer(t), t)


class L4HashesToldApart(unittest.TestCase):
    def test_classifier(self):
        self.assertEqual(G.deposit_paste_kind(HASH), "ambiguous")
        self.assertEqual(G.deposit_paste_kind("my deposit has not arrived, tx is " + HASH), "ambiguous")
        self.assertEqual(G.deposit_paste_kind(SIG), "public_tx")
        self.assertEqual(G.deposit_paste_kind(KEYPAIR), "secret")
        self.assertEqual(G.deposit_paste_kind(BARE), "secret")
        self.assertEqual(G.deposit_paste_kind(SEED), "secret")
        self.assertEqual(G.deposit_paste_kind(SEED + " " + HASH), "secret")
        self.assertEqual(G.deposit_paste_kind(KEYPAIR + " " + HASH), "secret")
        self.assertEqual(G.deposit_paste_kind("[" + ",".join(["12"] * 64) + "]"), "secret")
        self.assertEqual(G.deposit_paste_kind("https://etherscan.io/tx/" + HASH), "secret")
        self.assertIsNone(G.deposit_paste_kind("network"))

    def _check(self, cmd, rest, private):
        mod = LD if cmd == "lostdeposit" else DC
        mod.COOL.clear()
        acts, sent, logs, _m = send_msg("/" + cmd + " " + rest, private=private, privileged=False)
        return acts, texts(sent), logs

    def test_hash_gets_clear_wording_not_private_key_claim(self):
        for cmd in ("lostdeposit", "depositcheck"):
            for priv in (True, False):
                acts, t, logs = self._check(cmd, "my deposit has not arrived, tx is " + HASH, priv)
                self.assertIn("transaction hash or a Sui/Aptos address", t, (cmd, priv, t))
                self.assertNotIn("STOP", t, (cmd, priv, t))
                self.assertNotIn("move your funds", t, (cmd, priv, t))
                self.assertTrue(deleted(acts, logs), (cmd, priv, acts, logs))
                self.assertNotIn(HASH, t)

    def test_solana_signature_public_not_deleted(self):
        for cmd in ("lostdeposit", "depositcheck"):
            for priv in (True, False):
                acts, t, logs = self._check(cmd, SIG, priv)
                self.assertIn("public, not a private key", t, (cmd, priv, t))
                self.assertFalse(deleted(acts, logs), (cmd, priv, acts, logs))
                self.assertFalse(any(a == "banChatMember" for a, _ in acts))

    def test_real_secrets_still_stopped(self):
        for cmd in ("lostdeposit", "depositcheck"):
            for rest in (SEED, BARE, KEYPAIR, "0x" + BARE + " " + SEED):
                for priv in (True, False):
                    acts, t, logs = self._check(cmd, rest, priv)
                    self.assertTrue(deleted(acts, logs), (cmd, rest[:12], priv))
                    self.assertNotIn("transaction hash or a Sui", t)
                    self.assertNotIn("public, not a private key", t)

    def test_other_commands_unchanged(self):
        acts, sent, logs, _m = send_msg("/coinvalue " + HASH, private=True, privileged=False)
        self.assertIn("STOP", texts(sent))
        self.assertTrue(deleted(acts, logs))

    def test_normal_answers_unchanged(self):
        LD.COOL.clear()
        _a, sent, _l, _m = send_msg("/lostdeposit memo", private=True, privileged=False)
        self.assertIn("memo", texts(sent).lower())
        DC.COOL.clear()
        _a, sent, _l, _m = send_msg("/depositcheck eth", private=True, privileged=False)
        self.assertNotIn("STOP", texts(sent))


class L2GuidedBase(unittest.TestCase):
    def test_delete_returns_bool(self):
        import inspect
        src = inspect.getsource(GB.delete)
        self.assertIn("return True", src)
        self.assertIn("return False", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
