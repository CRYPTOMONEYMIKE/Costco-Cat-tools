#!/usr/bin/env python3
import datetime
"""Bitcoin ETF Flow Watch (/etfflows) tests. Offline fixtures, dry-run, temp state, no network."""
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
import urllib.error  # noqa: E402
urllib.request.urlopen = _blocked
import bot  # noqa: E402
import atexit  # noqa: E402
import shutil  # noqa: E402
import btc_etf_flows_tg as E  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="btc_etf_flows_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")






E.SYNC = True
CALLS = []
PAGE = {"html": None}
FAIL = {"on": False}


def page(rows, tickers=("IBIT", "FBTC", "GBTC")):
    head1 = "<tr><td></td>" + "".join("<td></td>" for _ in tickers) + "<td>Total</td></tr>"
    head2 = "<tr><td></td>" + "".join("<td>%s</td>" % t for t in tickers) + "<td></td></tr>"
    body = "".join("<tr><td>%s</td>%s<td>%s</td></tr>" % (d, "".join("<td>%s</td>" % v for v in vals), tot) for d, vals, tot in rows)
    return "<html><table>" + head1 + head2 + body + "<tr><td>Total</td></tr></table></html>"


def recent_rows():
    today = datetime.datetime.now(datetime.timezone.utc).date()
    out = []
    vals = [("10.0", "5.0", "(2.0)", "13.0"), ("0.0", "1.5", "0.0", "1.5"), ("(20.0)", "3.0", "(1.0)", "(18.0)"),
            ("100.0", "40.0", "0.0", "140.0"), ("5.0", "-", "(1.0)", "4.0"), ("-", "13.5", "0.0", "13.5")]
    for i, (a, b, c, t) in enumerate(vals):
        d = today - datetime.timedelta(days=len(vals) - 1 - i)
        out.append((d.strftime("%d %b %Y").lstrip("0"), (a, b, c), t))
    return out


def fake_fetch(url):
    CALLS.append(url)
    if FAIL["on"]:
        raise OSError("down")
    return PAGE["html"]


class Base(unittest.TestCase):
    def setUp(self):
        E.FETCH_FN = fake_fetch
        E.clear_cache()
        E.COOL.clear()
        CALLS.clear()
        FAIL["on"] = False
        PAGE["html"] = page(recent_rows())


class Unit(Base):
    def test_latest_and_recent_days(self):
        t = E.answer("")
        self.assertIn("Bitcoin ETF Flows", t)
        self.assertIn("Latest trading day", t)
        self.assertIn("+$13.5M net (partial, some funds not reported yet)", t)
        self.assertIn("Last 5 trading days:", t)
        self.assertIn("Total over these 5 days: +$141.0M", t)
        self.assertIn("-$18.0M", t)
        self.assertIn("Source: Farside Investors", t)
        self.assertIn("This is not advice.", t)

    def test_extra_text_rejected(self):
        self.assertIn("nothing after it", E.answer("IBIT"))
        self.assertEqual(CALLS, [])

    def test_flow_parsing(self):
        self.assertEqual(E._flow("(12.1)"), -12.1)
        self.assertEqual(E._flow("1,119.9"), 1119.9)
        self.assertEqual(E._flow("0.0"), 0.0)
        self.assertIsNone(E._flow("-"))
        self.assertEqual(E._money(-77.3), "-$77.3M")
        self.assertEqual(E._money(1373.8), "+$1,373.8M")
        for bad in ("abc", "1.2.3", "(x)", "1e5", "<b>"):
            with self.assertRaises(E.InvalidData):
                E._flow(bad)

    def test_failure_unknown_and_cached(self):
        FAIL["on"] = True
        self.assertEqual(E.answer(""), E.UNKNOWN)
        CALLS.clear()
        self.assertEqual(E.answer(""), E.UNKNOWN)
        self.assertEqual(CALLS, [])

    def test_bad_pages_unknown(self):
        today = datetime.datetime.now(datetime.timezone.utc).date()
        old = (today - datetime.timedelta(days=30)).strftime("%d %b %Y").lstrip("0")
        future = (today + datetime.timedelta(days=5)).strftime("%d %b %Y").lstrip("0")
        d = today.strftime("%d %b %Y").lstrip("0")
        for bad in ("", "<html>no table</html>", "<table><tr><td>x</td></tr></table>",
                    page([(d, ("1.0", "abc", "0.0"), "1.0")]),
                    page([(d, ("1.0", "2.0", "0.0"), "99999")]),
                    page([(old, ("1.0", "2.0", "0.0"), "3.0")]),
                    page([(future, ("1.0", "2.0", "0.0"), "3.0")]),
                    page([(d, ("1.0", "2.0", "0.0"), "3.0"), ((today - datetime.timedelta(days=1)).strftime("%d %b %Y").lstrip("0"), ("1", "1", "1"), "3")]),
                    page([(d, ("1.0", "2.0", "0.0"), "3.0")], tickers=("AAA", "BBB", "CCC"))):
            with self.subTest(bad=bad[:40]):
                E.clear_cache()
                PAGE["html"] = bad
                self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_cache_used(self):
        E.answer("")
        E.answer("")
        self.assertEqual(len(CALLS), 1)

    def test_deadline_timeout_not_marked_failed(self):
        def boom(url):
            raise E.DeadlineHit("deadline")
        E.FETCH_FN = boom
        self.assertEqual(E.answer(""), E.UNKNOWN)
        self.assertEqual(E._fail, {})

    def test_url_checks(self):
        for bad in ("https://farside.co.uk:8443/btc/", "https://u:p@farside.co.uk/btc/", "http://farside.co.uk/btc/",
                    "https://evil.example/", "https://farside.co.uk.evil.example/"):
            self.assertFalse(E._ok_url(bad), bad)
        self.assertTrue(E._ok_url(E.URL))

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
                return E.URL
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
                h["location"] = "https://farside.co.uk/btc/?r=1"
                return self.parent.error("https", req, Resp(302, h), 302, "found", h)
            return Resp(200, email.message.Message(), page(recent_rows()).encode())

        E.FETCH_FN = None
        try:
            with mock.patch.object(urllib.request.HTTPSHandler, "https_open", fake_open), \
                    mock.patch.object(E.time, "monotonic", side_effect=lambda: clock[0]):
                E._deadline.at = clock[0] + 20.0
                try:
                    E._fetch(E.URL)
                finally:
                    E._deadline.at = None
        finally:
            E.FETCH_FN = fake_fetch
        self.assertEqual(len(calls), 2, calls)
        self.assertLessEqual(calls[1], 8.0, calls)

    def test_live_mode_public_and_never_exempt(self):
        self.assertEqual(E.mode(), "public")
        self.assertFalse(E.MOD_EXEMPT)
        self.assertFalse(E.mod_input_ok(""))




class ReviewFixes(Base):
    """Kepler #2 Bitcoin ETF Flows review: M1, L2-L5."""

    def raw_page(self, rows_html, tickers=("IBIT", "FBTC", "GBTC")):
        head1 = "<tr><td></td>" + "".join("<td></td>" for _ in tickers) + "<td>Total</td></tr>"
        head2 = "<tr><td></td>" + "".join("<td>%s</td>" % t for t in tickers) + "<td></td></tr>"
        return "<html><table>" + head1 + head2 + rows_html + "</table></html>"

    def day(self, back):
        d = datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=back)
        return d.strftime("%d %b %Y").lstrip("0")

    def normal_rows(self, n=8):
        return "".join("<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>13.0</td></tr>" % self.day(n - 1 - i)
                       for i in range(n))

    def test_m1_extra_cell_in_recent_row_is_unknown(self):
        rows = self.normal_rows()
        bad = "<tr><td>%s</td><td>0.0</td><td>78.1</td><td>67.6</td><td>2.1</td><td>147.8</td></tr>" % self.day(1)
        rows = rows.replace("<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>13.0</td></tr>" % self.day(1), bad)
        self.assertIn(bad, rows)
        PAGE["html"] = self.raw_page(rows)
        self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_m1_missing_cell_in_recent_row_is_unknown(self):
        rows = self.normal_rows()
        rows = rows.replace("<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>13.0</td></tr>" % self.day(0),
                            "<tr><td>%s</td><td>10.0</td><td>5.0</td><td>13.0</td></tr>" % self.day(0))
        PAGE["html"] = self.raw_page(rows)
        self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_m1_fund_sum_mismatch_is_unknown(self):
        # mismatch on the newest row, which is always one of the shown days
        rows = self.normal_rows()
        good = "<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>13.0</td></tr>" % self.day(0)
        self.assertIn(good, rows)
        rows = rows.replace(good, "<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>99.0</td></tr>" % self.day(0))
        PAGE["html"] = self.raw_page(rows)
        self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_m1_columns_mapped_by_header_name(self):
        PAGE["html"] = self.raw_page(self.normal_rows())
        rows = E.parse_flows(PAGE["html"])
        self.assertEqual(rows[-1]["funds"], {"IBIT": 10.0, "FBTC": 5.0, "GBTC": -2.0})
        self.assertEqual(rows[-1]["total"], 13.0)

    def test_l3_old_malformed_row_skipped(self):
        old = "<tr><td>%s</td><td colspan=\"4\">Market closed</td></tr>" % self.day(20)
        PAGE["html"] = self.raw_page(old + self.normal_rows())
        t = E.answer("")
        self.assertIn("Latest trading day", t)
        self.assertNotIn("Market closed", t)

    def test_l3_old_short_row_skipped_but_recent_short_row_unknown(self):
        old = "<tr><td>%s</td><td>1.0</td></tr>" % self.day(20)
        PAGE["html"] = self.raw_page(old + self.normal_rows())
        self.assertIn("Latest trading day", E.answer(""))
        recent = "<tr><td>%s</td><td colspan=\"4\">Market closed</td></tr>" % self.day(0)
        PAGE["html"] = self.raw_page(self.normal_rows() + recent)
        E.clear_cache()
        self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_l4_total_says_includes_partial_days(self):
        t = E.answer("")
        self.assertIn("(partial)", t)
        self.assertRegex(t, r"Total over these 5 days: [^\n]+ \(includes partial days\)")
        PAGE["html"] = self.raw_page(self.normal_rows())
        E.clear_cache()
        t = E.answer("")
        self.assertNotIn("includes partial days", t)

    def test_l5_cleanup_and_ticker_whitelist(self):
        src = open(E.__file__, encoding="utf-8").read()
        for bad in ("TOP_N", "CANDIDATES", "DISPLAY_NAMES", "MAX_USD", "SLUG_RE", "SKIP_KEYS", "parsed JSON"):
            self.assertNotIn(bad, src, bad)
        self.assertEqual(src.count("\nimport re\n"), 1)
        self.assertEqual(src.count("\nPART_FAIL_TTL = "), 1)
        PAGE["html"] = self.raw_page(self.normal_rows(), tickers=("IBIT", "FBTC", "<b>evil</b>"))
        self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_l2_deadline_subclass_and_source_timeout(self):
        self.assertTrue(issubclass(E.DeadlineHit, TimeoutError))

        def deadline(url):
            raise E.DeadlineHit("deadline")
        E.FETCH_FN = deadline
        self.assertEqual(E.answer(""), E.UNKNOWN)
        self.assertEqual(E._fail, {})

        def slow(url):
            raise TimeoutError("read timed out")
        E.FETCH_FN = slow
        self.assertEqual(E.answer(""), E.UNKNOWN)
        self.assertIn("etf", E._fail)

    def test_note1_all_blank_newest_row_skipped(self):
        # Farside adds the next day's row before any fund reports: every cell "-"
        blank = "<tr><td>%s</td><td>-</td><td>-</td><td>-</td><td>-</td></tr>" % self.day(-1)
        PAGE["html"] = self.raw_page(self.normal_rows() + blank)
        t = E.answer("")
        self.assertIn("Latest trading day (%s)" % self.day(0), t)
        self.assertNotIn(self.day(-1) + ":", t)
        self.assertNotEqual(t, E.UNKNOWN)

    def test_note1_blank_row_in_middle_of_recent_days_unknown(self):
        rows = self.normal_rows()
        good = "<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>13.0</td></tr>" % self.day(1)
        self.assertIn(good, rows)
        rows = rows.replace(good, "<tr><td>%s</td><td>-</td><td>-</td><td>-</td><td>-</td></tr>" % self.day(1))
        PAGE["html"] = self.raw_page(rows)
        self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_note2_old_sum_mismatch_skipped(self):
        old = "<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>99.0</td></tr>" % self.day(20)
        PAGE["html"] = self.raw_page(old + self.normal_rows())
        t = E.answer("")
        self.assertIn("Latest trading day (%s)" % self.day(0), t)
        self.assertNotIn("99.0", t)

    def test_note2_recent_sum_mismatch_still_unknown(self):
        rows = self.normal_rows()
        good = "<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>13.0</td></tr>" % self.day(3)
        self.assertIn(good, rows)
        rows = rows.replace(good, "<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>99.0</td></tr>" % self.day(3))
        PAGE["html"] = self.raw_page(rows)
        self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_cosmetic_imports_at_top(self):
        src = open(E.__file__, encoding="utf-8").read()
        self.assertLess(src.index("\nimport datetime\n"), src.index("\nHERE = "))
        self.assertEqual(src.count("\nimport datetime\n"), 1)


    # Kepler #2 Dec 30 review: HIGH 1, MEDIUM 1, LOW 1
    ETH_TICKERS = ("IBIT", "FBTC", "BITB", "TBIT", "BTCO", "EZBC", "BRRR", "HODL", "BTCW", "MSBT", "GBTC", "BTC")

    def wide_row(self, back, funds, total):
        return "<tr><td>%s</td>%s<td>%s</td></tr>" % (self.day(back), "".join("<td>%s</td>" % v for v in funds), total)

    def wide_rows(self, n=8):
        return "".join(self.wide_row(n - 1 - i, ['1.0'] * 12, "12.0") for i in range(n))

    def test_high1_live_format_unreported_newest_row_skipped(self):
        # real Farside format: "-" in every fund column, "0.0" in Total
        row = "<tr><td>%s</td><td>-</td><td>-</td><td>-</td><td>0.0</td></tr>" % self.day(-1)
        PAGE["html"] = self.raw_page(self.normal_rows() + row)
        t = E.answer("")
        self.assertIn("Latest trading day (%s)" % self.day(0), t)
        self.assertNotIn(self.day(-1) + ":", t)
        self.assertNotIn("$0.0M net", t)

    def test_high1_live_format_on_real_eth_header(self):
        row = self.wide_row(-1, ["-"] * 12, "0.0")
        PAGE["html"] = self.raw_page(self.wide_rows() + row, tickers=self.ETH_TICKERS)
        t = E.answer("")
        self.assertIn("Latest trading day (%s)" % self.day(0), t)
        self.assertNotIn(self.day(-1) + ":", t)
        self.assertNotIn("$0.0M net", t)

    def test_high1_unreported_row_in_middle_still_unknown(self):
        rows = self.normal_rows()
        good = "<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>13.0</td></tr>" % self.day(1)
        self.assertIn(good, rows)
        rows = rows.replace(good, "<tr><td>%s</td><td>-</td><td>-</td><td>-</td><td>0.0</td></tr>" % self.day(1))
        PAGE["html"] = self.raw_page(rows)
        self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_high1_real_zero_day_with_reported_funds_kept(self):
        rows = self.normal_rows() + "<tr><td>%s</td><td>0.0</td><td>0.0</td><td>0.0</td><td>0.0</td></tr>" % self.day(-1)
        PAGE["html"] = self.raw_page(rows)
        self.assertIn("Latest trading day (%s)" % self.day(-1), E.answer(""))

    def test_medium1_blank_newest_plus_mismatch_in_oldest_shown_day_unknown(self):
        rows = self.normal_rows(8)
        good = "<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>13.0</td></tr>" % self.day(4)
        self.assertIn(good, rows)
        rows = rows.replace(good, "<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>99.0</td></tr>" % self.day(4))
        blank = "<tr><td>%s</td><td>-</td><td>-</td><td>-</td><td>0.0</td></tr>" % self.day(-1)
        PAGE["html"] = self.raw_page(rows + blank)
        self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_medium1_blank_newest_plus_malformed_oldest_shown_day_unknown(self):
        rows = self.normal_rows(8)
        good = "<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>13.0</td></tr>" % self.day(4)
        rows = rows.replace(good, "<tr><td>%s</td><td>10.0</td><td>13.0</td></tr>" % self.day(4))
        blank = "<tr><td>%s</td><td>-</td><td>-</td><td>-</td><td>-</td></tr>" % self.day(-1)
        PAGE["html"] = self.raw_page(rows + blank)
        self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_medium1_blank_newest_and_old_mismatch_outside_shown_skipped(self):
        rows = self.normal_rows(8)
        good = "<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>13.0</td></tr>" % self.day(6)
        rows = rows.replace(good, "<tr><td>%s</td><td>10.0</td><td>5.0</td><td>(2.0)</td><td>99.0</td></tr>" % self.day(6))
        blank = "<tr><td>%s</td><td>-</td><td>-</td><td>-</td><td>0.0</td></tr>" % self.day(-1)
        PAGE["html"] = self.raw_page(rows + blank)
        t = E.answer("")
        self.assertIn("Latest trading day (%s)" % self.day(0), t)
        self.assertIn("%s: " % self.day(4), t)

    def test_low1_real_eth_header_old_mismatch_skipped_recent_unknown(self):
        old = self.wide_row(20, ["1.0"] * 12, "99.0")
        PAGE["html"] = self.raw_page(old + self.wide_rows(), tickers=self.ETH_TICKERS)
        self.assertIn("Latest trading day (%s)" % self.day(0), E.answer(""))
        rows = self.wide_rows().replace(self.wide_row(2, ['1.0'] * 12, "12.0"), self.wide_row(2, ["1.0"] * 12, "99.0"))
        PAGE["html"] = self.raw_page(rows, tickers=self.ETH_TICKERS)
        E.clear_cache()
        self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_low1_real_eth_header_blank_newest_skipped(self):
        blank = self.wide_row(-1, ["-"] * 12, "-")
        PAGE["html"] = self.raw_page(self.wide_rows() + blank, tickers=self.ETH_TICKERS)
        t = E.answer("")
        self.assertIn("Latest trading day (%s)" % self.day(0), t)
        self.assertNotIn(self.day(-1) + ":", t)


_uid = [996000]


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
        acts, sent = send_msg("/etfflows", privileged=True)
        self.assertEqual(_moderated(acts), [])
        self.assertTrue(any("Bitcoin ETF Flows" in t and "Latest trading day" in t for _, t in sent), sent)

    def test_non_admin_gets_answer_in_public_mode(self):
        acts, sent = send_msg("/etfflows")
        self.assertTrue(any("Bitcoin ETF Flows" in t and "Latest trading day" in t for _, t in sent), sent)

    def test_non_admin_gets_nothing_in_admins_mode(self):
        with mock.patch.object(E, "mode", return_value="admins"):
            acts, sent = send_msg("/etfflows")
        self.assertFalse(any("Bitcoin ETF Flows" in t for _, t in sent), sent)
        self.assertEqual(CALLS, [])

    def test_command_never_shields_scam_phrases_or_links(self):
        for inp in ("dm me for support", "connect your wallet to claim", "https://claim-free-airdrop.example/connect", "evil.com"):
            alone, _ = send_msg(inp)
            acts, sent = send_msg("/etfflows " + inp)
            self.assertEqual(_moderated(acts), _moderated(alone), (inp, acts, alone))

    def test_pasted_secret_deleted_not_echoed(self):
        seed = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        for priv in (True, False):
            acts, sent = send_msg("/etfflows " + seed, privileged=priv)
            # KEP-591: in the group, Group Scam Guard deletes a seed/key paste first (admins too) and warns
            # the poster by private DM (gsg_seed_notice_dm); no STOP reply is posted in the group.
            self.assertTrue(any(a[0] == "deleteMessage" and "gsg_seed" in str(a[1]) for a in acts), (priv, acts))
            self.assertTrue(any(a[0] == "sendMessage" and "gsg_seed_notice" in str(a[1]) for a in acts), (priv, acts))
            self.assertFalse(any("abandon" in repr(a) for a in acts), (priv, acts))
            self.assertFalse(any("abandon" in t for _, t in sent), sent)

    def test_menu_button_visible_to_members_when_public(self):
        import free_tools_menu as M
        self.assertEqual(E.mode(), "public")
        for v in ({"private": False, "admin": False}, {"private": True, "admin": False}, {"private": False, "admin": True},
                  {"private": True, "admin": True}):
            texts = [b.get("text") for _c, _l, btns in M.grouped(v) for b in btns if b.get("callback_data") == "etfflows:open"]
            self.assertEqual(texts, ["\U0001F4B9 Bitcoin ETF Flows"], (v, texts))

    def test_menu_button_admins_only_when_mode_admins(self):
        import free_tools_menu as M
        with mock.patch.object(E, "mode", return_value="admins"):
            for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
                self.assertNotIn("etfflows:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
            texts = [b.get("text") for _c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns if b.get("callback_data") == "etfflows:open"]
            self.assertEqual(texts, ["\U0001F4B9 Bitcoin ETF Flows"], texts)



class TestKepler2Dec30Notes(ReviewFixes):
    """Kepler #2 review Dec 30 2026: E1 and E2."""

    def test_e1_unreported_newest_row_with_duplicate_date_unknown(self):
        row = "<tr><td>%s</td><td>-</td><td>-</td><td>-</td><td>0.0</td></tr>" % self.day(0)
        PAGE["html"] = self.raw_page(self.normal_rows() + row)
        self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_e1_unreported_newest_row_dated_earlier_unknown(self):
        row = "<tr><td>%s</td><td>-</td><td>-</td><td>-</td><td>0.0</td></tr>" % self.day(3)
        PAGE["html"] = self.raw_page(self.normal_rows() + row)
        self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_e1_unreported_newest_row_in_future_unknown(self):
        row = "<tr><td>%s</td><td>-</td><td>-</td><td>-</td><td>0.0</td></tr>" % self.day(-5)
        PAGE["html"] = self.raw_page(self.normal_rows() + row)
        self.assertEqual(E.answer(""), E.UNKNOWN)

    def test_e1_normal_unreported_next_day_still_skipped(self):
        row = "<tr><td>%s</td><td>-</td><td>-</td><td>-</td><td>0.0</td></tr>" % self.day(-1)
        PAGE["html"] = self.raw_page(self.normal_rows() + row)
        self.assertIn("Latest trading day (%s)" % self.day(0), E.answer(""))

    def test_e2_blank_funds_with_nonzero_total_unknown(self):
        row = "<tr><td>%s</td><td>-</td><td>-</td><td>-</td><td>25.0</td></tr>" % self.day(-1)
        PAGE["html"] = self.raw_page(self.normal_rows() + row)
        t = E.answer("")
        self.assertEqual(t, E.UNKNOWN)
        self.assertNotIn("25.0", t)


if __name__ == "__main__":
    unittest.main(verbosity=2)
