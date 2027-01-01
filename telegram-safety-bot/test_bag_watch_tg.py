#!/usr/bin/env python3
"""Unit tests for Bag Watch (/bagwatch). Offline: network hooks are replaced."""
import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TMP = tempfile.mkdtemp(prefix="bagwatch_test_")
os.environ["BAG_WATCH_DB"] = os.path.join(TMP, "bw.sqlite")
import bag_watch_tg as BW  # noqa: E402

BW.SYNC = True
CFG = dict(BW.DEFAULTS, mode="public", holders_only=True)
BW.cfg = lambda: dict(CFG)

W1 = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
SEED = " ".join(["abandon"] * 11 + ["about"])   # standard BIP39 test vector, not a real wallet
M_A = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
M_B = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
M_DUST = "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R"
SOL = "So11111111111111111111111111111111111111112"


class FakeBot:
    DRY_RUN = False

    def __init__(self, admins=()):
        self.sent = []
        self.acts = []
        self.logs = []
        self.admins = set(admins)

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "why": why, "chat_id": chat_id, "markup": reply_markup})
        return {"ok": True}

    def act(self, method, why, **kw):
        self.acts.append((method, why, kw))
        return {"ok": True}

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def admin_ids(self):
        return self.admins

    def msg_thread(self, msg):
        return None

    def redact(self, s):
        return str(s)


def dm(uid, text):
    return {"message_id": 5, "from": {"id": uid}, "chat": {"id": uid, "type": "private"}, "text": text}


def holdings(wallet):
    return [
        {"mint": SOL, "symbol": "SOL", "amount": 3.0, "decimals": 9, "program": "native"},
        {"mint": M_A, "symbol": "BONK", "amount": 1_000_000.0, "decimals": 5, "program": "spl"},
        {"mint": M_B, "symbol": "JUP", "amount": 100.0, "decimals": 6, "program": "spl"},
        {"mint": M_DUST, "symbol": "RAY", "amount": 0.001, "decimals": 6, "program": "spl"},
        {"mint": "SpamSpamSpamSpamSpamSpamSpamSpamSpamSpam111", "symbol": "CLAIM AIRDROP", "amount": 5, "decimals": 0, "program": "spl"},
    ]


MARKET = {
    SOL: {"price": 150.0, "liq": 1e9, "vol24": 1e9, "txns24": 1e6, "symbol": "SOL", "found": True},
    M_A: {"price": 0.00002, "liq": 200000.0, "vol24": 300000.0, "txns24": 12000, "symbol": "BONK", "found": True},
    M_B: {"price": 1.0, "liq": 500000.0, "vol24": 900000.0, "txns24": 5000, "symbol": "JUP", "found": True},
    M_DUST: {"price": 0.5, "liq": 1000.0, "vol24": 10.0, "txns24": 1, "symbol": "RAY", "found": True},
}


def market(mints):
    return {m: dict(MARKET.get(m, {"found": False, "price": None, "liq": None})) for m in mints}


RUG = {"ok": True, "mint_auth": "", "freeze_auth": "", "conc": 20.0}


def reset():
    if os.path.exists(BW.DB_PATH):
        os.remove(BW.DB_PATH)
    BW._cool.clear()
    BW._db_ready.clear()
    BW._rug_cache.clear()
    BW.CLOCK = time.time
    BW.GT_FN = None
    BW.HOLDINGS_FN = holdings
    BW.MARKET_FN = market
    BW.RUG_FN = lambda m: dict(RUG)
    BW.CCAT_FN = lambda w: 5_000_000
    CFG.update(mode="public", holders_only=True)


class T(unittest.TestCase):
    def setUp(self):
        reset()

    def test_prompt_and_deep_link(self):
        b = FakeBot()
        self.assertTrue(BW.handle_private(b, dm(1, "/start bagwatch")))
        self.assertIn("PUBLIC", b.sent[-1]["text"])
        self.assertTrue(BW.user_state(1)["awaiting_until"] > 0)

    def test_bare_address_after_prompt_starts(self):
        b = FakeBot()
        BW.handle_private(b, dm(1, "/start bagwatch"))
        self.assertTrue(BW.handle_private(b, dm(1, W1)))
        st = BW.user_state(1)
        self.assertEqual(st["wallet"], W1)
        self.assertEqual(st["active"], 1)
        mints = [c["mint"] for c in BW.watched_coins(1)]
        self.assertEqual(set(mints), {M_A, M_B})       # SOL skipped, dust + spam skipped
        self.assertIn("Bag Watch is on", b.sent[-1]["text"])

    def test_bare_address_without_prompt_ignored(self):
        b = FakeBot()
        self.assertFalse(BW.handle_private(b, dm(2, W1)))
        self.assertIsNone(BW.user_state(2))

    def test_command_with_address(self):
        b = FakeBot()
        self.assertTrue(BW.handle_private(b, dm(3, "/bagwatch " + W1)))
        self.assertEqual(BW.user_state(3)["active"], 1)

    def test_seed_refused_not_stored_deleted(self):
        b = FakeBot()
        BW.handle_private(b, dm(4, "/bagwatch"))
        self.assertTrue(BW.handle_private(b, dm(4, SEED)))
        self.assertIn("STOP", b.sent[-1]["text"])
        self.assertTrue(any(a[0] == "deleteMessage" for a in b.acts))
        st = BW.user_state(4)
        self.assertFalse(st and st.get("wallet"))
        self.assertNotIn("abandon", str(b.logs))
        b2 = FakeBot()
        BW.handle_private(b2, dm(5, "/bagwatch " + SEED))
        self.assertIn("STOP", b2.sent[-1]["text"])
        self.assertIsNone((BW.user_state(5) or {}).get("wallet"))

    def test_private_key_refused(self):
        b = FakeBot()
        key = "5" + "K" * 50
        BW.handle_private(b, dm(6, "/bagwatch"))
        BW.handle_private(b, dm(6, "4NMwxzmYj2uvHuq8xoqhY8RXg63KSVJM1DXkpbmkUY7YQWuoyQgFnnzn6yo3CMnqZasnNPNuAT2TLwQsCaKkUddp"))
        self.assertIn("STOP", b.sent[-1]["text"])
        self.assertIsNone((BW.user_state(6) or {}).get("wallet"))
        self.assertTrue(key)

    def test_non_holder_blocked(self):
        BW.CCAT_FN = lambda w: 10
        b = FakeBot()
        BW.handle_private(b, dm(7, "/bagwatch " + W1))
        self.assertIn("holder perk", b.sent[-1]["text"])
        self.assertFalse((BW.user_state(7) or {}).get("active"))

    def test_admin_exempt(self):
        BW.CCAT_FN = lambda w: 0
        b = FakeBot(admins={8})
        BW.handle_private(b, dm(8, "/bagwatch " + W1))
        self.assertEqual(BW.user_state(8)["active"], 1)

    def test_holder_rpc_fail_does_not_start(self):
        BW.CCAT_FN = lambda w: None
        b = FakeBot()
        BW.handle_private(b, dm(9, "/bagwatch " + W1))
        self.assertIn("try again", b.sent[-1]["text"])
        self.assertFalse((BW.user_state(9) or {}).get("active"))

    def test_stop(self):
        b = FakeBot()
        BW.handle_private(b, dm(10, "/bagwatch " + W1))
        BW.handle_private(b, dm(10, "/bagwatch stop"))
        self.assertIsNone(BW.user_state(10))          # review #1: the wallet row itself is gone
        self.assertEqual(BW.watched_coins(10), [])
        with BW.db() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM bw_users WHERE wallet=?", (W1,)).fetchone()[0], 0)

    def test_status(self):
        b = FakeBot()
        BW.handle_private(b, dm(11, "/bagwatch " + W1))
        BW.handle_private(b, dm(11, "/bagwatch status"))
        self.assertIn("Bag Watch is on", b.sent[-1]["text"])

    def test_other_commands_pass_through(self):
        b = FakeBot()
        self.assertFalse(BW.handle_private(b, dm(12, "/watchlist")))
        self.assertFalse(BW.handle_private(b, dm(12, "/start")))

    def test_off_mode(self):
        CFG["mode"] = "off"
        b = FakeBot()
        self.assertFalse(BW.handle_private(b, dm(13, "/bagwatch")))
        self.assertFalse(BW.is_on())

    def test_top_cap(self):
        coins = BW.select_coins(holdings(W1), market([SOL, M_A, M_B, M_DUST]), dict(CFG, max_coins=1))
        self.assertEqual(len(coins), 1)

    def _coin(self, **kw):
        base = {"user_id": 1, "mint": M_A, "symbol": "BONK", "base_liq": 100000.0, "base_vol": 50000.0,
                "mint_auth": "", "freeze_auth": "", "auth_known": 1, "base_conc": 20.0}
        base.update(kw)
        return base

    def test_detect_liq_drain(self):
        ev, upd = BW.detect(self._coin(), {"found": True, "liq": 50000.0, "vol24": 50000.0, "txns24": 900}, dict(RUG), CFG, {})
        self.assertIn("liq", [e[0] for e in ev])

    def test_detect_volume_dry(self):
        ev, _ = BW.detect(self._coin(), {"found": True, "liq": 100000.0, "vol24": 2000.0, "txns24": 30}, dict(RUG), CFG, {})
        self.assertIn("volume", [e[0] for e in ev])

    def test_detect_authority_on(self):
        rc = dict(RUG, freeze_auth=W1)
        ev, _ = BW.detect(self._coin(), {"found": True, "liq": 100000.0, "vol24": 50000.0, "txns24": 900}, rc, CFG, {})
        self.assertIn("freeze_auth", [e[0] for e in ev])

    def test_detect_authority_revoked_silent(self):
        ev, upd = BW.detect(self._coin(mint_auth=W1), {"found": True, "liq": 100000.0, "vol24": 50000.0}, dict(RUG), CFG, {})
        self.assertNotIn("mint_auth", [e[0] for e in ev])
        self.assertEqual(upd["mint_auth"], "")

    def test_detect_concentration(self):
        ev, _ = BW.detect(self._coin(), {"found": True, "liq": 100000.0, "vol24": 50000.0}, dict(RUG, conc=35.0), CFG, {})
        self.assertIn("conc", [e[0] for e in ev])

    def test_cooldown_and_worse(self):
        now = BW.CLOCK()
        mk = {"found": True, "liq": 50000.0, "vol24": 50000.0}
        ev, _ = BW.detect(self._coin(), mk, dict(RUG), CFG, {"liq": (now - 60, 50.0)})
        self.assertNotIn("liq", [e[0] for e in ev])
        ev, _ = BW.detect(self._coin(), {"found": True, "liq": 20000.0, "vol24": 50000.0}, dict(RUG), CFG, {"liq": (now - 60, 50.0)})
        self.assertIn("liq", [e[0] for e in ev])
        ev, _ = BW.detect(self._coin(), mk, dict(RUG), CFG, {"liq": (now - 7 * 3600, 50.0)})
        self.assertIn("liq", [e[0] for e in ev])

    def test_cycle_sends_dm_once(self):
        b = FakeBot()
        BW.handle_private(b, dm(20, "/bagwatch " + W1))
        BW.run_cycle(b)                      # baseline
        self.assertEqual([s for s in b.sent if s["why"] == "bag_watch_alert"], [])
        BW.MARKET_FN = lambda ms: {m: dict(market([m])[m], liq=(market([m])[m].get("liq") or 0) * 0.3) for m in ms}
        sent = BW.run_cycle(b)
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][0], 20)
        self.assertIn("lost", sent[0][1])
        self.assertEqual(BW.run_cycle(b), [])   # cooldown, not worse

    def test_group_points_to_dm(self):
        b = FakeBot()
        msg = {"message_id": 9, "from": {"id": 30}, "chat": {"id": -1, "type": "supergroup"}, "text": "/bagwatch"}
        self.assertTrue(BW.handle_group(b, {}, msg, "bagwatch", ""))
        self.assertIn("start=bagwatch", str(b.sent[-1]["markup"]))

    def test_menu_button(self):
        self.assertEqual(BW.MENU_BUTTON["callback_data"], "bagwatch:open")
        self.assertNotIn("url", BW.MENU_BUTTON)      # keeps the /tools URL-button count unchanged
        self.assertIn("Watch My Bags", BW.MENU_BUTTON["text"])

    def test_menu_tap_opens_dm(self):
        b = FakeBot()
        BW.on_menu_callback(b, {"id": "cb1", "from": {"id": 40}, "message": {"message_id": 3}})
        a = [x for x in b.acts if x[0] == "answerCallbackQuery"]
        self.assertEqual(a[0][2].get("url"), BW.DEEP_LINK)
        self.assertEqual(b.sent, [])

    def test_menu_tap_fallback_link(self):
        class NoUrl(FakeBot):
            def act(self, method, why, **kw):
                self.acts.append((method, why, kw))
                return {"ok": "url" not in kw}
        b = NoUrl()
        BW.on_menu_callback(b, {"id": "cb2", "from": {"id": 41}, "message": {"message_id": 3}})
        self.assertIn(BW.DEEP_LINK, str(b.sent[-1]["markup"]))

    def test_summarize_rug_excludes_pools(self):
        d = {"mint": M_A, "mintAuthority": None, "freezeAuthority": None,
             "markets": [{"liquidityA": "POOL1", "liquidityB": "POOL2"}],
             "topHolders": [{"address": "POOL1", "owner": "X", "pct": 60}, {"address": "a", "owner": "o1", "pct": 10},
                            {"address": "b", "owner": "o2", "pct": 5}],
             "knownAccounts": {}}
        s = BW.summarize_rug(d)
        self.assertEqual(s["conc"], 15.0)


    def test_authority_object_normalized(self):
        d = {"mint": M_A, "mintAuthority": {"lamports": 1, "owner": "prog"}, "freezeAuthority": {"lamports": 1},
             "token": {"mintAuthority": W1, "freezeAuthority": None}, "topHolders": [], "markets": []}
        s = BW.summarize_rug(d)
        self.assertEqual(s["mint_auth"], W1)
        self.assertEqual(s["freeze_auth"], "")


def clock(t):
    BW.CLOCK = lambda: t[0]


def watch(b, uid, wallet=W1):
    BW.handle_private(b, dm(uid, "/bagwatch " + wallet))
    return BW.user_state(uid)


def alerts_sent(b):
    return [x for x in b.sent if x["why"] == "bag_watch_alert"]


def crash_market(factor):
    return lambda ms: {m: dict(market([m])[m], liq=(market([m])[m].get("liq") or 0) * factor) for m in ms}


class Review1(unittest.TestCase):
    """Dec 29 2026: regression tests for Kepler #2's Bag Watch review (findings 1-21)."""

    def setUp(self):
        reset()

    def test_01_v1_inactive_wallets_cleaned(self):
        with BW.db() as con:
            con.execute("INSERT INTO bw_users(user_id, wallet, active) VALUES (77, ?, 0)", (W1,))
        BW._db_ready.clear()
        with BW.db() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM bw_users WHERE wallet IS NOT NULL AND active=0").fetchone()[0], 0)
            self.assertEqual(con.execute("PRAGMA secure_delete").fetchone()[0], 1)
        self.assertEqual(os.stat(BW.DB_PATH).st_mode & 0o777, 0o600)    # review #19

    def test_02_stop_during_refresh_and_cycle(self):
        b = FakeBot()
        t = [1000.0]
        clock(t)
        watch(b, 50)
        t[0] += 4000                                     # holdings refresh due

        def stop_midway(w):
            BW.stop_watch(50)
            return holdings(w)
        BW.HOLDINGS_FN = stop_midway
        BW.run_cycle(b)
        self.assertEqual(BW.watched_coins(50), [])
        self.assertIsNone(BW.user_state(50))
        # stop while a cycle is checking coins: no alert, no alert records
        reset()
        clock(t)
        watch(b, 51)
        BW.run_cycle(b)
        BW.MARKET_FN = crash_market(0.3)
        BW.RUG_FN = lambda m: (BW.stop_watch(51), dict(RUG))[1]
        b.sent.clear()
        BW.run_cycle(b)
        self.assertEqual(alerts_sent(b), [])
        with BW.db() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM bw_alerts WHERE user_id=51").fetchone()[0], 0)

    def test_02_wallet_switch_during_refresh(self):
        b = FakeBot()
        t = [1000.0]
        clock(t)
        watch(b, 52)
        t[0] += 4000
        W2 = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"
        other = {"done": False}

        def switch(w):
            if not other["done"]:
                other["done"] = True
                BW.HOLDINGS_FN = lambda w2: [holdings(w2)[2]]   # new wallet holds only JUP
                BW.start_watch(52, W2, False)
            return holdings(w)
        BW.HOLDINGS_FN = switch
        BW.refresh_holdings(dict(CFG), t[0])
        self.assertEqual(BW.user_state(52)["wallet"], W2)
        self.assertEqual({c["mint"] for c in BW.watched_coins(52)}, {M_B})

    def test_03_failed_delivery_retried_and_429_does_not_pause(self):
        class Flaky(FakeBot):
            fails = 3

            def send(self, text, why, **kw):
                if why == "bag_watch_alert" and self.fails > 0:
                    self.fails -= 1
                    return {"ok": False, "error_code": 429, "parameters": {"retry_after": 5}}
                return FakeBot.send(self, text, why, **kw)
        b = Flaky()
        t = [1000.0]
        clock(t)
        watch(b, 53)
        BW.run_cycle(b)
        BW.MARKET_FN = crash_market(0.3)
        for _ in range(3):
            self.assertEqual(BW.run_cycle(b), [])
            t[0] += 10
        self.assertEqual(BW.user_state(53)["paused"], 0)
        sent = BW.run_cycle(b)
        self.assertEqual(len(sent), 1)
        self.assertIn("lost", sent[0][1])
        self.assertEqual(BW.stats()["queued"], 0)

    def test_03_blocked_bot_pauses_after_three(self):
        class Blocked(FakeBot):
            def send(self, text, why, **kw):
                if why == "bag_watch_alert":
                    return {"ok": False, "error_code": 403, "description": "Forbidden: bot was blocked by the user"}
                return FakeBot.send(self, text, why, **kw)
        b = Blocked()
        t = [1000.0]
        clock(t)
        watch(b, 54)
        BW.run_cycle(b)
        BW.MARKET_FN = crash_market(0.3)
        for _ in range(8):
            BW.run_cycle(b)
            t[0] += 4000
            BW.HOLDINGS_FN = lambda w: holdings(w)
        st = BW.user_state(54)
        self.assertEqual((st["paused"], st["paused_reason"]), (1, "dm_failed"))
        b2 = FakeBot()
        BW.handle_private(b2, dm(54, "/bagwatch status"))
        self.assertIn("PAUSED", b2.sent[-1]["text"])

    def test_04_cycle_runs_in_background(self):
        b = FakeBot()
        watch(b, 55)
        BW.RUG_FN = lambda m: (time.sleep(0.5), dict(RUG))[1]
        BW.SYNC = False
        BW._last_cycle[0] = 0
        try:
            t0 = time.time()
            BW.maybe_cycle(b)
            self.assertLess(time.time() - t0, 0.3)
            self.assertIsNone(BW.maybe_cycle(b))       # one pass at a time
            for _ in range(50):
                if BW._cycle_lock.acquire(blocking=False):
                    BW._cycle_lock.release()
                    break
                time.sleep(0.1)
        finally:
            BW.SYNC = True

    def test_05_all_coins_get_checked(self):
        b = FakeBot()
        t = [1000.0]
        clock(t)
        mints = ["Mint%039d" % i for i in range(160)]
        BW.MARKET_FN = lambda ms: {m: {"price": 1.0, "liq": 50000.0, "vol24": 9000.0, "txns24": 100, "symbol": "X",
                                       "found": True} for m in ms}
        with BW.db() as con:
            for u in range(16):
                con.execute("INSERT INTO bw_users(user_id, wallet, active, holdings_at, gen) VALUES (?,?,1,?,1)", (100 + u, W1, t[0]))
                for k in range(10):
                    con.execute("INSERT INTO bw_coins(user_id, mint, symbol, value_usd) VALUES (?,?,?,?)",
                                (100 + u, mints[u * 10 + k], "X", 10.0))
        BW.run_cycle(b)
        t[0] += 300
        BW.run_cycle(b)
        with BW.db() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM bw_coins WHERE checked_at=0").fetchone()[0], 0)

    def test_06_long_alerts_split_not_trimmed(self):
        coin_events = []
        for i in range(10):
            coin = {"mint": "M%043d" % i}
            ev = [(k, 50.0, "x" * 300 + " " + k) for k in ("liq", "volume", "conc", "mint_auth", "freeze_auth")]
            coin_events.append((coin, ev))
        msgs = BW.split_alerts(coin_events)
        self.assertGreater(len(msgs), 1)
        for m in msgs:
            self.assertLessEqual(len(m.encode("utf-16-le")) // 2, BW.MAX_TG_UNITS)
        joined = "\n".join(msgs)
        for coin, _ in coin_events:
            self.assertIn(coin["mint"], joined)

    def test_07_rugged_coin_alerts_and_is_kept_on_refresh(self):
        b = FakeBot()
        t = [1000.0]
        clock(t)
        watch(b, 56)
        BW.run_cycle(b)
        t[0] += 4000
        dead = {"price": None, "liq": 10.0, "vol24": 0.0, "txns24": 0, "symbol": "BONK", "found": True}
        BW.MARKET_FN = lambda ms: {m: (dict(dead) if m == M_A else dict(MARKET.get(m, {"found": False}))) for m in ms}
        sent = BW.run_cycle(b)
        self.assertTrue(any("BONK" in x[1] and "lost" in x[1] for x in sent), sent)
        self.assertIn(M_A, [c["mint"] for c in BW.watched_coins(56)])
        # a failed market lookup on refresh keeps the coin
        t[0] += 4000
        BW.MARKET_FN = lambda ms: {m: ({"error": True} if m == M_A else dict(MARKET.get(m, {"found": False}))) for m in ms}
        BW.run_cycle(b)
        self.assertIn(M_A, [c["mint"] for c in BW.watched_coins(56)])

    def test_08_missing_fields_are_unknown(self):
        import requests

        class R:
            status_code = 200

            def json(self):
                return [{"chainId": "solana", "baseToken": {"address": M_A, "symbol": "BONK"}, "priceUsd": "0.1"}]
        old_get, old_fn = requests.get, BW.MARKET_FN
        requests.get = lambda *a, **k: R()
        BW.MARKET_FN = None
        try:
            mk = BW.fetch_market([M_A])[M_A]
        finally:
            requests.get, BW.MARKET_FN = old_get, old_fn
        self.assertIsNone(mk["liq"])
        self.assertIsNone(mk["vol24"])
        ev, _ = BW.detect({"symbol": "BONK", "base_liq": 100000.0, "base_vol": 50000.0, "auth_known": 1, "mint": M_A},
                          mk, None, CFG, {})
        self.assertEqual(ev, [])

    def test_08_coin_gone_alerts_after_two_misses(self):
        b = FakeBot()
        t = [1000.0]
        clock(t)
        watch(b, 57)
        BW.run_cycle(b)
        BW.GT_FN = lambda m: {"found": False, "confirmed_empty": True, "price": None, "liq": None}
        BW.MARKET_FN = lambda ms: {m: ({"found": False, "price": None, "liq": None} if m == M_A else dict(MARKET[m])) for m in ms}
        self.assertEqual(BW.run_cycle(b), [])
        t[0] += 300
        sent = BW.run_cycle(b)
        self.assertTrue(any("can't find ANY trading pool" in x[1] for x in sent), sent)

    def test_09_stable_baseline_keeps_measuring_from_peak(self):
        now = BW.CLOCK()
        coin = {"symbol": "X", "base_liq": 100000.0, "auth_known": 1}
        ev, upd = BW.detect(coin, {"found": True, "liq": 65000.0}, None, CFG, {})
        self.assertEqual([e[0] for e in ev], ["liq"])
        self.assertNotIn("base_liq", upd)                 # baseline not reset by the alert
        ev, _ = BW.detect(coin, {"found": True, "liq": 40000.0}, None, CFG, {"liq": (now - 60, 35.0)})
        self.assertEqual([e[0] for e in ev], ["liq"])      # 60% from the peak = 25 points worse

    def test_10_volume_rules(self):
        coin = {"symbol": "X", "base_vol": 10000.0, "auth_known": 1}
        ev, _ = BW.detect(coin, {"found": True, "vol24": 4000.0, "txns24": 3}, None, CFG, {})
        self.assertEqual([e[0] for e in ev], ["volume"])   # quiet (<=5 trades) and down 60% (>=50%): alert
        ev2, _ = BW.detect(coin, {"found": True, "vol24": 6000.0, "txns24": 3}, None, CFG, {})
        self.assertEqual(ev2, [])                           # quiet but only down 40%: documented rule, no alert
        ev3, _ = BW.detect(coin, {"found": True, "vol24": 1500.0, "txns24": 300}, None, CFG, {})
        self.assertEqual([e[0] for e in ev3], ["volume"])   # busy but down 85%: alert
        _, upd = BW.detect({"symbol": "X", "base_vol": 500.0, "auth_known": 1}, {"found": True, "vol24": 100000.0}, None, CFG, {})
        self.assertEqual(upd.get("base_vol"), 100000.0)   # low first baseline rises

    def test_11_admins_mode_checks_only_current_admins(self):
        b = FakeBot(admins={61})
        watch(b, 60)
        watch(b, 61)
        CFG["mode"] = "admins"
        BW.run_cycle(b)
        with BW.db() as con:
            checked = {r[0] for r in con.execute("SELECT DISTINCT user_id FROM bw_coins WHERE checked_at>0")}
        self.assertEqual(checked, {61})

    def test_12_valuable_coin_after_many_unpriced(self):
        junk = [{"mint": "Junk%040d" % i, "symbol": "J", "amount": 1.0, "decimals": 0, "program": "spl"} for i in range(150)]
        BW.HOLDINGS_FN = lambda w: junk + holdings(w)
        coins, err = BW.read_bags(W1, dict(CFG))
        self.assertIsNone(err)
        self.assertIn(M_B, [c["mint"] for c in coins])

    def test_14_secrets_anywhere_in_dm_deleted(self):
        b = FakeBot()
        cap = {"message_id": 7, "from": {"id": 70}, "chat": {"id": 70, "type": "private"}, "photo": [{}], "caption": SEED}
        self.assertTrue(BW.handle_private(b, cap))
        self.assertTrue(any(a[0] == "deleteMessage" for a in b.acts))
        CFG["mode"] = "off"
        b = FakeBot()
        self.assertTrue(BW.handle_private(b, dm(71, SEED)))   # no prompt, tool off: still deleted
        self.assertTrue(any(a[0] == "deleteMessage" for a in b.acts))

        class NoDelete(FakeBot):
            def act(self, method, why, **kw):
                return {"ok": False, "description": "message can't be deleted"}
        b = NoDelete()
        BW.guard_secret(b, dm(72, SEED))
        self.assertIn(("bag_watch_secret_delete", {"ok": False}), b.logs)

    def test_14_file_upload_refused_while_waiting(self):
        b = FakeBot()
        BW.handle_private(b, dm(73, "/bagwatch"))
        doc = {"message_id": 8, "from": {"id": 73}, "chat": {"id": 73, "type": "private"},
               "document": {"file_id": "f", "file_name": "id.json"}}
        self.assertTrue(BW.handle_private(b, doc))
        self.assertIn("don't send files", b.sent[-1]["text"])

    def test_15_group_admin_in_admins_mode(self):
        CFG["mode"] = "admins"
        b = FakeBot(admins={80})
        msg = {"message_id": 9, "from": {"id": 80}, "chat": {"id": -1, "type": "supergroup"}, "text": "/bagwatch"}
        self.assertTrue(BW.handle_group(b, {}, msg, "bagwatch", ""))
        b2 = FakeBot()
        msg2 = dict(msg, **{"from": {"id": 81}})
        self.assertFalse(BW.handle_group(b2, {}, msg2, "bagwatch", ""))

    def test_16_not_holder_anymore_deletes_and_tells(self):
        b = FakeBot()
        t = [1000.0]
        clock(t)
        watch(b, 82)
        t[0] += 4000
        BW.CCAT_FN = lambda w: 5
        BW.run_cycle(b)
        self.assertIsNone(BW.user_state(82))
        self.assertTrue(any("holder" in x["text"] and x["chat_id"] == 82 for x in b.sent))

    def test_17_ccat_malformed_is_unknown(self):
        self.assertIsNone(BW._sum_ccat({}))
        self.assertIsNone(BW._sum_ccat({"value": [{"account": {}}]}))
        ok = {"value": [{"account": {"data": {"parsed": {"info": {"tokenAmount": {"amount": "1500000000000", "decimals": 6}}}}}}]}
        self.assertEqual(BW._sum_ccat(ok), 1500000.0)
        self.assertEqual(BW._sum_ccat({"value": []}), 0.0)

    def test_18_cooldown_reply_not_silent(self):
        b = FakeBot()
        BW.handle_private(b, dm(83, "/bagwatch " + W1))
        BW.handle_private(b, dm(83, "/bagwatch " + W1))
        self.assertIn("One moment", b.sent[-1]["text"])

    def test_20_stables_skipped_and_owner_grouping(self):
        self.assertIn("2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo", BW.SKIP_MINTS)
        d = {"mint": M_A, "markets": [], "knownAccounts": {},
             "topHolders": [{"address": "a1", "owner": "o1", "pct": 4}, {"address": "a2", "owner": "o1", "pct": 4}] +
                           [{"address": "b%d" % i, "owner": "p%d" % i, "pct": 5} for i in range(10)]}
        self.assertEqual(BW.summarize_rug(d)["conc"], 53.0)   # o1 = 8% counts as one holder
        _, upd = BW.detect({"symbol": "X", "base_liq": 0.0, "auth_known": 1}, {"found": True, "liq": 5000.0}, None, CFG, {})
        self.assertEqual(upd.get("base_liq"), 5000.0)

    def test_21_stop_when_off_and_admin_slots(self):
        b = FakeBot()
        watch(b, 84)
        CFG["mode"] = "off"
        self.assertTrue(BW.handle_private(b, dm(84, "/bagwatch stop")))
        self.assertIsNone(BW.user_state(84))
        CFG.update(mode="public", max_users=1)
        try:
            watch(b, 85)
            b2 = FakeBot(admins={86})
            self.assertEqual(watch(b2, 86)["active"], 1)
        finally:
            CFG["max_users"] = 200


if __name__ == "__main__":
    unittest.main(verbosity=2)
