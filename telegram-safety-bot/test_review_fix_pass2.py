#!/usr/bin/env python3
"""Regression tests for Kepler #2 combined review of Dec 29 2026 11:17 AM PT (1 High, 6 Medium). Offline."""
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
TMP = tempfile.mkdtemp(prefix="bw_review2_")
os.environ["BAG_WATCH_DB"] = os.path.join(TMP, "bw.sqlite")
import bag_watch_tg as BW  # noqa: E402

CFG = dict(BW.DEFAULTS, mode="public", holders_only=True)
BW.cfg = lambda: dict(CFG)
W1 = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
W2 = "9xQeWvG816bUx9EPjHmaT23yvVM2ZWbrrpZb9PusVFin"
SEED = " ".join(["abandon"] * 11 + ["about"])
M_A = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
M_B = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"


class FakeBot:
    DRY_RUN = False

    def __init__(self, admins=()):
        self.sent, self.acts, self.logs, self.admins = [], [], [], set(admins)

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "why": why})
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


def dm(uid, text):
    return {"message_id": 5, "from": {"id": uid}, "chat": {"id": uid, "type": "private"}, "text": text}


def holdings(wallet):
    return [{"mint": M_A, "symbol": "BONK", "amount": 1_000_000.0, "decimals": 5, "program": "spl"},
            {"mint": M_B, "symbol": "JUP", "amount": 100.0, "decimals": 6, "program": "spl"}]


MARKET = {M_A: {"price": 0.00002, "liq": 200000.0, "vol24": 300000.0, "txns24": 12000, "symbol": "BONK", "found": True},
          M_B: {"price": 1.0, "liq": 500000.0, "vol24": 900000.0, "txns24": 5000, "symbol": "JUP", "found": True}}


def market(mints):
    return {m: dict(MARKET.get(m, {"found": False, "price": None, "liq": None})) for m in mints}


def reset():
    for suffix in ("", "-wal", "-journal"):
        if os.path.exists(BW.DB_PATH + suffix):
            os.remove(BW.DB_PATH + suffix)
    BW._cool.clear()
    BW._db_ready.clear()
    BW.CLOCK = time.time
    BW.GT_FN = None
    BW.SYNC = True
    BW.HOLDINGS_FN = holdings
    BW.MARKET_FN = market
    BW.RUG_FN = lambda m: {"ok": True, "mint_auth": "", "freeze_auth": "", "conc": 20.0}
    BW.CCAT_FN = lambda w: 5_000_000
    CFG.update(mode="public", holders_only=True)


def wait_jobs():
    for _ in range(100):
        if BW._setup_jobs[0] == 0:
            return
        time.sleep(0.05)


class BagWatchHigh(unittest.TestCase):
    def setUp(self):
        reset()

    def test_n1_stop_during_setup_does_not_resave(self):
        b = FakeBot()
        gate = threading.Event()

        def slow(wallet):
            gate.wait(5)
            return holdings(wallet)
        BW.HOLDINGS_FN = slow
        BW.SYNC = False
        try:
            BW.handle_private(b, dm(70, "/bagwatch " + W1))
            time.sleep(0.2)
            BW.handle_private(b, dm(70, "/bagwatch stop"))
            self.assertIn("deleted", b.sent[-1]["text"])
            gate.set()
            wait_jobs()
            time.sleep(0.2)
        finally:
            BW.SYNC = True
        st = BW.user_state(70)
        self.assertFalse(st and st.get("active"), st)
        self.assertEqual(BW.watched_coins(70), [])
        self.assertTrue(any("cancelled" in x["text"] for x in b.sent), b.sent)

    def test_n1_cancel_during_setup_does_not_resave(self):
        tok = BW.begin_setup(71)
        BW.cancel_setup(71)
        self.assertEqual(BW.start_watch(71, W1, False, tok), BW.CANCELLED)
        self.assertEqual(BW.watched_coins(71), [])

    def test_n1_older_setup_finishing_last_does_not_overwrite_newer(self):
        t1 = BW.begin_setup(72)
        t2 = BW.begin_setup(72)
        self.assertIn("Bag Watch is on", BW.start_watch(72, W2, True, t2))
        self.assertEqual(BW.start_watch(72, W1, True, t1), BW.CANCELLED)
        self.assertEqual(BW.user_state(72)["wallet"], W2)

    def test_n5_generation_never_reused_after_stop(self):
        BW.start_watch(73, W1, False)
        g1 = BW.user_state(73)["gen"]
        BW.stop_watch(73)
        BW.start_watch(73, W1, False)
        g2 = BW.user_state(73)["gen"]
        self.assertGreater(g2, g1)
        with BW.db() as con:
            self.assertFalse(BW._still(con, 73, g1))

    def test_n6_failed_checking_reply_releases_slot(self):
        class Bad(FakeBot):
            def send(self, text, why, **kw):
                if "Checking" in text:
                    raise RuntimeError("boom")
                return super().send(text, why, **kw)
        BW.SYNC = False
        before = BW._setup_jobs[0]
        try:
            BW.handle_private(Bad(), dm(74, "/bagwatch " + W1))
        finally:
            BW.SYNC = True
        self.assertEqual(BW._setup_jobs[0], before)


class BagWatchMedium(unittest.TestCase):
    def setUp(self):
        reset()

    def _watch_two(self, uid):
        BW.start_watch(uid, W1, False)
        BW.run_cycle(FakeBot())

    def test_n2_collapsed_coin_not_checked_this_cycle_is_kept(self):
        t = [1000.0]
        BW.CLOCK = lambda: t[0]
        self._watch_two(80)
        CFG["max_mints_per_cycle"] = 1
        try:
            t[0] += 4000
            # BONK collapses (price gone) but is not among the coins checked this cycle (limit 1)
            BW.MARKET_FN = lambda ms: {m: ({"price": None, "liq": 5.0, "vol24": 0.0, "txns24": 0, "symbol": "BONK",
                                            "found": True} if m == M_A else dict(MARKET[m])) for m in ms}
            with BW.db() as con:   # make JUP the oldest so it is checked first, BONK is skipped by the limit
                con.execute("UPDATE bw_coins SET checked_at=1 WHERE mint=?", (M_B,))
                con.execute("UPDATE bw_coins SET checked_at=2 WHERE mint=?", (M_A,))
                con.execute("UPDATE bw_users SET holdings_at=0 WHERE user_id=80")
            BW.run_cycle(FakeBot())
            self.assertIn(M_A, [c["mint"] for c in BW.watched_coins(80)])
        finally:
            CFG.pop("max_mints_per_cycle", None)

    def test_n3_gt_failure_is_not_a_miss(self):
        self._watch_two(81)
        BW.MARKET_FN = lambda ms: {m: {"found": False, "price": None, "liq": None, "vol24": None, "txns24": None}
                                   for m in ms}
        BW.GT_FN = lambda m: None   # GeckoTerminal down / 429
        b = FakeBot()
        for _ in range(3):
            BW.run_cycle(b)
        self.assertFalse(any("ANY trading pool" in x["text"] for x in b.sent), b.sent)
        with BW.db() as con:
            self.assertEqual([r[0] for r in con.execute("SELECT miss_count FROM bw_coins WHERE user_id=81")], [0, 0])

    def test_n3_confirmed_empty_still_alerts(self):
        self._watch_two(82)
        BW.MARKET_FN = lambda ms: {m: {"found": False, "price": None, "liq": None, "vol24": None, "txns24": None}
                                   for m in ms}
        BW.GT_FN = lambda m: {"found": False, "confirmed_empty": True, "price": None, "liq": None, "vol24": None,
                              "txns24": None}
        b = FakeBot()
        for _ in range(3):
            BW.run_cycle(b)
        self.assertTrue(any("ANY trading pool" in x["text"] for x in b.sent), b.sent)

    def test_n3_gt_missing_fields_stay_unknown(self):
        import requests

        class R:
            status_code = 200

            def json(self):
                return {"data": [{"attributes": {"base_token_price_usd": "0.5"}}]}
        old_get, old_mkt = requests.get, BW.MARKET_FN
        requests.get, BW.MARKET_FN = (lambda *a, **k: R()), None
        try:
            g = BW.fetch_market_gt(M_A)
        finally:
            requests.get, BW.MARKET_FN = old_get, old_mkt
        self.assertTrue(g["found"])
        self.assertIsNone(g["liq"])
        self.assertIsNone(g["vol24"])
        self.assertIsNone(g["txns24"])

    def test_n6_missing_authority_field_is_unknown(self):
        s = BW.summarize_rug({"mint": M_A, "token": {"supply": 1}})
        self.assertFalse(s["mint_auth_known"])
        coin = {"symbol": "BONK", "auth_known": 1, "mint_auth": "SomeAuthority111", "freeze_auth": ""}
        ev, upd = BW.detect(coin, dict(MARKET[M_A]), s, CFG, {})
        self.assertFalse(any(k == "mint_auth" for k, _, _ in ev))
        self.assertNotIn("mint_auth", upd)


class PhishingN1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, "/workspace/tools/phishing-screenshot-checker")
        from psc import analyze
        cls.A = analyze

    def test_real_requests_not_safe(self):
        for s in ["Don't delay send your seed phrase", "Not a problem send your seed phrase",
                  "Send your seed phrase and keep it secret"]:
            self.assertNotEqual(self.A.analyze_text(s)["verdict"], "Safe", s)

    def test_clear_warnings_stay_safe(self):
        for s in ["Never share your seed phrase", "Don't send your seed phrase to anyone",
                  "We will never ask for your seed phrase", "Write your seed phrase on paper and keep it offline",
                  "Support will never ask you to send your seed phrase", "Never install AnyDesk for someone who contacts you"]:
            self.assertEqual(self.A.analyze_text(s)["verdict"], "Safe", s)


class CieloN1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, "/workspace/tools/cielo-import")
        from cieloimport import parse
        cls.P = parse

    def test_pretty_keypair_json_refused(self):
        kp = "[\n" + ",\n".join(str((i * 7) % 256) for i in range(64)) + "\n]"
        self.assertTrue(self.P.parse_list(kp)["secret"])

    def test_seed_split_on_lines_with_addresses_refused(self):
        seed = "abandon ability able about above absent absorb abstract absurd abuse access accident".split()
        txt = "%s %s\n%s %s" % (W1, " ".join(seed[:6]), W2, " ".join(seed[6:]))
        self.assertTrue(self.P.parse_list(txt)["secret"])

    def test_header_column_no_fallback(self):
        txt = "wallet,token\n0x%s,%s" % ("a" * 40, M_A)
        r = self.P.parse_list(txt)
        self.assertEqual(r["wallets"], [])


class Installers(unittest.TestCase):
    def test_ape_patch_guided_disabled(self):
        env = dict(os.environ)
        env.pop("ALLOW_PATCH_GUIDED", None)
        r = subprocess.run([sys.executable, "/workspace/tools/ape-check/patch_guided.py"], capture_output=True,
                           text=True, env=env, timeout=30)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("DISABLED", r.stderr + r.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
