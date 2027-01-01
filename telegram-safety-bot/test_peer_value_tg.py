#!/usr/bin/env python3
"""Peer Value Check (/peervalue) tests. Offline fixtures, dry-run, temp state, no network."""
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
import json  # noqa: E402
import peer_value_tg as C  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="peer_value_")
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
CCAT = C.CCAT_MINT
OTHER_MINT = "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr"


def coin(cid, sym, name, price, mcap, fdv=None, vol=None, ath=-50.0, cats=()):
    return {"id": cid, "symbol": sym, "name": name, "categories": list(cats),
            "market_data": {"current_price": {"usd": price}, "market_cap": {"usd": mcap},
                            "fully_diluted_valuation": {"usd": fdv if fdv is not None else mcap},
                            "total_volume": {"usd": vol if vol is not None else mcap * 0.05},
                            "ath_change_percentage": {"usd": ath}, "price_change_percentage_30d": -5.0}}


def mrow(i, mcap, fdv=None, vol=None, ath=-90.0, cid=None, sym=None):
    return {"id": cid or "peer-%d" % i, "symbol": sym or "p%d" % i, "name": "Peer %d" % i, "current_price": 1.0, "market_cap": mcap,
            "fully_diluted_valuation": fdv if fdv is not None else mcap, "total_volume": vol if vol is not None else mcap * 0.03,
            "ath_change_percentage": ath}


def gt_pools(mint, price, fdv, liq, vol, mcap=None, sym="CCAT"):
    def pool(addr, l, v):
        return {"id": "solana_" + addr, "attributes": {"name": "%s / COST" % sym, "base_token_price_usd": str(price),
                                                       "fdv_usd": str(fdv), "market_cap_usd": None if mcap is None else str(mcap),
                                                       "reserve_in_usd": str(l), "volume_usd": {"h24": str(v)}},
                "relationships": {"base_token": {"data": {"id": "solana_" + mint}}}}
    return {"data": [pool("3i9HGe74b5UBWBrgJSvVuJj2xL446EBTAwUGoLMNgELW", liq, vol),
                     pool("4i9HGe74b5UBWBrgJSvVuJj2xL446EBTAwUGoLMNgELW", liq / 10, vol / 2),
                     {"id": "x", "attributes": {"reserve_in_usd": "9e9"}, "relationships": {"base_token": {"data": {"id": "solana_OTHER"}}}}]}


SOLMEME = [mrow(1, 275e6, cid="official-trump", sym="trump"), mrow(2, 200e6, cid="pudgy-penguins", sym="pengu"),
           mrow(3, 167e6, cid="bonk", sym="bonk")] + [mrow(i, 100e6 / i, fdv=100e6 / i * (1.5 if i % 2 else 1.0)) for i in range(4, 41)]
MEME = [mrow(1, 7e9, cid="dogecoin", sym="doge")] + [mrow(i, 1e9 / i) for i in range(2, 30)] + [mrow(30, 167e6, cid="bonk", sym="bonk")]
CATS = [{"category_id": "solana-meme-coins", "name": "Solana Meme"}, {"category_id": "meme-token", "name": "Meme"},
        {"category_id": "solana-ecosystem", "name": "Solana Ecosystem"}, {"category_id": "dog-themed-coins", "name": "Dog-Themed"},
        {"category_id": "smart-contract-platform", "name": "Smart Contract Platform"},
        {"category_id": "gmci-meme-index", "name": "GMCI Meme Index"}, {"category_id": "artificial-intelligence", "name": "Artificial Intelligence (AI)"},
        {"category_id": "tiny", "name": "Tiny Group"}]
R = {}
ERR = {}


def routes():
    R.clear()
    R[C.URL_COIN % "bonk"] = coin("bonk", "bonk", "Bonk", 1.9e-06, 167e6, vol=19.4e6, ath=-96.8,
                                  cats=["BNB Chain Ecosystem", "Solana Ecosystem", "Meme", "Dog-Themed", "Solana Meme", "GMCI Meme Index"])
    R[C.URL_COIN % "solana"] = coin("solana", "sol", "Solana", 58.72, 35.05e9, fdv=37.59e9, cats=["Smart Contract Platform", "Solana Ecosystem"])
    R[C.URL_COIN % "ethereum"] = coin("ethereum", "eth", "Ethereum", 1557.79, 190.59e9, cats=["Smart Contract Platform"])
    R[C.URL_COIN % "nocap"] = coin("nocap", "nc", "No Cap", 1.0, 0, cats=["Meme"])
    R[C.URL_COIN % "lonely"] = coin("lonely", "lon", "Lonely", 1.0, 5e6, cats=["Tiny Group"])
    R[C.URL_COIN % "nocat"] = coin("nocat", "ncat", "No Cat", 1.0, 5e6, cats=["Solana Ecosystem", "GMCI Meme Index"])
    R[C.URL_SEARCH % "popcat"] = {"coins": [{"id": "popcat-fake", "symbol": "POPCAT", "name": "Pop Fake", "market_cap_rank": None},
                                            {"id": "popcat", "symbol": "POPCAT", "name": "Popcat", "market_cap_rank": 300},
                                            {"id": "../evil", "symbol": "POPCAT", "name": "x", "market_cap_rank": 1}]}
    R[C.URL_COIN % "popcat"] = coin("popcat", "popcat", "Popcat", 0.05, 50e6, cats=["Meme", "Solana Meme"])
    R[C.URL_SEARCH % "zzzz"] = {"coins": []}
    R[C.URL_CATS] = CATS
    R[C.URL_MARKETS % "solana-meme-coins"] = SOLMEME
    R[C.URL_MARKETS % "meme-token"] = MEME
    R[C.URL_MARKETS % "smart-contract-platform"] = [mrow(i, 400e9 / i) for i in range(1, 30)] + [mrow(99, 35.05e9, cid="solana", sym="sol")]
    R[C.URL_MARKETS % "tiny"] = [mrow(1, 1e6), mrow(2, 2e6)]
    R[C.URL_GT_POOLS % CCAT] = gt_pools(CCAT, 7.048e-06, 7048, 7138.86, 0)
    R[C.URL_GT_POOLS % OTHER_MINT] = gt_pools(OTHER_MINT, 0.002, 2e6, 150000, 400000, mcap=1.5e6, sym="MOON")


def fake_fetch(url):
    CALLS.append(url)
    if url in ERR:
        raise ERR[url]
    if url not in R:
        raise RuntimeError("no fixture for " + url)
    return json.dumps(R[url])


class FakeB:
    def __init__(self, admin=True):
        self.admin = admin
        self.acts, self.sent, self.logs = [], [], []
        self.CHAT_ID = -100

    def act(self, method, why, **p):
        self.acts.append((method, why, p))
        return {"ok": True, "result": {"message_id": 5}}

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "why": why, "chat_id": chat_id, "markup": reply_markup})
        return {"ok": True, "result": {"message_id": 6}}

    def msg_thread(self, msg):
        return None

    def is_privileged(self, msg):
        return self.admin

    def log(self, action, **kw):
        self.logs.append((action, kw))


def dm(uid):
    return {"message_id": 1, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"}, "text": "/peervalue"}


def gmsg(uid, chat=-100):
    return {"message_id": 2, "from": {"id": uid, "first_name": "t"}, "chat": {"id": chat, "type": "supergroup"}, "text": "/peervalue"}


class Base(unittest.TestCase):
    def setUp(self):
        C.FETCH_FN = fake_fetch
        C.clear_cache()
        C.COOL.clear()
        C.GROUP_COOL.clear()
        CALLS.clear()
        ERR.clear()
        routes()
        self._mode = mock.patch.object(C, "mode", return_value="admins")
        self._mode.start()
        self.addCleanup(self._mode.stop)


class Parse(Base):
    def test_queries(self):
        self.assertEqual(C.parse_query("bonk"), ("one", ("cg", "bonk"), None))
        self.assertEqual(C.parse_query("$BONK"), ("one", ("cg", "bonk"), None))
        self.assertEqual(C.parse_query("ccat"), ("one", ("sol", CCAT), None))
        self.assertEqual(C.parse_query("$CCAT"), ("one", ("sol", CCAT), None))
        self.assertEqual(C.parse_query(OTHER_MINT), ("one", ("sol", OTHER_MINT), None))
        self.assertEqual(C.parse_query("sol vs eth"), ("vs", ("cg", "sol"), ("cg", "eth")))
        self.assertEqual(C.parse_query("ccat VS bonk"), ("vs", ("sol", CCAT), ("cg", "bonk")))
        self.assertEqual(C.parse_query("bonk in solana meme"), ("one", ("cg", "bonk"), "solana meme"))
        self.assertEqual(C.parse_query("shiba inu"), ("one", ("cg", "shiba-inu"), None))

    def test_bad_queries(self):
        for q in ("", "sol vs sol", "<b>x</b>", "https://evil.example", "a" * 130, "@scam"):
            self.assertIsNone(C.parse_query(q), q)

    def test_clean_names(self):
        self.assertEqual(C.clean_sym("<b>t.me/x</b>"), "BTMEXB")
        self.assertNotIn("/", C.clean_name("http://evil.com/x"))

    def test_resolve_search_picks_ranked_exact_and_safe_id(self):
        self.assertEqual(C.resolve_cg("popcat"), "popcat")
        with self.assertRaises(C.NotFound):
            C.resolve_cg("zzzz")
        self.assertEqual(C.resolve_cg("sol"), "solana")
        self.assertEqual(CALLS, [C.URL_SEARCH % "popcat", C.URL_SEARCH % "zzzz"])


class Category(Base):
    def test_most_specific(self):
        cm = C.categories()
        self.assertEqual(C.pick_category(["BNB Chain Ecosystem", "Meme", "Dog-Themed", "Solana Meme", "GMCI Meme Index"], cm),
                         ("solana-meme-coins", "Solana Meme"))
        self.assertEqual(C.pick_category(["Smart Contract Platform", "Solana Ecosystem"], cm),
                         ("smart-contract-platform", "Smart Contract Platform"))
        self.assertIsNone(C.pick_category(["Solana Ecosystem", "GMCI Meme Index"], cm))

    def test_query(self):
        cm = C.categories()
        self.assertEqual(C.pick_category([], cm, "meme"), ("meme-token", "Meme"))
        self.assertEqual(C.pick_category([], cm, "solana meme"), ("solana-meme-coins", "Solana Meme"))
        self.assertEqual(C.pick_category([], cm, "ai"), ("artificial-intelligence", "Artificial Intelligence (AI)"))
        self.assertIsNone(C.pick_category([], cm, "unicorns"))

    def test_categories_cached_a_day(self):
        C.categories()
        C.categories()
        self.assertEqual(CALLS.count(C.URL_CATS), 1)


class Analysis(Base):
    def test_bonk_vs_solana_meme(self):
        t = C.answer("bonk")
        self.assertIn("$BONK vs Solana Meme (top 40 by market cap)", t)
        self.assertIn("#3 of 40 in the group", t)
        self.assertIn("From all-time high: -96.8% (median peer -90.0%)", t)
        self.assertIn("the group leader $TRUMP ($275.00M)", t)
        self.assertNotIn("#10 in the group", t)   # v2 M2: BONK is #3, so the #10 line is skipped
        self.assertIn("Simple read: $BONK is valued above about 95% of its group", t)
        self.assertIn("trades much more than its peers", t)    # 11.6% vs 3%
        self.assertIn("is not \"fair value\"", t)
        self.assertIn("Not advice", t)
        self.assertNotIn("http", t)

    def test_price_targets_math(self):
        coin_ = C.coin_cg("bonk")
        a = C.analyze(coin_, C.peers("solana-meme-coins"))
        leader = [x for x in a["targets"] if x[0] == "the group leader"][0]
        self.assertAlmostEqual(coin_["price"] * leader[1] / coin_["mcap"], 1.9e-06 * 275e6 / 167e6)
        self.assertEqual(a["rank"], 3)
        self.assertEqual(a["n"], 40)

    def test_fdv_overhang_flag(self):
        R[C.URL_COIN % "bonk"]["market_data"]["fully_diluted_valuation"]["usd"] = 167e6 * 3
        t = C.answer("bonk")
        self.assertIn("FDV / market cap: 3.0x", t)
        self.assertIn("/unlockwatch", t)
        self.assertIn("more future supply than most peers", t)

    def test_user_category(self):
        t = C.answer("bonk in meme")
        self.assertIn("vs Meme", t)
        self.assertIn("$DOGE", t)

    def test_ccat_uses_gt_and_solana_meme(self):
        t = C.answer("ccat")
        self.assertIn("$CCAT vs Solana Meme", t)
        self.assertIn("Value (FDV) $7.05K", t)
        self.assertIn("#41 of 41", t)
        self.assertIn("FDV / market cap: unknown", t)
        self.assertIn("Pool cash (biggest pool): $7.14K", t)
        self.assertIn("official $CCAT mint", t)
        self.assertIn("smaller than all of the top 40 Solana Meme coins", t)   # v2 L2
        self.assertNotIn(C.URL_CATS, CALLS)

    def test_other_mint_uses_market_cap_and_sums_volume(self):
        c = C.coin_sol(OTHER_MINT)
        self.assertEqual(c["mcap"], 1.5e6)
        self.assertFalse(c["fdv_only"])
        self.assertEqual(c["vol"], 600000)
        self.assertEqual(c["liq"], 150000)
        self.assertIn("$MOON vs Solana Meme", C.answer(OTHER_MINT))

    def test_whatif(self):
        t = C.answer("sol vs eth")
        self.assertIn("$SOL at $ETH's market cap: $319.30 (5.4x)", t)
        self.assertIn("$SOL at $ETH's FDV", t)
        self.assertIn("$SOL's market cap would have to grow by $155.54B", t)   # v2 L3

    def test_whatif_with_ccat(self):
        t = C.answer("ccat vs bonk")
        self.assertIn("$CCAT with $BONK's value", t)
        self.assertIn("value (FDV) $7.05K", t)

    def test_no_market_cap(self):
        R[C.URL_SEARCH % "nocap"] = {"coins": []}
        C.KNOWN["nocap"] = "nocap"
        try:
            self.assertIn("no market cap listed", C.answer("nocap"))
        finally:
            C.KNOWN.pop("nocap")

    def test_no_group_and_tiny_group(self):
        C.KNOWN.update({"nocat": "nocat", "lonely": "lonely"})
        try:
            self.assertIn("couldn't find a peer group", C.answer("nocat"))
            self.assertIn("too few coins", C.answer("lonely"))
        finally:
            C.KNOWN.pop("nocat")
            C.KNOWN.pop("lonely")

    def test_not_found(self):
        self.assertIn("couldn't find that coin", C.answer("zzzz"))

    def test_source_failure_unknown_and_cached_failure(self):
        ERR[C.URL_MARKETS % "solana-meme-coins"] = RuntimeError("429")
        self.assertEqual(C.answer("bonk"), C.UNKNOWN)
        n = len(CALLS)
        self.assertEqual(C.answer("bonk"), C.UNKNOWN)
        self.assertEqual(CALLS.count(C.URL_MARKETS % "solana-meme-coins"), 1)
        self.assertGreater(n, 0)

    def test_api_error_object_rejected(self):
        R[C.URL_COIN % "bonk"] = {"error": "coin not found"}
        self.assertEqual(C.answer("bonk"), C.UNKNOWN)

    def test_bad_numbers_skipped(self):
        R[C.URL_MARKETS % "solana-meme-coins"] = SOLMEME + [mrow(77, float("nan")), mrow(78, -5), mrow(79, True), {"id": "../x", "market_cap": 1}]
        a = C.analyze(C.coin_cg("bonk"), C.peers("solana-meme-coins"))
        self.assertEqual(a["n"], 40)

    def test_cache_reused(self):
        C.answer("bonk")
        n = len(CALLS)
        C.answer("bonk")
        self.assertEqual(len(CALLS), n)

    def test_usage(self):
        self.assertIn("/peervalue sol vs eth", C.answer(""))
        self.assertEqual(CALLS, [])


class Fetching(Base):
    def test_ok_url(self):
        self.assertTrue(C._ok_url(C.URL_CATS))
        self.assertTrue(C._ok_url(C.URL_GT_POOLS % CCAT))
        for u in ("http://api.coingecko.com/x", "https://evil.com/", "https://api.coingecko.com.evil.com/",
                  "https://u@api.coingecko.com/", "https://api.coingecko.com:8443/"):
            self.assertFalse(C._ok_url(u), u)

    def test_real_fetch_refuses_bad_url(self):
        C.FETCH_FN = None
        with self.assertRaises(ValueError):
            C._fetch_raw("https://evil.com/")

    def test_config_limits(self):
        with mock.patch("builtins.open", mock.mock_open(read_data=json.dumps(
                {"peer_value": {"mode": "public", "cache_seconds": 1, "group_cooldown_seconds": "x", "user_cooldown_seconds": float("inf")}}))):
            c = C.cfg()
        self.assertEqual((c["cache_seconds"], c["group_cooldown_seconds"], c["user_cooldown_seconds"]), (60.0, 120.0, 15.0))

    def test_gt_pacing(self):
        C._gt_last[0] = time.monotonic()
        t0 = time.monotonic()
        C._gt_pace()
        self.assertGreaterEqual(time.monotonic() - t0, C.GT_GAP - 0.05)


SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
KEYLIKE = "4" + "Zx9" * 29


class Run(Base):
    def test_dm_answer(self):
        B = FakeB()
        self.assertTrue(C.run(B, dm(5), "bonk", True))
        self.assertIn("Peer Value Check: $BONK", B.sent[-1]["text"])

    def test_empty_gives_usage(self):
        B = FakeB()
        C.run(B, dm(5), "", True)
        self.assertIn("/peervalue bonk", B.sent[-1]["text"])
        self.assertEqual(CALLS, [])

    def test_prompt(self):
        self.assertIn("sol vs eth", C.prompt_text())
        self.assertFalse(C.RUN_ON_OPEN)

    def test_non_admin_ignored(self):
        B = FakeB(admin=False)
        self.assertFalse(C.run(B, dm(5), "bonk", True))
        self.assertEqual((B.sent, CALLS), ([], []))

    def test_off(self):
        with mock.patch.object(C, "mode", return_value="off"):
            self.assertFalse(C.run(FakeB(), dm(5), "bonk", True))
            self.assertFalse(C.handles("peervalue"))

    def test_public_member_cooldown(self):
        with mock.patch.object(C, "mode", return_value="public"):
            B = FakeB(admin=False)
            C.run(B, dm(5), "bonk", True)
            C.run(B, dm(5), "bonk", True)
            C.run(B, dm(5), "bonk", True)
            self.assertEqual(sum("One moment" in s["text"] for s in B.sent), 1)
            self.assertEqual(sum("Peer Value Check:" in s["text"] for s in B.sent), 1)

    def test_group_rate_limit(self):
        B = FakeB()
        C.run(B, gmsg(5), "bonk", False)
        C.run(B, gmsg(6), "ccat", False)
        C.run(B, gmsg(7), "wif", False)
        texts = [s["text"] for s in B.sent]
        self.assertEqual(len(texts), 2, texts)
        self.assertIn("$BONK", texts[0])
        self.assertIn("just answered", texts[1])
        self.assertEqual(B.sent[1]["markup"]["inline_keyboard"][0][0]["url"], "https://t.me/CostcopussycatCCAT_bot?start=peervalue")
        C.run(B, gmsg(5, chat=-200), "bonk", False)
        self.assertEqual(len(B.sent), 3)

    def test_secret_refused(self):
        for private in (True, False):
            for secret in (SEED, KEYLIKE, "bonk " + SEED):
                B = FakeB()
                CALLS.clear()
                self.assertTrue(C.run(B, dm(5) if private else gmsg(5), secret, private))
                self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts) or any(a == "WOULD_deleteMessage" for a, _ in B.logs))
                self.assertTrue(any("STOP" in s["text"] for s in B.sent))
                self.assertFalse(any("abandon" in repr(x) or "Zx9Zx9" in repr(x) for x in (B.sent, B.acts, B.logs)))
                self.assertEqual(CALLS, [])

    def test_mint_and_queries_not_secret(self):
        for q in (CCAT, OTHER_MINT, "sol vs eth", "bonk in solana meme", "ccat"):
            self.assertFalse(C._pasted_secret(q), q)

    def test_hooks(self):
        self.assertFalse(C.mod_input_ok("x"))
        self.assertIsNone(C.redact_for_log("x"))
        import guided_tools
        self.assertIn("peer_value_tg", guided_tools.TOOL_MODULES)
        self.assertEqual(guided_tools.KNOWN_COMMANDS["peer_value_tg"], ("peervalue", "fairvalue"))


LAST_LOGS = []


def send_msg(text, private=False, privileged=False, uid=4242):
    sent, acts, logs = [], [], []

    def _log(action, **kw):
        logs.append((action, kw))
    chat = {"id": uid, "type": "private"} if private else {"id": bot.CHAT_ID, "type": "supergroup"}
    m = {"message_id": 10, "date": int(time.time()), "from": {"id": uid, "first_name": "T", "is_bot": False}, "chat": chat, "text": text}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    with mock.patch.object(bot, "is_privileged", return_value=privileged), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why, k)) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api", k)) or {"ok": True, "result": {}}), \
            mock.patch.object(bot, "log", side_effect=_log):
        bot.process({}, {"update_id": uid, "message": m})
    LAST_LOGS[:] = logs
    return acts, sent


def _moderated(acts):
    return sorted(a[0] for a in acts if a[0] in ("deleteMessage", "banChatMember"))


class Integration(Base):
    def test_admin_command_dm_and_group(self):
        for private in (True, False):
            C.GROUP_COOL.clear()
            acts, sent = send_msg("/peervalue bonk", private=private, privileged=True)
            self.assertEqual(_moderated(acts), [])
            self.assertTrue(any("Peer Value Check: $BONK" in t for _, t in sent), sent)

    def test_alias(self):
        acts, sent = send_msg("/fairvalue sol vs eth", private=True, privileged=True)
        self.assertTrue(any("What if: $SOL" in t for _, t in sent), sent)

    def test_mint_command_not_moderated(self):
        acts, sent = send_msg("/peervalue " + OTHER_MINT, private=True, privileged=True)
        self.assertEqual(_moderated(acts), [])
        self.assertTrue(any("$MOON" in t for _, t in sent), sent)

    def test_non_admin_nothing(self):
        acts, sent = send_msg("/peervalue bonk")
        self.assertFalse(any("Peer Value Check:" in t for _, t in sent), sent)
        self.assertEqual(CALLS, [])

    def test_command_never_shields_scam_phrases_or_links(self):
        for inp in ("dm me for support", "connect your wallet to claim", "https://claim-free-airdrop.example/connect"):
            alone, _ = send_msg(inp)
            acts, sent = send_msg("/peervalue " + inp)
            self.assertEqual(_moderated(acts), _moderated(alone), (inp, acts, alone))

    def test_pasted_secret_deleted_not_echoed(self):
        for priv in (True, False):
            for private in (True, False):
                acts, sent = send_msg("/peervalue " + SEED, private=private, privileged=priv)
                logs = list(LAST_LOGS)
                deleted = any(a[0] == "deleteMessage" for a in acts) or any(a == "WOULD_deleteMessage" for a, _ in logs)
                self.assertTrue(deleted, (priv, private, acts, logs))
                self.assertFalse(any("abandon" in t for _, t in sent), (priv, private, sent))
                self.assertFalse(any("abandon" in repr(a) for a in acts), (priv, private, acts))
                self.assertFalse(any("abandon" in repr(l) for l in logs), (priv, private, logs))
        self.assertEqual(CALLS, [])

    def test_menu_button_admins_only(self):
        import free_tools_menu as M
        with mock.patch("peer_value_tg.mode", return_value="admins"):
            for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
                self.assertNotIn("peervalue:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
            found = [(c, b.get("text")) for c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                     if b.get("callback_data") == "peervalue:open"]
        self.assertEqual(found, [("trade", "\u2696\uFE0F Peer Value Check")], found)

    def test_live_config_is_public(self):
        # Dec 30 2026 3:21 PM PT: Mike made the fixed tools public.
        self._mode.stop()
        try:
            self.assertEqual(C.cfg()["mode"], "public")
        finally:
            self._mode.start()


BONK_MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
PARTIAL_SEED = "witch collapse practice feed shame open"


class ReviewV2(Base):
    """Kepler #2 review of v1: H1, M1-M4, L1-L7."""

    # ---- H1
    def test_h1_ccat_gap_lines_no_price_no_multiplier(self):
        t = C.answer("ccat")
        self.assertIn("Market cap gap:", t)
        self.assertIn("The median top-40 Solana Meme coin is worth about 693 times more than $CCAT.", t)
        self.assertNotIn("Price if", t)
        self.assertNotRegex(t, r"\(\d[\d,.]*x\)")
        self.assertNotIn("(390x)", t)
        self.assertIn("Not advice", t)

    def test_h1_below_median_and_outside_group_use_gap_lines(self):
        # popcat: $50M, inside Meme group? use a coin below the median
        R[C.URL_COIN % "popcat"]["market_data"]["market_cap"]["usd"] = 1e6
        t = C.answer("popcat")
        self.assertIn("Market cap gap:", t)
        self.assertNotIn("Price if", t)
        # the other mint ($MOON, $1.5M) is outside / below the Solana Meme median
        t2 = C.answer(OTHER_MINT)
        self.assertIn("Market cap gap:", t2)
        self.assertNotIn("Price if", t2)

    def test_h1_leader_coin_keeps_price_lines_with_math_only_note(self):
        t = C.answer("bonk")
        self.assertIn("Price if $BONK had the market cap of:", t)
        self.assertIn("(math only, not a prediction)", t)

    def test_h1_ccat_vs_bonk_no_ccat_price_target(self):
        t = C.answer("ccat vs bonk")
        self.assertIn("$BONK is worth about", t)
        self.assertIn("times more than $CCAT by market cap.", t)
        self.assertIn("Math only, not a prediction.", t)
        self.assertNotIn("$CCAT at $BONK", t)
        self.assertNotRegex(t, r"\(\d[\d,.]*x\)")

    # ---- M1
    def test_m1_whole_word_category_match(self):
        cm = {"AI": "ai", "BNB Chain": "bnb-chain"}
        self.assertEqual(C.pick_category(["AI", "BNB Chain"], cm), ("ai", "AI"))
        cm2 = {"Meme": "meme-token", "AI": "ai", "AI Meme": "ai-meme-coins"}
        self.assertEqual(C.pick_category(["Meme", "AI", "AI Meme"], cm2), ("ai-meme-coins", "AI Meme"))
        self.assertFalse(C._whole_word("ai", "BNB Chain"))
        self.assertTrue(C._whole_word("ai", "Artificial Intelligence (AI)"))

    def test_m1_tie_prefers_chain_meme(self):
        cm = {"Meme": "meme-token", "AI Meme": "ai-meme-coins", "Solana Meme": "solana-meme-coins"}
        self.assertEqual(C.pick_category(["Meme", "AI Meme", "Solana Meme"], cm), ("solana-meme-coins", "Solana Meme"))

    # ---- M2
    def test_m2_top10_coin_skips_tenth_line_and_leader_is_real(self):
        coin_ = C.coin_cg("bonk")
        a = C.analyze(coin_, C.peers("solana-meme-coins"))
        self.assertEqual(a["rank"], 3)
        labels = [x[0] for x in a["targets"]]
        self.assertNotIn("#10 in the group", labels)
        leader = [x for x in a["targets"] if x[0] == "the group leader"][0]
        self.assertEqual(leader[2], "TRUMP")

    def test_m2_leader_line_skipped_for_leader_and_tenth_is_real_tenth(self):
        group = C.peers("solana-meme-coins")
        top = dict(group[0])
        lead = {"id": top["id"], "sym": top["sym"], "name": top["name"], "price": 1.0, "mcap": top["mcap"], "fdv": top["mcap"],
                "vol": 1.0, "ath_chg": -1.0, "cats": [], "src": "CoinGecko", "fdv_only": False}
        a = C.analyze(lead, group)
        self.assertEqual(a["rank"], 1)
        self.assertNotIn("the group leader", [x[0] for x in a["targets"]])
        # a coin ranked #15: the #10 line is the real #10 of the full list
        low = dict(lead, id="peer-15", sym="P15", mcap=group[14]["mcap"])
        a2 = C.analyze(low, group)
        self.assertEqual(a2["rank"], 15)
        tenth = [x for x in a2["targets"] if x[0] == "#10 in the group"][0]
        full = sorted(group, key=lambda p: -p["mcap"])
        self.assertEqual(tenth[1], full[9]["mcap"])
        tenth_coin = dict(lead, id=full[9]["id"], sym=full[9]["sym"], mcap=full[9]["mcap"])
        a3 = C.analyze(tenth_coin, group)
        self.assertEqual(a3["rank"], 10)
        self.assertNotIn("#10 in the group", [x[0] for x in a3["targets"]])

    # ---- M3
    def test_m3_tiny_prices_plain_decimals(self):
        for v in (7.054e-06, 0.00009, 1.888e-06, 7.048e-06, 3.111e-08, 1e-12):
            out = C._price(v)
            self.assertNotIn("e", out.lower(), (v, out))
            self.assertAlmostEqual(float(out[1:]), v, delta=v * 0.001)
        self.assertEqual(C._price(7.054e-06), "$0.000007054")
        self.assertEqual(C._price(0.00009), "$0.00009")
        self.assertEqual(C._price(58.72), "$58.72")
        t = C.answer("ccat")
        self.assertIn("Price $0.000007048", t)
        self.assertNotRegex(t, r"\$\d(\.\d+)?e-?\d+")

    # ---- M4
    def test_m4_mint_resolved_to_coingecko_id_not_counted_twice(self):
        R[C.URL_GT_POOLS % BONK_MINT] = gt_pools(BONK_MINT, 1.9e-06, 167e6, 5e6, 1e6, mcap=167e6, sym="BONK")
        R[C.URL_CONTRACT % BONK_MINT] = {"id": "bonk", "symbol": "bonk"}
        c = C.coin_sol(BONK_MINT)
        self.assertEqual(c["cg_id"], "bonk")
        a = C.analyze(c, C.peers("solana-meme-coins"))
        self.assertEqual((a["rank"], a["n"]), (3, 40))
        self.assertTrue(a["in_group"])
        t = C.answer(BONK_MINT)
        self.assertIn("#3 of 40 in the group", t)

    def test_m4_symbol_and_market_cap_fallback_when_lookup_fails(self):
        R[C.URL_GT_POOLS % BONK_MINT] = gt_pools(BONK_MINT, 1.9e-06, 167e6, 5e6, 1e6, mcap=168e6, sym="BONK")
        ERR[C.URL_CONTRACT % BONK_MINT] = RuntimeError("404")
        c = C.coin_sol(BONK_MINT)
        self.assertNotIn("cg_id", c)
        a = C.analyze(c, C.peers("solana-meme-coins"))
        self.assertEqual((a["rank"], a["n"]), (3, 40))
        # a different coin with the same symbol but a very different market cap is not dropped
        far = dict(c, mcap=10e6)
        self.assertEqual(C.analyze(far, C.peers("solana-meme-coins"))["n"], 41)

    def test_m4_ccat_not_listed_still_outside_group(self):
        ERR[C.URL_CONTRACT % CCAT] = RuntimeError("404")
        c = C.coin_sol(CCAT)
        a = C.analyze(c, C.peers("solana-meme-coins"))
        self.assertFalse(a["in_group"])
        self.assertEqual(a["n"], 41)

    # ---- L1
    def test_l1_category_aliases_and_whole_words(self):
        cm = C.categories()
        cm = dict(cm, **{"Dex Aggregator": "dex-aggregator", "Decentralized Exchange (DEX)": "decentralized-exchange",
                         "Gaming (GameFi)": "gaming", "Layer 1 (L1)": "layer-1", "Layer 2 (L2)": "layer-2",
                         "Decentralized Finance (DeFi)": "decentralized-finance-defi",
                         "Real World Assets (RWA)": "real-world-assets-rwa"})
        self.assertEqual(C.pick_category([], cm, "dex")[1], "Decentralized Exchange (DEX)")
        self.assertEqual(C.pick_category([], cm, "games")[1], "Gaming (GameFi)")
        self.assertEqual(C.pick_category([], cm, "l1")[1], "Layer 1 (L1)")
        self.assertEqual(C.pick_category([], cm, "l2")[1], "Layer 2 (L2)")
        self.assertEqual(C.pick_category([], cm, "defi")[1], "Decentralized Finance (DeFi)")
        self.assertEqual(C.pick_category([], cm, "rwa")[1], "Real World Assets (RWA)")
        self.assertEqual(C.pick_category([], cm, "ai")[1], "Artificial Intelligence (AI)")

    def test_l1_vs_with_trailing_in_category(self):
        self.assertEqual(C.parse_query("sol vs eth in meme"), ("vs", ("cg", "sol"), ("cg", "eth")))
        self.assertIn("What if: $SOL", C.answer("sol vs eth in meme"))

    # ---- L2
    def test_l2_outside_group_wording(self):
        t = C.answer("ccat")
        self.assertIn("smaller than all of the top 40 Solana Meme coins", t)
        self.assertNotIn("smallest coin by value in this group", t)
        self.assertIn("compared with the group", t)

    # ---- L3
    def test_l3_growth_wording(self):
        t = C.answer("ccat")
        self.assertIn("would mean its market cap growing by $", t)
        self.assertNotIn("needs that much new money", t)
        w = C.answer("sol vs eth")
        self.assertIn("market cap would have to grow by", w)
        self.assertNotIn("of new value", w)

    # ---- L4
    def test_l4_unlockwatch_only_plain_for_solana_mints(self):
        R[C.URL_COIN % "bonk"]["market_data"]["fully_diluted_valuation"]["usd"] = 167e6 * 3
        t = C.answer("bonk")
        self.assertIn("for Solana tokens: /unlockwatch <token address>", t)
        R[C.URL_GT_POOLS % OTHER_MINT] = gt_pools(OTHER_MINT, 0.002, 6e6, 150000, 400000, mcap=1.5e6, sym="MOON")
        c = C.coin_sol(OTHER_MINT)
        c["fdv_only"] = False
        a = C.analyze(c, C.peers("solana-meme-coins"))
        a["fdv_mc"], a["med_fdv_mc"] = 4.0, 1.0
        self.assertIn("/unlockwatch %s" % OTHER_MINT, C.render(c, "Solana Meme", a))

    # ---- L5
    def test_l5_partial_seed_refused_before_network(self):
        for q in (PARTIAL_SEED, "abandon ability able about above absent", "1. abandon 2. ability 3. able 4. about"):
            self.assertTrue(C._pasted_secret(q), q)
        for private in (True, False):
            B = FakeB()
            CALLS.clear()
            C.run(B, dm(5) if private else gmsg(5), PARTIAL_SEED, private)
            self.assertEqual(CALLS, [])
            self.assertTrue(any("STOP" in s["text"] for s in B.sent))
            self.assertFalse(any("witch" in repr(x) for x in (B.sent, B.acts, B.logs)))

    def test_l5_normal_multiword_queries_still_allowed(self):
        for q in ("bonk in solana meme", "bonk in artificial intelligence", "sol vs eth in meme", "shiba inu",
                  "official trump", "pudgy penguins", CCAT, OTHER_MINT):
            self.assertFalse(C._pasted_secret(q), q)

    # ---- L6
    def test_l6_typo_does_not_use_group_window(self):
        B = FakeB()
        C.run(B, gmsg(5), "<b>x</b>", False)
        self.assertIn("/peervalue bonk", B.sent[-1]["text"])
        C.run(B, gmsg(6), "bonk", False)
        self.assertIn("Peer Value Check: $BONK", B.sent[-1]["text"])
        C.run(B, gmsg(7), "ccat", False)
        self.assertIn("just answered", B.sent[-1]["text"])

    def test_l6_busy_does_not_use_group_window(self):
        B = FakeB()
        with mock.patch.object(C.JOBS, "try_start", return_value=False):
            C.run(B, gmsg(5), "bonk", False)
        self.assertIn("busy", B.sent[-1]["text"])
        C.run(B, gmsg(6), "bonk", False)
        self.assertIn("Peer Value Check: $BONK", B.sent[-1]["text"])

    # ---- L7
    def test_l7_cache_capped_at_100(self):
        C.clear_cache()
        for i in range(150):
            url = C.URL_SEARCH % ("q%d" % i)
            R[url] = {"coins": []}
            C._get(url)
        self.assertLessEqual(len(C._cache), 100)
        self.assertEqual(C.CACHE_MAX, 100)
        C.clear_cache()


if __name__ == "__main__":
    unittest.main(verbosity=2)
