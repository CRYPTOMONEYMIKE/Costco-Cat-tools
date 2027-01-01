#!/usr/bin/env python3
"""Chain Activity Board (/chainactivity) tests. Offline fixtures, dry-run, temp state, no network."""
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
import chain_activity_tg as C  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="chain_activity_")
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
FAIL = set()
CHAIN = {}


def overview(chains):
    # chains: {slug: 24h}
    return {"protocols": [{"name": "p-" + k, "chains": [k], "breakdown24h": {k: {"p": v}}} for k, v in chains.items()],
            "allChains": list(chains)}


FEES = {"ethereum": 8e6, "solana": 6e6, "hyperliquid": 4e6, "bsc": 2e6, "ton": 1.6e6, "base": 1.5e6, "off_chain": 29e6}
DEX = {"solana": 1.2e9, "ethereum": 1.0e9, "base": 0.85e9, "bsc": 0.75e9, "hyperliquid": 0.3e9, "arbitrum": 0.1e9}
NAMES = {"ethereum": "Ethereum", "solana": "Solana", "hyperliquid": "Hyperliquid L1", "bsc": "BSC", "ton": "TON",
         "base": "Base", "arbitrum": "Arbitrum"}


def fake_fetch(url):
    CALLS.append(url)
    path = urllib.parse.urlsplit(url).path
    parts = path.strip("/").split("/")
    kind = parts[1]
    if len(parts) == 2:
        if kind in FAIL or "all" in FAIL:
            raise OSError("down")
        return overview(FEES if kind == "fees" else DEX)
    slug = urllib.parse.unquote(parts[2])
    if kind not in ("fees", "dexs"):
        raise OSError("HTTP 500: unknown DefiLlama route %s" % kind)  # H1: /overview/dex/<slug> fails live
    if (kind, slug) in FAIL or "chains" in FAIL:
        raise OSError("chain down")
    src = FEES if kind == "fees" else DEX
    if slug in CHAIN:
        return CHAIN[slug]
    return {"chain": NAMES.get(slug, slug), "total24h": src.get(slug, 0) * 0.95, "total7d": src.get(slug, 0) * 6.5}


class Base(unittest.TestCase):
    def setUp(self):
        C.FETCH_FN = fake_fetch
        C.clear_cache()
        C.COOL.clear()
        CALLS.clear()
        FAIL.clear()
        CHAIN.clear()


class Unit(Base):
    def test_board_shows_top_chains(self):
        t = C.answer("")
        self.assertIn("Top chains by fees paid:", t)
        self.assertIn("1. Ethereum:", t)
        self.assertIn("2. Solana:", t)
        self.assertNotIn("off_chain", t)
        self.assertIn("Top chains by DEX trading volume:", t)
        self.assertIn("1. Solana: $1.14B in 24h, $7.80B in 7 days", t)
        self.assertIn("Source: DefiLlama", t)
        self.assertIn("This is not advice.", t)
        self.assertIn("This result can be up to 30 minutes old.", t)
        self.assertLess(len(t.encode("utf-16-le")) // 2, 4096)

    def test_extra_text_rejected(self):
        self.assertIn("nothing after it", C.answer("solana"))
        self.assertEqual(CALLS, [])

    def test_one_overview_down_shows_other(self):
        FAIL.add("fees")
        t = C.answer("")
        self.assertIn("Top chains by fees paid:\nunknown", t)
        self.assertIn("Top chains by DEX trading volume:\n1. Solana", t)
        C.clear_cache()
        FAIL.clear()
        FAIL.add("dexs")
        t = C.answer("")
        self.assertIn("Top chains by DEX trading volume:\nunknown", t)
        self.assertIn("Top chains by fees paid:\n1. Ethereum", t)

    def test_both_down_unknown(self):
        FAIL.add("all")
        self.assertEqual(C.answer(""), C.UNKNOWN)

    def test_chain_detail_failure_never_shows_overview_estimate(self):
        FAIL.add("chains")
        t = C.answer("")
        self.assertNotIn("approx", t)
        self.assertNotIn("$8.00M", t)
        self.assertIn("Top chains by fees paid:\nunknown", t)
        self.assertIn("Top chains by DEX trading volume:\nunknown", t)

    def test_bad_chain_numbers_skip_that_chain(self):
        CHAIN["ethereum"] = {"chain": "Ethereum", "total24h": float("nan"), "total7d": -5}
        t = C.answer("")
        fees = t.split("Top chains by DEX")[0]
        self.assertNotIn("Ethereum", fees)
        self.assertNotIn("approx", t)
        self.assertIn("1. Solana:", fees)
        C.clear_cache()
        CHAIN["ethereum"] = {"chain": "Ethereum", "total24h": 1e308, "total7d": True}
        t = C.answer("")
        self.assertNotIn("inf", t)
        self.assertNotIn("Ethereum", t.split("Top chains by DEX")[0])

    def test_bad_overview_unknown(self):
        for bad in (None, [], {}, {"protocols": []}, {"protocols": "x"}, {"protocols": [{"breakdown24h": "x"}]},
                    {"protocols": [{"breakdown24h": {"ethereum": {"p": "5"}}}]},
                    {"protocols": [{"breakdown24h": {"ethereum": {"p": -1}}}]},
                    {"protocols": [{"breakdown24h": {"off_chain": {"p": 5}}}]}):
            with self.subTest(bad=bad):
                C.FETCH_FN = lambda url, bad=bad: bad
                C.clear_cache()
                self.assertEqual(C.answer(""), C.UNKNOWN)

    def test_hostile_chain_name_not_shown(self):
        CHAIN["ethereum"] = {"chain": "<b>evil</b>\u202e", "total24h": 7e6, "total7d": 50e6}
        t = C.answer("")
        self.assertNotIn("evil", t)
        self.assertIn("1. Ethereum: $7.00M", t)  # L2: display name, not the raw slug

    def test_cache_used_and_partial_cached_separately(self):
        C.answer("")
        n = len(CALLS)
        C.answer("")
        self.assertEqual(len(CALLS), n)
        C.clear_cache()
        FAIL.add("fees")
        CALLS.clear()
        for _ in range(3):
            C.answer("")
        self.assertEqual(sum(1 for u in CALLS if "/overview/fees?" in u), 1, CALLS)
        self.assertEqual(sum(1 for u in CALLS if "/overview/dexs?" in u), 1, CALLS)

    def test_failed_part_retried_after_60_seconds(self):
        clock = [time.time()]
        FAIL.add("fees")
        with mock.patch.object(C.time, "time", side_effect=lambda: clock[0]):
            C.answer("")
            FAIL.clear()
            clock[0] += 61
            t = C.answer("")
        self.assertIn("Top chains by fees paid:\n1. Ethereum", t)

    def test_lowered_ttl_applies_to_cache(self):
        clock = [time.time()]
        real_cfg = C.cfg
        settings = {"ttl": 86400.0}

        def fake_cfg():
            c = dict(real_cfg())
            c["cache_seconds"] = settings["ttl"]
            return c
        with mock.patch.object(C, "cfg", side_effect=fake_cfg), \
                mock.patch.object(C.time, "time", side_effect=lambda: clock[0]):
            C.answer("")
            n = len(CALLS)
            settings["ttl"] = 1800.0
            clock[0] += 1801
            C.answer("")
            self.assertGreater(len(CALLS), n)

    def test_money_format(self):
        self.assertEqual([C._money(v) for v in (None, 0, 0.5, 999, 1500, 2.5e6, 3.2e9)],
                         ["unknown", "$0", "under $1", "$999", "$1.5K", "$2.50M", "$3.20B"])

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
                return C.FEES_URL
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
                h["location"] = "https://api.llama.fi/overview/fees?r=1"
                return self.parent.error("https", req, Resp(302, h), 302, "found", h)
            return Resp(200, email.message.Message(), json.dumps(overview(FEES)).encode())

        C.FETCH_FN = None
        try:
            with mock.patch.object(urllib.request.HTTPSHandler, "https_open", fake_open), \
                    mock.patch.object(C.time, "monotonic", side_effect=lambda: clock[0]):
                C._deadline.at = clock[0] + 40.0
                try:
                    C._fetch(C.FEES_URL)
                finally:
                    C._deadline.at = None
        finally:
            C.FETCH_FN = fake_fetch
        self.assertEqual(len(calls), 2, calls)
        self.assertLessEqual(calls[1], 10.0, calls)
        self.assertLess(calls[1], 28.0)

    def test_url_checks(self):
        for bad in ("https://api.llama.fi:8443/x", "https://u:p@api.llama.fi/x", "http://api.llama.fi/x",
                    "https://evil.example/", "https://api.llama.fi.evil.example/"):
            self.assertFalse(C._ok_url(bad), bad)
        self.assertTrue(C._ok_url(C.FEES_URL))
        self.assertTrue(C._ok_url(C._chain_url("dexs", "solana")))

    def test_live_mode_public_and_never_exempt(self):
        self.assertEqual(C.mode(), "public")
        self.assertFalse(C.MOD_EXEMPT)
        self.assertFalse(C.mod_input_ok(""))




class ReviewFixes(Base):
    """Kepler #2 Chain Activity Board review: H1, L1-L4."""

    def test_h1_load_fetches_only_real_defillama_routes(self):
        C.answer("")
        per_chain = [u for u in CALLS if urllib.parse.urlsplit(u).path.strip("/").count("/") == 2]
        self.assertGreaterEqual(len(per_chain), 10, CALLS)
        for u in per_chain:
            self.assertTrue(u.startswith("https://api.llama.fi/overview/fees/") or
                            u.startswith("https://api.llama.fi/overview/dexs/"), u)
        self.assertTrue(any(u.startswith("https://api.llama.fi/overview/dexs/") for u in per_chain), per_chain)
        self.assertEqual(C._chain_url("dex", "solana").split("?")[0], "https://api.llama.fi/overview/dexs/solana")

    def test_h1_dex_list_uses_chain_page_numbers(self):
        t = C.answer("")
        dex = t.split("Top chains by DEX trading volume:")[1]
        self.assertIn("1. Solana: $1.14B in 24h, $7.80B in 7 days", dex)
        self.assertNotIn("approx", dex)

    def test_l1_sorted_by_displayed_24h(self):
        # Overview sum ranks ethereum first, but the chain pages say solana is higher.
        CHAIN["ethereum"] = {"chain": "Ethereum", "total24h": 5e6, "total7d": 30e6}
        CHAIN["solana"] = {"chain": "Solana", "total24h": 6e6, "total7d": 36e6}
        t = C.answer("")
        fees = t.split("Top chains by DEX")[0]
        self.assertLess(fees.index("1. Solana: $6.00M"), fees.index("2. Ethereum: $5.00M"))
        vals = [float(x.split("$")[1].split("M")[0]) for x in fees.splitlines() if x[:2] in ("1.", "2.", "3.", "4.", "5.")]
        self.assertEqual(vals, sorted(vals, reverse=True), fees)

    def test_l1_candidate_outside_top5_by_sum_can_enter(self):
        # base is 6th by overview sum; if chain pages put it above others it should be shown.
        CHAIN["base"] = {"chain": "Base", "total24h": 9e6, "total7d": 50e6}
        t = C.answer("")
        fees = t.split("Top chains by DEX")[0]
        self.assertIn("1. Base: $9.00M", fees)
        self.assertEqual(sum(1 for x in fees.splitlines() if x[:2] in ("1.", "2.", "3.", "4.", "5.", "6.")), 5, fees)

    def test_l2_display_names(self):
        self.assertEqual([C.display_name(x) for x in ("bsc", "avax", "era", "xdai", "hyperliquid", "op_bnb", "some_new-chain")],
                         ["BSC", "Avalanche", "ZKsync Era", "Gnosis", "Hyperliquid L1", "opBNB", "Some New Chain"])
        CHAIN["bsc"] = {"chain": None, "total24h": 1.6e6, "total7d": 11e6}
        t = C.answer("")
        self.assertIn("BSC: $1.60M", t)
        self.assertNotIn("bsc:", t)

    def test_l4_size_cap_headroom(self):
        self.assertGreaterEqual(C.MAX_BYTES, 20_000_000)
        self.assertGreaterEqual(C.MAX_BYTES, 3 * 7_083_581)



class ReviewNotes(Base):
    """Kepler #2 /chainactivity fixes review: M1, L1-L3."""

    def test_m1_top_chain_failure_adds_skipped_note(self):
        FAIL.add(("fees", "ethereum"))
        t = C.answer("")
        fees = t.split("Top chains by DEX")[0]
        self.assertNotIn("Ethereum", fees)
        self.assertIn("1. Solana", fees)
        self.assertIn("Note: 1 chain skipped (data unavailable), so this list may be missing a chain.", fees)
        dex = t.split("Top chains by DEX trading volume:")[1]
        self.assertNotIn("skipped", dex)

    def test_m1_two_skipped_plural_note(self):
        FAIL.add(("fees", "ethereum"))
        FAIL.add(("fees", "solana"))
        fees = C.answer("").split("Top chains by DEX")[0]
        self.assertIn("Note: 2 chains skipped (data unavailable), so this list may be missing some.", fees)

    def test_m1_no_note_when_all_candidates_ok(self):
        self.assertNotIn("skipped", C.answer(""))

    def test_l1_candidates_raised(self):
        self.assertGreaterEqual(C.CANDIDATES, 10)
        C.answer("")
        per_chain = [u for u in CALLS if urllib.parse.urlsplit(u).path.strip("/").count("/") == 2]
        self.assertGreaterEqual(len(per_chain), 12)

    def test_l2_deadline_timeout_not_marked_failed(self):
        def boom(url):
            CALLS.append(url)
            raise C.DeadlineHit("deadline")
        C.FETCH_FN = boom
        self.assertEqual(C.answer(""), C.UNKNOWN)
        self.assertEqual(C._fail, {})
        C.FETCH_FN = fake_fetch
        CALLS.clear()
        self.assertIn("Top chains by fees paid:\n1. Ethereum", C.answer(""))

    def test_l2_other_errors_still_marked_failed(self):
        FAIL.add("all")
        self.assertEqual(C.answer(""), C.UNKNOWN)
        self.assertIn("fees", C._fail)

    def test_l3_leftovers_removed(self):
        import inspect
        self.assertEqual(list(inspect.signature(C._section).parameters), ["title", "part"])
        src = open(C.__file__, encoding="utf-8").read()
        self.assertNotIn('"approx"', src)



class DeadlineSubclass(Base):
    """Kepler #2 review L2: source read timeouts are fail-marked, our own deadline is not."""

    def test_l2_source_timeout_is_marked_failed(self):
        def slow(url):
            CALLS.append(url)
            raise TimeoutError("read timed out")
        C.FETCH_FN = slow
        self.assertEqual(C.answer(""), C.UNKNOWN)
        self.assertTrue(C._fail)

    def test_l2_own_deadline_is_not_marked_failed(self):
        def deadline(url):
            raise C.DeadlineHit("deadline")
        C.FETCH_FN = deadline
        self.assertEqual(C.answer(""), C.UNKNOWN)
        self.assertEqual(C._fail, {})

_uid = [999000]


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
        acts, sent = send_msg("/chainactivity", privileged=True)
        self.assertEqual(_moderated(acts), [])
        self.assertTrue(any("Chain Activity Board" in t and "Top chains" in t for _, t in sent), sent)

    def test_non_admin_gets_answer_in_public_mode(self):
        acts, sent = send_msg("/chainactivity")
        self.assertTrue(any("Chain Activity Board" in t and "Top chains" in t for _, t in sent), sent)

    def test_non_admin_gets_nothing_in_admins_mode(self):
        with mock.patch.object(C, "mode", return_value="admins"):
            acts, sent = send_msg("/chainactivity")
        self.assertFalse(any("Chain Activity Board" in t for _, t in sent), sent)
        self.assertEqual(CALLS, [])

    def test_command_never_shields_scam_phrases_or_links(self):
        for inp in ("dm me for support", "connect your wallet to claim", "https://claim-free-airdrop.example/connect", "evil.com"):
            alone, _ = send_msg(inp)
            acts, sent = send_msg("/chainactivity " + inp)
            self.assertEqual(_moderated(acts), _moderated(alone), (inp, acts, alone))

    def test_pasted_secret_deleted_not_echoed(self):
        seed = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
        for priv in (True, False):
            acts, sent = send_msg("/chainactivity " + seed, privileged=priv)
            # KEP-591: in the group, Group Scam Guard deletes a seed/key paste first (admins too) and warns
            # the poster by private DM (gsg_seed_notice_dm); no STOP reply is posted in the group.
            self.assertTrue(any(a[0] == "deleteMessage" and "gsg_seed" in str(a[1]) for a in acts), (priv, acts))
            self.assertTrue(any(a[0] == "sendMessage" and "gsg_seed_notice" in str(a[1]) for a in acts), (priv, acts))
            self.assertFalse(any("abandon" in repr(a) for a in acts), (priv, acts))
            self.assertFalse(any("abandon" in t for _, t in sent), sent)

    def test_menu_button_visible_to_members_when_public(self):
        import free_tools_menu as M
        self.assertEqual(C.mode(), "public")
        for v in ({"private": False, "admin": False}, {"private": True, "admin": False}, {"private": False, "admin": True},
                  {"private": True, "admin": True}):
            texts = [b.get("text") for _c, _l, btns in M.grouped(v) for b in btns if b.get("callback_data") == "chainactivity:open"]
            self.assertEqual(texts, ["\U0001F310 Chain Activity Board"], (v, texts))

    def test_menu_button_admins_only_when_mode_admins(self):
        import free_tools_menu as M
        with mock.patch.object(C, "mode", return_value="admins"):
            for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
                self.assertNotIn("chainactivity:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
            cats = {c: [b.get("callback_data") for b in btns] for c, _l, btns in M.grouped({"private": True, "admin": True})}
            self.assertIn("chainactivity:open", cats.get("trade", []), cats.keys())


if __name__ == "__main__":
    unittest.main(verbosity=2)
