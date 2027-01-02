#!/usr/bin/env python3
"""Stablecoin Supply Watch (/stablesupply) tests. Offline fixtures, dry-run, temp state, no network."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import sys
import time
import json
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
import urllib.error  # noqa: E402
urllib.request.urlopen = _blocked
import bot  # noqa: E402
import atexit  # noqa: E402
import shutil  # noqa: E402
import stablecoin_supply_tg as S  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="stablecoin_supply_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")

S.SYNC = True
CALLS = []
DATA = {}
FAIL = set()


def coin(sym, now, day=None, week=None, month=None, price=1.0, peg="peggedUSD"):
    d = {"symbol": sym, "name": sym, "pegType": peg, "circulating": {"peggedUSD": now}, "price": price}
    for k, v in (("circulatingPrevDay", day), ("circulatingPrevWeek", week), ("circulatingPrevMonth", month)):
        if v is not None:
            d[k] = {"peggedUSD": v}
    return d


def fixture():
    return {"peggedAssets": [
        coin("USDT", 169e9, 169.1e9, 170e9, 173e9, 0.999),
        coin("USDC", 69e9, 69.2e9, 68.9e9, 69.3e9, 1.0),
        coin("EURC", 300e6, 300e6, 300e6, 300e6, 1.1, peg="peggedEUR"),
        coin("USDS", 4.7e9, 4.7e9, 4.5e9, 3.1e9, 1.0),
    ]}


def fake_fetch(url):
    CALLS.append(url)
    if "fail" in FAIL:
        raise OSError("down")
    return DATA["d"]


class Base(unittest.TestCase):
    def setUp(self):
        S.FETCH_FN = fake_fetch
        S.clear_cache()
        S.COOL.clear()
        CALLS.clear()
        FAIL.clear()
        DATA["d"] = fixture()


class Unit(Base):
    def test_top_list(self):
        t = S.answer("")
        self.assertIn("Stablecoin Supply Watch", t)
        self.assertIn("USDT: $169.00B", t)
        self.assertIn("USDC: $69.00B", t)
        self.assertLess(t.index("USDT:"), t.index("USDC:"))
        self.assertNotIn("EURC", t)
        self.assertIn("7 days: -$1.00B (-0.6%)", t)
        self.assertIn("Source: DefiLlama", t)
        self.assertIn("up to 10 minutes old", t)

    def test_one_ticker(self):
        t = S.answer("$usdc")
        self.assertIn("USDC: $69.00B", t)
        self.assertNotIn("USDT:", t)
        self.assertIn("30 days: +$1.60B (+51.6%)", S.answer("USDS"))

    def test_unknown_ticker(self):
        self.assertIn("couldn't find", S.answer("NOPE"))

    def test_bad_argument(self):
        self.assertIn("Send a stablecoin ticker", S.answer("<b>x</b> hi"))

    def test_missing_previous_is_unknown(self):
        DATA["d"] = {"peggedAssets": [coin("USDT", 100e9)]}
        t = S.answer("USDT")
        self.assertIn("1 day: unknown", t)
        self.assertIn("7 days: unknown", t)

    def test_missing_price_is_unknown(self):
        DATA["d"] = {"peggedAssets": [coin("USDT", 100e9, price=None)]}
        self.assertIn("price unknown", S.answer("USDT"))

    def test_failure_unknown(self):
        FAIL.add("fail")
        self.assertEqual(S.answer(""), S.UNKNOWN)

    def test_malformed_unknown(self):
        for bad in (None, [], {}, {"peggedAssets": "x"}, {"peggedAssets": []},
                    {"peggedAssets": [{"symbol": "USDT", "pegType": "peggedUSD", "circulating": {"peggedUSD": "1"}}]},
                    {"peggedAssets": [{"symbol": "USDT", "pegType": "peggedUSD", "circulating": {"peggedUSD": float("nan")}}]},
                    {"peggedAssets": [{"symbol": "USDT", "pegType": "peggedUSD", "circulating": {"peggedUSD": -5}}]},
                    {"peggedAssets": [{"symbol": "USDT", "pegType": "peggedUSD", "circulating": {"peggedUSD": True}}]}):
            S.clear_cache()
            DATA["d"] = bad
            self.assertEqual(S.answer(""), S.UNKNOWN, repr(bad))

    def test_invalid_not_cached_long(self):
        DATA["d"] = {"peggedAssets": []}
        self.assertEqual(S.answer(""), S.UNKNOWN)
        self.assertNotIn("list", S._cache)
        n = len(CALLS)
        self.assertEqual(S.answer(""), S.UNKNOWN)
        self.assertEqual(len(CALLS), n)
        S._fail["list"] -= S.FAIL_TTL + 1
        DATA["d"] = fixture()
        self.assertIn("USDT", S.answer(""))

    def test_cache_used(self):
        S.answer("")
        S.answer("USDC")
        self.assertEqual(len(CALLS), 1)

    def test_redirect_and_url_checks(self):
        for bad in ("https://stablecoins.llama.fi:8443/x", "https://u:p@stablecoins.llama.fi/x",
                    "http://stablecoins.llama.fi/x", "https://evil.example/"):
            self.assertFalse(S._ok_url(bad), bad)
        self.assertTrue(S._ok_url(S.URL))
        h = S._SameHostRedirect()
        req = urllib.request.Request(S.URL)
        S._deadline.at = time.monotonic() + 3
        try:
            new = h.redirect_request(req, None, 302, "found", {}, "https://stablecoins.llama.fi/x")
            self.assertLessEqual(new.timeout, 3.0)
            with self.assertRaises(urllib.error.HTTPError):
                h.redirect_request(req, None, 302, "found", {}, "https://evil.example/x")
        finally:
            S._deadline.at = None

    def test_bad_config_falls_back(self):
        path = os.path.join(_TEST_DIR, "cfg.json")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write('{"stablecoin_supply": {"mode": "admins", "cache_seconds": NaN, "user_cooldown_seconds": -4}}')
        with mock.patch.object(S, "CFG_PATH", path):
            c = S.cfg()
            self.assertEqual(c["cache_seconds"], 600.0)
            self.assertEqual(c["user_cooldown_seconds"], 10.0)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"stablecoin_supply": {"mode": "weird"}}, fh)
        with mock.patch.object(S, "CFG_PATH", path):
            self.assertEqual(S.mode(), "off")

    def test_live_mode_public_and_never_exempt(self):
        self.assertEqual(S.mode(), "public")
        self.assertFalse(S.MOD_EXEMPT)
        for rest in ("", " USDC", " dm me for support"):
            self.assertFalse(S.mod_input_ok(rest))


_uid = [996000]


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


def _moderated(acts):
    return sorted(a[0] for a in acts if a[0] in ("deleteMessage", "banChatMember"))


class Integration(Base):
    def test_admin_command_answers(self):
        acts, sent = send_msg("/stablesupply", privileged=True)
        self.assertEqual(_moderated(acts), [])
        self.assertTrue(any("Stablecoin Supply Watch" in t and "USDT" in t for _, t in sent), sent)

    def test_non_admin_gets_answer_in_public_mode(self):
        acts, sent = send_msg("/stablesupply")
        self.assertTrue(any("Stablecoin Supply Watch" in t for _, t in sent), sent)

    def test_non_admin_gets_nothing_in_admins_mode(self):
        with mock.patch.object(S, "mode", return_value="admins"):
            acts, sent = send_msg("/stablesupply")
        self.assertFalse(any("Stablecoin Supply Watch" in t for _, t in sent), sent)
        self.assertEqual(CALLS, [])

    def test_command_never_shields_scam_phrases_or_links(self):
        for inp in ("dm me for support", "connect your wallet to claim", "https://claim-free-airdrop.example/connect", "evil.com"):
            alone, _ = send_msg(inp)
            acts, sent = send_msg("/stablesupply " + inp)
            self.assertEqual(_moderated(acts), _moderated(alone), (inp, acts, alone))

    def test_pasted_secret_deleted_not_echoed(self):
        seed = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        for priv in (True, False):
            acts, sent = send_msg("/stablesupply " + seed, privileged=priv)
            # KEP-591: in the group, Group Scam Guard deletes a seed/key paste first (admins too) and warns
            # the poster by private DM (gsg_seed_notice_dm); no STOP reply is posted in the group.
            self.assertTrue(any(a[0] == "deleteMessage" and "gsg_seed" in str(a[1]) for a in acts), (priv, acts))
            self.assertTrue(any(a[0] == "sendMessage" and "gsg_seed_notice" in str(a[1]) for a in acts), (priv, acts))
            self.assertFalse(any("abandon" in repr(a) for a in acts), (priv, acts))
            self.assertFalse(any("abandon" in t for _, t in sent), sent)

    def test_menu_button_visible_to_members_when_public(self):
        import free_tools_menu as F
        self.assertEqual(S.mode(), "public")
        for v in ({"private": False, "admin": False}, {"private": True, "admin": False}, {"private": True, "admin": True}):
            cats = {c: [b.get("callback_data") for b in btns] for c, _l, btns in F.grouped(v)}
            self.assertIn("stablesupply:open", cats.get("trade", []), v)

    def test_menu_button_admins_only(self):
        import free_tools_menu as F
        with mock.patch.object(S, "mode", return_value="admins"):
          for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
            self.assertNotIn("stablesupply:open", [b.get("callback_data") for _c, _l, btns in F.grouped(v) for b in btns], v)
        cats = {c: [b.get("callback_data") for b in btns] for c, _l, btns in F.grouped({"private": True, "admin": True})}
        self.assertIn("stablesupply:open", cats.get("trade", []), cats.keys())


class ReviewFixes(Base):
    """Kepler #2 Stablecoin Supply Watch review: L2-L7."""

    def test_l2_redirect_flow_uses_remaining_time(self):
        clock = [1000.0]

        class Resp:
            def __init__(self, status, headers, body=b""):
                self.status, self.headers, self._body = status, headers, body
                self.reason = "x"
                self.code = status
                self.msg = "x"
            def read(self, n=-1):
                b, self._body = self._body, b""
                return b
            def read1(self, n=-1):
                return self.read(n)
            def close(self):
                pass
            def info(self):
                return self.headers
            def geturl(self):
                return S.URL
            def getcode(self):
                return self.status
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        import email.message
        calls = []

        def fake_open(self, req):
            calls.append(req.timeout)
            if len(calls) == 1:
                clock[0] += 12.0
                h = email.message.Message()
                h["location"] = "https://stablecoins.llama.fi/stablecoins?includePrices=true&r=1"
                resp = Resp(302, h)
                return self.parent.error("https", req, resp, 302, "found", h)
            return Resp(200, email.message.Message(), json.dumps(fixture()).encode())

        S.FETCH_FN = None
        with mock.patch.object(urllib.request.HTTPSHandler, "https_open", fake_open), \
                mock.patch.object(S.time, "monotonic", side_effect=lambda: clock[0]):
            S._deadline.at = clock[0] + 20.0
            try:
                S._fetch(S.URL)
            finally:
                S._deadline.at = None
                S.FETCH_FN = fake_fetch
        self.assertEqual(len(calls), 2, calls)
        self.assertLessEqual(calls[1], 8.0, calls)

    def test_l3_invalid_dollar_coin_marks_partial(self):
        for bad in (None, {"peggedUSD": None}, {"peggedUSD": -1}, {"peggedUSD": float("nan")}, {"peggedUSD": "5"}):
            S.clear_cache()
            c = coin("BADX", 120e6)
            if bad is None:
                c.pop("circulating")
            else:
                c["circulating"] = bad
            DATA["d"] = {"peggedAssets": [c, coin("USDC", 2e6)]}
            t = S.answer("")
            self.assertIn("Some dollar stablecoins", t, bad)
            self.assertIn("Partial result: 1 coin had missing or invalid supply data", t, bad)
            self.assertNotIn("All dollar stablecoins", t, bad)
            S.clear_cache()
            self.assertIn("unknown", S.answer("BADX"))
            self.assertNotIn("couldn't find", S.answer("BADX"))

    def test_l4_waiters_use_failure_cache(self):
        import threading
        gate = threading.Event()
        started = threading.Event()

        def slow_fail(url):
            CALLS.append(url)
            started.set()
            gate.wait(2)
            raise OSError("down")
        S.FETCH_FN = slow_fail
        out = []
        threads = [threading.Thread(target=lambda: out.append(S.answer(""))) for _ in range(5)]
        for th in threads:
            th.start()
        started.wait(2)
        time.sleep(0.1)
        gate.set()
        for th in threads:
            th.join(5)
        self.assertEqual(len(CALLS), 1, CALLS)
        self.assertEqual(out, [S.UNKNOWN] * 5)

    def test_l5_shared_ticker_shows_name_and_others(self):
        a = coin("USDS", 4.7e9)
        a["name"] = "Sky Dollar"
        b = coin("USDS", 0.28e9)
        b["name"] = "ARQ USDs"
        DATA["d"] = {"peggedAssets": [a, b, coin("USDT", 169e9)]}
        t = S.answer("USDS")
        self.assertIn("USDS (Sky Dollar)", t)
        self.assertIn("1 other coin also uses the ticker USDS: ARQ USDs. Showing the largest.", t)

    def test_l6_huge_values_and_tiny_price(self):
        DATA["d"] = {"peggedAssets": [coin("USDT", 1e308), coin("USDC", 1e308)]}
        self.assertEqual(S.answer(""), S.UNKNOWN)
        S.clear_cache()
        DATA["d"] = {"peggedAssets": [coin("USDT", 1e9, day=1e308), coin("TINY", 1e6, price=0.00001)]}
        t = S.answer("")
        self.assertNotIn("inf", t)
        self.assertIn("price under $0.001", t)
        self.assertLess(len(t.encode("utf-16-le")) // 2, 4096)

    def test_l7_supply_wording(self):
        t = S.answer("")
        self.assertIn("Supply going up means there are more of these stablecoins. Supply going down means there are fewer. "
                      "This alone does not show where the money came from or went.", t)
        self.assertNotIn("dollars moved into", t)


if __name__ == "__main__":
    unittest.main(verbosity=2)
