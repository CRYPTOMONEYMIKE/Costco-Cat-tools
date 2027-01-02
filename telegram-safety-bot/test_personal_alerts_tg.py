#!/usr/bin/env python3
"""Personal Alerts (/alerts) tests. Offline fixtures, dry-run, temp state, no network."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
_PA = tempfile.mkdtemp(prefix="patest_")
os.environ["PERSONAL_ALERTS_DB"] = os.path.join(_PA, "pa.sqlite")
os.environ["PERSONAL_ALERTS_POSTED"] = os.path.join(_PA, "posted.json")
import sys
import json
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

_TEST_DIR = tempfile.mkdtemp(prefix="personal_alerts_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
atexit.register(shutil.rmtree, _PA, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import personal_alerts_tg as PA  # noqa: E402

ADMIN = 111
USER = 222
MINT_A = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
MINT_B = "3vqEZhWEHyRUNMcHqCDSignmemHBgLSZgPC7VgVxpump"
CFG = {"mode": "public", "action_cooldown_seconds": 0, "lookup_cooldown_seconds": 0}   # A6 limits tested separately


class FakeBot:
    DRY_RUN = True

    def __init__(self):
        self.sent = []
        self.acts = []
        self.logs = []

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "chat_id": chat_id, "markup": reply_markup, "why": why})
        return {"ok": True}

    def act(self, method, why, **p):
        self.acts.append((method, p))
        return {"ok": True}

    def log(self, action, **kw):
        self.logs.append(action)

    def admin_ids(self):
        return {ADMIN}

    def is_privileged(self, msg):
        return (msg.get("from") or {}).get("id") == ADMIN

    def msg_thread(self, msg):
        return None


def dm(uid, text):
    return {"chat": {"id": uid, "type": "private"}, "from": {"id": uid}, "text": text, "message_id": 5}


def tap(uid, data, chat_type="private"):
    return {"id": "cb1", "from": {"id": uid}, "data": data,
            "message": {"message_id": 9, "chat": {"id": uid, "type": chat_type}}}


def buttons(markup):
    return [b["callback_data"] for row in (markup or {}).get("inline_keyboard", []) for b in row]


def pair(pc1=0.0, pc24=0.0, h1=1000.0, h24=24000.0, age_h=100):
    return {"chainId": "solana", "baseToken": {"address": MINT_A, "symbol": "CCAT"},
            "priceChange": {"h1": pc1, "h6": 0.0, "h24": pc24}, "volume": {"h1": h1, "h24": h24},
            "liquidity": {"usd": 100000}, "pairCreatedAt": (time.time() - age_h * 3600) * 1000}


NOON = None


def noon_ts():
    import datetime
    d = datetime.datetime(2026, 12, 30, 12, 0, tzinfo=PA.TZ)
    return d.timestamp()


def night_ts():
    import datetime
    d = datetime.datetime(2026, 12, 30, 23, 30, tzinfo=PA.TZ)
    return d.timestamp()


class Base(unittest.TestCase):
    def setUp(self):
        for f in os.listdir(_PA):
            os.remove(os.path.join(_PA, f))
        self.cfg = dict(CFG)
        self.p = mock.patch.object(PA, "cfg", side_effect=lambda: dict(PA.DEFAULTS, **self.cfg))
        self.p.start()
        self.addCleanup(self.p.stop)
        self.B = FakeBot()
        PA._rate.clear()   # A6 rate limits are per user; each test starts fresh
        try:
            import dm_waiting
            dm_waiting.clear(USER)
            dm_waiting.clear(ADMIN)
        except Exception:
            pass
        PA.RESOLVE_FN = lambda kind, val: ((val if kind == "address" else MINT_A), "CCAT" if val in ("CCAT", MINT_A) else "HODL")
        PA.MARKET_FN = lambda mints: {}
        PA.FNG_FN = lambda: [(50, time.time())]
        self.addCleanup(self._reset)

    def _reset(self):
        PA.RESOLVE_FN = PA.MARKET_FN = PA.FNG_FN = None

    def posted(self, d):
        with open(os.environ["PERSONAL_ALERTS_POSTED"], "w") as f:
            json.dump(d, f)

    def subscribe(self, uid=USER):
        PA.handle_private(self.B, dm(uid, "/alerts"))
        PA.on_callback(self.B, tap(uid, "alerts:on"))

    def frozen(self, ts):
        # A1: setup happens 2 hours before the fixed cycle time, and cycles run at the fixed time
        self.clock = [ts - 7200]
        p = mock.patch.object(PA, "CLOCK", side_effect=lambda: self.clock[0])
        p.start()
        self.addCleanup(p.stop)

    def cycle(self, ts, dry=True):
        self.clock[0] = ts
        return PA.run_cycle(self.B, dry=dry)

    def add(self, uid=USER, coin="$CCAT"):
        PA.on_callback(self.B, tap(uid, "alerts:add"))
        PA.handle_private(self.B, dm(uid, coin))


class TestOptIn(Base):
    def test_panel_and_subscribe(self):
        self.assertTrue(PA.handle_private(self.B, dm(USER, "/start alerts")))
        self.assertIn("alerts:on", buttons(self.B.sent[-1]["markup"]))
        u = PA.get_user(USER)
        self.assertEqual(u["started"], 1)
        self.assertEqual(u["subscribed"], 0)   # opening the panel is not opting in
        PA.on_callback(self.B, tap(USER, "alerts:on"))
        self.assertEqual(PA.get_user(USER)["subscribed"], 1)

    def test_plain_text_not_taken_unless_adding(self):
        self.assertFalse(PA.handle_private(self.B, dm(USER, "hello")))
        self.assertFalse(PA.handle_private(self.B, dm(USER, "/start")))
        self.assertFalse(PA.handle_private(self.B, dm(USER, "/watch")))

    def test_toggle_types_pause_stop(self):
        self.subscribe()
        PA.on_callback(self.B, tap(USER, "alerts:t:fng"))
        self.assertEqual(PA.get_user(USER)["fng"], 0)
        PA.on_callback(self.B, tap(USER, "alerts:pause"))
        self.assertEqual(PA.get_user(USER)["paused"], 1)
        PA.on_callback(self.B, tap(USER, "alerts:resume"))
        self.assertEqual(PA.get_user(USER)["paused"], 0)
        PA.on_callback(self.B, tap(USER, "alerts:off"))
        self.assertEqual(PA.get_user(USER)["subscribed"], 0)

    def test_add_and_remove_coin(self):
        self.subscribe()
        self.add()
        self.assertEqual([c["mint"] for c in PA.coins(USER)], [MINT_A])
        PA.on_callback(self.B, tap(USER, "alerts:rm"))
        self.assertIn("alerts:rm:" + MINT_A, buttons(self.B.sent[-1]["markup"]))
        PA.on_callback(self.B, tap(USER, "alerts:rm:" + MINT_A))
        self.assertEqual(PA.coins(USER), [])

    def test_add_bad_input(self):
        self.subscribe()
        PA.on_callback(self.B, tap(USER, "alerts:add"))
        PA.handle_private(self.B, dm(USER, "what is this coin??"))
        self.assertEqual(PA.coins(USER), [])
        self.assertIn("token address", self.B.sent[-1]["text"])

    def test_secret_paste_refused(self):
        self.subscribe()
        PA.on_callback(self.B, tap(USER, "alerts:add"))
        words = "abandon ability able about above absent absorb abstract absurd abuse access accident"
        self.assertTrue(PA.handle_private(self.B, dm(USER, words)))
        self.assertIn("STOP", self.B.sent[-1]["text"])
        self.assertEqual(PA.coins(USER), [])

    def test_admins_only_blocks_member(self):
        self.cfg["mode"] = "admins"
        self.assertFalse(PA.handle_private(self.B, dm(USER, "/alerts")))
        PA.on_callback(self.B, tap(USER, "alerts:on"))
        self.assertFalse((PA.get_user(USER) or {}).get("subscribed"))
        self.assertTrue(PA.handle_private(self.B, dm(ADMIN, "/alerts")))

    def test_off_mode(self):
        self.cfg["mode"] = "off"
        self.assertFalse(PA.handle_private(self.B, dm(ADMIN, "/alerts")))
        self.assertFalse(PA.handles("alerts"))

    def test_callback_from_group_ignored(self):
        PA.on_callback(self.B, tap(USER, "alerts:on", chat_type="supergroup"))
        self.assertFalse((PA.get_user(USER) or {}).get("subscribed"))

    def test_group_command_points_to_dm(self):
        msg = {"chat": {"id": -100, "type": "supergroup"}, "from": {"id": USER}, "text": "/alerts", "message_id": 3}
        self.assertTrue(PA.handle_group(self.B, {}, msg, "alerts", ""))
        self.assertEqual(self.B.sent[-1]["markup"]["inline_keyboard"][0][0]["url"], PA.DEEP_LINK)


class TestAlerts(Base):
    def test_redflag_alert_only_new_and_once(self):
        self.frozen(noon_ts())   # A1: deterministic clock for setup and cycles
        now = noon_ts()
        self.posted({MINT_B: {"symbol": "HODL", "ts": now - 86400}})
        self.subscribe()
        self.add(coin=MINT_A)
        with mock.patch.object(PA, "CLOCK", return_value=now):
            self.assertEqual(self.cycle(now), [])   # baseline
            self.posted({MINT_B: {"symbol": "HODL", "ts": now - 86400}, MINT_A: {"symbol": "CCAT", "ts": now - 60}})
            sent = self.cycle(now)
            self.assertEqual(len(sent), 1)
            self.assertIn("Red Flag", sent[0][1])
            self.assertEqual(self.cycle(now), [])   # not repeated

    def test_redflag_for_coin_not_on_list_ignored(self):
        self.frozen(noon_ts())   # A1: deterministic clock for setup and cycles
        now = noon_ts()
        self.posted({})
        self.subscribe()
        self.add(coin=MINT_A)
        with mock.patch.object(PA, "CLOCK", return_value=now):
            self.cycle(now)
            self.posted({MINT_B: {"symbol": "HODL", "ts": now - 10}})
            self.assertEqual(self.cycle(now), [])

    def test_not_subscribed_gets_nothing(self):
        self.frozen(noon_ts())   # A1: deterministic clock for setup and cycles
        now = noon_ts()
        self.posted({})
        PA.handle_private(self.B, dm(USER, "/alerts"))   # opened but never tapped Turn on
        with mock.patch.object(PA, "CLOCK", return_value=now):
            self.cycle(now)
            self.posted({MINT_A: {"symbol": "CCAT", "ts": now}})
            self.assertEqual(self.cycle(now), [])

    def test_paused_gets_nothing(self):
        self.frozen(noon_ts())   # A1: deterministic clock for setup and cycles
        now = noon_ts()
        self.posted({})
        self.subscribe()
        self.add(coin=MINT_A)
        PA.on_callback(self.B, tap(USER, "alerts:pause"))
        with mock.patch.object(PA, "CLOCK", return_value=now):
            self.cycle(now)
            self.posted({MINT_A: {"symbol": "CCAT", "ts": now}})
            self.assertEqual(self.cycle(now), [])

    def test_admins_only_cycle_skips_members(self):
        self.frozen(noon_ts())   # A1: deterministic clock for setup and cycles
        now = noon_ts()
        self.posted({})
        self.subscribe(USER)
        self.add(USER, MINT_A)
        self.subscribe(ADMIN)
        self.add(ADMIN, MINT_A)
        self.cfg["mode"] = "admins"
        with mock.patch.object(PA, "CLOCK", return_value=now):
            self.cycle(now)
            self.posted({MINT_A: {"symbol": "CCAT", "ts": now}})
            sent = self.cycle(now)
        self.assertEqual([u for u, _t in sent], [ADMIN])

    def test_big_move_and_cooldown(self):
        self.frozen(noon_ts())   # A1: deterministic clock for setup and cycles
        now = noon_ts()
        self.posted({})
        self.subscribe()
        self.add(coin=MINT_A)
        PA.MARKET_FN = lambda mints: {MINT_A: pair(pc1=-25.0)}
        with mock.patch.object(PA, "CLOCK", return_value=now):
            sent = self.cycle(now)
            self.assertEqual(len(sent), 1)
            self.assertIn("-25.0%", sent[0][1])
            self.assertEqual(self.cycle(now), [])

    def test_cooling_off_signal(self):
        sig = PA.coin_signals(pair(h1=100.0, h24=24100.0))
        self.assertTrue(any(k == "cool" for k, _t in sig))
        self.assertEqual(PA.coin_signals(pair()), [])

    def test_fng_crossing(self):
        self.frozen(noon_ts())   # A1: deterministic clock for setup and cycles
        now = noon_ts()
        self.posted({})
        self.subscribe()
        with mock.patch.object(PA, "CLOCK", return_value=now):
            PA.FNG_FN = lambda: [(50, now)]
            self.assertEqual(self.cycle(now), [])
            PA.FNG_FN = lambda: [(20, now)]
            sent = self.cycle(now)
            self.assertEqual(len(sent), 1)
            self.assertIn("Extreme Fear", sent[0][1])
            self.assertEqual(self.cycle(now), [])

    def test_daily_cap(self):
        self.frozen(noon_ts())   # A1: deterministic clock for setup and cycles
        now = noon_ts()
        self.posted({})
        self.subscribe()
        self.add(coin=MINT_A)
        n = 0
        with mock.patch.object(PA, "CLOCK", return_value=now):
            self.cycle(now)
            for i in range(5):
                PA.MARKET_FN = (lambda v: (lambda mints: {MINT_A: pair(pc1=v)}))(25.0 + i)
                with PA.db() as con:
                    con.execute("DELETE FROM pa_sent")
                n += len(self.cycle(now))
        self.assertEqual(n, 3)

    def test_quiet_hours_hold_moves_but_not_redflags(self):
        self.frozen(night_ts())   # A1: deterministic clock for setup and cycles
        now = night_ts()
        self.posted({})
        self.subscribe()
        self.add(coin=MINT_A)
        PA.MARKET_FN = lambda mints: {MINT_A: pair(pc1=30.0)}
        with mock.patch.object(PA, "CLOCK", return_value=now):
            self.assertEqual(self.cycle(now), [])
            self.posted({MINT_A: {"symbol": "CCAT", "ts": now - 5}})
            sent = self.cycle(now)
        self.assertEqual(len(sent), 1)
        self.assertIn("Red Flag", sent[0][1])

    def test_alert_has_stop_button_when_sent(self):
        self.frozen(noon_ts())   # A1: deterministic clock for setup and cycles
        now = noon_ts()
        self.posted({})
        self.subscribe()
        self.add(coin=MINT_A)
        with mock.patch.object(PA, "CLOCK", return_value=now):
            self.cycle(now, dry=False)
            self.posted({MINT_A: {"symbol": "CCAT", "ts": now}})
            self.cycle(now, dry=False)
        alerts = [s for s in self.B.sent if s["why"] == "personal_alerts_alert"]
        self.assertEqual(len(alerts), 1)
        self.assertIn("alerts:off", buttons(alerts[0]["markup"]))
        self.assertEqual(alerts[0]["chat_id"], USER)

    def test_test_alert_admin_only(self):
        self.assertFalse(PA.send_test_alert(self.B, USER))
        self.assertFalse(PA.send_test_alert(self.B, ADMIN))   # A14: admin must have opted in
        self.subscribe(ADMIN)
        self.assertTrue(PA.send_test_alert(self.B, ADMIN))
        self.subscribe(USER)
        self.assertFalse(PA.send_test_alert(self.B, USER))    # A14: still admin-only

    def test_posted_format(self):
        self.posted({MINT_A: {"symbol": "CCAT ", "ts": 1.0, "duplicate_deleted": True},
                     MINT_B: {"symbol": "HODL", "ts": 2.0, "posted_tg": True}, "junk": {"ts": 3}})
        p = PA.load_posted()
        self.assertEqual(list(p), [MINT_B])
        self.assertEqual(p[MINT_B]["symbol"], "HODL")


class TestWiring(unittest.TestCase):
    def test_live_files_wired(self):
        src = open(os.path.join(HERE, "bot.py")).read()
        self.assertIn("personal_alerts_tg", src)
        self.assertIn("alerts:", src)
        self.assertIn("personal_alerts_tg.maybe_cycle", open(os.path.join(HERE, "watch_bot.py")).read())
        self.assertIn("personal_alerts_tg", open(os.path.join(HERE, "free_tools_menu.py")).read())
        self.assertIn("personal_alerts", json.load(open(os.path.join(HERE, "config.json"))))


class TestResolveReal(unittest.TestCase):
    def test_ccat_ticker_maps_to_official_and_unlisted_address_allowed(self):
        old = PA.RESOLVE_FN
        PA.RESOLVE_FN = None
        try:
            import cooling_off_tg as CO
            with mock.patch.object(CO, "resolve", side_effect=CO.NotFound("x")):
                self.assertEqual(PA.resolve_coin("ticker", "CCAT"), (MINT_A, "CCAT"))
                self.assertEqual(PA.resolve_coin("address", MINT_A)[0], MINT_A)
                self.assertEqual(PA.resolve_coin("address", MINT_B)[0], MINT_B)   # unlisted address still watchable for Red Flags
        finally:
            PA.RESOLVE_FN = old



class TestKepler2Dec30Notes(Base):
    """Kepler #2 review Dec 30 2026: A2-A16 and C1."""

    def waiting(self, uid=USER):
        return (PA.get_user(uid) or {}).get("awaiting_until", 0) > PA.CLOCK()

    def route(self, uid, text):
        """Same order as bot.py private messages: Personal Alerts, guided tools, Bag Watch."""
        import guided_tools
        import bag_watch_tg
        m = dm(uid, text)
        if PA.handle_private(self.B, m):
            return "alerts"
        if guided_tools.handle_private(bot, m):
            return "guided"
        if bag_watch_tg.handle_private(bot, m):
            return "bagwatch"
        return None

    def test_a2_add_coin_replaces_pending_walletcheck_prompt(self):
        import dm_waiting
        self.subscribe()
        dm_waiting.set_waiting(USER, "walletcheck", 600)
        PA.on_callback(self.B, tap(USER, "alerts:add"))
        self.assertEqual(dm_waiting.current(USER), "alerts")
        self.assertEqual(self.route(USER, MINT_A), "alerts")
        self.assertEqual([c["mint"] for c in PA.coins(USER)], [MINT_A])

    def test_a2_newer_prompt_takes_over_and_alerts_prompt_does_not_linger(self):
        import dm_waiting
        import guided_tools
        self.subscribe()
        PA.on_callback(self.B, tap(USER, "alerts:add"))
        self.assertTrue(self.waiting())
        guided_tools.end_prompts(bot, USER)          # another tool opens its prompt
        dm_waiting.set_waiting(USER, "walletcheck", 600)
        self.assertFalse(self.waiting())
        dm_waiting.clear(USER)
        self.assertNotEqual(self.route(USER, MINT_A), "alerts")
        self.assertEqual(PA.coins(USER), [])

    def test_a3_slash_cancel_clears_prompt(self):
        self.subscribe()
        PA.on_callback(self.B, tap(USER, "alerts:add"))
        self.assertTrue(self.waiting())
        self.assertEqual(self.route(USER, "/cancel"), "alerts")
        self.assertFalse(self.waiting())
        import dm_waiting
        self.assertIsNone(dm_waiting.current(USER))

    def test_a3_guided_cancel_also_clears_prompt_after_restart(self):
        import dm_waiting
        import guided_tools
        self.subscribe()
        PA.on_callback(self.B, tap(USER, "alerts:add"))
        dm_waiting.clear(USER)   # in-memory state lost on restart; saved flag remains
        self.assertTrue(self.waiting())
        guided_tools.handle_private(bot, dm(USER, "/cancel"))
        self.assertFalse(self.waiting())

    def test_a4_delivery_rechecks_mode_preferences_and_coins(self):
        now = noon_ts()
        self.frozen(now - 7200)
        self.posted({})
        self.subscribe()
        self.add(coin=MINT_A)
        self.clock[0] = now
        PA.MARKET_FN = lambda mints: {MINT_A: pair(pc1=-25.0)}
        cands = PA.collect(self.B, now)
        self.assertTrue(cands)
        self.cfg["mode"] = "admins"
        self.assertEqual(PA.deliver(self.B, cands, now, dry=True), [])
        self.cfg["mode"] = "public"
        PA.on_callback(self.B, tap(USER, "alerts:t:moves"))
        self.assertEqual(PA.deliver(self.B, cands, now, dry=True), [])
        PA.on_callback(self.B, tap(USER, "alerts:t:moves"))
        PA.on_callback(self.B, tap(USER, "alerts:rm:" + MINT_A))
        self.assertEqual(PA.deliver(self.B, cands, now, dry=True), [])

    def test_a5_shared_cooldown_across_move_types(self):
        now = noon_ts()
        self.frozen(now - 7200)
        self.posted({})
        self.subscribe()
        self.add(coin=MINT_A)
        PA.MARKET_FN = lambda mints: {MINT_A: pair(pc1=-25.0)}
        self.assertEqual(len(self.cycle(now)), 1)
        PA.MARKET_FN = lambda mints: {MINT_A: pair(pc24=-45.0)}
        self.assertEqual(self.cycle(now + 600), [])
        PA.MARKET_FN = lambda mints: {MINT_A: pair(h1=100.0, h24=24100.0)}
        self.assertEqual(self.cycle(now + 1200), [])
        PA.MARKET_FN = lambda mints: {MINT_A: pair(pc1=-25.0)}
        self.assertEqual(len(self.cycle(now + 21600 + 1)), 1)

    def test_a6_rate_limit_and_transactional_coin_limit(self):
        self.cfg["lookup_cooldown_seconds"] = 5
        self.cfg["action_cooldown_seconds"] = 2
        self.subscribe()
        PA._rate.clear()
        PA.on_callback(self.B, tap(USER, "alerts:add"))
        PA.handle_private(self.B, dm(USER, "$CCAT"))
        self.assertEqual(len(PA.coins(USER)), 1)
        PA._rate.pop((USER, "tap"), None)
        PA.on_callback(self.B, tap(USER, "alerts:add"))
        PA.handle_private(self.B, dm(USER, MINT_B))
        self.assertEqual(len(PA.coins(USER)), 1)
        self.assertTrue(any("few seconds" in x["text"] for x in self.B.sent[-2:]), self.B.sent[-2:])
        self.cfg["max_coins"] = 1
        PA._rate.clear()
        self.assertFalse(PA.add_coin(self.B, USER, MINT_B))
        self.assertEqual(len(PA.coins(USER)), 1)

    def test_a8_quiet_hours_rechecked_at_delivery(self):
        import datetime
        before = datetime.datetime(2026, 12, 30, 21, 59, tzinfo=PA.TZ).timestamp()
        after = datetime.datetime(2026, 12, 30, 22, 1, tzinfo=PA.TZ).timestamp()
        self.frozen(before - 7200)
        self.posted({})
        self.subscribe()
        self.add(coin=MINT_A)
        PA.MARKET_FN = lambda mints: {MINT_A: pair(pc1=-25.0)}
        self.clock[0] = before
        cands = PA.collect(self.B, before)
        self.assertTrue(cands)
        self.clock[0] = after
        self.assertEqual(PA.deliver(self.B, cands, before, dry=True), [])

    def test_a9_fingerprint_dedupe_and_resubscribe_ignores_old_flags(self):
        now = noon_ts()
        self.frozen(now - 7200)
        self.posted({})
        self.subscribe()
        self.add(coin=MINT_A)
        self.cycle(now - 3600)   # baseline
        self.posted({MINT_A: {"symbol": "CCAT", "ts": now - 60, "fingerprint": "fp1"}})
        self.assertEqual(len(self.cycle(now)), 1)
        self.posted({MINT_A: {"symbol": "CCAT", "ts": now - 30, "fingerprint": "fp1"}})
        self.assertEqual(self.cycle(now + 60), [])
        PA.on_callback(self.B, tap(USER, "alerts:off"))
        self.posted({MINT_A: {"symbol": "CCAT", "ts": now + 100, "fingerprint": "fp2"}})
        self.clock[0] = now + 200
        PA.on_callback(self.B, tap(USER, "alerts:on"))
        self.assertEqual(self.cycle(now + 300), [])

    def test_a9_baseline_set_without_users(self):
        now = noon_ts()
        self.frozen(now)
        self.posted({})
        PA.run_cycle(self.B, dry=True)
        self.assertIsNotNone(PA.state_get("rf_base"))

    def test_a10_fng_not_sent_to_later_subscriber(self):
        now = noon_ts()
        self.frozen(now - 7200)
        self.posted({})
        self.subscribe(ADMIN)
        PA.FNG_FN = lambda: [(50, now)]
        self.cycle(now)
        PA.FNG_FN = lambda: [(20, now)]
        self.clock[0] = now
        cands = PA.collect(self.B, now)
        self.assertIn(ADMIN, cands)
        self.clock[0] = now + 60
        self.subscribe(USER)
        self.clock[0] = now + 120
        sent = PA.run_cycle(self.B, dry=True)
        self.assertEqual([u for u, _t in sent], [ADMIN])

    def test_a11_bad_timestamps_and_pairs_do_not_abort(self):
        now = noon_ts()
        self.frozen(now - 7200)
        self.posted({MINT_B: {"symbol": "HODL", "ts": float("nan")}, MINT_A: {"symbol": "CCAT", "ts": 1e300}})
        self.assertEqual(PA.load_posted(), {})
        self.subscribe()
        self.add(coin=MINT_A)
        PA.MARKET_FN = lambda mints: {MINT_A: {"priceChange": "bad", "volume": 5}}
        self.assertEqual(self.cycle(now), [])

    def test_a12_bad_config_falls_back(self):
        self.p.stop()
        real = PA.cfg
        with mock.patch("builtins.open", mock.mock_open(read_data=json.dumps({"personal_alerts": {
                "mode": "public", "max_per_day": "lots", "quiet_start_hour": 99, "max_coins": -3}}))):
            c = real()
        self.assertEqual(c["max_per_day"], PA.DEFAULTS["max_per_day"])
        self.assertEqual(c["quiet_start_hour"], 22)
        self.assertEqual(c["max_coins"], 10)
        self.p.start()

    def test_a13_member_can_stop_when_admins_only(self):
        self.subscribe()
        self.cfg["mode"] = "admins"
        self.assertTrue(PA.handle_private(self.B, dm(USER, "/alerts stop")))
        self.assertEqual(PA.get_user(USER)["subscribed"], 0)
        self.cfg["mode"] = "public"
        self.subscribe()
        self.cfg["mode"] = "off"
        PA.on_callback(self.B, tap(USER, "alerts:off"))
        self.assertEqual(PA.get_user(USER)["subscribed"], 0)

    def test_a15_db_private_and_delete_on_stop(self):
        self.subscribe()
        self.add()
        self.assertEqual(os.stat(PA.DB_PATH).st_mode & 0o077, 0)
        PA.on_callback(self.B, tap(USER, "alerts:off"))
        self.assertIn("alerts:forget", buttons(self.B.sent[-1]["markup"]))
        PA.on_callback(self.B, tap(USER, "alerts:forget"))
        self.assertEqual(PA.coins(USER), [])

    def test_a16_panel_mentions_red_flag_exception(self):
        PA.handle_private(self.B, dm(USER, "/alerts"))
        self.assertIn("only Red Flag alerts are sent", self.B.sent[-1]["text"])

    def test_c1_added_address_keeps_requested_mint(self):
        old = PA.RESOLVE_FN
        PA.RESOLVE_FN = None
        try:
            import cooling_off_tg as CO
            p = {"chainId": "solana", "baseToken": {"address": MINT_B, "symbol": "HODL"},
                 "quoteToken": {"address": MINT_A, "symbol": "CCAT"}}
            with mock.patch.object(CO, "resolve", return_value=(p, MINT_B)):
                self.assertEqual(PA.resolve_coin("address", MINT_A)[0], MINT_A)
        finally:
            PA.RESOLVE_FN = old



PAIR_P = "PaiR2222222222222222222222222222222222222222"
TOKEN_T = "ToKn3333333333333333333333333333333333333333"
WSOL = "So11111111111111111111111111111111111111112"


class TestN1PairLinks(Base):
    """Kepler #2 fix check Dec 30 2026: N1 (DexScreener pair link) and N2."""

    def _routes(self, routes):
        import cooling_off_tg as CO
        calls = []

        def fake(url):
            calls.append(url)
            for k, v in routes.items():
                if k in url:
                    return json.dumps(v)
            raise OSError("no fixture " + url)
        CO.clear_cache()
        return CO, fake, calls

    def _pair(self):
        return {"chainId": "solana", "pairAddress": PAIR_P,
                "baseToken": {"address": TOKEN_T, "symbol": "DOGX"},
                "quoteToken": {"address": WSOL, "symbol": "SOL"},
                "liquidity": {"usd": 50000}, "volume": {"h1": 10, "h24": 1000}, "priceChange": {"h1": 0, "h24": 0}}

    def test_n1_dexscreener_pair_link_saves_base_token(self):
        old = PA.RESOLVE_FN
        PA.RESOLVE_FN = None
        try:
            CO, fake, calls = self._routes({"tokens/" + PAIR_P: {"pairs": []},
                                            "pairs/solana/" + PAIR_P: {"pairs": [self._pair()]}})
            kind, val = PA.parse_coin("https://dexscreener.com/solana/" + PAIR_P)
            self.assertEqual((kind, val), ("address", PAIR_P))
            with mock.patch.object(CO, "FETCH_FN", fake):
                self.assertEqual(PA.resolve_coin(kind, val), (TOKEN_T, "DOGX"))
            self.assertTrue(any("pairs/solana/" + PAIR_P in c for c in calls), calls)
        finally:
            PA.RESOLVE_FN = old

    def test_n1_pair_link_added_coin_is_base_token(self):
        old = PA.RESOLVE_FN
        PA.RESOLVE_FN = None
        try:
            CO, fake, _calls = self._routes({"tokens/" + PAIR_P: {"pairs": []},
                                             "pairs/solana/" + PAIR_P: {"pair": self._pair(), "pairs": None}})
            with mock.patch.object(CO, "FETCH_FN", fake):
                PA.add_coin(self.B, USER, "https://dexscreener.com/solana/" + PAIR_P)
            self.assertEqual([c["mint"] for c in PA.coins(USER)], [TOKEN_T])
        finally:
            PA.RESOLVE_FN = old

    def test_n1_token_address_and_quote_token_still_kept(self):
        old = PA.RESOLVE_FN
        PA.RESOLVE_FN = None
        try:
            CO, fake, _calls = self._routes({"tokens/" + TOKEN_T: {"pairs": [self._pair()]},
                                             "tokens/" + WSOL: {"pairs": [self._pair()]}})
            with mock.patch.object(CO, "FETCH_FN", fake):
                self.assertEqual(PA.resolve_coin("address", TOKEN_T), (TOKEN_T, "DOGX"))
                self.assertEqual(PA.resolve_coin("address", WSOL)[0], WSOL)   # quote token: keep what was sent (C1)
        finally:
            PA.RESOLVE_FN = old

    def test_n1_pair_with_bad_base_is_not_saved(self):
        old = PA.RESOLVE_FN
        PA.RESOLVE_FN = None
        try:
            import cooling_off_tg as CO
            p = dict(self._pair(), baseToken={"address": "not-a-mint", "symbol": "X"})
            with mock.patch.object(CO, "resolve", return_value=(p, "not-a-mint")):
                with self.assertRaises(CO.NotFound):
                    PA.resolve_coin("address", PAIR_P)
        finally:
            PA.RESOLVE_FN = old

if __name__ == "__main__":
    unittest.main(verbosity=2)
