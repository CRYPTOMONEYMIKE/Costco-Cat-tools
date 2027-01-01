#!/usr/bin/env python3
"""Recent Crypto Hacks Radar tests. Offline (feed is faked); bot paths redirected to a temp folder."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("BAG_WATCH_DB", os.path.join(tempfile.mkdtemp(prefix="bwtest_"), "bw.sqlite"))
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)
import hack_radar_tg as H  # noqa: E402

# P8-L6: a moderation case can write points; keep that out of the live points.json.
import features as _features_for_points  # noqa: E402
if not hasattr(_features_for_points, "POINTS_PATH"):
    raise SystemExit("test setup: features.POINTS_PATH is missing, refusing to run against live files")
_features_for_points.POINTS_PATH = os.path.join(tempfile.mkdtemp(prefix="points_test_"), "points.json")


H.SYNC = True
CFG = dict(H.DEFAULTS, mode="public")
H.cfg = lambda: dict(CFG)
NOW = time.time()


def hack(name, days_ago, amount=1000, chains=("Solana",), returned=None):
    return {"date": int(NOW - days_ago * 86400), "name": name, "amount": amount, "chain": list(chains),
            "returnedFunds": returned, "classification": None, "technique": None, "targetType": "DeFi Protocol"}


FEED = [hack("Brasil Bitcoin", 0, 6700000, ("Tron", "Solana")), hack("Save", 1, 10000), hack("Old One", 40, 5),
        hack("DeBank", 2, 21128, (), 21128), hack("MOOAR", 2, None, ())]


class FakeBot:
    DRY_RUN = True

    def __init__(self):
        self.sent = []

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append(text)
        return {"ok": True}

    def log(self, *a, **k):
        pass

    def is_privileged(self, msg):
        return False

    def msg_thread(self, msg):
        return None


def dm(uid, text):
    return {"message_id": 5, "from": {"id": uid}, "chat": {"id": uid, "type": "private"}, "text": text}


class T(unittest.TestCase):
    def setUp(self):
        CFG["mode"] = "public"
        H.COOL.clear()
        H._cache.update(at=0.0, rows=None)
        H.FETCH_FN = lambda: list(FEED)

    def test_week(self):
        b = FakeBot()
        H.run(b, dm(1, "/hackradar"), "", True)
        t = b.sent[-1]
        self.assertIn("Brasil Bitcoin", t)
        self.assertIn("Save", t)
        self.assertNotIn("Old One", t)
        self.assertIn("amount unknown", t)
        self.assertIn("funds returned: all", t)
        self.assertIn("List fetched", t)
        self.assertLessEqual(len(t), 4096)

    def test_lookup(self):
        b = FakeBot()
        H.run(b, dm(2, "x"), "old one", True)
        self.assertIn("Old One", b.sent[-1])
        H.COOL.clear()
        b = FakeBot()
        H.run(b, dm(3, "x"), "nosuchprotocol", True)
        self.assertIn("does not prove", b.sent[-1])

    def test_feed_failure_is_unknown(self):
        def boom():
            raise RuntimeError("down")
        H.FETCH_FN = boom
        b = FakeBot()
        H.run(b, dm(4, "x"), "", True)
        self.assertIn("unknown", b.sent[-1])
        self.assertNotIn("No hacks", b.sent[-1])

    def test_bad_query(self):
        b = FakeBot()
        H.run(b, dm(5, "x"), r"<script>alert(1)<\/script>", True)
        self.assertIn("just a protocol", b.sent[-1])

    def test_off(self):
        CFG["mode"] = "off"
        b = FakeBot()
        self.assertFalse(H.run(b, dm(6, "x"), "", True))
        self.assertEqual(b.sent, [])

    def test_button_and_start_show_week_and_menu_grouped(self):
        import bot
        td = tempfile.mkdtemp(prefix="hradar_")
        saved = {n: getattr(bot, n) for n in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH") if hasattr(bot, n)}
        for n, v in saved.items():
            setattr(bot, n, os.path.join(td, os.path.basename(v)))
        sent = []
        try:
            with mock.patch.object(H, "mode", return_value="public"), mock.patch.object(H, "SYNC", True), \
                    mock.patch.object(H, "FETCH_FN", lambda: list(FEED)), \
                    mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append(t_) or {"ok": True}), \
                    mock.patch.object(bot, "act", return_value={"ok": True}):
                bot.process({}, {"update_id": 71, "message": dm(717171, "/start hackradar")})
                bot.process({}, {"update_id": 72, "message": dm(727272, "/hackradar")})
        finally:
            for n, v in saved.items():
                setattr(bot, n, v)
        self.assertEqual(sum("last 7 days" in s for s in sent), 2, sent)
        import free_tools_menu
        safety = [btns for cid, _, btns in free_tools_menu.grouped() if cid == "safety"]
        if H.is_on():
            self.assertTrue(safety and "hackradar" in [free_tools_menu._button_key(b) for b in safety[0]])



class Pass5Lows(unittest.TestCase):
    def setUp(self):
        H._cache.update(at=0.0, rows=None, skipped=0)

    def rows(self, feed):
        H.FETCH_FN = lambda: feed
        try:
            return H.rows()
        finally:
            H.FETCH_FN = None

    def test_dotted_name_lookup(self):
        # P4-N6
        now = int(time.time())
        data, fetched = self.rows([{"date": now - 100, "name": "Curve.fi", "amount": 1000, "chain": ["Ethereum"]}])
        t = H.report("curve.fi", data, fetched)
        self.assertIn("Curve", t)
        self.assertNotIn("No hacks listed", t)
        self.assertIn("\u200b", t)   # still defanged when shown

    def test_extreme_values(self):
        # P4-N7
        now = int(time.time())
        data, fetched = self.rows([
            {"date": now - 100, "name": "Huge", "amount": 10**400, "chain": []},
            {"date": now - 100, "name": "Big1", "amount": 1e308, "chain": []},
            {"date": now - 100, "name": "Big2", "amount": 1e308, "chain": []},
            {"date": 10**20, "name": "BadDate", "amount": 1, "chain": []},
            {"date": now - 100, "name": "Fine", "amount": 5_000_000, "chain": []},
        ])
        t = H.report("", data, fetched)
        self.assertNotIn("inf", t)
        self.assertNotIn("BadDate", t)
        self.assertIn("$5.00M", t)
        self.assertGreaterEqual(H._cache.get("skipped", 0), 1)

    def test_trim_keeps_whole_entries(self):
        now = int(time.time())
        feed = [{"date": now - 100 - i, "name": "Protocol%02d" % i + "x" * 40, "amount": 1000, "chain": ["Ethereum"]}
                for i in range(40)]
        data, fetched = self.rows(feed)
        old = H.MAX_ROWS
        H.MAX_ROWS = 40
        try:
            t = H.report("", data, fetched)
        finally:
            H.MAX_ROWS = old
        self.assertLessEqual(H._u16(t), 4000)
        lines = t.split("\n")
        for i, ln in enumerate(lines):
            if ln.startswith("\u2022 "):
                self.assertTrue(i + 1 < len(lines) and lines[i + 1].startswith("   "), ln)


class Pass6Dates(unittest.TestCase):
    def test_millisecond_and_old_dates_skipped(self):
        H._cache.update(at=0.0, rows=None, skipped=0)
        now = int(time.time())
        feed = [{"date": 1798290000000, "name": "Millis", "amount": 1, "chain": []},
                {"date": 100000, "name": "Ancient", "amount": 1, "chain": []},
                {"date": now + 3 * 86400, "name": "Future", "amount": 1, "chain": []},
                {"date": now - 100, "name": "Fine", "amount": 5, "chain": []}]
        H.FETCH_FN = lambda: feed
        try:
            data, fetched = H.rows()
        finally:
            H.FETCH_FN = None
        names = [h["name"] for h in data]
        self.assertEqual(names, ["Fine"])
        self.assertEqual(H._cache.get("skipped"), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
