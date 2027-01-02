#!/usr/bin/env python3
"""$COST Rewards Check (/rewards) tests. Offline: holder list, creator lookup and price are faked; no network.

Unit tests use a fake bot object; Integration tests go through guided_tools and the real bot.process()."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import io  # noqa: E402
import json  # noqa: E402
import random  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402
import types  # noqa: E402
import glob  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from unittest import mock  # noqa: E402

os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
if os.path.isdir("/workspace/telegram") and "/workspace/telegram" not in sys.path:
    sys.path.append("/workspace/telegram")
import requests  # noqa: E402


def _blocked(*a, **k):
    raise RuntimeError("network blocked in test")


requests.sessions.Session.request = _blocked
import urllib.request  # noqa: E402
urllib.request.urlopen = _blocked
import atexit  # noqa: E402
import shutil  # noqa: E402

import rewards_check_tg as R  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="rewards_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
R.STATE_PATH = os.path.join(_TEST_DIR, "rewards_check.json")
R.CREATOR_CACHE_PATH = os.path.join(_TEST_DIR, "rewards_creator_cache.json")
R.SYNC = True
SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
PRIVKEY = "4Z7cXSyeFR8wNGMVXUE1TwtKn5D5Vu7FzEv69dokLv7KrQk7h6pu4LF8ZRR9yQBhc7uSM6RTTZtU1fmaxiNrxXrs"
U = R.UNIT
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_rng = random.Random(7)


def addr():
    n = int.from_bytes(bytes(_rng.getrandbits(8) for _ in range(32)), "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = _B58[r] + s
    return s.rjust(44, "1")[-44:] if len(s) < 32 else s


_uid = [940000000]


def new_uid():
    _uid[0] += 1
    return _uid[0]


class FakeB:
    def __init__(self, admin=True):
        self.admin = admin
        self.acts, self.sent, self.logs = [], [], []
        self.CHAT_ID = -100

    def act(self, method, why, **p):
        self.acts.append((method, why, p))
        return {"ok": True, "result": {"message_id": 5}}

    send_result = None

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "why": why, "chat_id": chat_id, "markup": reply_markup, "reply_to": reply_to})
        return self.send_result or {"ok": True, "result": {"message_id": 6}}

    def msg_thread(self, msg):
        return None

    def is_privileged(self, msg):
        return self.admin

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def all_text(self):
        return "\n".join([s["text"] for s in self.sent] + [str(a[2].get("text")) for a in self.acts])


def msg(uid, text, private=True):
    return {"message_id": 500 + uid % 1000, "from": {"id": uid, "first_name": "Alice", "username": "alice_real"},
            "chat": {"id": uid if private else -100, "type": "private" if private else "supergroup"}, "text": text}


def cb(uid, data, private=True):
    return {"id": "c%d" % uid, "from": {"id": uid, "first_name": "Alice"}, "data": data,
            "message": {"message_id": 77, "chat": {"id": uid if private else -100, "type": "private" if private else "supergroup"}}}


CREATOR = addr()
SMALL = addr()
BIG = addr()
MID = addr()
EXACT = addr()


def small_table():
    t = {CREATOR: 50_000_000 * U, BIG: 5_000_000 * U, MID: 52_000 * U, EXACT: 50_000 * U, SMALL: 10_000 * U}
    for i in range(30):
        t[addr()] = (1000 + i) * U
    return t


class Base(unittest.TestCase):
    MODE = "admins"

    def setUp(self):
        self.table = small_table()
        self.ps = [mock.patch.object(R, "cfg", return_value=dict(R.DEFAULTS, mode=self.MODE)),
                   mock.patch.object(R, "holder_table", side_effect=lambda: (self.table, None)),
                   mock.patch.object(R, "CREATOR_FN", lambda: {CREATOR}),
                   mock.patch.object(R, "PRICE_FN", lambda: 0.0001),
                   mock.patch.object(R, "ensure_loop", lambda B: None)]
        for p in self.ps:
            p.start()
        R.COOL.clear()
        R._line_last.clear()
        R._last_checked.clear()
        if os.path.exists(R.STATE_PATH):
            os.remove(R.STATE_PATH)

    def tearDown(self):
        for p in reversed(self.ps):
            p.stop()


class Rules(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(R.CCAT_MINT, "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH")
        self.assertEqual(R.MIN_RAW, R.SUPPLY_RAW * 5 // 100000)   # 0.005% of supply = 50,000
        self.assertEqual(R.MIN_RAW // R.UNIT, 50_000)
        with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["contract_address"], R.CCAT_MINT)
        import holder_rank_tg as HR
        self.assertEqual(HR.CCAT_MINT, R.CCAT_MINT)

    def test_under_2000_line_is_minimum(self):
        t = small_table()
        st = R.line_stats(t, {CREATOR})
        self.assertEqual((st["line"], st["competing"], st["wallets_in"]), (R.MIN_RAW, False, 3))
        self.assertEqual(st["holders"], len(t) - 1)

    def test_statuses(self):
        t = small_table()
        ex = {CREATOR}
        self.assertEqual(R.evaluate(CREATOR, t, ex)["status"], "excluded")
        self.assertEqual(R.evaluate(addr(), t, ex)["status"], "none")
        e = R.evaluate(SMALL, t, ex)
        self.assertEqual((e["status"], e["need"]), ("out", 40_000 * U))
        self.assertEqual(R.evaluate(EXACT, t, ex)["status"], "near")   # exactly the minimum counts, cushion 0
        self.assertEqual(R.evaluate(MID, t, ex)["status"], "near")    # 52k: within 10% of 50k
        b = R.evaluate(BIG, t, ex)
        self.assertEqual((b["status"], b["rank"]), ("in", 1))         # creator not ranked
        total = 5_000_000 + 52_000 + 50_000
        self.assertAlmostEqual(b["share"], 5_000_000 / total)
        self.assertAlmostEqual(sum(R.evaluate(w, t, ex)["share"] for w in (BIG, MID, EXACT)), 1.0)

    def test_rank_counts_every_wallet_not_excluded(self):
        t = small_table()
        self.assertEqual(R.evaluate(BIG, t, set())["rank"], 2)

    def test_competing_line_over_2000(self):
        t = {}
        ws = []
        for i in range(2100):
            w = addr()
            ws.append(w)
            t[w] = (60_000 + i * 10) * U
        st = R.line_stats(t, set())
        self.assertTrue(st["competing"])
        self.assertEqual(st["line"], (60_000 + 100 * 10) * U)        # wallet #2000's balance
        self.assertEqual(st["wallets_in"], 2000)
        out = R.evaluate(ws[99], t, set())                            # rank 2001
        self.assertEqual(out["status"], "out")
        self.assertEqual(out["need"], 10 * U + 1)                     # must pass the #2000 wallet
        edge = R.evaluate(ws[100], t, set())
        self.assertEqual((edge["status"], edge["rank"]), ("near", 2000))
        top = R.evaluate(ws[-1], t, set())
        self.assertEqual(top["status"], "in")
        self.assertEqual(top["cushion"], (2099 - 100) * 10 * U)

    def test_text_shows_short_address_only(self):
        t = small_table()
        for w in (BIG, MID, SMALL, CREATOR):
            txt = R.result_text(R.evaluate(w, t, {CREATOR}), price=0.0001)
            self.assertNotIn(w, txt)
            self.assertIn(R.short(w), txt)
        out = R.result_text(R.evaluate(SMALL, t, {CREATOR}), price=0.0001)
        self.assertIn("40,000 more $CCAT", out)
        self.assertIn("~$4.00 at today's price", out)
        self.assertIn("not guaranteed", out)
        stale = R.result_text(R.evaluate(BIG, t, {CREATOR}), stale=600)
        self.assertIn("10 min ago", stale)

    def test_money_and_fmt(self):
        self.assertEqual(R.money(1234.5), "$1,234")
        self.assertEqual(R.money(5.5), "$5.50")
        self.assertEqual(R.fmt(2_500_000 * U), "2.50M")
        self.assertEqual(R.fmt(50_000 * U), "50,000")


class Sources(unittest.TestCase):
    def test_creator_from_rugcheck_and_cache(self):
        import holder_tracker_tg as HT
        R._creator_cache.update(at=0.0, set=None, fail=0.0)
        if os.path.exists(R.CREATOR_CACHE_PATH):
            os.remove(R.CREATOR_CACHE_PATH)
        rc = {"creator": CREATOR, "knownAccounts": {BIG: {"type": "CREATOR"}, MID: {"type": "AMM"}}}
        with mock.patch.object(HT, "rugcheck", return_value=rc) as m:
            self.assertEqual(R.creator_wallets(), {CREATOR, BIG})
            R.creator_wallets()
            self.assertEqual(m.call_count, 1)
        R._creator_cache["at"] = 0.0
        with mock.patch.object(HT, "rugcheck", return_value={}):
            self.assertEqual(R.creator_wallets(), {CREATOR, BIG})   # failed lookup keeps the last good list
        with mock.patch.object(R, "cfg", return_value=dict(R.DEFAULTS, excluded_wallets=[SMALL, 5])):
            self.assertIn(SMALL, R.excluded_wallets())

    def test_price_parse(self):
        R._price_cache.update(at=0.0, v=None)
        body = json.dumps({"pairs": [
            {"baseToken": {"address": R.CCAT_MINT}, "priceUsd": "0.0002", "liquidity": {"usd": 10}},
            {"baseToken": {"address": R.CCAT_MINT}, "priceUsd": "0.0003", "liquidity": {"usd": 900}},
            {"baseToken": {"address": "fake"}, "priceUsd": "9", "liquidity": {"usd": 99999}}]}).encode()

        class Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        with mock.patch.object(R.urllib.request, "urlopen", return_value=Resp(body)):
            self.assertEqual(R.price_usd(), 0.0003)
        R._price_cache.update(at=0.0, v=None)
        with mock.patch.object(R.urllib.request, "urlopen", side_effect=OSError("down")):
            self.assertIsNone(R.price_usd())


class DM(Base):
    def test_check_wallet(self):
        B, uid = FakeB(), new_uid()
        self.assertTrue(R.run(B, msg(uid, BIG), BIG, True))
        txt = B.sent[-1]["text"]
        self.assertIn("IN: this wallet qualifies", txt)
        self.assertNotIn(BIG, B.all_text())
        self.assertEqual(R._last_checked[uid][0], BIG)

    def test_not_yet_with_cost(self):
        B, uid = FakeB(), new_uid()
        R.run(B, msg(uid, "/rewards " + SMALL), SMALL, True)
        self.assertIn("NOT YET", B.sent[-1]["text"])
        self.assertIn("at today's price", B.sent[-1]["text"])

    def test_explorer_link_input(self):
        B, uid = FakeB(), new_uid()
        R.run(B, msg(uid, "https://solscan.io/account/" + MID), "https://solscan.io/account/" + MID, True)
        self.assertIn("qualifies", B.sent[-1]["text"])

    def test_token_account_maps_to_owner(self):
        import holder_rank_tg as HR
        ta = addr()
        with mock.patch.object(HR, "owner_of_token_account", side_effect=lambda a: BIG if a == ta else None):
            B, uid = FakeB(), new_uid()
            R.run(B, msg(uid, ta), ta, True)
        self.assertIn("token account", B.sent[-1]["text"])
        self.assertIn("qualifies", B.sent[-1]["text"])

    def test_empty_prompts_and_waits(self):
        import dm_waiting
        B, uid = FakeB(), new_uid()
        R.run(B, msg(uid, "/rewards"), "", True)
        self.assertIn("PUBLIC Solana wallet", B.sent[-1]["text"])
        self.assertEqual(dm_waiting.current(uid), R.KEY)
        dm_waiting.clear(uid)

    def test_invalid_reprompts(self):
        B, uid = FakeB(), new_uid()
        R.run(B, msg(uid, "hello there"), "hello there", True)
        self.assertIn("doesn't look like a Solana wallet", B.sent[-1]["text"])

    def test_cooldown(self):
        B, uid = FakeB(), new_uid()
        R.run(B, msg(uid, BIG), BIG, True)
        R.run(B, msg(uid, MID), MID, True)
        self.assertIn("One check at a time", B.sent[-1]["text"])

    def test_holder_list_down(self):
        with mock.patch.object(R, "holder_table", side_effect=RuntimeError("rpc")):
            B, uid = FakeB(), new_uid()
            R.run(B, msg(uid, BIG), BIG, True)
        self.assertIn("couldn't read the $CCAT holder list", B.sent[-1]["text"])

    def test_dm_line(self):
        B, uid = FakeB(), new_uid()
        R.run(B, msg(uid, "/rewardsline"), "", True)
        self.assertIn("Line: 50,000 $CCAT", B.sent[-1]["text"])
        self.assertIn("Open spots: 1,997", B.sent[-1]["text"])


class Alerts(Base):
    def watch(self, B, uid, wallet):
        R.run(B, msg(uid, wallet), wallet, True)
        R.on_callback(B, cb(uid, "rwd:watch"))
        R.COOL.clear()

    def test_watch_and_transitions(self):
        B, uid = FakeB(), new_uid()
        self.watch(B, uid, BIG)
        self.assertEqual(R.watching(uid)["wallet"], BIG)
        self.assertIn("Line alerts ON", B.sent[-1]["text"])
        self.assertEqual(R.check_alerts(B, now=1e9), 0)               # still in, nothing sent
        self.table[BIG] = 52_000 * U
        self.assertEqual(R.check_alerts(B, now=1e9), 1)
        self.assertIn("within 10%", B.sent[-1]["text"])
        self.assertNotIn(BIG, B.sent[-1]["text"])
        self.assertEqual(R.check_alerts(B, now=1e9 + 10), 0)          # no repeat
        self.table[BIG] = 10 * U
        self.assertEqual(R.check_alerts(B, now=1e9 + 20), 0)          # cooldown holds it back
        self.assertEqual(R.check_alerts(B, now=1e9 + 50000), 1)       # after cooldown: reported
        self.assertIn("dropped below", B.sent[-1]["text"])
        self.table[BIG] = 5_000_000 * U
        self.assertEqual(R.check_alerts(B, now=1e9 + 200000), 1)
        self.assertIn("back above", B.sent[-1]["text"])
        self.assertEqual(B.sent[-1]["chat_id"], uid)

    def test_sold_out_alert(self):
        B, uid = FakeB(), new_uid()
        self.watch(B, uid, MID)
        del self.table[MID]
        self.assertEqual(R.check_alerts(B, now=1e9), 1)
        self.assertIn("no longer holds", B.sent[-1]["text"])

    def test_watch_needs_a_check_first(self):
        B, uid = FakeB(), new_uid()
        R.on_callback(B, cb(uid, "rwd:watch"))
        self.assertIsNone(R.watching(uid))
        self.assertIn("Check your wallet again first", B.all_text())

    def test_unwatch_deletes(self):
        B, uid = FakeB(), new_uid()
        self.watch(B, uid, BIG)
        R.on_callback(B, cb(uid, "rwd:unwatch"))
        R.on_callback(B, cb(uid, "rwd:unwatchyes"))
        self.assertIsNone(R.watching(uid))
        with open(R.STATE_PATH, encoding="utf-8") as f:
            self.assertNotIn(BIG, f.read())

    def test_state_private_no_names(self):
        B, uid = FakeB(), new_uid()
        self.watch(B, uid, BIG)
        with open(R.STATE_PATH, encoding="utf-8") as f:
            raw = f.read()
        self.assertNotIn("Alice", raw)
        self.assertNotIn("alice_real", raw)
        self.assertEqual(os.stat(R.STATE_PATH).st_mode & 0o777, 0o600)

    def test_corrupt_state(self):
        with open(R.STATE_PATH, "w") as f:
            f.write("{bad")
        self.assertIsNone(R.watching(1))
        with open(R.STATE_PATH, "w") as f:
            json.dump({"watch": {"1": {"wallet": "x"}, "abc": {"wallet": BIG}, "2": {"wallet": BIG}}}, f)
        self.assertEqual([k for k, _v in R._watch_items()], ["2"])

    def test_alerts_off_when_tool_off(self):
        B, uid = FakeB(), new_uid()
        self.watch(B, uid, BIG)
        self.table[BIG] = 10 * U
        with mock.patch.object(R, "cfg", return_value={"mode": "off"}):
            self.assertEqual(R.check_alerts(B, now=1e9), 0)


class Group(Base):
    def test_group_button_only_with_cooldown(self):
        B, uid = FakeB(), new_uid()
        R.run(B, msg(uid, "/rewards", private=False), "", False)
        R.run(B, msg(uid, "/rewards", private=False), "", False)
        self.assertEqual(len(B.sent), 1)
        self.assertTrue(B.sent[0]["markup"]["inline_keyboard"][0][0]["url"].endswith("start=rewards"))

    def test_wallet_in_group_deleted_never_echoed(self):
        B, uid = FakeB(), new_uid()
        R.run(B, msg(uid, "/rewards " + BIG, private=False), BIG, False)
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts) or any(lg[0] == "WOULD_deleteMessage" for lg in B.logs))
        self.assertNotIn(BIG, B.all_text())
        self.assertNotIn(R.short(BIG), B.all_text())
        self.assertNotIn("qualifies", B.all_text())

    def test_group_line_rate_limited_and_no_addresses(self):
        B = FakeB()
        a = new_uid()
        R.run(B, msg(a, "/rewardsline", private=False), "", False)
        R.run(B, msg(a, "/rewardsline", private=False), "", False)
        for _ in range(10):
            R.run(B, msg(new_uid(), "/rewardsline", private=False), "", False)
        self.assertEqual(len(B.sent), 1)
        txt = B.sent[0]["text"]
        for w in self.table:
            self.assertNotIn(w, txt)
            self.assertNotIn(R.short(w), txt)
        self.assertIn("Wallets in: 3 of 2,000", txt)

    def test_group_callback_redirects(self):
        B = FakeB()
        R.on_callback(B, cb(new_uid(), "rwd:again", private=False))
        self.assertTrue(B.acts[-1][2]["url"].endswith("start=rewards"))


class Access(Base):
    def test_non_admin(self):
        B, uid = FakeB(admin=False), new_uid()
        self.assertFalse(R.run(B, msg(uid, BIG), BIG, True))
        R.on_callback(B, cb(uid, "rwd:watch"))
        self.assertIn("switched off", B.all_text())
        self.assertEqual(B.sent, [])

    def test_off(self):
        with mock.patch.object(R, "cfg", return_value={"mode": "off"}):
            self.assertFalse(R.handles("rewards"))
        with mock.patch.object(R, "cfg", return_value={"mode": "bogus"}):
            self.assertEqual(R.mode(), "off")

    def test_bad_callbacks(self):
        B, uid = FakeB(), new_uid()
        for d in ("rwd:nope", "rwd:watch:1", "rwd:" + "x" * 70):
            R.on_callback(B, cb(uid, d))
        self.assertTrue(all("expired" in str(a[2].get("text")) for a in B.acts))


class Secrets(Base):
    def check(self, private, payload, typed=False):
        B, uid = FakeB(), new_uid()
        text = payload if typed else "/rewards " + payload
        self.assertTrue(R.run(B, msg(uid, text, private=private), payload, private))
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts) or any(lg[0] == "WOULD_deleteMessage" for lg in B.logs))
        self.assertIn("STOP", B.all_text())
        self.assertNotIn(payload[:20], B.all_text())
        self.assertNotIn(payload[:20], json.dumps(B.logs))

    def test_seed(self):
        self.check(True, SEED, typed=True)
        self.check(True, SEED)
        self.check(False, SEED)

    def test_private_key(self):
        self.check(True, PRIVKEY, typed=True)
        self.check(False, PRIVKEY)

    def test_classify_and_redact(self):
        self.assertEqual(R.classify(SEED)[0], "secret")
        self.assertEqual(R.classify(BIG), ("wallet", BIG))
        self.assertEqual(R.classify(""), ("empty", None))
        self.assertEqual(R.redact_for_log("/rewards " + BIG), "/rewards [input not logged]")
        self.assertIsNone(R.redact_for_log("/rewards"))
        self.assertFalse(R.mod_input_ok(BIG))


GPSN = "GPSn5yrQYnXfpWBi4jNLPkihzE92SuJtick6uL2o12a7"


def deleted(B):
    return any(a[0] == "deleteMessage" for a in B.acts)


class FixM1Startup(unittest.TestCase):
    """M1: the alert loop starts at bot startup, not only on first /rewards use."""

    def test_start_loop_on_off_dry_run(self):
        B = FakeB()
        with mock.patch.object(R, "ensure_loop") as el, mock.patch.object(R, "cfg", return_value=dict(R.DEFAULTS, mode="admins")):
            self.assertTrue(R.start_loop(B))
            el.assert_called_once_with(B)
        with mock.patch.object(R, "ensure_loop") as el, mock.patch.object(R, "cfg", return_value=dict(R.DEFAULTS, mode="off")):
            self.assertFalse(R.start_loop(B))
            el.assert_not_called()
        B.DRY_RUN = True
        with mock.patch.object(R, "ensure_loop") as el, mock.patch.object(R, "cfg", return_value=dict(R.DEFAULTS, mode="public")):
            self.assertFalse(R.start_loop(B))
            el.assert_not_called()

    def test_saved_watchers_checked_after_restart_without_any_command(self):
        ev = threading.Event()
        seen = []
        B = FakeB()
        R._loop.update(thread=None, B=None)
        with mock.patch.object(R, "SYNC", False), mock.patch.object(R, "FIRST_CHECK_SECONDS", 0.05), \
                mock.patch.object(R, "cfg", return_value=dict(R.DEFAULTS, mode="admins")), \
                mock.patch.object(R, "watching_count", return_value=1), \
                mock.patch.object(R, "check_alerts", side_effect=lambda b: (seen.append(b), ev.set())):
            self.assertTrue(R.start_loop(B))
            self.assertTrue(ev.wait(5))
        self.assertIs(seen[0], B)
        R._loop.update(thread=None, B=None)


class FixM2Creator(unittest.TestCase):
    """M2: creator stays excluded when RugCheck is down; last good RugCheck answer persists across restarts."""

    def setUp(self):
        R._creator_cache.update(at=0.0, set=None, fail=0.0)
        if os.path.exists(R.CREATOR_CACHE_PATH):
            os.remove(R.CREATOR_CACHE_PATH)
        self.cfg = mock.patch.object(R, "cfg", return_value=dict(R.DEFAULTS, mode="admins"))
        self.cfg.start()

    def tearDown(self):
        self.cfg.stop()

    def test_fallback_when_rugcheck_down_on_cold_start(self):
        import holder_tracker_tg as HT
        self.assertIn(GPSN, R.FALLBACK_EXCLUDED)
        with mock.patch.object(HT, "rugcheck", side_effect=OSError("down")):
            ex = R.excluded_wallets()
        self.assertIn(GPSN, ex)
        t = small_table()
        t[GPSN] = 40_000_000 * U
        self.assertEqual(R.evaluate(GPSN, t, ex)["status"], "excluded")
        self.assertEqual(R.line_stats(t, ex)["wallets_in"], R.line_stats(t, set())["wallets_in"] - 1)
        with mock.patch.object(HT, "rugcheck", return_value={}):
            self.assertIn(GPSN, R.excluded_wallets())

    def test_last_good_rugcheck_survives_restart(self):
        import holder_tracker_tg as HT
        with mock.patch.object(HT, "rugcheck", return_value={"creator": CREATOR}):
            self.assertEqual(R.creator_wallets(), {CREATOR})
        self.assertEqual(os.stat(R.CREATOR_CACHE_PATH).st_mode & 0o777, 0o600)
        R._creator_cache.update(at=0.0, set=None, fail=0.0)        # simulated restart: memory cache gone
        with mock.patch.object(HT, "rugcheck", side_effect=OSError("down")) as m:
            self.assertEqual(R.creator_wallets(), {CREATOR})
            self.assertIn(CREATOR, R.excluded_wallets())
            self.assertEqual(m.call_count, 1)                       # failure backoff: not retried every call
        with open(R.CREATOR_CACHE_PATH, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["wallets"], [CREATOR])

    def test_new_rugcheck_answer_replaces_disk_cache(self):
        import holder_tracker_tg as HT
        with mock.patch.object(HT, "rugcheck", return_value={"creator": CREATOR}):
            R.creator_wallets()
        R._creator_cache.update(at=0.0, set=None, fail=0.0)
        with mock.patch.object(HT, "rugcheck", return_value={"knownAccounts": {BIG: {"type": "CREATOR"}}}):
            self.assertEqual(R.creator_wallets(), {BIG})
        with open(R.CREATOR_CACHE_PATH, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["wallets"], [BIG])

    def test_corrupt_disk_cache_ignored_fallback_still_applies(self):
        import holder_tracker_tg as HT
        with open(R.CREATOR_CACHE_PATH, "w") as f:
            f.write("{bad")
        with mock.patch.object(HT, "rugcheck", side_effect=OSError("down")):
            self.assertEqual(R.creator_wallets(), set())
            self.assertIn(GPSN, R.excluded_wallets())


class FixL1Ties(unittest.TestCase):
    def test_tie_at_cutoff_is_flagged(self):
        t = {}
        for i in range(1998):
            t[addr()] = (70_000 + i) * U
        tied = [addr() for _ in range(5)]
        for w in tied:
            t[w] = 60_000 * U
        for _ in range(50):
            t[addr()] = 55_000 * U
        st = R.line_stats(t, set())
        self.assertTrue(st["competing"])
        self.assertEqual(st["line"], 60_000 * U)
        e = R.evaluate(tied[0], t, set())
        self.assertEqual((e["status"], e["rank"], e["tie"]), ("near", 1999, 4))
        self.assertIn("Tied at the line with 4 other", R.result_text(e))
        top = R.evaluate(max(t, key=t.get), t, set())
        self.assertNotIn("tie", top)
        self.assertNotIn("Tied at the line", R.result_text(top))

    def test_no_tie_flag_under_2000(self):
        t = small_table()
        t[addr()] = 50_000 * U
        self.assertNotIn("tie", R.evaluate(EXACT, t, {CREATOR}))


class FixL4OnePass(Base):
    def test_ctx_matches_plain_evaluate(self):
        t = small_table()
        ex = {CREATOR}
        ctx = R.prepare(t, ex)
        for w in list(t) + [addr()]:
            self.assertEqual(R.evaluate(w, t, ex), R.evaluate(w, t, ex, ctx))

    def test_line_stats_once_per_alert_pass(self):
        B = FakeB()
        for w in (BIG, MID, EXACT, SMALL):
            uid = new_uid()
            R.run(B, msg(uid, w), w, True)
            R.on_callback(B, cb(uid, "rwd:watch"))
            R.COOL.clear()
        self.table[BIG] = 10 * U
        with mock.patch.object(R, "line_stats", wraps=R.line_stats) as ls:
            R.check_alerts(B, now=1e9)
        self.assertEqual(ls.call_count, 1)


class FixL2L3Alerts(Base):
    def watch(self, B, uid, wallet):
        R.run(B, msg(uid, wallet), wallet, True)
        R.on_callback(B, cb(uid, "rwd:watch"))
        R.COOL.clear()

    def test_excluded_wallet_gets_own_text_and_watch_dropped(self):
        B, uid = FakeB(), new_uid()
        self.watch(B, uid, MID)
        with mock.patch.object(R, "CREATOR_FN", lambda: {CREATOR, MID}):
            self.assertEqual(R.check_alerts(B, now=1e9), 1)
            self.assertEqual(R.check_alerts(B, now=1e9 + 99999), 0)   # told once only
        self.assertIn("excluded list", B.sent[-1]["text"])
        self.assertNotIn("no longer holds", B.sent[-1]["text"])
        self.assertNotIn(MID, B.sent[-1]["text"])
        self.assertIsNone(R.watching(uid))
        with open(R.STATE_PATH, encoding="utf-8") as f:
            self.assertNotIn(MID, f.read())

    def test_blocked_bot_drops_watch(self):
        B, uid = FakeB(), new_uid()
        self.watch(B, uid, BIG)
        self.table[BIG] = 10 * U
        B.send_result = {"ok": False, "error_code": 403, "description": "Forbidden: bot was blocked by the user"}
        self.assertEqual(R.check_alerts(B, now=1e9), 0)
        self.assertIsNone(R.watching(uid))

    def test_deactivated_user_drops_watch(self):
        B, uid = FakeB(), new_uid()
        self.watch(B, uid, BIG)
        self.table[BIG] = 10 * U
        B.send_result = {"ok": False, "error_code": 403, "description": "Forbidden: user is deactivated"}
        R.check_alerts(B, now=1e9)
        self.assertIsNone(R.watching(uid))

    def test_temporary_error_keeps_watch_and_retries(self):
        B, uid = FakeB(), new_uid()
        self.watch(B, uid, BIG)
        self.table[BIG] = 10 * U
        B.send_result = {"ok": False, "error_code": 429, "description": "Too Many Requests: retry after 5"}
        self.assertEqual(R.check_alerts(B, now=1e9), 0)
        self.assertEqual(R.watching(uid)["last"], "in")
        B.send_result = None
        self.assertEqual(R.check_alerts(B, now=1e9 + 10), 1)
        self.assertIn("dropped below", B.sent[-1]["text"])

    def test_gone_rules(self):
        self.assertFalse(R._gone({"ok": True}))
        self.assertFalse(R._gone(None))
        self.assertTrue(R._gone({"ok": False, "error_code": 400, "description": "Bad Request: chat not found"}))
        self.assertFalse(R._gone({"ok": False, "error_code": 500, "description": "Internal"}))


class FixL5SecretGuard(unittest.TestCase):
    def test_old_dm_secret_guard_without_bip39_fallback(self):
        fake = types.SimpleNamespace(_strict_secret=lambda s: False)
        err = io.StringIO()
        with mock.patch.dict(sys.modules, {"dm_secret_guard": fake}), mock.patch.object(sys, "stderr", err):
            self.assertFalse(R._secret(BIG))
            self.assertTrue(R._secret(SEED))
        self.assertNotIn("secret check failed", err.getvalue())

    def test_live_guard_has_bip39_fallback(self):
        import dm_secret_guard
        self.assertTrue(callable(getattr(dm_secret_guard, "_bip39_fallback", None)))
        err = io.StringIO()
        with mock.patch.object(sys, "stderr", err):
            self.assertFalse(R._secret(BIG))
            self.assertTrue(R._secret(SEED))
        self.assertNotIn("secret check failed", err.getvalue())


class FixL6L7L8Group(Base):
    def test_has_wallet(self):
        self.assertTrue(R.has_wallet("hey is " + BIG + " in?"))
        self.assertFalse(R.has_wallet("hello world"))
        self.assertFalse(R.has_wallet("x" * 50))
        self.assertFalse(R.has_wallet(""))

    def test_wallet_inside_sentence_deleted(self):
        B, uid = FakeB(), new_uid()
        rest = "is " + BIG + " in?"
        R.run(B, msg(uid, "/rewards " + rest, private=False), rest, False)
        self.assertTrue(deleted(B))
        self.assertNotIn(BIG, B.all_text())
        self.assertNotIn(R.short(BIG), B.all_text())

    def test_non_admin_wallet_deleted_in_admins_mode(self):
        B, uid = FakeB(admin=False), new_uid()
        self.assertFalse(R.run(B, msg(uid, "/rewards " + BIG, private=False), BIG, False))
        self.assertTrue(deleted(B))
        self.assertEqual(B.sent, [])

    def test_plain_command_not_deleted_and_replies(self):
        B, uid = FakeB(), new_uid()
        m = msg(uid, "/rewards", private=False)
        R.run(B, m, "", False)
        self.assertFalse(deleted(B))
        self.assertEqual(B.sent[-1]["reply_to"], m["message_id"])

    def test_no_reply_to_deleted_message(self):
        B, uid = FakeB(), new_uid()
        R.run(B, msg(uid, "/rewards " + BIG, private=False), BIG, False)
        self.assertEqual(len(B.sent), 1)
        self.assertIsNone(B.sent[0]["reply_to"])
        B2 = FakeB()
        R.run(B2, msg(new_uid(), "/rewardsline " + MID, private=False), MID, False)
        self.assertTrue(deleted(B2))
        self.assertEqual(len(B2.sent), 1)
        self.assertIsNone(B2.sent[0]["reply_to"])
        self.assertNotIn(R.short(MID), B2.all_text())

    def test_line_cooldown_is_per_chat(self):
        B = FakeB()
        m1 = msg(new_uid(), "/rewardsline", private=False)
        m2 = msg(new_uid(), "/rewardsline", private=False)
        m2["chat"] = {"id": -200, "type": "supergroup"}
        m3 = msg(new_uid(), "/rewardsline", private=False)
        R.run(B, m1, "", False)
        R.run(B, m2, "", False)
        R.run(B, m3, "", False)
        self.assertEqual(len(B.sent), 2)

    def test_busy_queue_does_not_lock_group(self):
        B = FakeB()
        with mock.patch.object(R.JOBS, "try_start", return_value=False):
            R.run(B, msg(new_uid(), "/rewardsline", private=False), "", False)
        self.assertEqual(B.sent, [])
        R.run(B, msg(new_uid(), "/rewardsline", private=False), "", False)
        self.assertEqual(len(B.sent), 1)


class FixCorruptFiles(Base):
    def test_corrupt_copies_private_and_pruned(self):
        for i in range(6):
            with open(R.STATE_PATH, "w") as f:
                f.write("{bad")
            with mock.patch.object(R.time, "time", return_value=1e9 + i):
                R._load()
        left = glob.glob(R.STATE_PATH + ".corrupt-*")
        self.assertEqual(len(left), R.CORRUPT_KEEP)
        for p in left:
            self.assertEqual(os.stat(p).st_mode & 0o777, 0o600)
            os.remove(p)


class Integration(Base):
    @classmethod
    def setUpClass(cls):
        import guided_tools
        if "rewards_check_tg" not in guided_tools.TOOL_MODULES:
            raise unittest.SkipTest("not registered in guided_tools yet")
        cls.G = guided_tools

    def test_registered(self):
        for c in R.COMMANDS:
            self.assertTrue(self.G.handles(c), c)
        self.assertTrue(self.G.owns_callback("rwd:again") and self.G.owns_callback("rewards:open"))
        self.assertIn("rewards_check_tg", self.G.KNOWN_COMMANDS)

    def test_start_prompt_then_wallet(self):
        B, uid = FakeB(), new_uid()
        self.assertTrue(self.G.handle_private(B, msg(uid, "/start rewards")))
        self.assertIn("PUBLIC Solana wallet", B.sent[-1]["text"])
        self.assertTrue(self.G.handle_private(B, msg(uid, BIG)))
        self.assertIn("qualifies", B.sent[-1]["text"])
        self.assertFalse(self.G.handle_private(B, msg(uid, MID)))   # prompt used up

    def test_cancel(self):
        B, uid = FakeB(), new_uid()
        self.G.handle_private(B, msg(uid, "/rewards"))
        self.G.handle_private(B, msg(uid, "/cancel"))
        self.assertFalse(self.G.handle_private(B, msg(uid, BIG)))

    def test_menu_button(self):
        B, uid = FakeB(), new_uid()
        self.G.on_menu_callback(B, cb(uid, "rewards:open"))
        self.assertTrue(any(a[2].get("url", "").endswith("start=rewards") for a in B.acts if a[0] == "answerCallbackQuery"))

    def test_group_router(self):
        B = FakeB()
        self.assertTrue(self.G.on_command(B, {}, msg(new_uid(), "/rewards", private=False), "rewards", ""))
        B2 = FakeB(admin=False)
        self.assertFalse(self.G.on_command(B2, {}, msg(new_uid(), "/rewards", private=False), "rewards", ""))
        B3 = FakeB(admin=False)
        self.assertTrue(self.G.on_command(B3, {}, msg(new_uid(), "/rewards " + SEED, private=False), "rewards", SEED))
        self.assertNotIn(SEED[:20], B3.all_text())

    def test_bot_process_dm(self):
        import bot
        for name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
            if not hasattr(bot, name):
                raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % name)
            setattr(bot, name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, name))))
        import features
        features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")
        uid = new_uid()
        sent = []
        m = {"message_id": uid, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"},
             "text": "/rewards", "date": int(time.time()), "entities": [{"type": "bot_command", "offset": 0, "length": 8}]}
        with mock.patch.object(bot, "is_privileged", return_value=True), \
                mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_, k)) or {"ok": True}), \
                mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: {"ok": True}), \
                mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: {"ok": True, "result": {}}):
            bot.process({}, {"update_id": uid, "message": m})
            bot.process({}, {"update_id": uid + 1, "message": dict(m, message_id=uid + 1, text=BIG, entities=[])})
        self.assertTrue(any("PUBLIC Solana wallet" in t for _w, t, _k in sent), sent)
        self.assertTrue(any("qualifies" in t for _w, t, _k in sent), sent)

    def test_bot_starts_alert_loop_at_startup(self):
        import bot
        with open(bot.__file__, encoding="utf-8") as f:
            src = f.read()
        call = "rewards_check_tg.start_loop(sys.modules[__name__])"
        self.assertEqual(src.count(call), 1)
        self.assertGreater(src.index(call), src.index('log("startup", bot='))

    def test_config_excludes_creator_and_stays_admins(self):
        with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
            c = json.load(f)["rewards_check"]
        self.assertIn(GPSN, c["excluded_wallets"])
        self.assertEqual(c["mode"], "admins")

    def test_menu_category(self):
        import free_tools_menu as M
        self.assertIn("rewards", [k for _cid, _l, keys in M.CATEGORIES for k in keys])


if __name__ == "__main__":
    unittest.main(verbosity=1)
