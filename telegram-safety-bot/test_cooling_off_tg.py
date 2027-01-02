#!/usr/bin/env python3
"""Cooling-Off Check (/coolingoff) tests. Offline fixtures, dry-run, temp state, no network."""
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
import cooling_off_tg as C  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="cooling_off_")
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
WIF = "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
NOW = time.time() * 1000


def pair(addr=WIF, h1=1000.0, h24=24000.0, pc1=-0.5, pc6=-1.0, pc24=2.0, liq=100000.0, age_h=1000.0, sym="WIF", name="dogwifhat"):
    return {"chainId": "solana", "pairAddress": "P" + addr[:6], "dexId": "raydium",
            "baseToken": {"address": addr, "symbol": sym, "name": name},
            "quoteToken": {"address": "So11111111111111111111111111111111111111112", "symbol": "SOL"},
            "volume": {"h1": h1, "h24": h24}, "priceChange": {"h1": pc1, "h6": pc6, "h24": pc24},
            "liquidity": {"usd": liq}, "pairCreatedAt": NOW - age_h * 3600_000}


ROUTES = {}


def fake_fetch(url):
    CALLS.append(url)
    for key, val in ROUTES.items():
        if key in url:
            if isinstance(val, Exception):
                raise val
            return json.dumps(val)
    raise OSError("no fixture for " + url)


class Base(unittest.TestCase):
    def setUp(self):
        C.FETCH_FN = fake_fetch
        C.clear_cache()
        C.COOL.clear()
        CALLS.clear()
        ROUTES.clear()
        ROUTES["tokens/" + WIF] = {"pairs": [pair()]}
        ROUTES["tokens/v2/search"] = [{"id": WIF, "symbol": "$WIF", "name": "dogwifhat", "liquidity": 3000000}]


class Unit(Base):
    def test_parse_input(self):
        self.assertEqual(C.parse_input(""), ("empty", ""))
        self.assertEqual(C.parse_input(WIF), ("address", WIF))
        self.assertEqual(C.parse_input("$wif"), ("ticker", "WIF"))
        self.assertEqual(C.parse_input("https://dexscreener.com/solana/" + WIF), ("address", WIF))
        self.assertEqual(C.parse_input("hello world!")[0], "bad")

    def test_cooling_off_price_calm(self):
        # earlier hourly average = (24000-400)/23 = 1026; last hour 400 -> 39%
        ROUTES["tokens/" + WIF] = {"pairs": [pair(h1=400.0, h24=24000.0)]}
        t = C.answer("WIF")
        self.assertIn("Trading is cooling off, even though the price looks calm.", t)
        self.assertIn("Last hour vs that average: 39%", t)

    def test_cooling_off_price_moving(self):
        ROUTES["tokens/" + WIF] = {"pairs": [pair(h1=400.0, pc1=-8.0)]}
        self.assertIn("Trading is cooling off, and the price is moving.", C.answer(WIF))

    def test_steady_and_picking_up(self):
        ROUTES["tokens/" + WIF] = {"pairs": [pair(h1=1000.0)]}
        self.assertIn("Trading looks steady", C.answer(WIF))
        C.clear_cache()
        ROUTES["tokens/" + WIF] = {"pairs": [pair(h1=3000.0, h24=26000.0)]}
        self.assertIn("picking up", C.answer(WIF))

    def test_too_new_and_too_little(self):
        ROUTES["tokens/" + WIF] = {"pairs": [pair(age_h=5.0)]}
        self.assertIn("less than a day old", C.answer(WIF))
        C.clear_cache()
        ROUTES["tokens/" + WIF] = {"pairs": [pair(h1=1.0, h24=50.0)]}
        self.assertIn("too little trading", C.answer(WIF))

    def test_bad_data_unknown(self):
        for bad in (pair(h1=30000.0, h24=24000.0), pair(h1=-1.0), {"chainId": "solana", "baseToken": {"address": WIF}}):
            C.clear_cache()
            ROUTES["tokens/" + WIF] = {"pairs": [bad]}
            self.assertEqual(C.answer(WIF), C.UNKNOWN, bad)

    def test_missing_price_change_not_called_calm(self):
        p = pair(h1=400.0)
        p["priceChange"] = {"h24": 1.0}
        ROUTES["tokens/" + WIF] = {"pairs": [p]}
        t = C.answer(WIF)
        # C2 (Kepler #2, Dec 30 2026): missing price change is "unknown", not "moving"
        self.assertIn("Trading is cooling off. The price change is unknown", t)
        self.assertNotIn("the price is moving", t)
        self.assertIn("1h unknown", t)

    def test_dead_copycat_pair_not_chosen(self):
        dead = pair(addr=BONK, liq=9000000.0, sym="WIF")
        dead["volume"] = {"h24": 0.63}
        ROUTES["tokens/" + WIF] = {"pairs": [dead, pair(h1=400.0)]}
        self.assertIn("cooling off, even though", C.answer(WIF))

    def test_ambiguous_ticker_lists_addresses(self):
        ROUTES["tokens/v2/search"] = [{"id": WIF, "symbol": "WIF", "name": "dogwifhat", "liquidity": 100},
                                      {"id": BONK, "symbol": "$WIF", "name": "copy", "liquidity": 80}]
        t = C.answer("WIF")
        self.assertIn("More than one Solana coin", t)
        self.assertIn(BONK, t)

    def test_not_found(self):
        ROUTES["tokens/v2/search"] = []
        self.assertIn("couldn't find that coin", C.answer("ZZZZ"))

    def test_fetch_failure_unknown_and_cached(self):
        ROUTES["tokens/" + WIF] = OSError("down")
        self.assertEqual(C.answer(WIF), C.UNKNOWN)
        n = len(CALLS)
        self.assertEqual(C.answer(WIF), C.UNKNOWN)
        self.assertEqual(len(CALLS), n)

    def test_url_checks(self):
        self.assertTrue(C._ok_url(C.TOKEN_URL % WIF))
        self.assertTrue(C._ok_url(C.JUP_URL % "WIF"))
        for bad in ("http://api.dexscreener.com/x", "https://evil.example/x", "https://api.dexscreener.com:444/x",
                    "https://u:p@api.dexscreener.com/x"):
            self.assertFalse(C._ok_url(bad), bad)

    def test_empty_shows_usage_and_bad_input(self):
        self.assertIn("Send /coolingoff", C.answer(""))
        self.assertIn("Send a Solana token address", C.answer("what is this?"))
        self.assertEqual(CALLS, [])

    def test_live_mode_admins_and_never_exempt(self):
        self.assertIn(C.mode(), ("admins", "public"))   # public since Dec 30 2026 after Kepler #2 notes were fixed
        self.assertFalse(C.MOD_EXEMPT)
        self.assertFalse(C.mod_input_ok(WIF))


_uid = [997000]


def send_msg(text, private=False, privileged=False):
    _uid[0] += 1
    uid = _uid[0]
    acts, sent = [], []
    m = {"message_id": uid, "from": {"id": uid, "first_name": "t"},
         "chat": {"id": uid if private else bot.CHAT_ID, "type": "private" if private else "supergroup"},
         "text": text, "date": int(time.time())}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    with mock.patch.object(bot, "is_privileged", return_value=privileged), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why)) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api")) or {"ok": True, "result": {}}):
        bot.process({}, {"update_id": uid, "message": m})
    return acts, sent


def _moderated(acts):
    return sorted(a[0] for a in acts if a[0] in ("deleteMessage", "banChatMember"))


class Integration(Base):
    def test_admin_command_answers(self):
        acts, sent = send_msg("/coolingoff WIF", privileged=True)
        self.assertEqual(_moderated(acts), [])
        self.assertTrue(any("Cooling-Off Check" in t for _, t in sent), sent)

    def test_non_admin_gets_nothing_in_admins_mode(self):
        with mock.patch.object(C, "mode", return_value="admins"):
            acts, sent = send_msg("/coolingoff WIF")
        self.assertFalse(any("Cooling-Off Check" in t for _, t in sent), sent)
        self.assertEqual(CALLS, [])

    def test_non_admin_gets_answer_in_public_mode(self):
        with mock.patch.object(C, "mode", return_value="public"):
            acts, sent = send_msg("/coolingoff WIF")
        self.assertTrue(any("Cooling-Off Check" in t for _, t in sent), sent)

    def test_command_never_shields_scam_phrases_or_links(self):
        for inp in ("dm me for support", "connect your wallet to claim", "https://claim-free-airdrop.example/connect"):
            alone, _ = send_msg(inp)
            acts, sent = send_msg("/coolingoff " + inp)
            self.assertEqual(_moderated(acts), _moderated(alone), (inp, acts, alone))

    def test_pasted_secret_deleted_not_echoed(self):
        seed = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        for priv in (True, False):
            acts, sent = send_msg("/coolingoff " + seed, privileged=priv)
            # KEP-591: in the group, Group Scam Guard deletes a seed/key paste first (admins too) and warns
            # the poster by private DM (gsg_seed_notice_dm); no STOP reply is posted in the group.
            self.assertTrue(any(a[0] == "deleteMessage" and "gsg_seed" in str(a[1]) for a in acts), (priv, acts))
            self.assertTrue(any(a[0] == "sendMessage" and "gsg_seed_notice" in str(a[1]) for a in acts), (priv, acts))
            self.assertFalse(any("abandon" in repr(a) for a in acts), (priv, acts))
            self.assertFalse(any("abandon" in t for _, t in sent), sent)

    def test_menu_button_admins_only(self):
        import free_tools_menu as M
        patcher = mock.patch.object(C, "mode", return_value="admins")
        patcher.start()
        self.addCleanup(patcher.stop)
        for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
            self.assertNotIn("coolingoff:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
        texts = [b.get("text") for _c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                 if b.get("callback_data") == "coolingoff:open"]
        self.assertEqual(texts, ["\U0001F976 Cooling-Off Check"], texts)



class TestKepler2Dec30Notes(Base):
    """Kepler #2 review Dec 30 2026: C1 and C2."""

    def test_c1_quote_side_pair_not_reported_as_other_coin(self):
        p = pair(addr=BONK)
        p["quoteToken"] = {"address": WIF, "symbol": "WIF"}
        ROUTES["tokens/" + WIF] = {"pairs": [p]}
        t = C.answer(WIF)
        self.assertIn("only shows up as the other side", t)
        self.assertNotIn("Cooling-Off Check:", t)
        with self.assertRaises(C.QuoteOnly):
            C.resolve("address", WIF)

    def test_c1_base_pair_preferred_over_quote_pair(self):
        q = pair(addr=BONK, liq=9000000.0)
        q["quoteToken"] = {"address": WIF, "symbol": "WIF"}
        ROUTES["tokens/" + WIF] = {"pairs": [q, pair(h1=400.0)]}
        t = C.answer(WIF)
        self.assertIn("dogwifhat", t)
        self.assertIn("cooling off, even though", t)

    def test_c1_pair_fallback_requires_matching_pair_address(self):
        other = pair(addr=BONK)
        other["pairAddress"] = "DifferentPair111"
        ROUTES["tokens/" + WIF] = {"pairs": []}
        ROUTES["pairs/solana/" + WIF] = {"pairs": [other]}
        self.assertIn("couldn't find", C.answer(WIF))
        mine = pair()
        mine["pairAddress"] = WIF
        C.clear_cache()
        ROUTES["pairs/solana/" + WIF] = {"pairs": [mine]}
        self.assertIn("Cooling-Off Check:", C.answer(WIF))

    def test_c2_cooling_off_with_big_move_still_moving(self):
        ROUTES["tokens/" + WIF] = {"pairs": [pair(h1=400.0, pc1=-9.0)]}
        self.assertIn("the price is moving", C.answer(WIF))

    def test_c2_cooling_off_missing_6h_is_unknown_price(self):
        p = pair(h1=400.0)
        p["priceChange"] = {"h1": 0.5, "h24": 1.0}
        ROUTES["tokens/" + WIF] = {"pairs": [p]}
        self.assertIn("The price change is unknown", C.answer(WIF))



class TestC3C4(Base):
    """Kepler #2 fix check Dec 30 2026: C3 Jupiter fallback and C4 bounded failure cache."""

    def test_c3_jupiter_failure_falls_back_to_dexscreener_search(self):
        ROUTES["tokens/v2/search"] = OSError("jupiter down")
        ROUTES["dex/search"] = {"pairs": [pair()]}
        t = C.answer("WIF")
        self.assertIn("WIF", t)
        self.assertNotEqual(t, C.UNKNOWN)
        self.assertTrue(any("dex/search" in c for c in CALLS), CALLS)

    def test_c3_fallback_ambiguous_and_not_found(self):
        ROUTES["tokens/v2/search"] = OSError("jupiter down")
        ROUTES["tokens/" + BONK] = {"pairs": [pair(addr=BONK, sym="WIF")]}
        ROUTES["dex/search"] = {"pairs": [pair(liq=100000.0), pair(addr=BONK, sym="WIF", liq=90000.0)]}
        t = C.answer("WIF")
        self.assertIn("More than one Solana coin", t)
        ROUTES["dex/search"] = {"pairs": []}
        C.clear_cache()
        self.assertIn("couldn't find that coin", C.answer("ZZZZ"))

    def test_c3_jupiter_not_found_does_not_fall_back(self):
        ROUTES["tokens/v2/search"] = []
        ROUTES["dex/search"] = {"pairs": [pair()]}
        self.assertIn("couldn't find that coin", C.answer("WIF"))
        self.assertFalse(any("dex/search" in c for c in CALLS), CALLS)

    def test_c4_failure_cache_pruned_and_capped(self):
        C.clear_cache()
        now = time.time()
        with C._lock:
            for i in range(50):
                C._fail["old%d" % i] = now - C.PART_FAIL_TTL - 5
            for i in range(C.FAIL_MAX_ENTRIES + 20):
                C._mark_failed("k%d" % i)
        self.assertLessEqual(len(C._fail), C.FAIL_MAX_ENTRIES)
        self.assertFalse(any(k.startswith("old") for k in C._fail))
        with C._lock:
            C._fail["expired"] = now - C.PART_FAIL_TTL - 1
            self.assertFalse(C._recently_failed("expired"))
        self.assertNotIn("expired", C._fail)
        C.clear_cache()

if __name__ == "__main__":
    unittest.main(verbosity=2)
