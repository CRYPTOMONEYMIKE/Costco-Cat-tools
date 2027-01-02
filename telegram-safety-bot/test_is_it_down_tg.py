#!/usr/bin/env python3
"""Is It Down? (/isitdown) tests. Offline fixtures, dry-run, temp state, no network."""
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
import is_it_down_tg as I  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="is_it_down_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")

I.SYNC = True
NOW = time.time()


def iso(ts):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def summary(indicator="none", comps=None, incidents=None, maint=None, desc="All Systems Operational"):
    return {"status": {"indicator": indicator, "description": desc},
            "components": comps if comps is not None else [{"name": "Mainnet Beta - Cluster", "status": "operational"}],
            "incidents": incidents if incidents is not None else [],
            "scheduled_maintenances": maint if maint is not None else []}


DATA = {}
CALLS = []
FAIL = set()


def reset_data():
    DATA.clear()
    DATA["status.solana.com/api/v2/summary.json"] = summary()
    DATA["status.solana.com/api/v2/incidents.json"] = {"incidents": []}
    DATA["status.coinbase.com/api/v2/summary.json"] = summary(
        comps=[{"name": "Coinbase - Website", "status": "operational"}, {"name": "Solana Network", "status": "degraded_performance"}],
        maint=[{"name": "Scheduled System Maintenance", "status": "scheduled", "scheduled_for": iso(NOW + 5 * 86400)}])
    DATA["status.coinbase.com/api/v2/incidents.json"] = {"incidents": [
        {"name": "Delayed Sends and Receives - Solana Network", "status": "resolved", "created_at": iso(NOW - 2 * 86400)},
        {"name": "Old incident", "status": "resolved", "created_at": iso(NOW - 40 * 86400)},
        {"name": "@scam_support https://evil%2ecom/claim", "status": "resolved", "created_at": iso(NOW - 86400)},
    ]}


def fake_fetch(url):
    CALLS.append(url)
    key = url.split("https://", 1)[1]
    host = key.split("/", 1)[0]
    if host in FAIL or key in FAIL:
        raise OSError("down")
    return json.loads(json.dumps(DATA[key]))


import json  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        I.FETCH_FN = fake_fetch
        I.clear_cache()
        I.COOL.clear()
        CALLS.clear()
        FAIL.clear()
        reset_data()


class Unit(Base):
    def test_both_services_shown(self):
        t = I.answer("")
        self.assertIn("Solana", t)
        self.assertIn("Coinbase", t)
        self.assertIn("All systems operational", t)
        self.assertIn("Solana Network: degraded performance", t)
        self.assertIn("Scheduled maintenance", t)
        self.assertIn("Delayed Sends and Receives - Solana Network", t)
        self.assertNotIn("Old incident", t)

    def test_single_service(self):
        t = I.answer("solana")
        self.assertIn("Solana", t)
        self.assertNotIn("Coinbase\n", t)
        self.assertTrue(all("status.solana.com" in u for u in CALLS), CALLS)
        self.assertIn("Coinbase", I.answer("cb"))

    def test_outage_indicator(self):
        DATA["status.solana.com/api/v2/summary.json"] = summary(
            "major", comps=[{"name": "Mainnet Beta - Cluster", "status": "major_outage"}],
            incidents=[{"name": "Cluster outage", "status": "investigating", "created_at": iso(NOW - 600)}])
        t = I.answer("sol")
        self.assertIn("Major outage reported", t)
        self.assertIn("Mainnet Beta - Cluster: major outage", t)
        self.assertIn("Cluster outage (investigating", t)

    def test_one_service_down_other_shown_and_unknown(self):
        FAIL.add("status.solana.com")
        t = I.answer("")
        self.assertIn("Current status: couldn't check (unknown, not all clear)", t)
        self.assertIn("Coinbase", t)
        self.assertIn("All systems operational", t)

    def test_both_down_unknown(self):
        FAIL.update({"status.solana.com", "status.coinbase.com"})
        t = I.answer("")
        self.assertIn("unknown, not all clear", t)
        self.assertNotIn("operational", t.lower().replace("not all clear", ""))

    def test_missing_fields_unknown(self):
        DATA["status.solana.com/api/v2/summary.json"] = {"status": {}, "components": None}
        FAIL.add("status.solana.com/api/v2/incidents.json")
        t = I.answer("solana")
        self.assertIn("Current status: unknown", t)
        self.assertIn("Parts: couldn't check", t)
        self.assertIn("Open incidents: couldn't check", t)
        self.assertIn("Recent incidents: couldn't check", t)

    def test_incident_text_sanitized(self):
        t = I.answer("coinbase")
        self.assertNotIn("@scam_support", t)
        self.assertNotIn("evil", t)
        self.assertNotIn("@", t)
        self.assertEqual(I._clean("https://evil.com"), "unknown")
        self.assertEqual(I._clean("@admin"), "\uff20admin")

    def test_unknown_input_not_echoed(self):
        for bad in ("https://evil.com/claim", "evil.com", "@someone", "<b>x</b>"):
            t = I.answer(bad)
            self.assertIn("Send /isitdown", t)
            self.assertNotIn("evil", t)
            self.assertNotIn("someone", t)

    def test_cache_and_failure_cache(self):
        I.answer("")
        n = len(CALLS)
        self.assertEqual(n, 4)
        I.answer("")
        I.answer("solana")
        self.assertEqual(len(CALLS), 4)
        I.clear_cache()
        CALLS.clear()
        FAIL.add("status.solana.com")
        I.answer("solana")
        I.answer("solana")
        self.assertEqual(len([u for u in CALLS if "solana" in u]), 1, CALLS)   # summary failure is cached; incidents not fetched

    def test_redirect_refused_before_following(self):
        import urllib.error
        h = I._SameHostRedirect()
        req = urllib.request.Request("https://status.solana.com/api/v2/summary.json")
        for bad in ("https://evil.example/x", "http://status.solana.com/x", "https://status.coinbase.com/x"):
            with self.assertRaises(urllib.error.HTTPError, msg=bad):
                h.redirect_request(req, None, 302, "Found", {}, bad)
        self.assertIsNotNone(h.redirect_request(req, None, 302, "Found", {}, "https://status.solana.com/api/v2/x"))
        with self.assertRaises(ValueError):
            I.FETCH_FN = None
            I._fetch("https://evil.example/api")

    def test_overall_deadline(self):
        import io

        class Slow(io.BytesIO):
            def geturl(self):
                return "https://status.solana.com/api/v2/summary.json"

            def read1(self, n):
                time.sleep(0.02)
                return super().read(n)

        opener = type("O", (), {"open": lambda self, req, timeout=None: Slow(b"{}" + b" " * 500)})()
        with mock.patch.object(I, "FETCH_FN", None), mock.patch.object(I, "_OPENER", opener), \
                mock.patch.object(I, "FETCH_DEADLINE", 0.05), mock.patch.object(I, "CHUNK", 10):
            with self.assertRaises(TimeoutError):
                I._fetch("https://status.solana.com/api/v2/summary.json")

    def test_bad_config_falls_back(self):
        path = os.path.join(_TEST_DIR, "cfg.json")
        for bad in ("abc", None, -1, float("nan"), float("inf"), True, 10 ** 9, [1]):
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"is_it_down": {"mode": "admins", "user_cooldown_seconds": bad, "cache_seconds": bad}}, fh)
            with mock.patch.object(I, "CFG_PATH", path):
                c = I.cfg()
                self.assertEqual(c["user_cooldown_seconds"], 10.0, bad)
                self.assertEqual(c["cache_seconds"], 120.0, bad)
        for top in ([], {"is_it_down": []}, {"is_it_down": {"mode": 5}}):
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(top, fh)
            with mock.patch.object(I, "CFG_PATH", path):
                self.assertEqual(I.mode(), "off", top)

    def test_defaults_and_live_mode_public(self):
        self.assertEqual(I.DEFAULTS["mode"], "off")
        self.assertEqual(I.mode(), "public")
        self.assertFalse(I.MOD_EXEMPT)
        for m in ("off", "admins", "public"):
            with mock.patch.object(I, "mode", return_value=m):
                for rest in ("", " solana", " coinbase", " dm me for support"):
                    self.assertFalse(I.mod_input_ok(rest))
        with open(I.__file__, encoding="utf-8") as fh:
            self.assertNotIn("helius", fh.read().lower().replace("no helius", ""))


_uid = [980000]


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
         "\u0441costcocat%2ecom/claim", "\u0441costcocat.com/claim", "crypto.com", "status.solana.com"]
DUMMY_SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"


def _moderated(acts):
    return sorted(a[0] for a in acts if a[0] in ("deleteMessage", "banChatMember"))


class Integration(Base):
    def test_admin_commands_answer(self):
        acts, sent = send_msg("/isitdown", privileged=True)
        self.assertEqual(_moderated(acts), [])
        self.assertTrue(any("Current status" in t for _, t in sent), sent)
        acts, sent = send_msg("/isitdown coinbase", private=True, privileged=True)
        self.assertTrue(any("Coinbase" in t for _, t in sent), sent)

    def test_non_admin_gets_no_report_in_admins_mode(self):
        # The live mode is public now, so this admins-only check sets admins mode itself.
        with mock.patch.object(I, "mode", return_value="admins"):
            self._non_admin_admins_mode()

    def _non_admin_admins_mode(self):
        for text in ("/isitdown", "/isitdown solana"):
            acts, sent = send_msg(text)
            self.assertFalse(any("Current status" in t for _, t in sent), (text, sent))
        acts, sent = send_msg("/start isitdown", private=True)
        self.assertFalse(any("Current status" in t for _, t in sent), sent)
        self.assertEqual(CALLS, [])

    def test_command_never_shields_scam_phrases_or_links(self):
        for mode in ("admins", "public"):
            with mock.patch.object(I, "mode", return_value=mode):
                for inp in SCAM_PHRASES + LINKS + ["solana"]:
                    alone, _ = send_msg(inp)
                    acts, sent = send_msg("/isitdown " + inp)
                    self.assertEqual(_moderated(acts), _moderated(alone), (mode, inp, acts, alone))
                    if inp in SCAM_PHRASES:
                        self.assertIn("banChatMember", _moderated(acts), (mode, inp))

    def test_hidden_text_link_after_command_moderated(self):
        acts, _ = send_msg("/isitdown claim here", entities=[
            {"type": "bot_command", "offset": 0, "length": 9},
            {"type": "text_link", "offset": 10, "length": 10, "url": "https://claim-free-airdrop.example/connect"}])
        self.assertIn("deleteMessage", [a[0] for a in acts])

    def test_pasted_secret_deleted_not_echoed(self):
        for priv in (True, False):
            for private in (True, False):
                acts, sent = send_msg("/isitdown " + DUMMY_SEED, private=private, privileged=priv)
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
        with mock.patch.object(I, "mode", return_value="admins"):
            self._menu_admins_only()

    def _menu_admins_only(self):
        import free_tools_menu as F
        flat = [b.get("callback_data") for row in F.menu_buttons()["inline_keyboard"] for b in row]
        self.assertIn("isitdown:open", flat)
        for v in ({"private": False, "admin": True}, {"private": True, "admin": False}):
            self.assertNotIn("isitdown:open", [b.get("callback_data") for _c, _l, btns in F.grouped(v) for b in btns], v)
        cats = {c: [b.get("callback_data") for b in btns] for c, _l, btns in F.grouped({"private": True, "admin": True})}
        self.assertIn("isitdown:open", cats.get("safety", []))

    def test_real_yield_public_button_visible_to_members(self):
        import free_tools_menu as F
        import real_yield_tg
        if real_yield_tg.mode() != "public":
            self.skipTest("real_yield not public")
        for v in ({"private": False, "admin": False}, {"private": True, "admin": False}):
            cats = {c: [b.get("callback_data") for b in btns] for c, _l, btns in F.grouped(v)}
            self.assertIn("realyield:open", cats.get("trade", []), v)

    def test_button_opens_report_for_admin(self):
        import guided_tools
        self.assertIn("is_it_down_tg", guided_tools.TOOL_MODULES)
        acts, sent = send_msg("/start isitdown", private=True, privileged=True)
        self.assertTrue(any("Current status" in t for _, t in sent), sent)




class ReviewFixes(Base):
    """Kepler #2 Is It Down review, Dec 29 2026: L4, L5, and public mode."""

    def test_l4_group_containers_not_counted_as_parts(self):
        comps = [{"id": "g1", "name": "Digital Currencies", "status": "operational", "group": True, "components": ["a", "b"]},
                 {"id": "a", "name": "BTC", "status": "operational", "group": False, "group_id": "g1"},
                 {"id": "b", "name": "ETH", "status": "operational", "group": False, "group_id": "g1"},
                 {"id": "g2", "name": "Dapp", "status": "operational", "group": True, "components": ["c"]},
                 {"id": "c", "name": "Wallet", "status": "operational", "group_id": "g2"}]
        DATA["status.coinbase.com/api/v2/summary.json"] = summary(comps=comps)
        text = I.answer("coinbase")
        self.assertIn("All 3 listed parts: operational", text)
        self.assertNotIn("All 5 listed parts", text)

    def test_l4_degraded_group_not_listed_twice(self):
        comps = [{"id": "g1", "name": "Digital Currencies", "status": "degraded_performance", "group": True},
                 {"id": "a", "name": "BTC", "status": "degraded_performance", "group_id": "g1"},
                 {"id": "b", "name": "ETH", "status": "operational", "group_id": "g1"},
                 {"id": "g2", "name": "Lonely Group", "status": "major_outage", "group": True}]
        DATA["status.coinbase.com/api/v2/summary.json"] = summary(indicator="minor", comps=comps)
        text = I.answer("coinbase")
        self.assertIn("BTC: degraded performance", text)
        self.assertNotIn("Digital Currencies", text)
        # a degraded group whose children are not listed is still reported
        self.assertIn("Lonely Group: major outage", text)

    def test_l5_long_reply_keeps_footer_and_nfa(self):
        long_name = "Incident " + "x" * 180
        rows = [{"name": long_name + str(n), "status": "investigating", "created_at": iso(NOW - 3600)} for n in range(40)]
        comps = [{"name": "Part %d %s" % (n, "y" * 60), "status": "degraded_performance"} for n in range(40)]
        for host in ("status.solana.com", "status.coinbase.com"):
            DATA[host + "/api/v2/summary.json"] = summary(indicator="major", comps=comps, incidents=rows)
            DATA[host + "/api/v2/incidents.json"] = {"incidents": rows}
        text = I.answer("")
        self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4000)
        self.assertIn(I.FOOTER, text)
        self.assertTrue(text.rstrip().endswith(I.NFA.strip()), text[-200:])
        self.assertIn("...", text)

    def test_l5_time_label_house_style(self):
        import calendar
        ts = calendar.timegm((2026, 12, 9, 17, 5, 0))
        with mock.patch.object(time, "localtime", return_value=time.gmtime(ts)):
            self.assertEqual(I._when(ts), "Dec 9, 5:05 PM PT")

    def test_truncation_keeps_both_services_and_no_dangling_heading(self):
        long_name = "Incident " + "x" * 180
        rows = [{"name": long_name + str(n), "status": "investigating", "created_at": iso(NOW - 3600)} for n in range(40)]
        comps = [{"name": "Part %d %s" % (n, "y" * 60), "status": "degraded_performance"} for n in range(40)]
        for host in ("status.solana.com", "status.coinbase.com"):
            DATA[host + "/api/v2/summary.json"] = summary(indicator="major", comps=comps, incidents=rows)
            DATA[host + "/api/v2/incidents.json"] = {"incidents": rows}
        text = I.answer("")
        self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4000)
        self.assertIn("Solana", text)
        self.assertIn("Coinbase", text)
        lines = text.split("\n")
        for i, ln in enumerate(lines[:-1]):
            if ln.rstrip().endswith(":"):
                self.assertTrue(lines[i + 1].startswith("\u2022"), (ln, lines[i + 1]))
                self.assertNotIn(lines[i + 1].strip(), ("", "..."), ln)
        self.assertIn(I.FOOTER, text)

    def test_public_members_get_report_and_button(self):
        import free_tools_menu as F
        self.assertEqual(I.mode(), "public")
        for private in (False, True):
            acts, sent = send_msg("/isitdown", private=private)
            self.assertTrue(any("Current status" in t for _, t in sent), (private, sent))
        for v in ({"private": False, "admin": False}, {"private": True, "admin": False}):
            cats = {c: [b.get("callback_data") for b in btns] for c, _l, btns in F.grouped(v)}
            self.assertIn("isitdown:open", cats.get("safety", []), v)


if __name__ == "__main__":
    unittest.main(verbosity=2)
