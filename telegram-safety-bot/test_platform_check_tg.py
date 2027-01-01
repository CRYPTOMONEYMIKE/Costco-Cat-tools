#!/usr/bin/env python3
"""Is This Platform Legit? (/platformcheck) tests. Offline, dry-run, temp config, network blocked."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import json  # noqa: E402
import sys  # noqa: E402
import unittest  # noqa: E402
from unittest import mock  # noqa: E402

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
import atexit  # noqa: E402
import shutil  # noqa: E402

import platform_check_tg as P  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="platform_check_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
P.TAP_GAP_SECONDS = 0.0
with open(os.path.join(HERE, "config.json"), encoding="utf-8") as _f:
    LIVE_CFG = json.load(_f)
SEED = ("abandon ability able about above absent absorb abstract absurd abuse access accident "
        "account accuse achieve acid")
N = P.NQ - 1


def set_mode(m, **extra):
    p = os.path.join(_TEST_DIR, "cfg_%s.json" % m)
    sec = {"mode": m}
    sec.update(extra)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"platform_check": sec}, f)
    P.CFG_PATH = p


class FakeB:
    CHAT_ID = -100123

    def __init__(self, admin=True):
        self.admin = admin
        self.acts, self.sent, self.logs = [], [], []

    def act(self, method, why, **p):
        self.acts.append((method, why, p))
        return {"ok": True, "result": {"message_id": 5}}

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "why": why, "chat_id": chat_id, "markup": reply_markup})
        return {"ok": True, "result": {"message_id": 6}}

    def is_privileged(self, msg):
        return self.admin

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def msg_thread(self, msg):
        return None

    def screens(self):
        return [(p["text"], p.get("reply_markup")) for m, _w, p in self.acts if m == "editMessageText"]

    def toasts(self):
        return [p.get("text") for m, _w, p in self.acts if m == "answerCallbackQuery"]


def cb(uid, data, chat_type="private"):
    return {"id": "cb%d" % uid, "data": data, "from": {"id": uid, "first_name": "Tess"},
            "message": {"message_id": 50, "chat": {"id": uid if chat_type == "private" else -100123, "type": chat_type}}}


def tap(B, uid, data, chat_type="private"):
    return P.on_callback(B, cb(uid, data, chat_type))


def last(B):
    s = B.screens()
    return s[-1] if s else (None, None)


def buttons(markup):
    return [b for row in (markup or {}).get("inline_keyboard", []) for b in row]


def datas(markup):
    return [b.get("callback_data") for b in buttons(markup) if "callback_data" in b]


def msg(uid=7, text="/platformcheck", chat_type="private"):
    return {"message_id": 99, "text": text, "from": {"id": uid, "first_name": "Tess"},
            "chat": {"id": uid if chat_type == "private" else -100123, "type": chat_type}}


def answers(sent="n", **flags):
    return sent + "".join(flags.get(f, "n") for f in P.FLAG_IDS)


def walk(B, uid, ans):
    """Tap through every question by pressing the buttons actually shown."""
    tap(B, uid, "plchk:go")
    for k in range(P.NQ):
        _t, kb = last(B)
        want = [d for d in datas(kb) if d.startswith("plchk:q:%d:" % (k + 1)) and d.endswith(ans[:k + 1])]
        if len(want) != 1:
            raise AssertionError((k, datas(kb)))
        tap(B, uid, want[0])


class Base(unittest.TestCase):
    def setUp(self):
        set_mode("admins")
        P._last_tap.clear()
        P._group_user_hits.clear()
        P._group_chat_hits.clear()


class TestContent(Base):
    def test_flags_shape(self):
        self.assertEqual(N, 14)
        self.assertEqual(len(set(P.FLAG_IDS)), N)
        for fid, w, crit, q, why in P.FLAGS:
            self.assertIn(w, (5, 6, 8, 10))
            self.assertEqual(crit, w == 10 or fid == "remote", fid)
            self.assertTrue(q.endswith("?"), fid)
            self.assertGreater(len(why), 30)
        self.assertEqual(P.TOTAL_W, sum(f[1] for f in P.FLAGS))

    def test_every_screen_fits_and_callbacks_valid(self):
        full = "y" * P.NQ
        screens = [P.home_screen("Tess"), P.result_screen(full), P.plan_screen(full), P.reg_menu_screen(full),
                   P.reg_menu_screen(), P.result_screen("n" * P.NQ), P.plan_screen("n" * P.NQ),
                   P.plan_screen("y" + "n" * N)]
        screens += [P.question_screen(k, "y" * k) for k in range(P.NQ)]
        screens += [P.country_screen(c[0], full) for c in P.COUNTRIES] + [P.country_screen(c[0]) for c in P.COUNTRIES]
        for text, kb in screens:
            self.assertLess(len(text), 4096)
            for b in buttons(kb):
                self.assertLessEqual(len(b["text"]), 64)
                if "callback_data" in b:
                    self.assertLessEqual(len(b["callback_data"].encode()), 64, b["callback_data"])
                    self.assertTrue(P._CB_RE.match(b["callback_data"]), b["callback_data"])
                else:
                    self.assertTrue(b["url"].startswith("https://"))

    def test_country_links_official_https(self):
        hosts = ("securities-administrators.ca", "antifraudcentre-centreantifraude.ca",
                 "brokercheck.finra.org", "nmlsconsumeraccess.org", "ic3.gov", "reportfraud.ftc.gov",
                 "register.fca.org.uk", "fca.org.uk", "reportfraud.police.uk", "moneysmart.gov.au",
                 "scamwatch.gov.au", "esma.europa.eu", "iosco.org")
        for _c, _l, links in P.COUNTRIES:
            self.assertTrue(links)
            for _t, u in links:
                host = u.split("/")[2].removeprefix("www.")
                self.assertIn(host, hosts, u)

    def test_footer_present(self):
        for text, _kb in (P.home_screen(), P.result_screen("n" * P.NQ), P.plan_screen("n" * P.NQ)):
            self.assertIn(P.FOOTER, text)


class TestScoring(Base):
    def test_verdict_levels(self):
        self.assertEqual(P.verdict(answers())[0], "green")
        self.assertEqual(P.risk(answers()), 0)
        self.assertEqual(P.verdict(answers(secrecy="y"))[0], "yellow")
        self.assertEqual(P.verdict(answers(met_online="y", app_link="y", pay_wallet="y", pressure="y"))[0], "red")
        self.assertEqual(P.verdict(answers(chat_support="y", new_site="y", not_registered="y"))[0], "orange")
        for crit in ("guaranteed", "withdraw_fee", "frozen", "seed_ask"):
            self.assertEqual(P.verdict(answers(**{crit: "y"}))[0], "red", crit)

    def test_unsure_counts_half(self):
        a = answers(remote="u")
        self.assertEqual(P.risk(a), round(100 * 4 / P.TOTAL_W))
        self.assertEqual(P.verdict(a)[0], "orange")   # M1: an unsure critical answer is never green
        self.assertEqual(P.verdict(answers(new_site="u"))[0], "green")
        self.assertEqual(P.risk("y" * P.NQ), 100)
        self.assertEqual(P.risk("n" + "u" * N), 50)

    def test_sent_flag_not_scored(self):
        self.assertEqual(P.risk(answers(sent="y")), P.risk(answers(sent="n")))

    def test_result_lists_flags_critical_first(self):
        text, kb = P.result_screen(answers(sent="y", secrecy="y", withdraw_fee="y"))
        self.assertIn("known scam pattern", text)
        i_crit = text.index("Real platforms take fees")
        i_sec = text.index("Scammers coach victims")
        self.assertLess(i_crit, i_sec)
        self.assertIn("Do NOT pay any withdrawal fee", text)
        self.assertEqual(datas(kb)[0], "plchk:p:" + answers(sent="y", secrecy="y", withdraw_fee="y"))

    def test_plans_differ(self):
        red_sent = P.plan_screen(answers(sent="y", frozen="y"))[0]
        self.assertIn("recovery", red_sent.lower())
        self.assertIn("/firstaid", red_sent)
        self.assertIn("bank", red_sent)
        not_sent = P.plan_screen(answers(sent="n", frozen="y"))[0]
        self.assertIn("Stop here", not_sent)
        self.assertIn("Don't send anything yet", P.plan_screen(answers(sent="n"))[0])
        green_sent = P.plan_screen(answers(sent="y"))[0]
        self.assertIn("small withdrawal", green_sent)


class TestSiteCheck(Base):
    def test_official(self):
        for s in ("coinbase.com", "https://www.coinbase.com/signin", "phantom.app", "kraken.com/", "jup.ag",
                  "costcocat.com", "Binance.US"):
            r = P.check_site(s)
            self.assertEqual(r["level"], "ok", s)

    def test_lookalikes(self):
        cases = {"coinbase-pro-trade.com": "Coinbase", "krakken.com": "Kraken", "coinbsae.com": "Coinbase",
                 "solfare.com": "Solflare", "metamsk.io": "MetaMask", "crypto-com-login.com": "Crypto.com",
                 "phantom-wallet-claim.com": "Phantom", "ledger-support.io": "Ledger",
                 "https://user@binance.com.evil.top/x": "Binance", "bitget-vip.cc": "Bitget"}
        for s, brand in cases.items():
            r = P.check_site(s)
            self.assertEqual((r["level"], r["brand"]), ("bad", brand), s)
            self.assertIn("NOT" if "contains" in r["issues"][0] else "letters away", r["issues"][0])

    def test_homographs(self):
        self.assertEqual(P.check_site("c\u043einbase.com")["level"], "bad")
        self.assertEqual(P.check_site("xn--cinbase-g3a.com")["level"], "bad")
        self.assertEqual(P.check_site("coinbase\u3002com")["level"], "ok")

    def test_no_false_alarms(self):
        for s in ("cryptoacademy.org", "jupyter.org", "google.com", "phantomfans.net", "newtonfitness.com",
                  "geminiastrology.com", "someplatform.net"):
            self.assertEqual(P.check_site(s)["level"], "unknown", s)

    def test_warn_words_tld(self):
        r = P.check_site("profit-ai-trade.vip")
        self.assertEqual(r["level"], "warn")
        self.assertTrue(any(".vip" in i for i in r["issues"]))

    def test_invalid(self):
        for s in ("hello", "", "a..b", "http://", "x" * 300 + ".com"):
            self.assertIsNone(P.check_site(s), s)
        self.assertIn("doesn't look like a website", P.site_text(None))

    def test_site_text(self):
        t = P.site_text(P.check_site("coinbase-pro-trade.com"))
        self.assertIn("FAKE", t)
        self.assertIn("/linkxray coinbase-pro-trade.com", t)
        self.assertIn("official domain of Coinbase", P.site_text(P.check_site("coinbase.com")))
        self.assertIn("Not one of the well-known", P.site_text(P.check_site("someplatform.net")))


class TestFlow(Base):
    def test_full_walk_red(self):
        B = FakeB()
        S0 = P.run(B, msg(), "", True)
        self.assertTrue(S0)
        self.assertIn("plchk:go", datas(B.sent[-1]["markup"]))
        a = answers(sent="y", withdraw_fee="y", chat_support="u")
        walk(B, 7, a)
        text, kb = last(B)
        self.assertIn("known scam pattern", text)
        self.assertIn("Worth checking", text)
        self.assertTrue(any(x == "platformcheck_result" and k["level"] == "red" for x, k in B.logs))
        tap(B, 7, "plchk:p:" + a)
        self.assertIn("What to do now", last(B)[0])
        tap(B, 7, "plchk:g:" + a)
        self.assertIn("plchk:c:ca:" + a, datas(last(B)[1]))
        tap(B, 7, "plchk:c:ca:" + a)
        text, kb = last(B)
        self.assertIn("Canada", text)
        self.assertIn("https://www.securities-administrators.ca/registration/are-they-registered",
                      [b.get("url") for b in buttons(kb)])
        self.assertIn("plchk:g:" + a, datas(kb))
        tap(B, 7, "plchk:r:" + a)
        self.assertIn("Result", last(B)[0])

    def test_back_button(self):
        B = FakeB()
        tap(B, 7, "plchk:go")
        tap(B, 7, "plchk:q:1:y")
        tap(B, 7, "plchk:q:2:yn")
        self.assertIn("Question 3 of 15", last(B)[0])
        self.assertIn("plchk:q:1:y", datas(last(B)[1]))
        tap(B, 7, "plchk:q:1:y")
        self.assertIn("Question 2 of 15", last(B)[0])

    def test_question0_has_no_unsure(self):
        _t, kb = P.question_screen(0, "")
        self.assertEqual(datas(kb), ["plchk:q:1:y", "plchk:q:1:n"])

    def test_registration_from_home(self):
        B = FakeB()
        tap(B, 7, "plchk:regmenu")
        self.assertIn("plchk:cc:uk", datas(last(B)[1]))
        tap(B, 7, "plchk:cc:uk")
        self.assertIn("register.fca.org.uk", json.dumps(last(B)[1]))
        self.assertIn("plchk:regmenu", datas(last(B)[1]))

    def test_tampered_callbacks(self):
        B = FakeB()
        bad = ("plchk:q:3:y", "plchk:q:2:uy", "plchk:q:16:" + "n" * 16, "plchk:r:" + "n" * 14, "plchk:r:u" + "n" * 14,
               "plchk:c:zz:" + "n" * 15, "plchk:x", "plchk:q:1:", "cacad:home", "plchk:p:" + "q" * 15)
        for d in bad:
            tap(B, 7, d)
            self.assertIn("expired", B.toasts()[-1] or "", d)

    def test_double_tap_ignored(self):
        P.TAP_GAP_SECONDS = 5.0
        try:
            B = FakeB()
            tap(B, 7, "plchk:go")
            n = len(B.screens())
            tap(B, 7, "plchk:go")
            self.assertEqual(len(B.screens()), n)
        finally:
            P.TAP_GAP_SECONDS = 0.0

    def test_site_command(self):
        B = FakeB()
        P.run(B, msg(text="/platformcheck coinbase-pro-trade.com"), "coinbase-pro-trade.com", True)
        self.assertIn("FAKE", B.sent[-1]["text"])
        self.assertEqual(datas(B.sent[-1]["markup"]), ["plchk:go"])
        self.assertTrue(any(x == "platformcheck_site" and k["level"] == "bad" for x, k in B.logs))
        self.assertNotIn("coinbase-pro", json.dumps(B.logs))

    def test_stateless_nothing_written(self):
        before = set(os.listdir(os.path.join(HERE, "data"))) if os.path.isdir(os.path.join(HERE, "data")) else set()
        B = FakeB()
        walk(B, 7, answers(sent="y", frozen="y"))
        after = set(os.listdir(os.path.join(HERE, "data"))) if os.path.isdir(os.path.join(HERE, "data")) else set()
        self.assertEqual(before, after)
        self.assertNotIn("Tess", json.dumps(B.logs))


class TestAccess(Base):
    def test_modes(self):
        set_mode("off")
        self.assertFalse(P.handles("platformcheck"))
        self.assertFalse(P.run(FakeB(), msg(), "", True))
        set_mode("admins")
        self.assertTrue(P.handles("platformcheck"))
        self.assertTrue(P.handles("legitcheck"))
        self.assertFalse(P.is_on())
        set_mode("public")
        self.assertTrue(P.is_on())
        set_mode("weird")
        self.assertEqual(P.mode(), "off")

    def test_non_admin_blocked(self):
        B = FakeB(admin=False)
        self.assertFalse(P.run(B, msg(), "", True))
        tap(B, 7, "plchk:go")
        self.assertIn("switched off", B.toasts()[-1])
        set_mode("public")
        self.assertTrue(P.run(B, msg(), "", True))

    def test_group_button_only(self):
        B = FakeB()
        with mock.patch.object(P, "_schedule_group_delete") as sd:
            self.assertTrue(P.run(B, msg(chat_type="supergroup", text="/platformcheck scam.top"), "scam.top", False))
            self.assertTrue(sd.called)
        self.assertEqual(len(B.sent), 1)
        self.assertNotIn("scam.top", B.sent[0]["text"])
        self.assertEqual(buttons(B.sent[0]["markup"])[0]["url"], P.deep_link())
        with mock.patch.object(P, "_schedule_group_delete"):
            P.run(B, msg(chat_type="supergroup"), "", False)
            P.run(B, msg(uid=8, chat_type="supergroup"), "", False)
        self.assertEqual(len(B.sent), 1)

    def test_group_tap_opens_private(self):
        B = FakeB()
        tap(B, 7, "plchk:go", chat_type="supergroup")
        self.assertEqual(B.acts[-1][2].get("url"), P.deep_link())
        self.assertEqual(B.screens(), [])

    def test_cfg_clamps(self):
        set_mode("admins", group_user_cooldown_seconds="junk", group_delete_seconds=10 ** 7)
        c = P.cfg()
        self.assertEqual(c["group_user_cooldown_seconds"], 60.0)
        self.assertEqual(c["group_delete_seconds"], 3600.0)

    def test_timer_fallback(self):
        started = []

        class FakeTimer:
            def __init__(self, secs, fn):
                self.daemon = False

            def start(self):
                started.append(1)
        with mock.patch.object(P, "_bot_module", return_value=None), mock.patch.object(P.threading, "Timer", FakeTimer):
            P._schedule_group_delete(FakeB(), -5, 77, 120)
        self.assertEqual(started, [1])
        self.assertIsNone(P._schedule_group_delete(FakeB(), -5, 77, 0))


class TestSecrets(Base):
    def test_seed_refused_dm_and_group(self):
        for private in (True, False):
            B = FakeB()
            m = msg(text="/platformcheck " + SEED, chat_type="private" if private else "supergroup")
            self.assertTrue(P.run(B, m, SEED, private))
            self.assertTrue(any(meth == "deleteMessage" for meth, _w, _p in B.acts), B.acts)
            blob = json.dumps(B.sent) + json.dumps(B.acts) + json.dumps(B.logs)
            self.assertNotIn("abandon", blob)
            self.assertTrue(any(a == "platformcheck_secret_refused" for a, _k in B.logs))

    def test_seed_refused_for_non_admin_via_guided(self):
        import guided_tools as G
        B = FakeB(admin=False)
        res = G.on_command(B, {}, msg(text="/platformcheck " + SEED, chat_type="supergroup"), "platformcheck", SEED)
        self.assertTrue(res)
        self.assertNotIn("abandon", json.dumps(B.sent))

    def test_keys(self):
        self.assertTrue(P._secret("[" + ",".join(["12"] * 64) + "]"))
        self.assertFalse(P._secret("coinbase-pro-trade.com"))
        self.assertFalse(P._secret("https://example.com/path?x=1"))

    def test_redact(self):
        self.assertEqual(P.redact_for_log("/platformcheck " + SEED), "/platformcheck [input not logged]")
        self.assertEqual(P.redact_for_log("/LegitCheck@CostcopussycatCCAT_bot x.com"), "/legitcheck [input not logged]")
        self.assertIsNone(P.redact_for_log("/platformcheck"))
        self.assertIsNone(P.redact_for_log("/platformcheckx a"))
        self.assertFalse(P.mod_input_ok("x.com"))


class TestIntegration(Base):
    def test_registered(self):
        import guided_tools as G
        self.assertIn("platform_check_tg", G.TOOL_MODULES)
        self.assertEqual(G.KNOWN_COMMANDS.get("platform_check_tg"), ("platformcheck", "legitcheck"))
        self.assertTrue(G.owns_callback("platformcheck:open"))
        self.assertTrue(G.owns_callback("plchk:home"))

    def test_guided_routes(self):
        import guided_tools as G
        B = FakeB()
        G.on_menu_callback(B, cb(7, "plchk:go"))
        self.assertIn("Question 1 of 15", last(B)[0])

    def test_no_clash(self):
        import guided_tools as G
        for name, cmds in G.KNOWN_COMMANDS.items():
            if name != "platform_check_tg":
                self.assertFalse(set(cmds) & set(P.COMMANDS), name)
        for t in G.tools():
            if t.__name__ != "platform_check_tg":
                self.assertNotEqual(getattr(t, "CALLBACK_PREFIX", None), P.CALLBACK_PREFIX)
                self.assertNotEqual(t.KEY, P.KEY)

    def test_live_config(self):
        self.assertEqual(LIVE_CFG.get("platform_check", {}).get("mode"), "public")  # public since Dec 30 2026 3:21 PM PT

    def test_menu_hide(self):
        import free_tools_menu as M
        P.CFG_PATH = os.path.join(HERE, "config.json")
        old = getattr(M.VIEWER, "info", None)
        try:
            M.VIEWER.info = {"private": True, "admin": True}
            self.assertFalse(M._hide_admins_only_platform_check())
            # public since Dec 30 2026 3:21 PM PT: button shows for everyone
            M.VIEWER.info = {"private": False, "admin": True}
            self.assertFalse(M._hide_admins_only_platform_check())
            M.VIEWER.info = {"private": True, "admin": False}
            self.assertFalse(M._hide_admins_only_platform_check())
        finally:
            M.VIEWER.info = old


class TestReviewFixesV2(Base):
    """Kepler #2 review of v1 (Dec 30 2026): H1-H2, M1-M5, L1-L6."""

    def test_h1_backslash_and_encoded_at(self):
        for u in ("https://evil.xyz\\@coinbase.com", "https://evil.xyz%5C@coinbase.com", "https://evil.xyz%5c@coinbase.com",
                  "https:\\\\evil.xyz\\coinbase.com", "https://evil.xyz%2F@coinbase.com", "evil.xyz\\@coinbase.com",
                  "https://evil.xyz%255C@coinbase.com", "HTTPS://EVIL.XYZ\\@COINBASE.COM"):
            self.assertEqual(P.parse_host(u), "evil.xyz", u)
            r = P.check_site(u)
            self.assertEqual(r["reg"], "evil.xyz", u)
            self.assertIsNone(r["official"], u)
            self.assertEqual(r["level"], "bad", u)
            self.assertNotIn("official domain of", P.site_text(r))
            self.assertIn("really opens evil.xyz", " ".join(r["issues"]))

    def test_h1_userinfo(self):
        self.assertEqual(P.parse_host("https://evil.xyz%40coinbase.com/x"), "coinbase.com")
        r = P.check_site("https://evil.xyz%40coinbase.com/x")
        self.assertEqual(r["level"], "warn")
        self.assertIn("'@'", r["issues"][0])
        r = P.check_site("https://coinbase.com@evil.xyz/login")
        self.assertEqual((r["reg"], r["level"], r["brand"]), ("evil.xyz", "bad", "Coinbase"))
        self.assertEqual(P.check_site("https://www.coinbase.com/signin?next=/home")["level"], "ok")
        self.assertEqual(P.check_site("https://help.coinbase.com/en/coinbase")["level"], "ok")

    def test_h2_firstaid_whenever_wallet_at_risk(self):
        for k in ("seed_ask", "remote"):
            for v in ("y", "u"):
                for sent in ("y", "n"):
                    a = answers(sent=sent, **{k: v})
                    self.assertTrue(P.danger(a))
                    res = P.result_screen(a)[0]
                    plan = P.plan_screen(a)[0]
                    for text in (res, plan):
                        self.assertIn(P.FIRSTAID_LINE, text, (k, v, sent))
                    self.assertLess(res.index(P.FIRSTAID_LINE), res.index(P.verdict(a)[1]))
                    self.assertLess(plan.index(P.FIRSTAID_LINE), plan.index("1. "))
        self.assertIn("open /firstaid NOW", P.FIRSTAID_LINE)
        self.assertIn("connected your wallet", P.FIRSTAID_LINE)
        for a in (answers(), answers(sent="y", frozen="y"), answers(guaranteed="u")):
            self.assertFalse(P.danger(a))
            self.assertNotIn(P.FIRSTAID_LINE, P.result_screen(a)[0])
            self.assertNotIn(P.FIRSTAID_LINE, P.plan_screen(a)[0])

    def test_h2_red_not_sent_plan_is_not_mild(self):
        plan = P.plan_screen(answers(sent="n", seed_ask="y"))[0]
        self.assertNotIn("Don't send anything yet", plan)
        self.assertIn("Stop here", plan)

    def test_m1_classic_combos(self):
        self.assertEqual(P.verdict(answers(remote="y"))[0], "red")
        for combo in (dict(met_online="y", app_link="y"), dict(met_online="y", pay_wallet="y"),
                      dict(met_online="y", small_win="y"), dict(met_online="y", secrecy="y"),
                      dict(app_link="y", pay_wallet="y"), dict(small_win="y", pressure="y")):
            self.assertEqual(P.verdict(answers(**combo))[0], "red", combo)
        self.assertEqual(P.verdict(answers(chat_support="y", new_site="y", secrecy="y"))[0], "orange")
        self.assertEqual(P.verdict(answers(seed_ask="u"))[0], "orange")
        self.assertEqual(P.verdict(answers(app_link="y", not_registered="y"))[0], "orange")
        self.assertEqual(P.verdict(answers(new_site="y"))[0], "yellow")
        self.assertEqual(P.verdict(answers(met_online="u", app_link="u"))[0], "yellow")
        self.assertEqual(P.verdict(answers())[0], "green")

    def test_m2_real_sites_not_typosquats(self):
        for s in ("finance.com", "meteor.com", "solarflare.com", "radium.com", "revolt.chat", "trevor.org",
                  "bitcamp.org", "https://www.finance.com/news"):
            r = P.check_site(s)
            self.assertNotEqual(r["level"], "bad", s)
            self.assertIsNone(r["brand"], s)
            self.assertFalse(any("typosquat" in i for i in r["issues"]), s)
        self.assertIn("If you meant Binance", P.site_text(P.check_site("finance.com")))
        for s, b in (("coinbsae.com", "Coinbase"), ("c0inbase.com", "Coinbase"), ("binnance.com", "Binance"),
                     ("phantorn.app", "Phantom"), ("radium-claim.com", "Raydium"), ("finance-bonus.top", "Binance"),
                     ("solfare.com", "Solflare"), ("krakken.com", "Kraken")):
            r = P.check_site(s)
            self.assertEqual((r["level"], r["brand"]), ("bad", b), s)

    def test_m3_bait_whole_tokens(self):
        for s in ("proton.me", "learn.org", "helpscout.net", "provident.com", "yieldstreet.example", "earnest.com",
                  "tradewinds.org", "supporters.net"):
            r = P.check_site(s)
            self.assertFalse(any("bait words" in i for i in r["issues"]), s)
        self.assertEqual(P.bait_words("coinbase-pro-trade.com"), ["pro", "trade"])
        self.assertEqual(P.bait_words("coinbasesupport.net"), ["support"])
        self.assertEqual(P.bait_words("secure-login.example"), ["secure", "login"])
        self.assertEqual(P.bait_words("proton.me"), [])

    def test_m4_cryptocompare_and_paypal_me(self):
        r = P.check_site("cryptocompare.com")
        self.assertEqual((r["level"], r["brand"]), ("unknown", None))
        for s in ("cryptonews.com", "cryptocomics.net", "cryptocompare.com/coins"):
            self.assertIsNone(P.check_site(s)["brand"], s)
        r = P.check_site("paypal.me")
        self.assertEqual((r["level"], r["official"]), ("ok", "PayPal"))
        self.assertEqual(P.check_site("https://paypal.me/someone")["level"], "ok")
        for s in ("crypto-com-login.com", "cryptocom-support.xyz", "crypto.com.verify-now.top"):
            self.assertEqual((P.check_site(s)["level"], P.check_site(s)["brand"]), ("bad", "Crypto.com"), s)

    def test_m5_public_suffixes_and_free_hosts(self):
        self.assertEqual(P.registrable("www.servicesaustralia.gov.au"), "servicesaustralia.gov.au")
        self.assertEqual(P.registrable("www.tax.service.gov.uk"), "service.gov.uk")
        self.assertEqual(P.registrable("a.b.example.co.za"), "example.co.za")
        self.assertEqual(P.registrable("coinbase-login.vercel.app"), "coinbase-login.vercel.app")
        self.assertEqual(P.registrable("x.y.github.io"), "y.github.io")
        self.assertEqual(P.registrable("evil.s3.amazonaws.com"), "evil.s3.amazonaws.com")
        r = P.check_site("https://my-airdrop.vercel.app/claim")
        self.assertEqual(r["reg"], "my-airdrop.vercel.app")
        self.assertEqual(r["level"], "warn")
        self.assertTrue(any("free hosting" in i for i in r["issues"]))
        self.assertIn("/linkxray my-airdrop.vercel.app", P.site_text(r))
        r = P.check_site("phantom-wallet.netlify.app")
        self.assertEqual((r["level"], r["brand"]), ("bad", "Phantom"))
        r = P.check_site("plain.pages.dev")
        self.assertEqual(r["level"], "warn")
        self.assertNotEqual(P.check_site("www.gov.uk")["level"], "bad")

    def test_l1_question_count_consistent(self):
        self.assertEqual(P.NQ, 15)
        self.assertIn("15 quick questions", P.home_screen()[0])
        self.assertIn("of 15", P.question_screen(0, "")[0])
        self.assertIn("of 15", P.question_screen(14, "n" * 14)[0])
        self.assertNotIn("14 quick", P.home_screen()[0])

    def test_l2_fca_warning_list_link(self):
        uk = dict((c[0], c[2]) for c in P.COUNTRIES)["uk"]
        urls = [u for _t, u in uk]
        self.assertIn("https://www.fca.org.uk/consumers/warning-list-unauthorised-firms", urls)
        self.assertTrue(any("Warning List" in t for t, _u in uk))

    def test_l3_verified_links(self):
        allu = [u for c in P.COUNTRIES for _t, u in c[2]]
        for bad in ("aretheyregistered.ca", "actionfraud.police.uk", "crypto-trading-platforms-authorized",
                    "fca.org.uk/scamsmart"):
            self.assertFalse(any(bad in u for u in allu), bad)
        self.assertEqual(len(allu), len(set(allu)))
        self.assertIn("https://www.reportfraud.police.uk/", allu)

    def test_l4_no_retake_wording(self):
        for a in (answers(sent="y"), answers(sent="y", new_site="y")):
            t = P.plan_screen(a)[0]
            self.assertNotIn("honestly", t)
            self.assertNotIn("answer again", t)
        self.assertIn("Back to result", P.plan_screen(answers(sent="y"))[0])

    def test_l5_non_ascii_nuanced(self):
        for s in ("b\u00fccher.de", "m\u00fcnchen.de", "\u043f\u0440\u0438\u043c\u0435\u0440.\u0440\u0444",
                  "xn--e1afmkfd.xn--p1ai", "\u4f8b\u3048.jp"):
            r = P.check_site(s)
            self.assertEqual(r["level"], "warn", s)
            self.assertIn("normal for sites in other languages", r["note"])
            self.assertIn("normal for sites in other languages", P.site_text(r))
        for s in ("c\u043einbase.com", "\u0441oinbase.com", "bin\u00e4nce.com", "xn--cinbase-g3a.com",
                  "p\u0430ypal.com", "\u0440h\u0430ntom.app"):
            self.assertEqual(P.check_site(s)["level"], "bad", s)
        r = P.check_site("shop\u0440ing.com")   # Latin + Cyrillic mixed in one word
        self.assertEqual(r["level"], "bad")
        self.assertTrue(any("different alphabets" in i for i in r["issues"]))

    def test_l6_urls_exempt_from_seed_check(self):
        long_url = ("https://secure-coinbase-verify.example.top/session/" + "abcdef0123456789" * 12 +
                    "?ref=" + "x" * 80 + "&token=" + "9" * 64)
        self.assertFalse(P._secret(long_url))
        self.assertFalse(P._secret("www.example-claim.top/" + "a" * 120))
        self.assertTrue(P._secret(SEED))
        self.assertTrue(P._secret("https://x.com " + SEED))
        self.assertTrue(P._secret("[" + ",".join(["12"] * 64) + "]"))
        B = FakeB()
        self.assertTrue(P.run(B, msg(text="/platformcheck " + long_url), long_url, True))
        self.assertFalse(any(m == "deleteMessage" for m, _w, _p in B.acts))
        self.assertIn("Website check", B.sent[-1]["text"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
