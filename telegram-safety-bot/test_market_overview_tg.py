#!/usr/bin/env python3
"""Crypto Market Overview (/marketoverview) tests. Offline fixtures, dry-run, temp state, no network."""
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
import requests  # noqa: E402


def _blocked(*a, **k):
    raise RuntimeError("network blocked in test")


requests.sessions.Session.request = _blocked
import urllib.request  # noqa: E402
urllib.request.urlopen = _blocked
import bot  # noqa: E402
import atexit  # noqa: E402
import shutil  # noqa: E402
import json  # noqa: E402
import market_overview_tg as C  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="market_overview_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")


C.SYNC = True
CALLS = []
NOW = time.time()


def data(**kw):
    d = {"market_cap_usd": 1871470302651, "volume_24h_usd": 56464717514, "bitcoin_dominance_percentage": 52.53,
         "cryptocurrencies_number": 11875, "market_cap_change_24h": 1.2, "volume_24h_change_24h": 12.29,
         "last_updated": int(NOW) - 120}
    d.update(kw)
    return d


RESP = {"d": None, "err": None}


def fake_fetch(url):
    CALLS.append(url)
    if RESP["err"] is not None:
        raise RESP["err"]
    return json.dumps(RESP["d"])


class Base(unittest.TestCase):
    def setUp(self):
        C.FETCH_FN = fake_fetch
        C.clear_cache()
        C.COOL.clear()
        CALLS.clear()
        RESP["d"] = data()
        RESP["err"] = None


class Unit(Base):
    def test_overview_lines(self):
        t = C.answer("")
        for s in ("Crypto Market Overview", "Total crypto market value: $1.87 trillion", "Change over the last 24 hours: +1.2%",
                  "Bitcoin dominance: 52.5%", "24h trading volume: $56.46 billion (change +12.3%)", "Coins tracked: 11,875",
                  "Source: CoinPaprika", "This is not advice.", "NFA"):
            self.assertIn(s, t)
        self.assertIn("PT", t)

    def test_extra_text_rejected(self):
        self.assertIn("nothing after it", C.answer("btc"))
        self.assertEqual(CALLS, [])

    def test_bad_numbers_unknown(self):
        for kw in ({"market_cap_usd": None}, {"market_cap_usd": -5}, {"market_cap_usd": "1"}, {"market_cap_usd": True},
                   {"volume_24h_usd": -1}, {"bitcoin_dominance_percentage": 0}, {"bitcoin_dominance_percentage": 101},
                   {"market_cap_change_24h": 500}, {"last_updated": None}):
            C.clear_cache()
            RESP["d"] = data(**kw)
            self.assertEqual(C.answer(""), C.UNKNOWN, kw)

    def test_stale_or_future_unknown(self):
        for upd in (int(NOW) - 7 * 3600, int(NOW) + 2 * 3600):
            C.clear_cache()
            RESP["d"] = data(last_updated=upd)
            self.assertEqual(C.answer(""), C.UNKNOWN, upd)

    def test_missing_change_shown_unknown(self):
        RESP["d"] = data(market_cap_change_24h=None)
        self.assertIn("Change over the last 24 hours: unknown", C.answer(""))

    def test_failure_unknown_and_cached(self):
        RESP["err"] = OSError("down")
        self.assertEqual(C.answer(""), C.UNKNOWN)
        n = len(CALLS)
        self.assertEqual(C.answer(""), C.UNKNOWN)
        self.assertEqual(len(CALLS), n)

    def test_cache_used(self):
        C.answer("")
        C.answer("")
        self.assertEqual(len(CALLS), 1)

    def test_url_checks(self):
        self.assertTrue(C._ok_url(C.URL))
        for bad in ("http://api.coinpaprika.com/v1/global", "https://evil.example/x", "https://api.coinpaprika.com:444/x",
                    "https://u:p@api.coinpaprika.com/x", "https://api.dexscreener.com/x"):
            self.assertFalse(C._ok_url(bad), bad)

    def test_live_mode_admins_and_never_exempt(self):
        self.assertIn(C.mode(), ("admins", "public"))  # admins until review fixes, public after
        self.assertFalse(C.MOD_EXEMPT)
        self.assertFalse(C.mod_input_ok(""))

_uid = [997000]


LAST_LOGS = []


def send_msg(text, private=False, privileged=False):
    _uid[0] += 1
    uid = _uid[0]
    acts, sent, logs = [], [], []
    real_log = bot.log

    def _log(action, **kw):
        logs.append((action, kw))
        return real_log(action, **kw)
    m = {"message_id": uid, "from": {"id": uid, "first_name": "t"},
         "chat": {"id": uid if private else bot.CHAT_ID, "type": "private" if private else "supergroup"},
         "text": text, "date": int(time.time())}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    with mock.patch.object(bot, "is_privileged", return_value=privileged), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why, k)) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api", k)) or {"ok": True, "result": {}}), \
            mock.patch.object(bot, "log", side_effect=_log):
        bot.process({}, {"update_id": uid, "message": m})
    LAST_LOGS[:] = logs
    return acts, sent


def _moderated(acts):
    return sorted(a[0] for a in acts if a[0] in ("deleteMessage", "banChatMember"))


class Integration(Base):
    def test_admin_command_answers(self):
        acts, sent = send_msg("/marketoverview", privileged=True)
        self.assertEqual(_moderated(acts), [])
        self.assertTrue(any("Crypto Market Overview" in t for _, t in sent), sent)

    def test_non_admin_gets_nothing_in_admins_mode(self):
        if C.mode() != "admins":
            self.skipTest("tool is public now")
        acts, sent = send_msg("/marketoverview")
        self.assertFalse(any("Crypto Market Overview" in t for _, t in sent), sent)
        self.assertEqual(CALLS, [])

    def test_command_never_shields_scam_phrases_or_links(self):
        for inp in ("dm me for support", "connect your wallet to claim", "https://claim-free-airdrop.example/connect"):
            alone, _ = send_msg(inp)
            acts, sent = send_msg("/marketoverview " + inp)
            self.assertEqual(_moderated(acts), _moderated(alone), (inp, acts, alone))

    def test_pasted_secret_deleted_not_echoed(self):
        # Fix check v3: loop admin/non-admin and DM/group. Assert deletion and no echo in replies, API actions and
        # logs. DMs get the STOP reply; in the group, Group Scam Guard deletes the paste first (admins too) and
        # warns the poster by private DM.
        seed = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        for priv in (True, False):
            for private in (True, False):
                acts, sent = send_msg("/marketoverview " + seed, private=private, privileged=priv)
                logs = list(LAST_LOGS)
                deleted = any(a[0] == "deleteMessage" for a in acts) or any(a == "WOULD_deleteMessage" for a, _ in logs)
                self.assertTrue(deleted, (priv, private, acts, logs))
                self.assertFalse(any("abandon" in t for _, t in sent), (priv, private, sent))
                self.assertFalse(any("abandon" in repr(a) for a in acts), (priv, private, acts))
                self.assertFalse(any("abandon" in repr(l) for l in logs), (priv, private, logs))
                if private:
                    self.assertTrue(any("STOP" in t for _, t in sent), (priv, private, sent))
                else:
                    guard = any(a[0] == "deleteMessage" and "gsg_seed" in str(a[1]) for a in acts)
                    dm = [a for a in acts if a[0] == "sendMessage" and "gsg_seed_notice" in str(a[1])]
                    self.assertTrue(guard, (priv, private, acts))
                    self.assertTrue(dm and "seed phrase" in str(dm[0][2].get("text", "")), (priv, private, acts))
                    self.assertFalse(any("STOP" in t for _, t in sent), (priv, private, sent))

    def test_menu_button_admins_only(self):
        import free_tools_menu as M
        if C.mode() != "admins":
            self.skipTest("tool is public now")
        self.assertIn(C.mode(), ("admins", "public"))  # admins until review fixes, public after
        for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
            self.assertNotIn("marketoverview:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
        texts = [b.get("text") for _c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                 if b.get("callback_data") == "marketoverview:open"]
        self.assertEqual(texts, ["\U0001F30D Crypto Market Overview"], texts)


if __name__ == "__main__":
    unittest.main(verbosity=2)
