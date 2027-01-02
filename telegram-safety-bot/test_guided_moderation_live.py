#!/usr/bin/env python3
"""Defensive check (no network, nothing posted): group messages starting with the guided tool commands still go
through bot.classify() moderation unless they are exactly one address / validated explorer link."""
import os
import tempfile
# P5-M1: always a fresh temp database made by this test; a caller-supplied BAG_WATCH_DB is never used or deleted
_BW_OWN_DIR = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW_OWN_DIR, "bw.sqlite")   # never the live DB
import sys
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
import bot  # noqa: E402

# Dec 29 2026: keep dry-run test traffic out of the live recent.jsonl / mod_state.json / actions.log
_TEST_DIR = tempfile.mkdtemp(prefix="guided_mod_live_")
import atexit  # noqa: E402
import shutil  # noqa: E402
_BW_DIR = _BW_OWN_DIR   # P5-M1: only the folder this test created
atexit.register(shutil.rmtree, _TEST_DIR, True)   # P4-N8
atexit.register(shutil.rmtree, _BW_DIR, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH"):   # P4-N8: lock too
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))

# P7-L2: a moderation case can award/write points; keep that out of the live points.json.
import features  # noqa: E402
if not hasattr(features, "POINTS_PATH"):
    raise SystemExit("test setup: features.POINTS_PATH is missing, refusing to run against live files")
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")

WALLET = "HyK6iUXzRqyFmDn9pX2FAiAgHmEDndSjrnVd3jDD98ad"
SCAMS = ["https://claim-free-airdrop.example/connect", "join https://t.me/+AbCdEfGhIjK",
         "send 1 SOL to get 2 back, wallet support here to help https://dapp-fix.example"]


def msg(text, **kw):
    m = {"message_id": 1, "from": {"id": 424242, "first_name": "t"}, "chat": {"id": bot.CHAT_ID, "type": "supergroup"},
         "text": text, "entities": [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]}
    m.update(kw)
    return m


class T(unittest.TestCase):
    def test_filter_is_called_and_scams_moderated(self):
        self.assertIsNotNone(bot.guided_tools)
        for scam in SCAMS:
            base = bot.classify(msg(scam))[0]
            self.assertIsNotNone(base, "baseline must be moderated: " + scam)
            for cmd in ("/walletage", "/whofunded", "/apecheck", "/importlist", "/cielo"):
                with mock.patch.object(bot.guided_tools, "moderation_exempt", wraps=bot.guided_tools.moderation_exempt) as spy:
                    cat = bot.classify(msg(cmd + " " + scam))[0]
                self.assertTrue(spy.called, cmd)
                self.assertFalse(any(c.args and bot.guided_tools.moderation_exempt(*c.args) for c in spy.call_args_list))
                self.assertIsNotNone(cat, "%s %s was NOT moderated" % (cmd, scam))

    def test_address_plus_scam_moderated(self):
        for cmd in ("/walletage", "/apecheck"):
            self.assertIsNotNone(bot.classify(msg("%s %s https://claim-free-airdrop.example/x" % (cmd, WALLET)))[0])

    def test_caption_and_hidden_link_moderated(self):
        cap = {"message_id": 1, "from": {"id": 424242}, "chat": {"id": bot.CHAT_ID, "type": "supergroup"}, "photo": [{}],
               "caption": "/walletage https://claim-free-airdrop.example/x"}
        self.assertIsNotNone(bot.classify(cap)[0])
        self.assertFalse(bot.guided_tools.moderation_exempt(bot, msg("/walletage " + WALLET, entities=[
            {"type": "text_link", "offset": 0, "length": 10, "url": "https://claim-free-airdrop.example"}])))

    def test_single_valid_input_exempt(self):
        wa = bot.guided_tools.wallet_age_tg if hasattr(bot.guided_tools, "wallet_age_tg") else sys.modules["wallet_age_tg"]
        with mock.patch.object(wa, "mode", return_value="public"):
            self.assertTrue(bot.guided_tools.moderation_exempt(bot, msg("/walletage https://solscan.io/account/" + WALLET)))
        self.assertFalse(bot.guided_tools.moderation_exempt(bot, msg("/importlist " + WALLET)))

    def test_tool_off_means_no_exemption(self):
        # Dec 29 2026: a tool switched off (e.g. while review fixes are pending) never skips moderation
        wa = sys.modules["wallet_age_tg"]
        with mock.patch.object(wa, "mode", return_value="off"):
            self.assertFalse(bot.guided_tools.moderation_exempt(bot, msg("/walletage " + WALLET)))
            for scam in SCAMS:
                self.assertIsNotNone(bot.classify(msg("/walletage " + scam))[0])


    def test_plain_dm_list_not_logged(self):
        # Cielo review #1: a wallet list (or a missed secret) pasted after a guided prompt never reaches the logs
        import dm_waiting
        il = sys.modules.get("import_list_tg") or __import__("import_list_tg")
        logged, sent = [], []
        body = WALLET + ",Whale secretlabel\nJ8UdKSem6pX2YRr3t8qtp9RhzNyKk8nhqN7H33ck1Hrd,Dev"
        upd = {"update_id": 1, "message": {"message_id": 7, "from": {"id": 5151, "first_name": "m"},
                                           "chat": {"id": 5151, "type": "private"}, "text": body}}
        with mock.patch.object(il, "mode", return_value="public"), \
                mock.patch.object(il, "SYNC", True), \
                mock.patch.object(il, "import_wallets", return_value=([], 0, 0, 0, 4)), \
                mock.patch.object(bot, "log", side_effect=lambda a, **kw: logged.append((a, kw))), \
                mock.patch.object(bot, "send", side_effect=lambda *a, **k: sent.append(a) or {"ok": True}), \
                mock.patch.object(bot, "act", return_value={"ok": True}):
            dm_waiting.set_waiting(5151, "importlist", 600)
            bot.process({}, upd)
            dm_waiting.clear(5151)
            bot.process({}, {"update_id": 2, "message": dict(upd["message"], text="just chatting secretlabel")})
        self.assertTrue(sent)
        self.assertNotIn("secretlabel", repr(logged))
        self.assertNotIn(WALLET, repr(logged))


    def test_apecheck_links_not_banned_full_handler(self):
        # Ape review H1: a NON-admin /apecheck with a DexScreener or Pump.fun link (or a bare CA) goes through the full
        # group update handler without being deleted, muted or banned, and gets the checklist
        ac = sys.modules.get("ape_check_tg") or __import__("ape_check_tg")
        mint = "717ydTUNUsCTjksiLBdFS7G28ibtx2QqdcKSNUsJpump"
        pool = "7cRktf2DMBVGNTutKFfRW8EeVu8TnHWpiN7x9i5wjJWE"
        inputs = [mint, "https://dexscreener.com/solana/" + pool, "https://pump.fun/coin/" + mint]
        acts, sent = [], []
        for i, arg in enumerate(inputs):
            acts.clear()
            sent.clear()
            text = "/apecheck " + arg
            m = {"message_id": 100 + i, "from": {"id": 424242 + i, "first_name": "t"},
                 "chat": {"id": bot.CHAT_ID, "type": "supergroup"}, "text": text, "date": int(__import__("time").time()),
                 "entities": [{"type": "bot_command", "offset": 0, "length": 9}]}
            with mock.patch.object(ac, "mode", return_value="public"), \
                    mock.patch.object(ac, "SYNC", True), \
                    mock.patch.object(ac, "cfg", return_value={"mode": "public", "user_cooldown_seconds": 0}), \
                    mock.patch.object(ac.C, "check", return_value={"mint": mint, "ok": True, "symbol": "T", "rows": [],
                                                                   "problems": {}}), \
                    mock.patch.object(bot, "is_privileged", return_value=False), \
                    mock.patch.object(bot, "act", side_effect=lambda meth, why, **kw: acts.append(meth) or {"ok": True}), \
                    mock.patch.object(bot, "api", side_effect=lambda meth, *a, **kw: acts.append(meth) or {"ok": True, "result": {}}), \
                    mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append(why) or {"ok": True}):
                bot.process({}, {"update_id": 900 + i, "message": m})
            bad = [a for a in acts if a in ("banChatMember", "restrictChatMember", "deleteMessage")]
            self.assertEqual(bad, [], arg)
            self.assertIn("command:/apecheck", sent, arg)
        # and a shill link for another coin WITH extra text is still moderated
        self.assertIsNotNone(bot.classify(msg("/apecheck https://dexscreener.com/solana/%s buy now https://claim-free-airdrop.example" % pool))[0])


class Pass6ExplorerLinks(unittest.TestCase):
    """P5-H1: a NON-admin group member who sends a guided command with an official explorer link is never deleted or
    banned; extra text, lookalike hosts, hidden links and captions are still moderated."""
    TX = "https://etherscan.io/tx/0x" + "a" * 64
    SOLTX = "https://solscan.io/tx/" + WALLET

    def run_group(self, text, uid, **kw):
        import freeze_check_tg as F
        acts, sent = [], []
        m = msg(text, message_id=uid, **{"from": {"id": uid, "first_name": "t"}, "date": int(__import__("time").time())})
        m.update(kw)
        with mock.patch.object(F, "mode", return_value="public"), \
                mock.patch.object(F, "SYNC", True), \
                mock.patch.object(F, "CALL_FN", lambda chk, a: False), \
                mock.patch.object(bot, "is_privileged", return_value=False), \
                mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append(meth) or {"ok": True}), \
                mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append(meth) or {"ok": True, "result": {}}), \
                mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append(t_) or {"ok": True}):
            bot.process({}, {"update_id": uid, "message": m})
        return [a for a in acts if a in ("banChatMember", "restrictChatMember", "deleteMessage")], sent

    def test_freeze_explorer_links_not_banned_for_member(self):
        A = "0x" + "1" * 40
        links = [self.TX, "https://basescan.org/tx/0x" + "b" * 64, "https://www.etherscan.io/tx/0x" + "a" * 64 + "#eventlog",
                 "https://etherscan.io/address/" + A, "https://etherscan.io/token/" + A, "https://basescan.org/token/" + A,
                 "https://etherscan.io/block/12345"]
        for i, link in enumerate(links):
            for cmd in ("/freeze", "/freezecheck"):
                bad, sent = self.run_group(cmd + " " + link, 610000 + i * 2 + len(cmd))
                self.assertEqual(bad, [], cmd + " " + link)
                self.assertTrue(sent, cmd + " " + link)
                if "/tx/" in link:
                    self.assertIn("transaction link", sent[-1])

    def test_freeze_extra_text_and_lookalikes_still_moderated(self):
        for text in ("/freeze " + self.TX + " claim now", "/freeze https://etherscan.io.evil.com/tx/0x" + "a" * 64,
                     "/freeze http://etherscan.io/tx/0x" + "a" * 64, "/freeze " + self.TX + " " + self.TX):
            self.assertIsNotNone(bot.classify(msg(text))[0], text)
        self.assertFalse(bot.guided_tools.moderation_exempt(bot, msg("/freeze " + self.TX, entities=[
            {"type": "text_link", "offset": 0, "length": 7, "url": "https://claim-free-airdrop.example"}])))
        cap = {"message_id": 1, "from": {"id": 424242}, "chat": {"id": bot.CHAT_ID, "type": "supergroup"}, "photo": [{}],
               "caption": "/freeze " + self.TX}
        self.assertFalse(bot.guided_tools.moderation_exempt(bot, cap))

    def test_other_guided_tools_solscan_tx_link_not_banned(self):
        for i, cmd in enumerate(("/walletage", "/whofunded", "/apecheck", "/holderrank", "/myrank")):
            bad, sent = self.run_group(cmd + " " + self.SOLTX, 620000 + i)
            self.assertEqual(bad, [], cmd)
        bad, _ = self.run_group("/walletage " + self.SOLTX + " buy now", 620100)
        self.assertTrue(bad, "extra text after a tx link must still be moderated")


if __name__ == "__main__":
    unittest.main(verbosity=2)
