#!/usr/bin/env python3
"""Bitcoin Mining Pools (/miningpools) tests. Offline fixtures, dry-run, temp state, no network."""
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
import mining_pools_tg as C  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="mining_pools_")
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


def data(pools=None, total=None, hashrate=9.27e20):
    if pools is None:
        pools = [("Foundry USA", 254), ("AntPool", 207), ("F2Pool", 167), ("SpiderPool", 102),
                 ("ViaBTC", 87), ("MARA Pool", 47), ("Luxor", 45), ("SECPOOL", 40), ("Small Pool", 50)]
    rows = [{"name": n, "blockCount": b, "rank": i + 1} for i, (n, b) in enumerate(pools)]
    d = {"pools": rows, "blockCount": sum(b for _n, b in pools) if total is None else total,
         "lastEstimatedHashrate1w": hashrate}
    return d


RESP = {"d": None, "err": None, "raw": None}


def fake_fetch(url):
    CALLS.append(url)
    if RESP["err"] is not None:
        raise RESP["err"]
    if RESP["raw"] is not None:
        return RESP["raw"]
    return json.dumps(RESP["d"])


class Base(unittest.TestCase):
    def setUp(self):
        C.FETCH_FN = fake_fetch
        C.clear_cache()
        C.COOL.clear()
        CALLS.clear()
        RESP["d"] = data()
        RESP["err"] = None
        RESP["raw"] = None


class Unit(Base):
    def test_pool_lines(self):
        t = C.answer("")
        for s in ("Bitcoin Mining Pools", "Blocks found in the last 7 days: 999",
                  "Mining pools that found blocks: 9",
                  "1. Foundry USA: 254 blocks (25.4%)",
                  "2. AntPool: 207 blocks (20.7%)",
                  "3. F2Pool: 167 blocks (16.7%)",
                  "Top 3 pools together: 62.9% of blocks",
                  "Estimated network hashrate, 1 week: 927 EH/s",
                  "Source: mempool.space", "This is not advice.", "NFA"):
            self.assertIn(s, t)
        self.assertNotIn("Small Pool", t.split("Top pools by blocks found:")[1].split("Top 3")[0].split("8.")[0])

    def test_sorted_by_blocks_not_source_order(self):
        RESP["d"] = data(pools=[("Small", 10), ("Big", 600), ("Mid", 390)])
        t = C.answer("")
        self.assertLess(t.index("1. Big"), t.index("2. Mid"))
        self.assertLess(t.index("2. Mid"), t.index("3. Small"))

    def test_zero_block_pool_left_out_of_count(self):
        RESP["d"] = data(pools=[("Big", 700), ("Mid", 299), ("Idle", 0)])
        t = C.answer("")
        self.assertIn("Mining pools that found blocks: 2", t)
        self.assertNotIn("Idle", t)

    def test_extra_text_rejected(self):
        self.assertIn("nothing after it", C.answer("btc"))
        self.assertEqual(CALLS, [])

    def test_bad_data_unknown(self):
        bad = []
        d = data(); d["pools"] = "nope"; bad.append(d)
        d = data(); d["pools"] = []; bad.append(d)
        d = data(); d["blockCount"] = 500; bad.append(d)
        d = data(); d["blockCount"] = "999"; bad.append(d)
        d = data(); d["blockCount"] = True; bad.append(d)
        d = data(total=50); bad.append(d)
        d = data(); d["pools"][0]["blockCount"] = -1; bad.append(d)
        d = data(); d["pools"][0]["blockCount"] = 1.5; bad.append(d)
        d = data(); d["pools"][0]["name"] = "<b>evil</b>"; bad.append(d)
        d = data(); d["pools"][0]["name"] = ""; bad.append(d)
        d = data(); d["pools"][1]["name"] = "foundry usa"; bad.append(d)
        d = data(); d["pools"][0] = "Foundry"; bad.append(d)
        for d in bad:
            C.clear_cache()
            RESP["d"] = d
            self.assertEqual(C.answer(""), C.UNKNOWN, d)

    def test_bad_json_unknown(self):
        RESP["raw"] = "[1, 2]"
        self.assertEqual(C.answer(""), C.UNKNOWN)

    def test_missing_hashrate_omitted(self):
        RESP["d"] = data(hashrate=None)
        t = C.answer("")
        self.assertNotIn("hashrate", t)
        self.assertIn("Top 3 pools together", t)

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
        for bad in ("http://mempool.space/api/v1/mining/pools/1w", "https://evil.example/x", "https://mempool.space:444/x",
                    "https://u:p@mempool.space/x", "https://api.coinpaprika.com/x"):
            self.assertFalse(C._ok_url(bad), bad)

    def test_live_mode_admins_and_never_exempt(self):
        self.assertIn(C.mode(), ("admins", "public"))  # admins until review fixes, public after
        self.assertFalse(C.MOD_EXEMPT)
        self.assertFalse(C.mod_input_ok(""))


_uid = [998000]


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
        acts, sent = send_msg("/miningpools", privileged=True)
        self.assertEqual(_moderated(acts), [])
        self.assertTrue(any("Bitcoin Mining Pools" in t for _, t in sent), sent)

    def test_non_admin_gets_nothing_in_admins_mode(self):
        if C.mode() != "admins":
            self.skipTest("tool is public now")
        acts, sent = send_msg("/miningpools")
        self.assertFalse(any("Bitcoin Mining Pools" in t for _, t in sent), sent)
        self.assertEqual(CALLS, [])

    def test_command_never_shields_scam_phrases_or_links(self):
        for inp in ("dm me for support", "connect your wallet to claim", "https://claim-free-airdrop.example/connect"):
            alone, _ = send_msg(inp)
            acts, sent = send_msg("/miningpools " + inp)
            self.assertEqual(_moderated(acts), _moderated(alone), (inp, acts, alone))

    def test_pasted_secret_deleted_not_echoed(self):
        # Fix check v3: loop admin/non-admin and DM/group. Assert deletion and no echo in replies, API actions and
        # logs. DMs get the STOP reply; in the group, Group Scam Guard deletes the paste first (admins too) and
        # warns the poster by private DM.
        seed = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        for priv in (True, False):
            for private in (True, False):
                acts, sent = send_msg("/miningpools " + seed, private=private, privileged=priv)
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
            self.assertNotIn("miningpools:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
        texts = [b.get("text") for _c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                 if b.get("callback_data") == "miningpools:open"]
        self.assertEqual(texts, ["\u26CF\uFE0F Bitcoin Mining Pools"], texts)


if __name__ == "__main__":
    unittest.main(verbosity=2)
