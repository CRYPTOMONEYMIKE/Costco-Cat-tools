#!/usr/bin/env python3
"""Crypto Fear & Greed (/feargreed) tests. Offline fixtures, dry-run, temp state, no network."""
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
import fear_greed_tg as F  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="fear_greed_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")


F.SYNC = True
CALLS = []
DATA = {}
FAIL = set()


def fixture(vals=(10, 12, 13, 16, 15, 15, 13, 10)):
    now = int(time.time()) - 3600
    return {"name": "Fear and Greed Index",
            "data": [{"value": str(v), "value_classification": "x", "timestamp": str(now - i * 86400)} for i, v in enumerate(vals)],
            "metadata": {"error": None}}


def fake_fetch(url):
    CALLS.append(url)
    if "fail" in FAIL:
        raise OSError("down")
    return DATA["d"]


class Base(unittest.TestCase):
    def setUp(self):
        F.FETCH_FN = fake_fetch
        F.clear_cache()
        F.COOL.clear()
        CALLS.clear()
        FAIL.clear()
        DATA["d"] = fixture()


class Unit(Base):
    def test_today_yesterday_week(self):
        t = F.answer("")
        self.assertIn("Today", t)
        self.assertIn("10 out of 100, Extreme Fear", t)
        self.assertIn("Yesterday", t)
        self.assertIn("down 2 from yesterday", t)
        self.assertIn("A week ago", t)
        self.assertIn("Source: alternative.me", t)
        self.assertIn("not advice to buy or sell", t)

    def test_extra_text_rejected(self):
        self.assertIn("nothing after it", F.answer("hello"))
        self.assertEqual(CALLS, [])

    def test_short_history_unknown_parts(self):
        DATA["d"] = fixture((50,))
        t = F.answer("")
        self.assertIn("Yesterday: unknown", t)
        self.assertIn("A week ago: unknown", t)
        self.assertIn("Neutral", t)

    def test_labels(self):
        self.assertEqual([F._label(n) for n in (0, 24, 25, 44, 45, 55, 56, 74, 75, 100)],
                         ["Extreme Fear", "Extreme Fear", "Fear", "Fear", "Neutral", "Neutral", "Greed", "Greed",
                          "Extreme Greed", "Extreme Greed"])

    def test_failure_unknown(self):
        FAIL.add("fail")
        self.assertEqual(F.answer(""), F.UNKNOWN)

    def test_malformed_unknown(self):
        bad_vals = ["101", "-1", "abc", "", None, True, 10.5, "10\n", []]
        for v in bad_vals:
            F.clear_cache()
            d = fixture()
            d["data"][0]["value"] = v
            DATA["d"] = d
            self.assertEqual(F.answer(""), F.UNKNOWN, repr(v))
        for d in (None, [], {}, {"data": []}, {"data": "x"}, {"data": ["x"]}, {"data": [{"value": "5"}]}):
            F.clear_cache()
            DATA["d"] = d
            self.assertEqual(F.answer(""), F.UNKNOWN, repr(d))
        F.clear_cache()
        d = fixture()
        d["data"] = list(reversed(d["data"]))
        DATA["d"] = d
        self.assertEqual(F.answer(""), F.UNKNOWN)
        F.clear_cache()
        d = fixture()
        d["metadata"] = {"error": "down"}
        DATA["d"] = d
        self.assertEqual(F.answer(""), F.UNKNOWN)
        F.clear_cache()
        d = fixture()
        for row in d["data"]:
            row["timestamp"] = str(int(row["timestamp"]) - 10 * 86400)
        DATA["d"] = d
        self.assertEqual(F.answer(""), F.UNKNOWN)

    def test_failure_cached_and_waiters(self):
        import threading
        gate = threading.Event()
        started = threading.Event()

        def slow_fail(url):
            CALLS.append(url)
            started.set()
            gate.wait(2)
            raise OSError("down")
        F.FETCH_FN = slow_fail
        out = []
        threads = [threading.Thread(target=lambda: out.append(F.answer(""))) for _ in range(4)]
        for th in threads:
            th.start()
        started.wait(2)
        time.sleep(0.1)
        gate.set()
        for th in threads:
            th.join(5)
        self.assertEqual(len(CALLS), 1, CALLS)
        self.assertEqual(out, [F.UNKNOWN] * 4)

    def test_cache_used(self):
        F.answer("")
        F.answer("")
        self.assertEqual(len(CALLS), 1)

    def test_redirect_flow_uses_remaining_time(self):
        import email.message
        clock = [1000.0]
        calls = []

        class Resp:
            def __init__(self, status, headers, body=b""):
                self.status = self.code = status
                self.headers = headers
                self._body = body
                self.reason = self.msg = "x"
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
                return F.URL
            def getcode(self):
                return self.status
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        def fake_open(self, req):
            calls.append(req.timeout)
            if len(calls) == 1:
                clock[0] += 12.0
                h = email.message.Message()
                h["location"] = "https://api.alternative.me/fng/?limit=8&r=1"
                return self.parent.error("https", req, Resp(302, h), 302, "found", h)
            return Resp(200, email.message.Message(), json.dumps(fixture()).encode())

        F.FETCH_FN = None
        try:
            with mock.patch.object(urllib.request.HTTPSHandler, "https_open", fake_open), \
                    mock.patch.object(F.time, "monotonic", side_effect=lambda: clock[0]):
                F._deadline.at = clock[0] + 20.0
                try:
                    F._fetch(F.URL)
                finally:
                    F._deadline.at = None
        finally:
            F.FETCH_FN = fake_fetch
        self.assertEqual(len(calls), 2, calls)
        self.assertLessEqual(calls[1], 8.0, calls)

    def test_url_checks(self):
        for bad in ("https://api.alternative.me:8443/x", "https://u:p@api.alternative.me/x", "http://api.alternative.me/x",
                    "https://evil.example/"):
            self.assertFalse(F._ok_url(bad), bad)
        self.assertTrue(F._ok_url(F.URL))

    def test_live_mode_public_and_never_exempt(self):
        self.assertEqual(F.mode(), "public")
        self.assertFalse(F.MOD_EXEMPT)
        self.assertFalse(F.mod_input_ok(""))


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




class DateLabels(Base):
    """Kepler #2 Crypto Fear & Greed review L1: label days by each point's actual UTC date."""

    DAY = 86400
    NOW = 1798588800 + 12 * 3600  # Dec 30 2026 12:00 UTC

    def rows_at(self, days, vals=None):
        vals = vals or [10, 12, 13, 16, 15, 15, 13, 10, 20, 21]
        base = 1798588800  # Dec 30 2026 00:00 UTC
        return {"name": "Fear and Greed Index",
                "data": [{"value": str(vals[i]), "value_classification": "x", "timestamp": str(base - d * self.DAY)}
                         for i, d in enumerate(days)],
                "metadata": {"error": None}}

    def run_at(self, now, data):
        DATA["d"] = data
        with mock.patch.object(F.time, "time", return_value=now):
            return F.answer("")

    def test_normal_labels(self):
        t = self.run_at(self.NOW, self.rows_at(range(8)))
        self.assertIn("Today (Dec 30 UTC): 10 out of 100", t)
        self.assertIn("Yesterday (Dec 29 UTC): 12, Extreme Fear (down 2 from yesterday)", t)
        self.assertIn("A week ago (Dec 23 UTC): 10", t)
        self.assertNotIn("Latest", t)

    def test_missing_yesterday_is_unknown(self):
        t = self.run_at(self.NOW, self.rows_at([0, 2, 3, 4, 5, 6, 7, 8]))
        self.assertIn("Today (Dec 30 UTC)", t)
        self.assertIn("Yesterday: unknown", t)
        self.assertNotIn("Yesterday (Dec 28", t)
        self.assertNotIn("from yesterday", t)

    def test_missing_week_ago_is_unknown(self):
        t = self.run_at(self.NOW, self.rows_at([0, 1, 2, 3, 4, 5, 6, 8]))
        self.assertIn("A week ago: unknown", t)
        self.assertNotIn("A week ago (Dec 22", t)

    def test_stale_newest_labeled_latest(self):
        t = self.run_at(self.NOW, self.rows_at([2, 3, 4, 5, 6, 7, 8, 9]))
        self.assertIn("Latest (Dec 28 UTC): 10 out of 100, Extreme Fear (no value for today yet)", t)
        self.assertIn("Today: unknown", t)
        self.assertIn("Yesterday: unknown", t)
        self.assertNotIn("Today (Dec 28", t)

    def test_newest_is_yesterday_shows_latest_and_yesterday(self):
        t = self.run_at(self.NOW, self.rows_at([1, 2, 3, 4, 5, 6, 7, 8]))
        self.assertIn("Latest (Dec 29 UTC)", t)
        self.assertIn("Today: unknown", t)
        self.assertIn("Yesterday (Dec 29 UTC): 10, Extreme Fear", t)
        self.assertNotIn("from yesterday", t)
        self.assertIn("A week ago (Dec 23 UTC)", t)

    def test_future_timestamp_unknown(self):
        self.assertEqual(self.run_at(self.NOW, self.rows_at([-1])), F.UNKNOWN)
        self.assertEqual(self.run_at(self.NOW, self.rows_at([-2, -1])), F.UNKNOWN)

    def test_small_future_skew_same_day_allowed(self):
        d = self.rows_at(range(8))
        d["data"][0]["timestamp"] = str(int(self.NOW + 600))
        t = self.run_at(self.NOW, d)
        self.assertIn("Today (Dec 30 UTC)", t)

    def test_cached_result_relabeled_after_midnight(self):
        before_midnight = 1798588800 + self.DAY - 60  # Dec 30 23:59 UTC
        after_midnight = 1798588800 + self.DAY + 60   # Dec 31 00:01 UTC
        data = self.rows_at(range(8))
        t1 = self.run_at(before_midnight, data)
        self.assertIn("Today (Dec 30 UTC)", t1)
        self.assertEqual(len(CALLS), 1)
        t2 = self.run_at(after_midnight, data)
        self.assertEqual(len(CALLS), 1, "served from cache")
        self.assertIn("Latest (Dec 30 UTC)", t2)
        self.assertIn("Today: unknown", t2)
        self.assertNotIn("Today (Dec 30 UTC)", t2)
        self.assertIn("Yesterday (Dec 30 UTC)", t2)

    def test_cached_result_going_stale_is_unknown(self):
        data = self.rows_at([2, 3, 4])
        t1 = self.run_at(self.NOW, data)
        self.assertIn("Latest (Dec 28 UTC)", t1)
        later = self.NOW + 2 * self.DAY  # newest is now more than 3 days old
        self.assertEqual(self.run_at(later, data), F.UNKNOWN)

class Integration(Base):
    def test_admin_command_answers(self):
        acts, sent = send_msg("/feargreed", privileged=True)
        self.assertEqual(_moderated(acts), [])
        self.assertTrue(any("Crypto Fear & Greed" in t and "Today" in t for _, t in sent), sent)

    def test_non_admin_gets_answer_in_public_mode(self):
        acts, sent = send_msg("/feargreed")
        self.assertTrue(any("Crypto Fear & Greed" in t for _, t in sent), sent)

    def test_non_admin_gets_nothing_in_admins_mode(self):
        with mock.patch.object(F, "mode", return_value="admins"):
            acts, sent = send_msg("/feargreed")
        self.assertFalse(any("Crypto Fear & Greed" in t for _, t in sent), sent)
        self.assertEqual(CALLS, [])

    def test_command_never_shields_scam_phrases_or_links(self):
        for inp in ("dm me for support", "connect your wallet to claim", "https://claim-free-airdrop.example/connect", "evil.com"):
            alone, _ = send_msg(inp)
            acts, sent = send_msg("/feargreed " + inp)
            self.assertEqual(_moderated(acts), _moderated(alone), (inp, acts, alone))

    def test_pasted_secret_deleted_not_echoed(self):
        seed = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        for priv in (True, False):
            acts, sent = send_msg("/feargreed " + seed, privileged=priv)
            # KEP-591: in the group, Group Scam Guard deletes a seed/key paste first (admins too) and warns
            # the poster by private DM (gsg_seed_notice_dm); no STOP reply is posted in the group.
            self.assertTrue(any(a[0] == "deleteMessage" and "gsg_seed" in str(a[1]) for a in acts), (priv, acts))
            self.assertTrue(any(a[0] == "sendMessage" and "gsg_seed_notice" in str(a[1]) for a in acts), (priv, acts))
            self.assertFalse(any("abandon" in repr(a) for a in acts), (priv, acts))
            self.assertFalse(any("abandon" in t for _, t in sent), sent)

    def test_menu_button_visible_to_members_when_public(self):
        import free_tools_menu as M
        self.assertEqual(F.mode(), "public")
        for v in ({"private": False, "admin": False}, {"private": True, "admin": False}, {"private": False, "admin": True},
                  {"private": True, "admin": True}):
            cats = {c: [b.get("callback_data") for b in btns] for c, _l, btns in M.grouped(v)}
            self.assertIn("feargreed:open", cats.get("trade", []), (v, list(cats.keys())))

    def test_menu_button_admins_only_when_mode_admins(self):
        import free_tools_menu as M
        with mock.patch.object(F, "mode", return_value="admins"):
            for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
                self.assertNotIn("feargreed:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
            cats = {c: [b.get("callback_data") for b in btns] for c, _l, btns in M.grouped({"private": True, "admin": True})}
            self.assertIn("feargreed:open", cats.get("trade", []), cats.keys())


if __name__ == "__main__":
    unittest.main(verbosity=2)
