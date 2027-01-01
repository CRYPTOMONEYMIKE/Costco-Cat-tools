#!/usr/bin/env python3
"""Kepler #2 batch 2 and batch 3 review fixes. Offline, dry-run, temp state."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import sys
import time
import unittest
from unittest import mock

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
import requests
def _blocked(*a, **k):
    raise RuntimeError("network blocked in test")
requests.sessions.Session.request = _blocked
import urllib.request
urllib.request.urlopen = _blocked
import bot
import atexit, shutil
_TEST_DIR = tempfile.mkdtemp(prefix="reviewfix_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")

import guided_tools
import deposit_check_tg
import average_buy_tg
import profit_loss_tg
import buy_amount_tg
import slippage_check_tg
import lost_deposit_tg
import approval_help_tg
import remote_access_tg

SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
_uid = [997000]


def send_msg(text, private=False, privileged=False):
    _uid[0] += 1
    uid = _uid[0]
    acts, sent, logs = [], [], []
    m = {"message_id": uid, "from": {"id": uid, "first_name": "t"},
         "chat": {"id": uid if private else bot.CHAT_ID, "type": "private" if private else "supergroup"},
         "text": text, "date": int(time.time())}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    real_log = bot.log
    def _log(action, **kw):
        logs.append((action, kw))
        return real_log(action, **kw)
    with mock.patch.object(bot, "is_privileged", return_value=privileged), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why)) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api")) or {"ok": True, "result": {}}), \
            mock.patch.object(bot, "log", side_effect=_log):
        bot.process({}, {"update_id": uid, "message": m})
    return acts, sent, logs


class ReviewFixes(unittest.TestCase):
    def test_redaction_only_own_command(self):
        for text in ("hello everyone", "/help", "/averagebuy 1 2 3 4"):
            self.assertIsNone(guided_tools.redact_for_log(text), text)
        self.assertEqual(guided_tools.redact_for_log("/depositcheck cosmos1abc"), "/depositcheck [input not logged]")
        self.assertEqual(guided_tools.redact_for_log("/depositcheck@CostcoCatBot addr"), "/depositcheck [input not logged]")
        self.assertIsNone(deposit_check_tg.redact_for_log("/depositcheck"))
        self.assertEqual(lost_deposit_tg.redact_for_log("/lostdeposit network"), "/lostdeposit [input not logged]")
        self.assertIsNone(lost_deposit_tg.redact_for_log("hello everyone"))

    def test_commas(self):
        self.assertIn("$0.5", average_buy_tg.answer("100 0,5 50 0.001"))
        self.assertIn("1,234 coins", average_buy_tg.answer("1,234 2 10 3"))
        self.assertIn("Buy price: $0.5", profit_loss_tg.answer("1 0,5 2"))
        self.assertIn("Dollars: $1.5", buy_amount_tg.answer("1,5 2"))
        self.assertIn("Slippage: 1.5%", slippage_check_tg.answer("100 1,5"))
        bad = average_buy_tg.answer("1,23,456 2 10 3")
        self.assertIn("couldn't read that number", bad)
        self.assertNotIn("Average buy price:", bad)

    def test_dollar_only_on_prices(self):
        self.assertIn("Use $ only on prices", average_buy_tg.answer("$100 0.002 50 0.001"))
        self.assertIn("Use $ only on prices", profit_loss_tg.answer("$150 0.002 0.0015"))
        self.assertIn("coins at $0.002", average_buy_tg.answer("100 $0.002 50 0.001"))

    def test_tiny_values_and_fees(self):
        t = average_buy_tg.answer("1 0.000000000001 1 0.000000000001")
        self.assertIn("1e-12", t)
        self.assertIn("This does not include fees.", t)
        self.assertIn("1e-12", buy_amount_tg.answer("1 1000000000000"))
        self.assertIn("amount and price for each buy", open(os.path.join(HERE, "average_buy_tg.py"), encoding="utf-8").read())

    def test_deposit_checksums(self):
        self.assertIn("Bitcoin", deposit_check_tg.answer("1BoatSLRHtKNngkdXEeobR76b53LETtpyT"))
        self.assertIn("could not tell", deposit_check_tg.answer("1BoatSLRHtKNngkdXEeobR76b53LETtpyU"))
        self.assertIn("Bitcoin", deposit_check_tg.answer("BC1QAR0SRRR7XFKVY5L643LYDNW9RE59GTZZWF5MDQ"))
        self.assertIn("could not tell", deposit_check_tg.answer("cosmos1" + "!" * 40))
        self.assertIn("Cosmos", deposit_check_tg.answer("cosmos1qypqxpq9qcrsszg2pvxq6rs0zqg3yyc5lzv7xu"))
        self.assertIn("Stellar", deposit_check_tg.answer("GAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAWHF"))
        self.assertIn("only a format check", deposit_check_tg.answer("0x" + "ab" * 20))
        self.assertIn("Solana", deposit_check_tg.answer("So11111111111111111111111111111111111111112"))
        self.assertIn("Solana", deposit_check_tg.answer("11111111111111111111111111111111"))  # fix-check M2: System Program is a valid Solana address

    def test_batch3_text_and_icons(self):
        net = lost_deposit_tg.answer("network")
        self.assertIn("same address format", net)
        self.assertIn("does not work between Solana and Ethereum", net)
        self.assertIn("Real exchange support never DMs you first.", net)
        self.assertTrue(approval_help_tg.MENU_BUTTON["text"].startswith("\U0001F511"))
        self.assertEqual(approval_help_tg.ICON, "\U0001F511")
        self.assertIn("On Solana, most drains come from signing a bad transaction", approval_help_tg.answer(""))
        self.assertTrue(remote_access_tg.MENU_BUTTON["text"].startswith("\U0001F5A5"))
        self.assertIn("change your exchange and email passwords", remote_access_tg.answer("installed"))
        self.assertIn("not a percent", slippage_check_tg.answer("100% 1"))
        self.assertIn("That slippage is high", slippage_check_tg.answer("100 20"))
        self.assertNotIn("That slippage is high", slippage_check_tg.answer("100 1"))

    def test_secret_deleted_group_and_private(self):
        cases = [
            ("/depositcheck " + SEED, "deposit"),
            ("/averagebuy " + SEED, "average"),
            ("/profitloss " + SEED, "profit"),
            ("/buyamount " + SEED, "buy"),
            ("/slippagecalc " + SEED, "slip"),
        ]
        for text, _label in cases:
            for priv in (True, False):
                for private in (True, False):
                    acts, sent, logs = send_msg(text, private=private, privileged=priv)
                    deleted = any(a == "deleteMessage" for a, _ in acts) or any(a == "WOULD_deleteMessage" for a, _ in logs)
                    # Fix-check L2: assert all four combinations, including a non-admin in the group.
                    self.assertFalse(any("abandon" in t for _, t in sent), sent)
                    self.assertTrue(deleted, (text, priv, private, acts, logs))
                    if private:
                        self.assertTrue(any("STOP" in t for _, t in sent), (text, priv, private, sent))
                    else:
                        # In the group, Group Scam Guard removes a pasted seed phrase first (admins included since its
                        # Dec 30 fixes) and warns the poster by DM, so the STOP reply may come from the guard instead.
                        guard = any(a == "deleteMessage" and "gsg_seed" in str(w) for a, w in acts)
                        self.assertTrue(guard or any("STOP" in t for _, t in sent), (text, priv, private, acts, sent))

    def test_group_visibility_note(self):
        _acts, sent, _logs = send_msg("/averagebuy 100 0.002 50 0.001", private=False, privileged=True)
        self.assertTrue(any("visible to the group" in t for _, t in sent), sent)
        _acts, sent, _logs = send_msg("/averagebuy 100 0.002 50 0.001", private=True, privileged=True)
        self.assertFalse(any("visible to the group" in t for _, t in sent), sent)

    def test_modes_stay_admins(self):
        for mod in (deposit_check_tg, average_buy_tg, profit_loss_tg, buy_amount_tg, slippage_check_tg, lost_deposit_tg, approval_help_tg, remote_access_tg):
            self.assertIn(mod.mode(), ("admins", "public"), mod.__name__)


if __name__ == "__main__":
    unittest.main(verbosity=2)
