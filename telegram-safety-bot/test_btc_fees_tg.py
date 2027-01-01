#!/usr/bin/env python3
"""Bitcoin Network Fees & Difficulty (/btcfees) tests. Offline fixtures, dry-run, temp state, no network."""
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
import btc_fees_tg as B  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="btc_fees_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")




B.SYNC = True
CALLS = []
DATA = {}
FAIL = set()


def fees(**kw):
    d = {"fastestFee": 12, "halfHourFee": 10, "hourFee": 8, "economyFee": 4, "minimumFee": 1}
    d.update(kw)
    return d


def diff(**kw):
    d = {"progressPercent": 22.42, "difficultyChange": 8.62, "estimatedRetargetDate": (time.time() + 10 * 86400) * 1000,
         "remainingBlocks": 1564, "remainingTime": 865633336, "previousRetarget": -5.9}
    d.update(kw)
    return d


def fake_fetch(url):
    CALLS.append(url)
    key = "fees" if url == B.FEES_URL else "diff"
    if key in FAIL or "all" in FAIL:
        raise OSError("down")
    return DATA[key]


class Base(unittest.TestCase):
    def setUp(self):
        B.FETCH_FN = fake_fetch
        B.clear_cache()
        B.COOL.clear()
        CALLS.clear()
        FAIL.clear()
        DATA["fees"] = fees()
        DATA["diff"] = diff()


class Unit(Base):
    def test_shows_fees_and_difficulty(self):
        t = B.answer("")
        self.assertIn("Fastest (next block): 12", t)
        self.assertIn("About 30 minutes: 10", t)
        self.assertIn("About 1 hour: 8", t)
        self.assertIn("Economy: 4", t)
        self.assertIn("Minimum: 1", t)
        self.assertIn("Progress: 22.4%", t)
        self.assertIn("Expected change: up about 8.62%", t)
        self.assertIn("Blocks left: 1564, about 10 days", t)
        self.assertIn("Estimated date:", t)
        self.assertIn("Source: mempool.space", t)
        self.assertIn("This is not advice.", t)
        self.assertEqual(sorted(CALLS), sorted([B.FEES_URL, B.DIFF_URL]))

    def test_negative_change_wording(self):
        DATA["diff"] = diff(difficultyChange=-3.456)
        self.assertIn("Expected change: down about 3.46%", B.answer(""))
        B.clear_cache()
        DATA["diff"] = diff(difficultyChange=0.001)
        self.assertIn("Expected change: about the same", B.answer(""))

    def test_fractional_fee(self):
        DATA["fees"] = fees(minimumFee=0.5, economyFee=0.5)
        self.assertIn("Minimum: 0.5", B.answer(""))

    def test_extra_text_rejected(self):
        self.assertIn("nothing after it", B.answer("hello"))
        self.assertEqual(CALLS, [])

    def test_one_source_down_shows_other_and_unknown(self):
        FAIL.add("fees")
        t = B.answer("")
        self.assertIn("Recommended fees: unknown", t)
        self.assertIn("Progress: 22.4%", t)
        B.clear_cache()
        FAIL.clear()
        FAIL.add("diff")
        CALLS.clear()
        t = B.answer("")
        self.assertIn("Next difficulty adjustment: unknown", t)
        self.assertIn("Fastest (next block): 12", t)

    def test_partial_cached_for_short_period(self):
        # Review L1: a failed part is remembered for 60 seconds, so it is not retried on the next request.
        FAIL.add("diff")
        B.answer("")
        FAIL.clear()
        CALLS.clear()
        t = B.answer("")
        self.assertIn("Next difficulty adjustment: unknown", t)
        self.assertEqual(CALLS, [])

    def test_both_down_unknown(self):
        FAIL.add("all")
        self.assertEqual(B.answer(""), B.UNKNOWN)

    def test_bad_fees_unknown_part(self):
        for bad in ({"fastestFee": -1}, {"fastestFee": "12"}, {"fastestFee": True}, {"fastestFee": None},
                    {"fastestFee": float("nan")}, {"fastestFee": float("inf")}, {"fastestFee": 1e308},
                    {"fastestFee": 10 ** 400}, {"fastestFee": 20000}, {"hourFee": 50}, {"minimumFee": None}):
            B.clear_cache()
            DATA["fees"] = fees(**bad)
            t = B.answer("")
            self.assertIn("Recommended fees: unknown", t, repr(bad))
            self.assertIn("Progress: 22.4%", t, repr(bad))
        for bad in (None, [], "x", {}):
            B.clear_cache()
            DATA["fees"] = bad
            self.assertIn("Recommended fees: unknown", B.answer(""), repr(bad))

    def test_bad_difficulty_unknown_part(self):
        now = time.time()
        for bad in ({"progressPercent": 101}, {"progressPercent": -1}, {"progressPercent": "x"},
                    {"difficultyChange": -100}, {"difficultyChange": 400}, {"difficultyChange": float("nan")},
                    {"remainingBlocks": 2017}, {"remainingBlocks": -1}, {"remainingBlocks": 1.5}, {"remainingBlocks": True},
                    {"remainingTime": -1}, {"remainingTime": 1e15},
                    {"estimatedRetargetDate": (now - 10 * 86400) * 1000},
                    {"estimatedRetargetDate": (now + 90 * 86400) * 1000},
                    {"estimatedRetargetDate": "soon"}, {"estimatedRetargetDate": None}):
            B.clear_cache()
            DATA["diff"] = diff(**bad)
            t = B.answer("")
            self.assertIn("Next difficulty adjustment: unknown", t, repr(bad))
            self.assertIn("Fastest (next block): 12", t, repr(bad))

    def test_failure_cached_and_waiters(self):
        import threading
        gate = threading.Event()
        started = threading.Event()

        def slow_fail(url):
            CALLS.append(url)
            started.set()
            gate.wait(2)
            raise OSError("down")
        B.FETCH_FN = slow_fail
        out = []
        threads = [threading.Thread(target=lambda: out.append(B.answer(""))) for _ in range(4)]
        for th in threads:
            th.start()
        started.wait(2)
        time.sleep(0.1)
        gate.set()
        for th in threads:
            th.join(5)
        self.assertLessEqual(len(CALLS), 2, CALLS)
        self.assertEqual(out, [B.UNKNOWN] * 4)
        B.FETCH_FN = fake_fetch
        CALLS.clear()
        self.assertEqual(B.answer(""), B.UNKNOWN)
        self.assertEqual(CALLS, [])

    def test_cache_used(self):
        B.answer("")
        B.answer("")
        self.assertEqual(len(CALLS), 2)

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
                return B.FEES_URL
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
                h["location"] = "https://mempool.space/api/v1/fees/recommended?r=1"
                return self.parent.error("https", req, Resp(302, h), 302, "found", h)
            return Resp(200, email.message.Message(), json.dumps(fees()).encode())

        B.FETCH_FN = None
        try:
            with mock.patch.object(urllib.request.HTTPSHandler, "https_open", fake_open), \
                    mock.patch.object(B.time, "monotonic", side_effect=lambda: clock[0]):
                B._deadline.at = clock[0] + 20.0
                try:
                    B._fetch(B.FEES_URL)
                finally:
                    B._deadline.at = None
        finally:
            B.FETCH_FN = fake_fetch
        self.assertEqual(len(calls), 2, calls)
        self.assertLessEqual(calls[1], 8.0, calls)

    def test_url_checks(self):
        for bad in ("https://mempool.space:8443/x", "https://u:p@mempool.space/x", "http://mempool.space/x",
                    "https://evil.example/", "https://mempool.space.evil.example/"):
            self.assertFalse(B._ok_url(bad), bad)
        self.assertTrue(B._ok_url(B.FEES_URL))
        self.assertTrue(B._ok_url(B.DIFF_URL))

    def test_live_mode_public_and_never_exempt(self):
        self.assertEqual(B.mode(), "public")
        self.assertFalse(B.MOD_EXEMPT)
        self.assertFalse(B.mod_input_ok(""))




class ReviewFixes(Base):
    """Kepler #2 Bitcoin Fees review: L1 per-part cache, L2 leftover wording, L3 tiny fees."""

    def test_l1_partial_failure_does_not_redownload_every_request(self):
        for bad, good_url, bad_url in (("fees", B.DIFF_URL, B.FEES_URL), ("diff", B.FEES_URL, B.DIFF_URL)):
            B.clear_cache()
            FAIL.clear()
            FAIL.add(bad)
            CALLS.clear()
            for _ in range(3):
                t = B.answer("")
                self.assertIn("unknown", t)
            self.assertEqual(CALLS.count(good_url), 1, (bad, CALLS))
            self.assertEqual(CALLS.count(bad_url), 1, (bad, CALLS))

    def test_l1_concurrent_partial_failure_one_download_each(self):
        import threading
        FAIL.add("fees")
        out = []
        threads = [threading.Thread(target=lambda: out.append(B.answer(""))) for _ in range(5)]
        for th in threads:
            th.start()
        for th in threads:
            th.join(5)
        self.assertEqual(len(out), 5)
        self.assertEqual(CALLS.count(B.FEES_URL), 1, CALLS)
        self.assertEqual(CALLS.count(B.DIFF_URL), 1, CALLS)

    def test_l1_failed_part_retried_after_60_seconds_good_part_kept(self):
        clock = [time.time()]
        FAIL.add("diff")
        with mock.patch.object(B.time, "time", side_effect=lambda: clock[0]):
            t = B.answer("")
            self.assertIn("Next difficulty adjustment: unknown", t)
            FAIL.clear()
            CALLS.clear()
            clock[0] += 30
            t = B.answer("")
            self.assertIn("Next difficulty adjustment: unknown", t)
            self.assertEqual(CALLS, [])
            clock[0] += 31
            t = B.answer("")
            self.assertIn("Progress: 22.4%", t)
            self.assertEqual(CALLS, [B.DIFF_URL], CALLS)

    def test_l1_good_part_refreshes_after_its_own_cache_time(self):
        clock = [time.time()]
        FAIL.add("fees")
        with mock.patch.object(B.time, "time", side_effect=lambda: clock[0]):
            B.answer("")
            CALLS.clear()
            clock[0] += 121
            B.answer("")
            self.assertIn(B.DIFF_URL, CALLS)
            self.assertIn(B.FEES_URL, CALLS)

    def test_l1_both_failed_still_cached_failure(self):
        FAIL.add("all")
        self.assertEqual(B.answer(""), B.UNKNOWN)
        CALLS.clear()
        self.assertEqual(B.answer(""), B.UNKNOWN)
        self.assertEqual(CALLS, [])

    def test_l2_no_leftover_fear_greed_wording(self):
        src = open(B.__file__, encoding="utf-8").read()
        for bad in ("Crypto Bitcoin", "Fear", "Greed", "alternative.me", "fng", "\U0001F628"):
            self.assertNotIn(bad, src, bad)
        self.assertEqual(B.MENU_BUTTON["text"], "\u26CF\uFE0F Bitcoin Fees & Difficulty")
        self.assertIn("Send /btcfees to see recommended Bitcoin network fees", B.USAGE)
        self.assertNotIn("Crypto", B.answer(""))

    def test_l2_busy_reply_wording(self):
        with mock.patch.object(B.JOBS, "try_start", return_value=False):
            acts, sent = send_msg("/btcfees", privileged=True)
        busy = [t for _, t in sent if "busy" in t]
        self.assertTrue(busy, sent)
        self.assertIn("Bitcoin Fees & Difficulty is busy right now.", busy[0])
        self.assertNotIn("Crypto", busy[0])

    def test_l3_tiny_fee_not_shown_as_zero(self):
        self.assertEqual(B._fee(0.001), "<0.01")
        self.assertEqual(B._fee(0.004), "<0.01")
        self.assertEqual(B._fee(0.006), "0.01")
        self.assertEqual(B._fee(0.5), "0.5")
        self.assertEqual(B._fee(0), "0")
        self.assertEqual(B._fee(1), "1")
        DATA["fees"] = fees(minimumFee=0.001)
        t = B.answer("")
        self.assertIn("Minimum: <0.01", t)
        self.assertNotIn("Minimum: 0\n", t)



class OptionalNotes(Base):
    """Kepler #2 /btcfees fixes review: optional L1-L3."""

    def test_n1_age_line_shown_when_only_one_part_known(self):
        for bad in ("fees", "diff"):
            B.clear_cache()
            FAIL.clear()
            FAIL.add(bad)
            t = B.answer("")
            self.assertIn("unknown", t)
            self.assertIn("This result can be up to", t, bad)
        B.clear_cache()
        FAIL.clear()
        FAIL.add("all")
        self.assertNotIn("This result can be up to", B.answer(""))

    def test_n2_unused_fail_ttl_removed(self):
        self.assertFalse(hasattr(B, "FAIL_TTL"))
        self.assertEqual(B.PART_FAIL_TTL, 60.0)

    def test_n3_cached_result_follows_lowered_ttl(self):
        clock = [time.time()]
        real_cfg = B.cfg
        settings = {"ttl": 86400.0}

        def fake_cfg():
            c = dict(real_cfg())
            c["cache_seconds"] = settings["ttl"]
            return c
        with mock.patch.object(B, "cfg", side_effect=fake_cfg), \
                mock.patch.object(B.time, "time", side_effect=lambda: clock[0]):
            B.answer("")
            self.assertEqual(len(CALLS), 2)
            settings["ttl"] = 120.0
            clock[0] += 121
            B.answer("")
            self.assertEqual(len(CALLS), 4, CALLS)

    def test_n3_raised_ttl_does_not_extend_stored_ttl(self):
        clock = [time.time()]
        real_cfg = B.cfg
        settings = {"ttl": 120.0}

        def fake_cfg():
            c = dict(real_cfg())
            c["cache_seconds"] = settings["ttl"]
            return c
        with mock.patch.object(B, "cfg", side_effect=fake_cfg), \
                mock.patch.object(B.time, "time", side_effect=lambda: clock[0]):
            B.answer("")
            settings["ttl"] = 86400.0
            clock[0] += 121
            B.answer("")
            self.assertEqual(len(CALLS), 4, CALLS)

_uid = [998000]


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
        acts, sent = send_msg("/btcfees", privileged=True)
        self.assertEqual(_moderated(acts), [])
        self.assertTrue(any("Bitcoin Fees & Difficulty" in t and "Fastest" in t for _, t in sent), sent)

    def test_non_admin_gets_answer_in_public_mode(self):
        acts, sent = send_msg("/btcfees")
        self.assertTrue(any("Bitcoin Fees & Difficulty" in t and "Fastest" in t for _, t in sent), sent)

    def test_non_admin_gets_nothing_in_admins_mode(self):
        with mock.patch.object(B, "mode", return_value="admins"):
            acts, sent = send_msg("/btcfees")
        self.assertFalse(any("Bitcoin Fees & Difficulty" in t for _, t in sent), sent)
        self.assertEqual(CALLS, [])

    def test_command_never_shields_scam_phrases_or_links(self):
        for inp in ("dm me for support", "connect your wallet to claim", "https://claim-free-airdrop.example/connect", "evil.com"):
            alone, _ = send_msg(inp)
            acts, sent = send_msg("/btcfees " + inp)
            self.assertEqual(_moderated(acts), _moderated(alone), (inp, acts, alone))

    def test_pasted_secret_deleted_not_echoed(self):
        seed = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        for priv in (True, False):
            acts, sent = send_msg("/btcfees " + seed, privileged=priv)
            # KEP-591: in the group, Group Scam Guard deletes a seed/key paste first (admins too) and warns
            # the poster by private DM (gsg_seed_notice_dm); no STOP reply is posted in the group.
            self.assertTrue(any(a[0] == "deleteMessage" and "gsg_seed" in str(a[1]) for a in acts), (priv, acts))
            self.assertTrue(any(a[0] == "sendMessage" and "gsg_seed_notice" in str(a[1]) for a in acts), (priv, acts))
            self.assertFalse(any("abandon" in repr(a) for a in acts), (priv, acts))
            self.assertFalse(any("abandon" in t for _, t in sent), sent)

    def test_menu_button_visible_and_named_for_members_when_public(self):
        import free_tools_menu as M
        self.assertEqual(B.mode(), "public")
        for v in ({"private": False, "admin": False}, {"private": True, "admin": False}, {"private": False, "admin": True},
                  {"private": True, "admin": True}):
            cats = {c: btns for c, _l, btns in M.grouped(v)}
            texts = [b.get("text") for b in cats.get("trade", []) if b.get("callback_data") == "btcfees:open"]
            self.assertEqual(texts, ["⛏️ Bitcoin Fees & Difficulty"], (v, texts))

    def test_menu_button_admins_only_when_mode_admins(self):
        import free_tools_menu as M
        with mock.patch.object(B, "mode", return_value="admins"):
            for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
                self.assertNotIn("btcfees:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
            cats = {c: [b.get("callback_data") for b in btns] for c, _l, btns in M.grouped({"private": True, "admin": True})}
            self.assertIn("btcfees:open", cats.get("trade", []), cats.keys())


if __name__ == "__main__":
    unittest.main(verbosity=2)
