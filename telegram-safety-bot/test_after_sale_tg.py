#!/usr/bin/env python3
"""After-the-Sale Check (/aftersale) tests. Offline fixtures, dry-run, temp state, no network."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import sys
import time
import json
import unittest
from unittest import mock
from datetime import datetime, timezone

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
import after_sale_tg as A  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="after_sale_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")

A.SYNC = True
CALLS = []
FAIL = set()
OVERRIDE = {}


def ts(y, m, d):
    return int(datetime(y, m, d, tzinfo=timezone.utc).timestamp())


# SOL sold Nov 1 2026: up after 1 day, down after a week, up after a month.
PRICES = {
    ("solana", ts(2026, 11, 1)): 100.0,
    ("solana", ts(2026, 11, 2)): 110.0,
    ("solana", ts(2026, 11, 8)): 90.0,
    ("solana", ts(2026, 12, 1)): 120.0,
    ("bitcoin", ts(2026, 11, 1)): 100000.0,
    ("bitcoin", ts(2026, 11, 2)): 90000.0,
    ("bitcoin", ts(2026, 11, 8)): 80000.0,
    ("bitcoin", ts(2026, 12, 1)): 70000.0,
}


def fake_fetch(url):
    CALLS.append(url)
    path = url.split("coins.llama.fi/", 1)[1]
    if "fail" in FAIL:
        raise OSError("down")
    if path.startswith("prices/current/"):
        cid = path.split("/", 2)[2]
        coin = cid.split(":")[1]
        return {"coins": {cid: {"price": 105.0 if coin == "solana" else 65000.0, "symbol": "X",
                                "timestamp": int(time.time()), "confidence": 0.99}}}
    _, _, t, cid = path.split("/")
    coin = cid.split(":")[1]
    key = (coin, int(t))
    if key in OVERRIDE:
        return OVERRIDE[key]
    if key not in PRICES:
        return {"coins": {}}
    return {"coins": {cid: {"price": PRICES[key], "symbol": "X", "timestamp": int(t) + 5, "confidence": 0.99}}}


class Base(unittest.TestCase):
    def setUp(self):
        A.FETCH_FN = fake_fetch
        A.clear_cache()
        A.COOL.clear()
        CALLS.clear()
        FAIL.clear()
        OVERRIDE.clear()


class Unit(Base):
    def test_dates_parse(self):
        for s in ("2026-12-01", "2026/12/01", "2026.12.1", "Dec 1 2026", "December 1, 2026", "1 Dec 2026", "dec 1st 2026"):
            self.assertEqual(A.parse_date(s), datetime(2026, 12, 1, tzinfo=timezone.utc), s)
        for s in ("2026-02-30", "yesterday", "12/01/2026", "", "2026-13-01"):
            self.assertIsNone(A.parse_date(s), s)

    def test_input_parsing(self):
        self.assertEqual(A.parse_input("SOL 2026-11-01")[:2], ("sol", datetime(2026, 11, 1, tzinfo=timezone.utc)))
        self.assertEqual(A.parse_input("$btc Dec 1 2026")[0], "btc")
        self.assertEqual(A.parse_input("2026-11-01 ethereum")[0], "eth")
        self.assertEqual(A.parse_input("")[2], "usage")
        self.assertEqual(A.parse_input("DOGE 2026-11-01")[2], "coin")
        self.assertEqual(A.parse_input("SOL")[2], "date")
        self.assertEqual(A.parse_input("SOL soon")[2], "date")
        self.assertEqual(A.parse_input("SOL 2099-01-01")[2], "future")
        self.assertEqual(A.parse_input("SOL 2010-01-01")[2], "old")

    def test_report_shows_later_prices(self):
        t = A.answer("SOL 2026-11-01")
        self.assertIn("Price on the sale date: $100.00", t)
        self.assertIn("1 day later (Nov 2, 2026): $110.00 (+10.0%)", t)
        self.assertIn("1 week later (Nov 8, 2026): $90.00 (-10.0%)", t)
        self.assertIn("1 month later (Dec 1, 2026): $120.00 (+20.0%)", t)
        self.assertIn("Price now: $105.00 (+5.0% since the sale)", t)
        self.assertIn("sometimes higher and sometimes lower", t)
        self.assertTrue(t.rstrip().endswith(A.NFA.strip()))

    def test_lesson_all_down(self):
        t = A.answer("BTC 2026-11-01")
        self.assertIn("Selling avoided the later drop", t)

    def test_not_reached_yet(self):
        t = A.answer("SOL 2026-12-01", now=ts(2026, 12, 5))
        self.assertIn("1 week later (Dec 8, 2026): not reached yet", t)
        self.assertIn("1 month later (Dec 31, 2026): not reached yet", t)

    def test_missing_prices_unknown(self):
        OVERRIDE[("solana", ts(2026, 11, 1))] = {"coins": {}}
        t = A.answer("SOL 2026-11-01")
        self.assertIn("Price on the sale date: unknown", t)
        self.assertIn("sale-date price is unknown", t)
        self.assertNotIn("Lesson", t)

    def test_bad_price_values_unknown(self):
        for bad in ({"price": "110", "timestamp": ts(2026, 11, 2)}, {"price": float("nan"), "timestamp": ts(2026, 11, 2)},
                    {"price": -5, "timestamp": ts(2026, 11, 2)}, {"price": 110, "timestamp": ts(2026, 10, 1)},
                    {"price": 110, "timestamp": ts(2026, 11, 2), "confidence": 0.1}, {"price": True, "timestamp": ts(2026, 11, 2)}):
            A.clear_cache()
            OVERRIDE[("solana", ts(2026, 11, 2))] = {"coins": {"coingecko:solana": bad}}
            t = A.answer("SOL 2026-11-01")
            self.assertIn("1 day later (Nov 2, 2026): unknown (unknown)", t, bad)

    def test_fetch_failure_unknown_and_cached(self):
        FAIL.add("fail")
        t = A.answer("SOL 2026-11-01")
        self.assertIn("unknown", t)
        self.assertNotIn("Lesson:", t)
        n = len(CALLS)
        A.answer("SOL 2026-11-01")
        self.assertEqual(len(CALLS), n, "failures should be cached briefly")

    def test_cache_one_download_per_point(self):
        A.answer("SOL 2026-11-01")
        n = len(CALLS)
        self.assertEqual(n, 5)
        A.answer("SOL 2026-11-01")
        self.assertEqual(len(CALLS), n)

    def test_redirect_refused_before_following(self):
        h = A._SameHostRedirect()
        req = urllib.request.Request("https://coins.llama.fi/prices/current/coingecko:solana")
        for bad in ("https://evil.example/x", "http://coins.llama.fi/x", "https://coins.llama.fi.evil.example/"):
            with self.assertRaises(urllib.error.HTTPError):
                h.redirect_request(req, None, 302, "Found", {}, bad)

    def test_only_fixed_host_fetched(self):
        A.FETCH_FN = None
        with mock.patch.object(A._OPENER, "open", side_effect=AssertionError("should not open")):
            for bad in ("http://coins.llama.fi/x", "https://evil.example/x"):
                with self.assertRaises(ValueError):
                    A._fetch(bad)

    def test_bad_config_falls_back(self):
        path = os.path.join(_TEST_DIR, "cfg.json")
        for bad in ("10", True, -1, 1e12, None, [1]):
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"after_sale": {"mode": "admins", "user_cooldown_seconds": bad, "cache_seconds": bad}}, fh)
            with mock.patch.object(A, "CFG_PATH", path):
                c = A.cfg()
                self.assertEqual(c["user_cooldown_seconds"], 10.0, bad)
                self.assertEqual(c["cache_seconds"], 3600.0, bad)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('{"after_sale": {"mode": "admins", "cache_seconds": NaN, "user_cooldown_seconds": Infinity}}')
        with mock.patch.object(A, "CFG_PATH", path):
            self.assertEqual(A.cfg()["cache_seconds"], 3600.0)
        for top in ([], {"after_sale": []}, {"after_sale": {"mode": 5}}, {"after_sale": {"mode": "weird"}}):
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(top, fh)
            with mock.patch.object(A, "CFG_PATH", path):
                self.assertEqual(A.mode(), "off", top)

    def test_defaults_and_live_mode_public(self):
        self.assertEqual(A.DEFAULTS["mode"], "off")
        self.assertEqual(A.mode(), "public")
        self.assertFalse(A.MOD_EXEMPT)
        for m in ("off", "admins", "public"):
            with mock.patch.object(A, "mode", return_value=m):
                for rest in ("", " SOL 2026-11-01", " dm me for support"):
                    self.assertFalse(A.mod_input_ok(rest))
        with open(A.__file__, encoding="utf-8") as fh:
            self.assertNotIn("helius", fh.read().lower().replace("no helius", ""))

    def test_unknown_coin_not_echoed(self):
        t = A.answer("<b>evil</b> 2026-11-01")
        self.assertNotIn("evil", t)


_uid = [990000]


def send_msg(text, private=False, privileged=False, entities=None):
    _uid[0] += 1
    uid = _uid[0]
    acts, sent = [], []
    m = {"message_id": uid, "from": {"id": uid, "first_name": "t"},
         "chat": {"id": uid if private else bot.CHAT_ID, "type": "private" if private else "supergroup"},
         "text": text, "date": int(time.time())}
    if entities is not None:
        m["entities"] = entities
    elif text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    with mock.patch.object(bot, "is_privileged", return_value=privileged), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why)) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api")) or {"ok": True, "result": {}}):
        bot.process({}, {"update_id": uid, "message": m})
    return acts, sent


SCAM_PHRASES = ["connect your wallet to claim", "dm me for support", "free airdrop claim now",
                "validate your wallet", "join my group"]
LINKS = ["https://claim-free-airdrop.example/connect", "https://t.me/someothergroup", "https://discord.com/invite/abcdef",
         "evil.com", "claim airdrop at evil.com", "solana evil.com", "https://evil%2ecom/claim",
         "\u0441costcocat%2ecom/claim", "\u0441costcocat.com/claim", "crypto.com"]
DUMMY_SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"


def _moderated(acts):
    return sorted(a[0] for a in acts if a[0] in ("deleteMessage", "banChatMember"))


class Integration(Base):
    def test_admin_commands_answer(self):
        acts, sent = send_msg("/aftersale SOL 2026-11-01", privileged=True)
        self.assertEqual(_moderated(acts), [])
        self.assertTrue(any("After-the-Sale Check: Solana" in t for _, t in sent), sent)
        acts, sent = send_msg("/aftersale", private=True, privileged=True)
        self.assertTrue(any("Send a coin and the date" in t for _, t in sent), sent)

    def test_non_admin_gets_no_report_in_admins_mode(self):
        with mock.patch.object(A, "mode", return_value="admins"):
            acts, sent = send_msg("/aftersale SOL 2026-11-01")
            self.assertFalse(any("Price on the sale date" in t for _, t in sent), sent)
            acts, sent = send_msg("/start aftersale", private=True)
            self.assertFalse(any("Send a coin and the date" in t for _, t in sent), sent)
        self.assertEqual(CALLS, [])

    def test_command_never_shields_scam_phrases_or_links(self):
        for mode in ("admins", "public"):
            with mock.patch.object(A, "mode", return_value=mode):
                for inp in SCAM_PHRASES + LINKS + ["SOL 2026-11-01"]:
                    alone, _ = send_msg(inp)
                    acts, sent = send_msg("/aftersale " + inp)
                    self.assertEqual(_moderated(acts), _moderated(alone), (mode, inp, acts, alone))
                    if inp in SCAM_PHRASES:
                        self.assertIn("banChatMember", _moderated(acts), (mode, inp))

    def test_hidden_text_link_after_command_moderated(self):
        acts, _ = send_msg("/aftersale claim here", entities=[
            {"type": "bot_command", "offset": 0, "length": 10},
            {"type": "text_link", "offset": 11, "length": 10, "url": "https://claim-free-airdrop.example/connect"}])
        self.assertIn("deleteMessage", [a[0] for a in acts])

    def test_pasted_secret_deleted_not_echoed(self):
        for priv in (True, False):
            for private in (True, False):
                acts, sent = send_msg("/aftersale " + DUMMY_SEED, private=private, privileged=priv)
                with open(bot.LOG_PATH, encoding="utf-8") as fh:
                    logged = fh.read()
                self.assertIn('"message_id": %d' % _uid[0], logged, (priv, private))
                self.assertIn("WOULD_deleteMessage", logged[-3000:], (priv, private))
                # KEP-591: in the group, Group Scam Guard deletes a seed/key paste first (admins too) and warns
                # the poster by private DM (gsg_seed_notice_dm); no STOP reply is posted in the group. DMs keep STOP.
                if private:
                    self.assertTrue(any("STOP" in t for _, t in sent), (priv, private, sent))
                else:
                    self.assertTrue(any(a[0] == "deleteMessage" and "gsg_seed" in str(a[1]) for a in acts), (priv, private, acts))
                    self.assertTrue(any(a[0] == "sendMessage" and "gsg_seed_notice" in str(a[1]) for a in acts), (priv, private, acts))
                    self.assertFalse(any("abandon" in repr(a) for a in acts), (priv, private, acts))
                self.assertFalse(any("abandon" in t for _, t in sent), sent)

    def test_menu_button_admins_only(self):
        import free_tools_menu as F
        with mock.patch.object(A, "mode", return_value="admins"):
            flat = [b.get("callback_data") for row in F.menu_buttons()["inline_keyboard"] for b in row]
            self.assertIn("aftersale:open", flat)
            for v in ({"private": False, "admin": True}, {"private": True, "admin": False},
                      {"private": False, "admin": False}):
                self.assertNotIn("aftersale:open", [b.get("callback_data") for _c, _l, btns in F.grouped(v) for b in btns], v)
            cats = {c: [b.get("callback_data") for b in btns] for c, _l, btns in F.grouped({"private": True, "admin": True})}
            self.assertIn("aftersale:open", cats.get("trade", []))

    def test_button_opens_prompt_for_admin(self):
        import guided_tools
        self.assertIn("after_sale_tg", guided_tools.TOOL_MODULES)
        acts, sent = send_msg("/start aftersale", private=True, privileged=True)
        self.assertTrue(any("Send a coin and the date" in t for _, t in sent), sent)


class ReviewFixes(Base):
    """Kepler #2 after-sale review, Dec 29 2026: L4 to L11."""

    def _set(self, coin, t, price, sample=None, **extra):
        row = {"price": price, "timestamp": t if sample is None else sample, "confidence": 0.99}
        row.update(extra)
        OVERRIDE[(coin, t)] = {"coins": {"coingecko:" + coin: row}}

    def test_l4_lesson_includes_current_price(self):
        # sale 100, day 1 110, week and month not reached, now 50
        self._set("solana", ts(2026, 12, 20), 100.0)
        self._set("solana", ts(2026, 12, 21), 110.0)
        with mock.patch.object(A, "price_now", return_value=(50.0, float(ts(2026, 12, 23)))):
            t = A.answer("SOL 2026-12-20", now=ts(2026, 12, 23))
        self.assertIn("Price now: $50.00 (-50.0% since the sale)", t)
        self.assertNotIn("every later price shown above was higher", t)
        self.assertIn("sometimes higher and sometimes lower", t)

    def test_l4_flat_and_missing_wording(self):
        self._set("solana", ts(2026, 11, 1), 100.0)
        self._set("solana", ts(2026, 11, 2), 110.0)
        self._set("solana", ts(2026, 11, 8), 100.0)
        self._set("solana", ts(2026, 12, 1), 110.0)
        t = A.answer("SOL 2026-11-01")
        self.assertIn("higher than or about the same", t)
        self.assertNotIn("every later price shown above was higher", t)
        OVERRIDE[("solana", ts(2026, 11, 8))] = {"coins": {}}
        A.clear_cache()
        t = A.answer("SOL 2026-11-01")
        self.assertIn("Some prices are missing (1 week later unknown)", t)

    def test_l5_sample_time_shown_and_current_limit(self):
        self._set("solana", ts(2026, 11, 1), 100.0, sample=ts(2026, 11, 1) - 35 * 3600)
        t = A.answer("SOL 2026-11-01")
        self.assertIn("Price on the sale date: $100.00 [sampled Oct 30, 2026", t)
        self.assertIsNone(A._price_of({"coins": {"coingecko:solana": {"price": 5, "timestamp": time.time() - 3 * 3600}}},
                                      "coingecko:solana", time.time(), A.NOW_MAX_GAP)[0])
        self.assertEqual(A._price_of({"coins": {"coingecko:solana": {"price": 5, "timestamp": time.time() - 600}}},
                                     "coingecko:solana", time.time(), A.NOW_MAX_GAP)[0], 5.0)

    def test_l6_current_price_short_cache(self):
        self.assertLessEqual(A.NOW_TTL, 300)
        A.price_now("sol")
        n = len([u for u in CALLS if "current" in u])
        A.price_now("sol")
        self.assertEqual(len([u for u in CALLS if "current" in u]), n)
        with A._lock:
            at, data = A._cache["sol:now"]
            A._cache["sol:now"] = (at - A.NOW_TTL - 1, data)
        A.price_now("sol")
        self.assertEqual(len([u for u in CALLS if "current" in u]), n + 1)

    def test_l7_invalid_response_short_cache_and_confidence(self):
        OVERRIDE[("solana", ts(2026, 11, 1))] = {"coins": {}}
        A.price_at("sol", ts(2026, 11, 1))
        n = len(CALLS)
        A.price_at("sol", ts(2026, 11, 1))
        self.assertEqual(len(CALLS), n)
        with A._lock:
            A._fail["sol:%d" % ts(2026, 11, 1)] -= 61
        OVERRIDE.pop(("solana", ts(2026, 11, 1)))
        self.assertEqual(A.price_at("sol", ts(2026, 11, 1))[0], 100.0)
        for conf in (float("nan"), "0.1", None, False, 0.2):
            row = {"price": 5, "timestamp": ts(2026, 11, 1), "confidence": conf}
            self.assertIsNone(A._price_of({"coins": {"coingecko:solana": row}}, "coingecko:solana", ts(2026, 11, 1))[0], conf)
        row = {"price": 5, "timestamp": ts(2026, 11, 1)}
        self.assertEqual(A._price_of({"coins": {"coingecko:solana": row}}, "coingecko:solana", ts(2026, 11, 1))[0], 5.0)

    def test_l8_extreme_price_no_infinite_percent(self):
        self.assertIsNone(A._pct(1e-320, 100.0))
        self.assertEqual(A._pct_text(A._pct(1e-320, 100.0)), "unknown")

    def test_l9_failures_and_locks_pruned(self):
        A.clear_cache()
        with A._lock:
            for i in range(600):
                A._fail["old:%d" % i] = time.time() - 120
                A._key_locks["old:%d" % i] = A.threading.Lock()
        A.price_at("sol", ts(2026, 11, 1))
        self.assertFalse([k for k in A._fail if k.startswith("old:")])
        self.assertFalse([k for k in A._key_locks if k.startswith("old:")])
        A.clear_cache()
        self.assertEqual(A._key_locks, {})

    def test_l10_port_and_userinfo_refused(self):
        for bad in ("https://coins.llama.fi:8443/x", "https://user:pass@coins.llama.fi/x", "https://coins.llama.fi@evil.example/x"):
            self.assertFalse(A._ok_url(bad), bad)
        self.assertTrue(A._ok_url("https://coins.llama.fi/prices/current/coingecko:solana"))
        self.assertTrue(A._ok_url("https://coins.llama.fi:443/x"))
        h = A._SameHostRedirect()
        req = urllib.request.Request("https://coins.llama.fi/x")
        for bad in ("https://coins.llama.fi:8443/x", "https://user:pass@coins.llama.fi/x"):
            with self.assertRaises(urllib.error.HTTPError):
                h.redirect_request(req, None, 302, "Found", {}, bad)

    def test_l11_month_words_and_separators(self):
        for s_ in ("Marvel 1 2026", "2026-12/01", "2026/12-01", "Decembr 1 2026", "junk 1 2026"):
            self.assertIsNone(A.parse_date(s_), s_)
        for s_ in ("Sept 1 2026", "September 1, 2026", "1 Sept 2026", "2026-09-01", "2026/09/01", "2026.09.01"):
            self.assertEqual(A.parse_date(s_), datetime(2026, 9, 1, tzinfo=timezone.utc), s_)


if __name__ == "__main__":
    unittest.main(verbosity=2)
