#!/usr/bin/env python3
"""Stablecoin Freeze Check tests. Offline (contract reads are faked); bot paths redirected to temp files."""
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("BAG_WATCH_DB", os.path.join(tempfile.mkdtemp(prefix="bwtest_"), "bw.sqlite"))
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
import freeze_check_tg as F  # noqa: E402
import dm_waiting  # noqa: E402

# P8-L6: a moderation case can write points; keep that out of the live points.json.
import features as _features_for_points  # noqa: E402
if not hasattr(_features_for_points, "POINTS_PATH"):
    raise SystemExit("test setup: features.POINTS_PATH is missing, refusing to run against live files")
_features_for_points.POINTS_PATH = os.path.join(tempfile.mkdtemp(prefix="points_test_"), "points.json")


F.SYNC = True
CFG = dict(F.DEFAULTS, mode="public")
F.cfg = lambda: dict(CFG)
A = "0xd8da6bf26964af9d7eed9e03e53415d37aa96045"
SEED = " ".join(["abandon"] * 11 + ["about"])
HEXKEY = "0x" + "ab" * 32


class FakeBot:
    DRY_RUN = True

    def __init__(self):
        self.sent, self.acts, self.logs = [], [], []

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append(text)
        return {"ok": True}

    def act(self, method, why, **kw):
        self.acts.append(method)
        return {"ok": True}

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def is_privileged(self, msg):
        return False

    def msg_thread(self, msg):
        return None


def dm(uid, text):
    return {"message_id": 5, "from": {"id": uid}, "chat": {"id": uid, "type": "private"}, "text": text}


class T(unittest.TestCase):
    def setUp(self):
        CFG["mode"] = "public"
        F.COOL.clear()
        F.CALL_FN = lambda chk, a: False

    def tearDown(self):
        F.CALL_FN = None

    def run_(self, text, uid=77):
        b = FakeBot()
        F.run(b, dm(uid, text), text, True)
        return b

    def test_not_frozen(self):
        t = self.run_(A).sent[-1]
        self.assertEqual(t.count("not frozen right now"), 3)
        self.assertIn("does not prove", t)

    def test_frozen(self):
        F.CALL_FN = lambda chk, a: chk[0] == "USDT on Ethereum"
        t = self.run_(A).sent[-1]
        self.assertIn("USDT on Ethereum: FROZEN", t)
        self.assertIn("Do NOT send", t)

    def test_failed_read_is_unknown(self):
        def boom(chk, a):
            if chk[0] == "USDC on Base":
                raise RuntimeError("down")
            return False
        F.CALL_FN = boom
        t = self.run_(A).sent[-1]
        self.assertIn("USDC on Base: unknown", t)
        self.assertIn("not an all-clear", t)

    def test_explorer_link(self):
        self.assertEqual(F.classify("https://etherscan.io/address/" + A)[0], "address")
        self.assertEqual(F.classify("https://basescan.org/address/" + A)[1], A)

    def test_solana_and_invalid(self):
        self.assertIn("Solana", self.run_("7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU").sent[-1])
        self.assertIn("doesn't look like", self.run_("hello").sent[-1])

    def test_secret_refused_and_deleted(self):
        for s in (SEED, HEXKEY):
            b = self.run_(s)
            self.assertIn("STOP", b.sent[-1])
            self.assertIn("freeze_check_secret_paste", repr(b.logs))
            self.assertNotIn(s, " ".join(b.sent))
            self.assertNotIn(s, repr(b.logs))

    def test_off(self):
        CFG["mode"] = "off"
        b = self.run_(A)
        self.assertEqual(b.sent, [])

    def test_bad_call_result_raises(self):
        F.CALL_FN = None
        with mock.patch.object(F, "_rpc", side_effect=lambda url, m, p: "0x1" if m == "eth_chainId" else "0x"):
            with self.assertRaises(Exception):
                F.check_one(F.CHECKS[0], A)


class ThroughBot(unittest.TestCase):
    def setUp(self):
        import bot
        self.bot = bot
        self.saved = {}
        td = tempfile.mkdtemp(prefix="freeze_bot_")
        for name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH"):
            if hasattr(bot, name):
                self.saved[name] = getattr(bot, name)
                setattr(bot, name, os.path.join(td, os.path.basename(getattr(bot, name))))

    def tearDown(self):
        for n, v in self.saved.items():
            setattr(self.bot, n, v)
        F.CALL_FN = None

    def test_bad_dm_paste_keeps_prompt(self):
        bot = self.bot
        sent = []
        uid = 818181
        with mock.patch.object(F, "mode", return_value="public"), mock.patch.object(F, "SYNC", True), \
                mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append(t_) or {"ok": True}), \
                mock.patch.object(bot, "act", return_value={"ok": True}):
            dm_waiting.set_waiting(uid, "freeze", 600)
            bot.process({}, {"update_id": 81, "message": dm(uid, "hello there")})
            self.assertEqual(dm_waiting.current(uid), "freeze")
        dm_waiting.clear(uid)

    def test_group_command_and_menu(self):
        bot = self.bot
        sent, acts = [], []
        m = {"message_id": 9, "from": {"id": 828282, "first_name": "g"}, "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
             "text": "/freeze " + A, "date": int(__import__("time").time()),
             "entities": [{"type": "bot_command", "offset": 0, "length": 7}]}
        with mock.patch.object(F, "mode", return_value="public"), mock.patch.object(F, "SYNC", True), \
                mock.patch.object(F, "CALL_FN", lambda chk, a: False), \
                mock.patch.object(bot, "is_privileged", return_value=False), \
                mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append(t_) or {"ok": True}), \
                mock.patch.object(bot, "act", side_effect=lambda meth, why, **kw: acts.append(meth) or {"ok": True}), \
                mock.patch.object(bot, "api", side_effect=lambda meth, *a, **kw: acts.append(meth) or {"ok": True, "result": {}}):
            F.COOL.clear()
            bot.process({}, {"update_id": 82, "message": m})
        self.assertTrue(any("Stablecoin Freeze Check" in s for s in sent), sent)
        self.assertEqual([a for a in acts if a in ("deleteMessage", "banChatMember", "restrictChatMember")], [])
        import free_tools_menu
        keys = [free_tools_menu._button_key(b) for _, _, btns in free_tools_menu.grouped() for b in btns]
        self.assertIn("freeze", keys)
        safety = [btns for cid, _, btns in free_tools_menu.grouped() if cid == "safety"][0]
        self.assertIn("freeze", [free_tools_menu._button_key(b) for b in safety])
        scam = dict(m, text="/freeze https://claim-free-airdrop.example/connect")
        self.assertIsNotNone(bot.classify(scam)[0])



class ReviewLows(unittest.TestCase):
    def test_tx_link_is_not_called_a_secret(self):
        import freeze_check_tg as F
        kind, _ = F.classify("https://etherscan.io/tx/0x" + "a" * 64)
        self.assertEqual(kind, "tx")
        kind, _ = F.classify("0x" + "a" * 64)
        self.assertEqual(kind, "secret")

    def test_frozen_plus_unknown_mentions_failed_checks(self):
        import freeze_check_tg as F
        t = F.report("0x" + "1" * 40, [("USDT on Ethereum", True), ("USDC on Ethereum", None), ("USDC on Base", False)])
        self.assertIn("Some other checks failed", t)

    def test_group_fragment_link_allowed(self):
        import guided_tools
        self.assertTrue(guided_tools.evm_input_ok(" https://etherscan.io/address/0x" + "1" * 40 + "#code"))
        self.assertFalse(guided_tools.evm_input_ok(" https://etherscan.io.evil.com/address/0x" + "1" * 40 + "#code"))


class Pass6DM(unittest.TestCase):
    """P5-L1: DM transaction links reach Freeze Check through bot.process(); bare 64-hex stays blocked."""
    TX = "https://etherscan.io/tx/0x" + "a" * 64

    def go(self, uid, text, setup=None):
        import bot
        import freeze_check_tg as F
        td = tempfile.mkdtemp(prefix="freeze_dm_")
        saved = {n: getattr(bot, n) for n in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH")}
        for n, v in saved.items():
            setattr(bot, n, os.path.join(td, os.path.basename(v)))
        sent = []
        try:
            with mock.patch.object(F, "mode", return_value="public"), mock.patch.object(F, "SYNC", True), \
                    mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append(t_) or {"ok": True}), \
                    mock.patch.object(bot, "act", return_value={"ok": True}), \
                    mock.patch.object(bot, "api", return_value={"ok": True, "result": {}}):
                if setup:
                    setup()
                bot.process({}, {"update_id": uid, "message": dm(uid, text)})
        finally:
            for n, v in saved.items():
                setattr(bot, n, v)
            import shutil
            shutil.rmtree(td, True)
        return sent

    def test_dm_tx_links_get_friendly_reply(self):
        import dm_waiting
        for i, text in enumerate(("/freeze " + self.TX, "/freezecheck " + self.TX)):
            sent = self.go(820001 + i, text)
            self.assertTrue(sent and "transaction link" in sent[-1], sent)
        sent = self.go(820010, self.TX, lambda: dm_waiting.set_waiting(820010, "freeze", 600))
        self.assertTrue(sent and "transaction link" in sent[-1], sent)
        self.assertEqual(dm_waiting.current(820010), "freeze")

    def test_bare_hex_and_unrelated_tx_link_still_blocked(self):
        import dm_waiting
        for i, text in enumerate(("/freeze 0x" + "a" * 64, "0x" + "a" * 64, self.TX)):
            sent = self.go(820020 + i, text)
            self.assertTrue(sent and "STOP" in sent[-1], (text, sent))
        sent = self.go(820030, self.TX, lambda: dm_waiting.set_waiting(820030, "walletage", 600))
        self.assertTrue(sent and "STOP" in sent[-1], sent)
        dm_waiting.clear(820030)



class Pass6BaseMock(unittest.TestCase):
    """P5-L5: frozen case on Base USDC, mocked (no live frozen Base address found)."""
    def test_base_frozen_mocked(self):
        import freeze_check_tg as F
        base = [c for c in F.CHECKS if c[0] == "USDC on Base"][0]
        self.assertEqual(base[1], "Base")
        results = [(c[0], c[0] == "USDC on Base") for c in F.CHECKS]
        text = F.report("0x" + "2" * 40, results)
        self.assertIn("USDC on Base: FROZEN", text)
        self.assertIn("Do NOT send", text)
        b = FakeBot()
        old = F.CALL_FN
        F.CALL_FN = lambda chk, a: chk[0] == "USDC on Base"
        CFG["mode"] = "public"
        F.COOL.clear()
        try:
            F.run(b, dm(840001, "0x" + "2" * 40), "0x" + "2" * 40, True)
        finally:
            F.CALL_FN = old
        self.assertTrue(b.sent and "USDC on Base: FROZEN" in b.sent[-1], b.sent)


if __name__ == "__main__":
    unittest.main(verbosity=2)
