#!/usr/bin/env python3
"""Wallet Profit & Loss Tracker (/walletpnl) tests. Offline, dry-run, no network.

Unit tests use a fake bot object and saved real Solana transactions (fixtures/); integration tests drive the real
bot.process() with Telegram calls mocked."""
import os
import tempfile
_BW = tempfile.mkdtemp(prefix="bwtest_")
os.environ["BAG_WATCH_DB"] = os.path.join(_BW, "bw.sqlite")
import copy  # noqa: E402
import glob  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
import unittest  # noqa: E402
from decimal import Decimal  # noqa: E402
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

import wallet_pnl_tg as W  # noqa: E402

atexit.register(shutil.rmtree, _BW, True)
W.SLEEP = lambda s: None
W.SYNC = True
with open(os.path.join(HERE, "config.json"), encoding="utf-8") as _f:
    LIVE_CFG = json.load(_f)
CCAT = LIVE_CFG.get("contract_address") or W.FALLBACK_CCAT
FIX = {}
for p in glob.glob(os.path.join(HERE, "wallet_pnl_fixtures", "wallet_*.json")):
    d = json.load(open(p, encoding="utf-8"))
    FIX[d["wallet"]] = d["txs"]
W1 = "6MgFGfbSxnceexXPv7Gm2jXamQgXZ3rZrXGwLZE8W3Mb"   # bought 14,126,602 CCAT once
W2 = "HAX3Ae5DzDWPp45xidt8p2Lv6BDtLMkqNHSW5J9hR3yc"   # bought CCAT, older GRASS trades
SOL_AT = 72.0
_uid = [930000000]


def new_uid():
    _uid[0] += 1
    return _uid[0]


def fake_chain(wallet, balances=None, sol_lamports=1000000, sig_override=None, missing=()):
    txs = FIX[wallet]
    by_sig = {}
    sigs = []
    for t in txs:
        sig = t["transaction"]["signatures"][0]
        by_sig[sig] = t
        sigs.append({"signature": sig, "err": None, "blockTime": t["blockTime"]})
    sigs.sort(key=lambda s: -s["blockTime"])

    def rpc_impl(url, payload):
        m, p = payload["method"], payload["params"]
        if m == "getSignaturesForAddress":
            return {"result": sig_override if sig_override is not None else sigs}
        if m == "getTransaction":
            if p[0] in missing:
                return {"result": None}
            return {"result": copy.deepcopy(by_sig.get(p[0]))}
        if m == "getTokenAccountsByOwner":
            prog = p[1]["programId"]
            vals = []
            if prog.startswith("Tokenkeg"):
                for mint, amt, dec in (balances or []):
                    vals.append({"account": {"data": {"parsed": {"info": {"mint": mint, "tokenAmount": {
                        "amount": str(amt), "decimals": dec}}}}}})
            return {"result": {"value": vals}}
        if m == "getBalance":
            return {"result": {"value": sol_lamports}}
        raise AssertionError("unexpected rpc " + m)
    return rpc_impl


def fake_get(url):
    if "/ohlcv/hour" in url:
        now_h = int(time.time()) // 3600 * 3600
        rows = [[h, SOL_AT, SOL_AT, SOL_AT, SOL_AT, 1] for h in range(now_h, now_h - 3600 * 24 * 500, -3600)]
        return {"data": {"attributes": {"ohlcv_list": rows}}}
    if "jup.ag/price" in url:
        return {W.WSOL: {"usdPrice": 58.7}}
    if "jup.ag/tokens" in url:
        return []
    if "/pools?page=1" in url:
        mint = url.split("/tokens/")[1].split("/")[0]
        if mint == CCAT:
            return {"data": [{"attributes": {"base_token_price_usd": "0.0000070", "reserve_in_usd": "7000",
                                             "name": "CCAT / COST"},
                              "relationships": {"base_token": {"data": {"id": "solana_" + mint}}}}]}
        return {"data": []}
    return None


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


def cb(uid, data, private=True):
    return {"id": "c%d" % uid, "from": {"id": uid, "first_name": "t"}, "data": data,
            "message": {"message_id": 77, "chat": {"id": uid if private else -100, "type": "private" if private else "supergroup"}}}


def dm(uid, text="/walletpnl"):
    return {"message_id": 1, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"}, "text": text}


def grp(uid, text="/walletpnl"):
    return {"message_id": 1, "from": {"id": uid, "first_name": "t"}, "chat": {"id": -100, "type": "supergroup"}, "text": text}


def last_screen(B):
    edits = [a for a in B.acts if a[0] == "editMessageText"]
    if edits:
        return edits[-1][2]["text"], edits[-1][2]["reply_markup"]
    return B.sent[-1]["text"], B.sent[-1]["markup"]


def buttons(markup):
    return [b.get("callback_data") for row in (markup or {}).get("inline_keyboard", []) for b in row]


ADMINS = {"mode": "admins"}


def w1_balances():
    return [(CCAT, 14126602206042, 6)]


class Base(unittest.TestCase):
    def setUp(self):
        self.p = mock.patch.object(W, "cfg", return_value=dict(ADMINS))
        self.p.start()
        self.addCleanup(self.p.stop)
        W._SESS.clear()
        W._CACHE.clear()
        W._TAP.clear()
        W.COOL.clear()
        W._SOL_CANDLES["rows"].clear()
        W._SOL_CANDLES["fetched"] = 0.0
        self.g = mock.patch.object(W, "GET_IMPL", fake_get)
        self.g.start()
        self.addCleanup(self.g.stop)


class Unit(Base):
    def test_fixtures_present(self):
        self.assertIn(W1, FIX)
        self.assertIn(W2, FIX)

    def test_input_parsing(self):
        self.assertEqual(W.parse_input(W1), (W1, None))
        self.assertEqual(W.parse_input("https://solscan.io/account/" + W1)[0], W1)
        self.assertEqual(W.parse_input("https://explorer.solana.com/address/%s?cluster=mainnet" % W1)[0], W1)
        self.assertIsNone(W.parse_input("hello")[0])
        self.assertEqual(W.parse_input(W1 + " " + W2)[1], "many")
        self.assertIsNone(W.parse_input("0" * 40)[0])          # '0' is not base58
        self.assertIsNone(W.parse_input(W1[:-2])[0])           # decodes to 31 bytes

    def test_real_buy_classified(self):
        evs = [W.classify(dict(t, _sig=t["transaction"]["signatures"][0]), W1) for t in FIX[W1]]
        kinds = sorted(e["kind"] for e in evs if e)
        self.assertEqual(kinds, ["buy"])
        buy = next(e for e in evs if e and e["kind"] == "buy")
        self.assertEqual(buy["coins"][CCAT], Decimal("14126602.206042"))
        self.assertGreater(buy["paid_sol"], Decimal("1.4"))

    def test_report_from_real_history(self):
        with mock.patch.object(W, "RPC_IMPL", fake_chain(W1, w1_balances())):
            rep = W.analyze(W1)
        cc = next(c for c in rep["coins"] if c["mint"] == CCAT)
        self.assertEqual(cc["qty"], Decimal("14126602.206042"))
        self.assertEqual(cc["buys"], 1)
        self.assertEqual(cc["known_qty"], cc["qty"])
        self.assertAlmostEqual(float(cc["cost"]), float(cc["spent"]), places=9)
        self.assertGreater(float(cc["cost"]), 90)
        self.assertLess(float(cc["cost"]), 125)
        self.assertFalse(rep["truncated"])
        text, kb = W.summary_screen(rep)
        self.assertIn("Wallet Profit & Loss", text)
        self.assertIn("$CCAT", text)
        self.assertIn("wpnl:ccat", buttons(kb))
        t2, _ = W.ccat_screen(rep)
        self.assertIn("Average buy price", t2)
        self.assertIn("Average buy price", t2)   # L8: separate break-even line only when some cost is unknown

    def test_sell_realized_average_cost(self):
        # synthetic: buy 100 tokens for 1 SOL, sell 50 tokens for 0.75 SOL, SOL = $72 -> cost $72, proceeds $54,
        # cost of sold half $36 -> realized +$18. Remaining 50 cost $36, price $1 -> value $50 -> unrealized +$14.
        M = "Mint111111111111111111111111111111111111111"[:43]
        M = CCAT
        wal = W1

        def tx(sig, ts, tok_pre, tok_post, sol_pre, sol_post):
            return {"blockTime": ts, "_sig": sig, "transaction": {"signatures": [sig], "message": {"accountKeys": [
                {"pubkey": wal, "signer": True}]}},
                "meta": {"err": None, "fee": 0, "preBalances": [sol_pre], "postBalances": [sol_post],
                         "preTokenBalances": [{"owner": wal, "mint": M, "uiTokenAmount": {"amount": str(tok_pre), "decimals": 0}}],
                         "postTokenBalances": [{"owner": wal, "mint": M, "uiTokenAmount": {"amount": str(tok_post), "decimals": 0}}]}}
        evs = [W.classify(tx("a", 1794772000, 0, 100, 2_000_000_000, 1_000_000_000), wal),
               W.classify(tx("b", 1794773000, 100, 50, 1_000_000_000, 1_750_000_000), wal)]
        self.assertEqual([e["kind"] for e in evs], ["buy", "sell"])
        rep = W.build_report(wal, evs, False, 0, {M: Decimal(50)}, Decimal(0), {M: Decimal(1)}, {M: "CCAT"}, Decimal(72))
        c = rep["coins"][0]
        self.assertAlmostEqual(float(c["cost"]), 36.0, places=6)
        self.assertAlmostEqual(float(c["realized"]), 18.0, places=6)
        self.assertAlmostEqual(float(c["unreal"]), 14.0, places=6)
        self.assertTrue(c["realized_known"])

    def test_transfer_in_has_unknown_cost(self):
        wal = W1
        t = {"blockTime": 1794772000, "_sig": "x", "transaction": {"signatures": ["x"], "message": {"accountKeys": [
            {"pubkey": "Other111", "signer": True}, {"pubkey": wal}]}},
            "meta": {"err": None, "fee": 5000, "preBalances": [10, 10], "postBalances": [10, 10],
                     "preTokenBalances": [], "postTokenBalances": [
                         {"owner": wal, "mint": CCAT, "uiTokenAmount": {"amount": "5000000", "decimals": 6}}]}}
        ev = W.classify(t, wal)
        self.assertEqual(ev["kind"], "transfer_in")
        rep = W.build_report(wal, [ev], False, 0, {CCAT: Decimal(5)}, Decimal(0), {CCAT: Decimal("0.001")}, {}, None)
        c = rep["coins"][0]
        self.assertEqual(c["known_qty"], 0)
        self.assertIsNone(c["unreal"])
        self.assertIn("cost unknown", W.ccat_screen(rep)[0])

    def test_sell_more_than_known_is_partial(self):
        wal = W1
        t = {"blockTime": 1794772000, "_sig": "s", "transaction": {"signatures": ["s"], "message": {"accountKeys": [
            {"pubkey": wal, "signer": True}]}},
            "meta": {"err": None, "fee": 5000, "preBalances": [10, ], "postBalances": [500_000_010],
                     "preTokenBalances": [{"owner": wal, "mint": CCAT, "uiTokenAmount": {"amount": "9000000", "decimals": 6}}],
                     "postTokenBalances": []}}
        ev = W.classify(t, wal)
        self.assertEqual(ev["kind"], "sell")
        rep = W.build_report(wal, [ev], True, 0, {}, Decimal(0), {}, {}, None)
        c = next(c for c in rep["coins"] if c["mint"] == CCAT)
        self.assertFalse(c["realized_known"])
        self.assertEqual(c["realized"], 0)

    def test_failed_tx_ignored(self):
        t = copy.deepcopy(FIX[W1][0])
        t["meta"]["err"] = {"InstructionError": [0, "x"]}
        self.assertIsNone(W.classify(t, W1))

    def test_missing_transactions_reported(self):
        sig = FIX[W1][2]["transaction"]["signatures"][0]
        with mock.patch.object(W, "RPC_IMPL", fake_chain(W1, w1_balances(), missing=(sig,))):
            rep = W.analyze(W1)
        self.assertEqual(rep["missing"], 1)
        self.assertIn("couldn't be read", W.summary_screen(rep)[0])

    def test_rpc_failure_raises_dataerror(self):
        def bad(url, payload):
            raise OSError("down")
        with mock.patch.object(W, "RPC_IMPL", bad):
            with self.assertRaises(W.DataError):
                W.analyze(W1)

    def test_history_paging(self):
        with mock.patch.object(W, "RPC_IMPL", fake_chain(W2)):
            rep = W.analyze(W2)
        text, kb = W.history_screen(rep, 0)
        self.assertIn("Trade history", text)
        text, kb = W.history_screen(rep, 99)
        self.assertTrue(text)

    def test_screens_fit_telegram(self):
        with mock.patch.object(W, "RPC_IMPL", fake_chain(W2)):
            rep = W.analyze(W2)
        for fn in (W.summary_screen, W.ccat_screen, W.coins_screen, W.history_screen):
            text, kb = fn(rep)
            self.assertLess(len(text), 4096)
            for row in kb["inline_keyboard"]:
                for b in row:
                    self.assertLessEqual(len(b["callback_data"].encode()), 64)
        self.assertLess(len(W.how_screen(True)[0]), 4096)

    def test_dm_home_waits_for_wallet(self):
        import dm_waiting
        B = FakeB()
        uid = new_uid()
        self.assertTrue(W.run(B, dm(uid), "", True))
        self.assertIn("Paste ONE public Solana wallet", B.sent[-1]["text"])
        self.assertEqual(dm_waiting.current(uid), "walletpnl")

    def test_dm_address_gives_summary_and_buttons(self):
        B = FakeB()
        uid = new_uid()
        with mock.patch.object(W, "RPC_IMPL", fake_chain(W1, w1_balances())):
            self.assertTrue(W.run(B, dm(uid), W1, True))
        self.assertIn("Reading the public history", B.sent[-2]["text"])
        self.assertIn("Wallet Profit & Loss \u00B7 6MgF", B.sent[-1]["text"])
        self.assertIn("wpnl:hist", buttons(B.sent[-1]["markup"]))
        self.assertIsNotNone(W.session(uid))

    def test_bad_address_asks_again(self):
        import dm_waiting
        B = FakeB()
        uid = new_uid()
        W.run(B, dm(uid), "not-a-wallet", True)
        self.assertIn("doesn't look like", B.sent[-1]["text"])
        self.assertEqual(dm_waiting.current(uid), "walletpnl")

    def test_group_only_dm_button(self):
        B = FakeB()
        W.run(B, grp(new_uid(), "/walletpnl " + W1), W1, False)
        s = B.sent[-1]
        self.assertIn("private chat", s["text"])
        self.assertNotIn(W1, s["text"])
        self.assertTrue(s["markup"]["inline_keyboard"][0][0]["url"].endswith("start=walletpnl"))

    def test_modes(self):
        B = FakeB(admin=False)
        with mock.patch.object(W, "cfg", return_value={"mode": "admins"}):
            self.assertFalse(W.run(B, dm(new_uid()), "", True))
        with mock.patch.object(W, "cfg", return_value={"mode": "off"}):
            self.assertFalse(W.run(FakeB(admin=True), dm(new_uid()), "", True))
        with mock.patch.object(W, "cfg", return_value={"mode": "public"}):
            self.assertTrue(W.run(FakeB(admin=False), dm(new_uid()), "", True))
        with mock.patch.object(W, "cfg", return_value={"mode": "typo"}):
            self.assertEqual(W.mode(), "off")

    def test_secret_refused_and_deleted(self):
        B = FakeB()
        seed = "witch collapse practice feed shame open despair creek road again ice least"
        self.assertTrue(W.run(B, dm(new_uid(), "/walletpnl " + seed), seed, True))
        self.assertIn("STOP", B.sent[-1]["text"])
        self.assertNotIn("witch", B.sent[-1]["text"])
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts))

    def test_buttons(self):
        B = FakeB()
        uid = new_uid()
        with mock.patch.object(W, "RPC_IMPL", fake_chain(W1, w1_balances())):
            W.run(B, dm(uid), W1, True)
            for data, want in (("wpnl:ccat", "$CCAT Profit & Loss"), ("wpnl:coins", "All coins"),
                               ("wpnl:hist", "Trade history"), ("wpnl:how", "How Wallet Profit"),
                               ("wpnl:sum", "Wallet Profit & Loss"), ("wpnl:refresh", "Wallet Profit & Loss")):
                W._TAP.clear()
                W._LAST_REFRESH.pop(uid, None)   # v3 N10: a fresh check starts the refresh cooldown
                B.acts.clear()
                self.assertTrue(W.on_callback(B, cb(uid, data)))
                self.assertIn(want, last_screen(B)[0], data)

    def test_button_after_expiry(self):
        B = FakeB()
        uid = new_uid()
        W.on_callback(B, cb(uid, "wpnl:ccat"))
        self.assertIn("expired", B.sent[-1]["text"])

    def test_non_admin_button_refused_and_group_tap_links_dm(self):
        B = FakeB(admin=False)
        W.on_callback(B, cb(new_uid(), "wpnl:sum"))
        self.assertFalse([a for a in B.acts if a[0] == "editMessageText"])
        B2 = FakeB(admin=True)
        W.on_callback(B2, cb(new_uid(), "wpnl:sum", private=False))
        self.assertTrue(any(a[0] == "answerCallbackQuery" and str(a[2].get("url", "")).endswith("start=walletpnl")
                            for a in B2.acts))

    def test_bad_callback_data(self):
        B = FakeB()
        W.on_callback(B, cb(new_uid(), "wpnl:evil:1"))
        self.assertTrue(any("expired" in str(a[2].get("text", "")) for a in B.acts))

    def test_nothing_written_to_disk(self):
        before = set(os.listdir(HERE))
        with mock.patch.object(W, "RPC_IMPL", fake_chain(W1, w1_balances())):
            W.run(FakeB(), dm(new_uid()), W1, True)
        after = set(os.listdir(HERE))
        self.assertEqual({f for f in after - before if not f.endswith((".sqlite-wal", ".sqlite-shm"))}, set())

    def test_log_redaction(self):
        self.assertEqual(W.redact_for_log("/walletpnl " + W1), "/walletpnl [wallet not logged]")
        self.assertIsNone(W.redact_for_log("/walletpnl"))
        self.assertIsNone(W.redact_for_log("hello"))

    def test_formatting(self):
        self.assertEqual(W.fmt_usd(Decimal("1234.5")), "$1,234.50")
        self.assertEqual(W.fmt_usd(Decimal("-2.5"), True), "\u2212$2.50")
        self.assertEqual(W.fmt_usd(Decimal("0.000007048")), "$0.000007048")
        self.assertEqual(W.fmt_qty(Decimal("14126602.206042")), "14,126,602")

    def test_live_config_mode_valid(self):
        sec = LIVE_CFG.get("wallet_pnl")
        if sec is not None:
            self.assertIn(sec.get("mode"), ("off", "admins", "public"))


def _registered():
    import guided_tools
    return "wallet_pnl_tg" in guided_tools.TOOL_MODULES


@unittest.skipUnless(_registered(), "not registered in guided_tools yet")
class Integration(Base):
    """Through the real bot.process(): commands, /start deep link, pasted address, menu and result buttons."""

    @classmethod
    def setUpClass(cls):
        import bot
        cls.bot = bot
        cls.tmp = tempfile.mkdtemp(prefix="wpnlbot_")
        for name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
            if not hasattr(bot, name):
                raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % name)
            setattr(bot, name, os.path.join(cls.tmp, os.path.basename(getattr(bot, name))))
        import features
        features.POINTS_PATH = os.path.join(cls.tmp, "points.json")

    def drive(self, upd, privileged, mode="admins"):
        bot = self.bot
        acts, sent = [], []
        with mock.patch.object(bot, "is_privileged", return_value=privileged), \
                mock.patch.object(W, "cfg", return_value={"mode": mode}), \
                mock.patch.object(W, "RPC_IMPL", fake_chain(W1, w1_balances())), \
                mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_, k)) or {"ok": True}), \
                mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why, k)) or {"ok": True}), \
                mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api", k)) or {"ok": True, "result": {}}):
            bot.process({}, upd)
        return acts, sent

    def msg(self, text, private=True, privileged=True, uid=None, mode="admins"):
        uid = uid or new_uid()
        m = {"message_id": uid % 1000000, "from": {"id": uid, "first_name": "t"},
             "chat": {"id": uid if private else self.bot.CHAT_ID, "type": "private" if private else "supergroup"},
             "text": text, "date": int(time.time()),
             "entities": [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]}
        return self.drive({"update_id": uid, "message": m}, privileged, mode) + (uid,)

    def test_admin_dm_command_and_start_link(self):
        for text in ("/walletpnl", "/walletprofit", "/start walletpnl"):
            acts, sent, uid = self.msg(text)
            self.assertTrue(any("Paste ONE public Solana wallet" in t for _w, t, _k in sent), (text, sent))

    def test_admin_dm_with_address(self):
        acts, sent, uid = self.msg("/walletpnl " + W1)
        self.assertTrue(any("Wallet Profit & Loss \u00B7 6MgF" in t for _w, t, _k in sent), sent)

    def test_pasted_address_after_prompt(self):
        acts, sent, uid = self.msg("/walletpnl")
        m = {"message_id": 5, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"},
             "text": W1, "date": int(time.time())}
        acts, sent = self.drive({"update_id": uid + 1, "message": m}, True)
        self.assertTrue(any("Wallet Profit & Loss \u00B7 6MgF" in t for _w, t, _k in sent), sent)

    def test_non_admin_gets_nothing(self):
        acts, sent, uid = self.msg("/walletpnl", privileged=False)
        self.assertFalse(any("Wallet Profit & Loss" in t for _w, t, _k in sent), sent)

    def test_public_non_admin_can_use(self):
        acts, sent, uid = self.msg("/walletpnl", privileged=False, mode="public")
        self.assertTrue(any("Paste ONE public Solana wallet" in t for _w, t, _k in sent), sent)

    def test_group_command_gives_dm_button(self):
        acts, sent, uid = self.msg("/walletpnl " + W1, private=False)
        hits = [(t, k) for _w, t, k in sent if "Wallet Profit & Loss in a private chat" in t]
        self.assertEqual(len(hits), 1, sent)
        self.assertTrue(hits[0][1]["reply_markup"]["inline_keyboard"][0][0]["url"].endswith("start=walletpnl"))
        self.assertFalse(any(W1 in t for _w, t, _k in sent))

    def test_result_buttons_route_through_bot(self):
        acts, sent, uid = self.msg("/walletpnl " + W1)
        acts, sent = self.drive({"update_id": uid + 1, "callback_query": cb(uid, "wpnl:ccat")}, True)
        edits = [a for a in acts if a[0] == "editMessageText"]
        self.assertTrue(edits and "$CCAT Profit & Loss" in edits[-1][2]["text"], acts)

    def test_menu_open_button_deep_links(self):
        uid = new_uid()
        acts, sent = self.drive({"update_id": uid, "callback_query": cb(uid, "walletpnl:open")}, True)
        self.assertTrue(any(a[0] == "answerCallbackQuery" and a[2].get("url", "").endswith("start=walletpnl") for a in acts), acts)

    def test_menu_button_admins_only_private(self):
        import free_tools_menu as M
        with mock.patch.object(W, "cfg", return_value={"mode": "admins"}):
            for v in ({"private": False, "admin": True}, {"private": True, "admin": False}, {"private": False, "admin": False}):
                self.assertNotIn("walletpnl:open", [b.get("callback_data") for _c, _l, btns in M.grouped(v) for b in btns], v)
            found = [(c, b.get("text")) for c, _l, btns in M.grouped({"private": True, "admin": True}) for b in btns
                     if b.get("callback_data") == "walletpnl:open"]
        self.assertEqual(found, [("wallet", "\U0001F4C8 Wallet Profit & Loss")], found)

    def test_wallet_not_in_logs(self):
        import guided_tools
        self.assertEqual(guided_tools.redact_for_log("/walletpnl " + W1), "/walletpnl [wallet not logged]")

    def _tmp_files_containing(self, needle):
        hits = []
        for root, _dirs, files in os.walk(self.tmp):
            for fn in files:
                p = os.path.join(root, fn)
                try:
                    with open(p, "rb") as f:
                        if needle.encode() in f.read():
                            hits.append(os.path.relpath(p, self.tmp))
                except OSError:
                    pass
        return hits

    def test_m6_bare_address_reply_not_stored_in_any_file(self):
        """M6: /walletpnl then a bare pasted address (or account link) must not leave the full address in any bot file."""
        for pasted in (W1, "https://solscan.io/account/" + W1):
            acts, sent, uid = self.msg("/walletpnl")
            m = {"message_id": 7, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"},
                 "text": pasted, "date": int(time.time())}
            self.drive({"update_id": uid + 1, "message": m}, True)
        acts, sent, uid = self.msg("/walletpnl " + W1)
        self.msg(W1)   # bare address with no prompt pending
        self.assertEqual(self._tmp_files_containing(W1), [])
        import guided_tools
        self.assertEqual(guided_tools.redact_for_log(W1), "[wallet address not logged]")


    def test_n5_secrets_via_command_and_reply_prompt_leave_no_trace(self):
        """N5: a real BIP39 phrase (plain, numbered, comma) and a hex key, via /walletpnl <x> and as the reply."""
        numbered = " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(BIP39_12.split()))
        hexkey = "9f" * 32
        for secret in (BIP39_12, numbered, ", ".join(BIP39_12.split()), hexkey):
            acts, sent, uid = self.msg("/walletpnl " + secret)
            texts = [t for _w, t, _k in sent]
            self.assertTrue(texts and not any("winner thank" in t or hexkey in t for t in texts), texts)
            self.assertTrue(any("STOP" in t for t in texts), texts)   # DRY_RUN: the delete is logged as WOULD_deleteMessage
            acts, sent, uid = self.msg("/walletpnl")
            m = {"message_id": 9, "from": {"id": uid, "first_name": "t"}, "chat": {"id": uid, "type": "private"},
                 "text": secret, "date": int(time.time())}
            acts, sent = self.drive({"update_id": uid + 1, "message": m}, True)
            texts = [t for _w, t, _k in sent]
            self.assertTrue(texts and not any("winner thank" in t or hexkey in t for t in texts), texts)
            self.assertTrue(any("STOP" in t for t in texts), texts)   # DRY_RUN: the delete is logged as WOULD_deleteMessage
        for needle in ("winner thank year", "winner, thank", "2. winner", hexkey):
            self.assertEqual(self._tmp_files_containing(needle), [], needle)


# ======================= Kepler #2 v1 review fixes (v2) =======================
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"


def mk_tx(wallet, ts, coins_pre, coins_post, sol_pre, sol_post, signer=True, fee=5000,
          accounts_pre=None, accounts_post=None, extra_owner_accounts=None):
    """Build a jsonParsed-like tx. coins_*: {mint: raw amount}. accounts_*: {account: (mint, lamports, raw)} owned by wallet."""
    keys = [wallet if signer else "OtherSigner111", "Acc1", "Acc2", "Acc3", "Acc4", "Acc5", "Acc6"]
    if not signer:
        keys.append(wallet)
    pre = [0] * len(keys)
    post = [0] * len(keys)
    wi = keys.index(wallet)
    pre[wi], post[wi] = sol_pre, sol_post
    pretb, posttb = [], []
    for acct, (mint, lam, raw) in (accounts_pre or {}).items():
        if acct not in keys:
            keys.append(acct)
            pre.append(lam)
            post.append(0)   # v3 N3: an account missing from accounts_post was closed, so its lamports are gone
        i = keys.index(acct)
        pre[i] = lam
        post[i] = 0
        pretb.append({"accountIndex": i, "owner": wallet, "mint": mint, "uiTokenAmount": {"amount": str(raw), "decimals": 6}})
    for acct, (mint, lam, raw) in (accounts_post or {}).items():
        if acct not in keys:
            keys.append(acct)
            pre.append(0)
            post.append(lam)
        i = keys.index(acct)
        post[i] = lam
        posttb.append({"accountIndex": i, "owner": wallet, "mint": mint, "uiTokenAmount": {"amount": str(raw), "decimals": 6}})
    sig = "sig%d" % ts
    return {"blockTime": ts, "_sig": sig, "transaction": {"signatures": [sig], "message": {"accountKeys": [
        {"pubkey": k, "signer": i == 0} for i, k in enumerate(keys)]}},
        "meta": {"err": None, "fee": fee, "preBalances": pre, "postBalances": post,
                 "preTokenBalances": pretb, "postTokenBalances": posttb}}


class ReviewFixes(Base):
    W = W1

    def report(self, evs, balances, prices=None):
        prices = prices or {CCAT: Decimal("0.0000070"), BONK: Decimal("0.00002")}
        return W.build_report(self.W, evs, False, 0, balances, Decimal(0), prices, {}, Decimal(72))

    def coin(self, rep, mint):
        return next((c for c in rep["coins"] if c["mint"] == mint), None)

    # H1
    def test_h1_coin_to_coin_swap_not_booked_at_fee(self):
        tx = mk_tx(self.W, 1794772000, {}, {}, 1_000_000_000, 1_000_000_000 - 5000 - 2_039_280,
                   accounts_pre={"BonkAcc": (BONK, 2_039_280, 500_000_000_000)},
                   accounts_post={"BonkAcc": (BONK, 2_039_280, 0), "CcatAcc": (CCAT, 2_039_280, 14_000_000_000_000)})
        ev = W.classify(tx, self.W)
        self.assertEqual(ev["kind"], "swap")
        rep = self.report([ev], {CCAT: Decimal(14_000_000)})
        cc = self.coin(rep, CCAT)
        self.assertEqual(cc["known_qty"], 0)
        self.assertIsNone(cc["unreal"])
        self.assertEqual(cc["tin"], Decimal(14_000_000))
        self.assertNotIn("above this wallet's average buy price", W.ccat_screen(rep)[0])

    # H2
    def test_h2_airdrop_claim_paying_rent_is_transfer_in(self):
        tx = mk_tx(self.W, 1794772000, {}, {}, 1_000_000_000, 1_000_000_000 - 5000 - 2_039_280,
                   accounts_post={"CcatAcc": (CCAT, 2_039_280, 10_000_000_000)})
        ev = W.classify(tx, self.W)
        self.assertEqual(ev["kind"], "transfer_in")
        rep = self.report([ev], {CCAT: Decimal(10_000)})
        cc = self.coin(rep, CCAT)
        self.assertEqual(cc["known_qty"], 0)
        self.assertEqual(cc["buys"], 0)

    def test_h2_real_buy_opening_account_still_buy_without_rent(self):
        tx = mk_tx(self.W, 1794772000, {}, {}, 2_000_000_000, 2_000_000_000 - 1_000_000_000 - 5000 - 1_488_440,
                   accounts_post={"CcatAcc": (CCAT, 1_488_440, 14_000_000_000_000)})
        ev = W.classify(tx, self.W)
        self.assertEqual(ev["kind"], "buy")
        self.assertEqual(ev["paid_sol"], Decimal("1.000005"))

    # M1
    def test_m1_transfer_out_closing_account_is_not_sell(self):
        tx = mk_tx(self.W, 1794772000, {}, {}, 1_000_000_000, 1_000_000_000 - 5000 + 2_039_280,
                   accounts_pre={"CcatAcc": (CCAT, 2_039_280, 10_000_000_000)})
        ev = W.classify(tx, self.W)
        self.assertEqual(ev["kind"], "transfer_out")

    def test_m1_real_sell_closing_account_excludes_rent_refund(self):
        tx = mk_tx(self.W, 1794773000, {}, {}, 1_000_000_000, 1_000_000_000 + 500_000_000 - 5000 + 2_039_280,
                   accounts_pre={"CcatAcc": (CCAT, 2_039_280, 10_000_000_000)})
        ev = W.classify(tx, self.W)
        self.assertEqual(ev["kind"], "sell")
        self.assertEqual(ev["got_sol"], Decimal("0.499995"))

    # M2
    def test_m2_rent_excluded_from_cost_and_how_text(self):
        tx = mk_tx(self.W, 1794772000, {}, {}, 2_000_000_000, 2_000_000_000 - 3_600_000_000 - 5000 - 1_488_440,
                   accounts_post={"CcatAcc": (CCAT, 1_488_440, 35_000_000_000)})
        ev = W.classify(tx, self.W)
        rep = self.report([ev], {CCAT: Decimal(35_000)})
        cc = self.coin(rep, CCAT)
        self.assertAlmostEqual(float(cc["cost"]), 3.600005 * 72.0, places=6)
        how = W.how_screen(False)[0]
        self.assertIn("rent is left out", how)
        self.assertNotIn("rent paid by the wallet are part of the cost", how)

    # M3
    def test_m3_sold_more_than_bought_shows_caveats(self):
        buy = W.classify(mk_tx(self.W, 1794772000, {}, {}, 2_000_000_000, 1_000_000_000,
                               accounts_post={"CcatAcc": (CCAT, 1_488_440, 900_000_000_000)}), self.W)
        sell = W.classify(mk_tx(self.W, 1794773000, {}, {}, 1_000_000_000, 1_600_000_000,
                                accounts_pre={"CcatAcc": (CCAT, 1_488_440, 900_000_000_000)},
                                accounts_post={"CcatAcc": (CCAT, 1_488_440, 50_000_000_000)}), self.W)
        # a sell of more than held in history: simulate by selling from a position that was partly received earlier
        rep = W.build_report(self.W, [sell, buy][:0] + [buy], True, 0, {CCAT: Decimal(50_000)}, Decimal(0),
                             {CCAT: Decimal("0.000007")}, {}, Decimal(72))
        # now the truncated case with a sale bigger than the tracked buys
        big_sell = dict(sell)
        big_sell["coins"] = {CCAT: Decimal(-1_200_000)}
        rep = W.build_report(self.W, [buy, big_sell], True, 0, {CCAT: Decimal(0)}, Decimal(0),
                             {CCAT: Decimal("0.000007")}, {}, Decimal(72))
        cc = self.coin(rep, CCAT)
        self.assertFalse(cc["realized_known"])
        self.assertIn("partial", W.summary_screen(rep)[0])
        self.assertIn("Heads up", W.ccat_screen(rep)[0])
        self.assertIn("Realized P&L:", W.ccat_screen(rep)[0])
        self.assertIn("(partial: some sold coins had unknown cost)", W.ccat_screen(rep)[0])

    # M4
    def test_m4_warnings_on_ccat_and_coins_and_partial_realized(self):
        rep = W.build_report(self.W, [], True, 2, {CCAT: Decimal(100)}, Decimal(0), {CCAT: Decimal("0.000007")}, {}, None)
        for text in (W.ccat_screen(rep)[0], W.coins_screen(rep)[0]):
            self.assertIn("Heads up", text)
            self.assertIn("only the last", text)
            self.assertIn("couldn't be read", text)
            self.assertIn("unknown cost", text)
        rep2 = W.build_report(self.W, [], False, 0, {}, Decimal(0), {}, {}, None)
        self.assertNotIn("Heads up", W.ccat_screen(rep2)[0])

    # M5
    def test_m5_refresh_cooldown_and_one_job_per_user(self):
        B = FakeB()
        uid = new_uid()
        W._LAST_REFRESH.clear()
        with mock.patch.object(W, "RPC_IMPL", fake_chain(W1, w1_balances())):
            W.run(B, dm(uid), W1, True)
            W._TAP.clear()
            W.on_callback(B, cb(uid, "wpnl:refresh"))
            W._TAP.clear()
            B.sent.clear()
            W.on_callback(B, cb(uid, "wpnl:refresh"))
        self.assertTrue(any("before refreshing" in s["text"] for s in B.sent), B.sent)
        self.assertTrue(W._claim_user(uid))
        self.assertFalse(W._claim_user(uid))
        B.sent.clear()
        W.COOL.clear()
        W.run(B, dm(uid), W1, True)
        self.assertTrue(any("still working" in s["text"] for s in B.sent), B.sent)
        W._release_user(uid)
        self.assertNotIn(uid, W._BUSY)

    def test_m5_admin_command_cooldown_applies(self):
        B = FakeB(admin=True)
        uid = new_uid()
        with mock.patch.object(W, "RPC_IMPL", fake_chain(W1, w1_balances())):
            W.run(B, dm(uid), W1, True)
            B.sent.clear()
            W.run(B, dm(uid), W1, True)
        self.assertTrue(any("One moment" in s["text"] for s in B.sent), B.sent)

    # L1
    def test_l1_remove_always_tuple(self):
        self.assertEqual(W._remove(W._new_pos(), Decimal(1)), (Decimal(0), Decimal(0), Decimal(0)))

    # L2
    def test_l2_no_dead_swap_condition(self):
        import inspect
        src = inspect.getsource(W.build_report)
        self.assertNotIn("len(ups) == 0", src)

    # L3
    def test_l3_max_transactions_fallback_90(self):
        with mock.patch.object(W, "cfg", return_value={"mode": "admins", "max_transactions": "bad"}):
            self.assertEqual(W.max_transactions(), 90)
        self.assertEqual(W.DEFAULTS["max_transactions"], 90)

    # L4
    def test_l4_signature_paging_limit_and_truncation(self):
        calls = []

        def rpc_impl(url, payload):
            _m, p = payload["method"], payload["params"]
            calls.append(p[1]["limit"])
            # short final page whose last signature failed
            return {"result": [{"signature": "a", "err": None}, {"signature": "b", "err": None},
                               {"signature": "c", "err": {"x": 1}}]}
        with mock.patch.object(W, "RPC_IMPL", rpc_impl):
            sigs, truncated = W.fetch_signatures(W1, 90)
        self.assertEqual(len(sigs), 2)
        self.assertFalse(truncated)
        self.assertEqual(calls, [140])

        def rpc_full(url, payload):
            lim = payload["params"][1]["limit"]
            return {"result": [{"signature": "s%d" % i, "err": None} for i in range(lim)]}
        with mock.patch.object(W, "RPC_IMPL", rpc_full):
            sigs, truncated = W.fetch_signatures(W1, 90)
        self.assertEqual(len(sigs), 90)
        self.assertTrue(truncated)

    # L5
    def test_l5_duplicate_and_copycat_symbols(self):
        coins = [{"mint": "MintA", "sym": "SNUT"}, {"mint": "MintB", "sym": "SNUT"},
                 {"mint": "FakeCcatMint", "sym": "CCAT"}, {"mint": CCAT, "sym": "CCAT"}]
        W._dedupe_symbols(coins)
        self.assertNotEqual(coins[0]["sym"], coins[1]["sym"])
        self.assertIn("not the official", coins[2]["sym"])
        self.assertEqual(coins[3]["sym"], "CCAT")

    def test_l5_symbols_looked_up_for_priced_coins(self):
        seen = []

        def get(url):
            seen.append(url)
            if "jup.ag/price" in url:
                return {BONK: {"usdPrice": 0.00002}}
            if "jup.ag/tokens" in url and BONK in url:
                return [{"id": BONK, "symbol": "BONK", "usdPrice": 0.00002}]
            return fake_get(url)
        with mock.patch.object(W, "GET_IMPL", get):
            prices, symbols = W.current_prices([BONK])
        self.assertEqual(symbols.get(BONK), "BONK")

    # L6
    def test_l6_tiny_values_show_under_cent(self):
        rep = W.build_report(self.W, [], False, 0, {BONK: Decimal(5)}, Decimal(0), {BONK: Decimal("0.001")},
                             {BONK: "BONK"}, None)
        for c in rep["coins"]:
            c["known_qty"] = c["qty"]   # known cost, so it is not hidden as dust
        text = W.coins_screen(rep)[0]
        self.assertIn("<$0.01", text)
        self.assertNotIn("$0.005", text)

    # L7
    def test_l7_candle_fetch_outside_lock(self):
        import inspect
        src = inspect.getsource(W.sol_price_at)
        self.assertNotIn("with _SOL_LOCK:\n        rows = _SOL_CANDLES[\"rows\"]\n        if hour not in rows and CLOCK()", src)
        self.assertIn("new_rows = _candle_rows()", src)
        W._SOL_CANDLES["rows"].clear()
        W._SOL_CANDLES["fetched"] = 0.0
        p = W.sol_price_at(1794772000)
        self.assertEqual(p, SOL_AT)

    # L8
    def test_l8_break_even_line_only_when_partial_cost(self):
        buy = W.classify(mk_tx(self.W, 1794772000, {}, {}, 2_000_000_000, 1_000_000_000,
                               accounts_post={"CcatAcc": (CCAT, 1_488_440, 100_000_000)}), self.W)
        rep = self.report([buy], {CCAT: Decimal(100)})
        self.assertNotIn("Break-even price", W.ccat_screen(rep)[0])
        rep2 = self.report([buy], {CCAT: Decimal(150)})
        self.assertIn("Break-even price for the coins with a known cost", W.ccat_screen(rep2)[0])

    # M6 unit part
    def test_m6_bare_address_redacted(self):
        self.assertEqual(W.redact_for_log(W1), "[wallet address not logged]")
        self.assertEqual(W.redact_for_log("https://solscan.io/account/" + W1), "[wallet address not logged]")
        self.assertIsNone(W.redact_for_log("hello there"))


# ======================= Kepler #2 v2 review fixes (v3) =======================
def with_ixs(tx, ixs=(), inner=(), extra=None):
    """Add parsed instructions and extra accounts {key: (pre_lamports, post_lamports)} to an mk_tx tx."""
    keys = tx["transaction"]["message"]["accountKeys"]
    meta = tx["meta"]
    for k, (pre, post) in (extra or {}).items():
        keys.append({"pubkey": k, "signer": False})
        meta["preBalances"].append(pre)
        meta["postBalances"].append(post)
    tx["transaction"]["message"]["instructions"] = list(ixs)
    if inner:
        meta["innerInstructions"] = [{"index": 0, "instructions": list(inner)}]
    return tx


def ata_create(source, account, wallet, mint):
    return {"program": "spl-associated-token-account", "parsed": {"type": "createIdempotent", "info": {
        "source": source, "account": account, "wallet": wallet, "mint": mint}}}


def sys_create(source, new, lamports):
    return {"program": "system", "parsed": {"type": "createAccount", "info": {
        "source": source, "newAccount": new, "lamports": lamports, "space": 165}}}


def close_acc(account, dest, owner):
    return {"program": "spl-token", "parsed": {"type": "closeAccount", "info": {
        "account": account, "destination": dest, "owner": owner}}}


RENT = 2_039_280
BIP39_12 = "legal winner thank year wave sausage worth useful legal winner thank yellow"


class ReviewFixesV3(Base):
    W = W1
    report = ReviewFixes.report
    coin = ReviewFixes.coin

    def bonk_buy(self, ts=1794770000, sol=1_000_000_000, raw=500_000_000_000):
        return W.classify(mk_tx(self.W, ts, {}, {}, 5_000_000_000, 5_000_000_000 - sol - 5000 - RENT,
                                accounts_post={"BonkAcc": (BONK, RENT, raw)}), self.W)

    def bonk_to_ccat(self, sol_delta, ts=1794772000, raw=500_000_000_000):
        tx = mk_tx(self.W, ts, {}, {}, 4_000_000_000, 4_000_000_000 - 5000 - RENT + sol_delta,
                   accounts_pre={"BonkAcc": (BONK, RENT, raw)},
                   accounts_post={"BonkAcc": (BONK, RENT, 0), "CcatAcc": (CCAT, RENT, 100_000_000)})
        return W.classify(tx, self.W)

    # N1
    def test_n1_swap_with_jito_tip_carries_cost_not_near_zero(self):
        buy, swap = self.bonk_buy(), self.bonk_to_ccat(-1_000_000)   # 0.001 SOL Jito tip
        self.assertEqual(swap["kind"], "swap")
        rep = self.report([buy, swap], {CCAT: Decimal(100)})
        cc, bk = self.coin(rep, CCAT), self.coin(rep, BONK)
        self.assertEqual(cc["known_qty"], Decimal(100))
        self.assertGreater(cc["cost"], Decimal(72))          # BONK's $72 cost moved over, plus the tip
        self.assertLess(cc["cost"], Decimal("72.2"))
        self.assertEqual(bk["realized"], 0)
        self.assertTrue(bk["realized_known"])

    def test_n1_swap_with_platform_fee_and_unknown_source_cost_stays_unknown(self):
        swap = self.bonk_to_ccat(-10_000_000)   # 0.01 SOL platform fee, BONK has no known cost
        rep = self.report([swap], {CCAT: Decimal(100)})
        cc = self.coin(rep, CCAT)
        self.assertEqual(cc["known_qty"], 0)
        self.assertIsNone(cc["unreal"])
        self.assertEqual(cc["buys"], 0)

    # N2
    def test_n2_dust_coming_back_is_not_a_sale(self):
        buy, swap = self.bonk_buy(), self.bonk_to_ccat(35_000)   # +0.00003 SOL after the fee
        self.assertEqual(swap["kind"], "swap")
        rep = self.report([buy, swap], {CCAT: Decimal(100)})
        bk, cc = self.coin(rep, BONK), self.coin(rep, CCAT)
        self.assertEqual(bk["realized"], 0)
        self.assertTrue(bk["realized_known"])
        self.assertEqual(bk["sells"], 0)
        self.assertAlmostEqual(float(cc["cost"]), 72.000360 - 0.00003 * 72, places=4)

    def test_n2_real_sol_back_marks_partial_not_full_sale(self):
        buy, swap = self.bonk_buy(), self.bonk_to_ccat(500_005_000)   # 0.5 SOL also came back
        rep = self.report([buy, swap], {CCAT: Decimal(100)})
        bk, cc = self.coin(rep, BONK), self.coin(rep, CCAT)
        self.assertFalse(bk["realized_known"])
        self.assertEqual(bk["realized"], 0)
        self.assertEqual(cc["known_qty"], 0)
        self.assertIn("partial", W.summary_screen(rep)[0])

    # N3
    def test_n3_sponsored_account_rent_not_counted_on_buy(self):
        for spend, kind in ((100_000_000, "buy"), (1_000_000, "buy")):
            tx = mk_tx(self.W, 1794772000, {}, {}, 1_000_000_000, 1_000_000_000 - spend - 5000,
                       accounts_post={"CcatAcc": (CCAT, RENT, 100_000_000)})
            with_ixs(tx, [ata_create("Sponsor1111", "CcatAcc", self.W, CCAT)],
                     [sys_create("Sponsor1111", "CcatAcc", RENT)])
            ev = W.classify(tx, self.W)
            self.assertEqual(ev["kind"], kind)
            self.assertEqual(ev["rent_paid"], 0)
            self.assertEqual(ev["paid_sol"], Decimal(spend + 5000) / Decimal(10 ** 9))

    def test_n3_own_paid_rent_still_left_out(self):
        tx = mk_tx(self.W, 1794772000, {}, {}, 1_000_000_000, 1_000_000_000 - 100_000_000 - 5000 - RENT,
                   accounts_post={"CcatAcc": (CCAT, RENT, 100_000_000)})
        with_ixs(tx, [ata_create(self.W, "CcatAcc", self.W, CCAT)], [sys_create(self.W, "CcatAcc", RENT)])
        ev = W.classify(tx, self.W)
        self.assertEqual(ev["paid_sol"], Decimal("0.100005"))

    def test_n3_sponsored_swap_not_a_sale_for_rent(self):
        buy = self.bonk_buy()
        tx = mk_tx(self.W, 1794772000, {}, {}, 4_000_000_000, 4_000_000_000,   # sponsor paid fee and rent
                   signer=False, accounts_pre={"BonkAcc": (BONK, RENT, 500_000_000_000)},
                   accounts_post={"BonkAcc": (BONK, RENT, 0), "CcatAcc": (CCAT, RENT, 100_000_000)})
        with_ixs(tx, [ata_create("OtherSigner111", "CcatAcc", self.W, CCAT)])
        ev = W.classify(tx, self.W)
        rep = self.report([buy, ev], {CCAT: Decimal(100)})
        bk = self.coin(rep, BONK)
        self.assertEqual(bk["sells"], 0)
        self.assertEqual(bk["realized"], 0)
        self.assertTrue(bk["realized_known"])

    def test_n3_refund_sent_elsewhere_not_subtracted(self):
        tx = mk_tx(self.W, 1794773000, {}, {}, 1_000_000_000, 1_000_000_000 + 500_000_000 - 5000,
                   accounts_pre={"CcatAcc": (CCAT, RENT, 10_000_000_000)})
        with_ixs(tx, [close_acc("CcatAcc", "Elsewhere111", self.W)])
        ev = W.classify(tx, self.W)
        self.assertEqual(ev["rent_back"], 0)
        self.assertEqual(ev["kind"], "sell")
        self.assertEqual(ev["got_sol"], Decimal("0.499995"))

    def test_n3_owner_change_is_not_a_close(self):
        tx = mk_tx(self.W, 1794773000, {}, {}, 1_000_000_000, 1_000_000_000 - 5000,
                   accounts_pre={"CcatAcc": (CCAT, RENT, 10_000_000_000)})
        i = [k["pubkey"] for k in tx["transaction"]["message"]["accountKeys"]].index("CcatAcc")
        tx["meta"]["postBalances"][i] = RENT   # account still open, now owned by someone else
        self.assertEqual(W.rent_flows(tx, self.W)[1], 0)

    def test_n3_seller_paying_recipient_account_rent_not_taken_from_proceeds(self):
        tx = mk_tx(self.W, 1794773000, {}, {}, 1_000_000_000, 1_000_000_000 + 500_000_000 - 5000 - RENT,
                   accounts_pre={"CcatAcc": (CCAT, RENT, 10_000_000_000)},
                   accounts_post={"CcatAcc": (CCAT, RENT, 0)})
        with_ixs(tx, [ata_create(self.W, "RecipAta111", "Recipient111", CCAT)], extra={"RecipAta111": (0, RENT)})
        ev = W.classify(tx, self.W)
        self.assertEqual(ev["kind"], "sell")
        self.assertEqual(ev["got_sol"], Decimal("0.499995"))

    # N6
    def test_n6_claim_paying_claim_record_is_transfer_in(self):
        tx = mk_tx(self.W, 1794772000, {}, {}, 1_000_000_000, 1_000_000_000 - 5000 - RENT - 1_500_000,
                   accounts_post={"CcatAcc": (CCAT, RENT, 10_000_000_000)})
        with_ixs(tx, [ata_create(self.W, "CcatAcc", self.W, CCAT), sys_create(self.W, "ClaimStatus111", 1_500_000)],
                 extra={"ClaimStatus111": (0, 1_500_000)})
        ev = W.classify(tx, self.W)
        self.assertEqual(ev["kind"], "transfer_in")

    def test_n6_big_wallet_funded_account_not_rent(self):
        tx = mk_tx(self.W, 1794772000, {}, {}, 2_000_000_000, 2_000_000_000 - 5000 - 1_000_000_000,
                   accounts_post={"CcatAcc": (CCAT, RENT, 10_000_000_000)})
        with_ixs(tx, [sys_create(self.W, "BigAcct111", 1_000_000_000), ata_create("Sponsor1111", "CcatAcc", self.W, CCAT)],
                 extra={"BigAcct111": (0, 1_000_000_000)})
        self.assertEqual(W.rent_flows(tx, self.W)[0], 0)

    # N4
    def test_n4_symbol_lookups_batched_capped_cached(self):
        mints = ["Mint%040d" % i for i in range(300)] + [CCAT]
        seen = []

        def get(url):
            seen.append(url)
            if "jup.ag/price" in url:
                ids = url.split("ids=")[1].split(",")
                return {m: {"usdPrice": 0.01} for m in ids if m.startswith("Mint") and int(m[4:]) < 100} | {
                    W.WSOL: {"usdPrice": 150}}
            if "jup.ag/tokens" in url:
                q = url.split("query=")[1].split(",")
                return [{"id": m, "symbol": "S" + m[-3:]} for m in q]
            return None
        W._SYM_CACHE.clear()
        with mock.patch.object(W, "GET_IMPL", get):
            prices, symbols = W.current_prices(mints)
        search = [u for u in seen if "jup.ag/tokens" in u]
        price = [u for u in seen if "jup.ag/price" in u]
        gt = [u for u in seen if "geckoterminal" in u]
        self.assertEqual(len(price), 5)                      # capped at 200 coins, 40 per request
        self.assertLessEqual(len(search), 2)                 # 50 per request, capped at 100 coins
        self.assertLessEqual(len(gt), W.MAX_GT_FALLBACKS)
        self.assertFalse(any(CCAT in u for u in search))
        self.assertTrue(all(("Mint%040d" % i) in symbols for i in range(100)))   # priced coins looked up first
        seen.clear()
        with mock.patch.object(W, "GET_IMPL", get):
            W.current_prices(["Mint%040d" % i for i in range(50)])
        self.assertEqual([u for u in seen if "jup.ag/tokens" in u], [])   # cached

    def test_n4_time_budget_stops_lookups(self):
        clock = [0.0]

        def get(url):
            clock[0] += 30.0
            return None
        W._SYM_CACHE.clear()
        with mock.patch.object(W, "GET_IMPL", get), mock.patch.object(W, "MONO", lambda: clock[0]):
            W.current_prices(["Mint%040d" % i for i in range(120)])
        self.assertEqual(clock[0], 30.0)   # one request, then out of time

    # N5
    def test_n5_fail_closed_when_detectors_break(self):
        import dm_secret_guard
        import bip39_ratio

        def boom(*a, **k):
            raise RuntimeError("detector down")
        with mock.patch.object(dm_secret_guard, "_strict_secret", boom), \
                mock.patch.object(dm_secret_guard, "_last_resort", boom), \
                mock.patch.object(bip39_ratio, "bip39_ratio_secret", boom):
            self.assertTrue(W._pasted_secret("one two three four five six seven eight nine ten eleven twelve thirteen"))
            self.assertTrue(W._pasted_secret("ab" * 32))
            self.assertTrue(W._pasted_secret("[" + ",".join(["12"] * 64) + "]"))
            self.assertFalse(W._pasted_secret(W1))
            self.assertFalse(W._pasted_secret("hello"))

    def test_n5_n8_real_bip39_variants_refused(self):
        numbered = " ".join("%d. %s" % (i + 1, w) for i, w in enumerate(BIP39_12.split()))
        for seed in (BIP39_12, BIP39_12.upper(), ", ".join(BIP39_12.split()), numbered, "ab" * 32):
            self.assertTrue(W._pasted_secret(seed), seed)
            B = FakeB()
            self.assertTrue(W.run(B, dm(new_uid(), "/walletpnl " + seed), seed, True))
            self.assertIn("STOP", B.sent[-1]["text"])
            for w in ("legal", "winner", "yellow", "abab"):
                self.assertNotIn(w, B.sent[-1]["text"].lower())
            self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts))

    # N7
    def test_n7_sold_unknown_cost_shows_caveat_on_all_coins(self):
        sell = W.classify(mk_tx(self.W, 1794773000, {}, {}, 1_000_000_000, 1_500_000_000,
                                accounts_pre={"BonkAcc": (BONK, RENT, 500_000_000_000)},
                                accounts_post={"BonkAcc": (BONK, RENT, 0)}), self.W)
        rep = self.report([sell], {})
        self.assertIn("Heads up", W.coins_screen(rep)[0])
        self.assertIn("realized P&L is partial", W.coins_screen(rep)[0])

    def test_n7_unpriced_swap_counted(self):
        buy, swap = self.bonk_buy(), self.bonk_to_ccat(-10_000_000)
        with mock.patch.object(W, "sol_price_at", return_value=None):
            rep = self.report([buy, swap], {CCAT: Decimal(100)})
        self.assertEqual(rep["unpriced_trades"], 2)

    # N8 (L3 / L7 stronger)
    def test_n8_l3_empty_and_missing_config(self):
        with mock.patch.object(W, "cfg", return_value={}):
            self.assertEqual(W.max_transactions(), 90)
        with mock.patch.object(W, "CFG_PATH", "/nonexistent/config.json"):
            self.assertEqual(W.max_transactions(), 90)

    def test_n8_l7_lock_free_during_fetch(self):
        import threading
        got = []

        def fetch(before=None):
            res = []
            t = threading.Thread(target=lambda: res.append(W._SOL_LOCK.acquire(timeout=1)))
            t.start()
            t.join()
            if res and res[0]:
                W._SOL_LOCK.release()
            got.append(bool(res and res[0]))
            return {1794772000 // 3600 * 3600: 70.0}
        W._SOL_CANDLES["rows"].clear()
        W._SOL_CANDLES["fetched"] = 0.0
        with mock.patch.object(W, "_candle_rows", fetch):
            self.assertEqual(W.sol_price_at(1794772000), 70.0)
        self.assertTrue(got and all(got))

    # N9
    def test_n9_later_signature_pages_are_bigger(self):
        calls = []

        def rpc_impl(url, payload):
            lim = payload["params"][1]["limit"]
            calls.append(lim)
            if len(calls) == 1:
                return {"result": [{"signature": "f%d" % i, "err": {"x": 1}} for i in range(lim)]}
            return {"result": [{"signature": "s%d" % i, "err": None} for i in range(30)]}
        with mock.patch.object(W, "RPC_IMPL", rpc_impl):
            sigs, truncated = W.fetch_signatures(W1, 90)
        self.assertEqual(calls, [140, 1000])
        self.assertEqual(len(sigs), 30)
        self.assertFalse(truncated)

    # N10
    def test_n10_rejected_refresh_does_not_start_cooldown(self):
        B = FakeB()
        uid = new_uid()
        W._LAST_REFRESH.clear()
        W.set_session(uid, {"wallet": W1})
        self.assertTrue(W._claim_user(uid))
        W._TAP.clear()
        W.on_callback(B, cb(uid, "wpnl:refresh"))
        self.assertTrue(any("still working" in s["text"] for s in B.sent), B.sent)
        self.assertNotIn(uid, W._LAST_REFRESH)
        W._release_user(uid)
        with mock.patch.object(W.JOBS, "try_start", return_value=False):
            W._TAP.clear()
            W.on_callback(B, cb(uid, "wpnl:refresh"))
        self.assertNotIn(uid, W._LAST_REFRESH)
        self.assertNotIn(uid, W._BUSY)

    def test_n10_command_starts_refresh_cooldown(self):
        B = FakeB()
        uid = new_uid()
        W._LAST_REFRESH.clear()
        with mock.patch.object(W, "RPC_IMPL", fake_chain(W1, w1_balances())):
            W.run(B, dm(uid), W1, True)
            W._TAP.clear()
            B.sent.clear()
            W.on_callback(B, cb(uid, "wpnl:refresh"))
        self.assertTrue(any("before refreshing" in s["text"] for s in B.sent), B.sent)

    def test_n10_single_flight_candle_fetch(self):
        import threading
        calls = []

        def fetch(before=None):
            calls.append(before)
            time.sleep(0.2)
            return {1794772000 // 3600 * 3600: 71.0}
        W._SOL_CANDLES["rows"].clear()
        W._SOL_CANDLES["fetched"] = 0.0
        out = []
        with mock.patch.object(W, "_candle_rows", fetch):
            ts = [threading.Thread(target=lambda: out.append(W.sol_price_at(1794772000))) for _ in range(2)]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
        self.assertEqual(out, [71.0, 71.0])
        self.assertEqual(len(calls), 1)

    # N11
    def test_n11_ellipsis_symbols_disambiguated_and_text(self):
        coins = [{"mint": "MintAAAA1111", "sym": "SNUT\u2026", "sym_known": True},
                 {"mint": "MintBBBB2222", "sym": "SNUT\u2026", "sym_known": True}]
        W._dedupe_symbols(coins)
        self.assertNotEqual(coins[0]["sym"], coins[1]["sym"])
        how = W.how_screen(False)[0]
        nums = [int(line.split(".")[0]) for line in how.split("\n") if line[:1].isdigit()]
        self.assertEqual(nums, sorted(nums))
        self.assertNotIn("token-account rent paid by the wallet are included", W.__doc__)

    # L9
    def test_l9_live_registrations_present(self):
        import guided_tools
        self.assertTrue(os.path.samefile(os.path.dirname(os.path.abspath(guided_tools.__file__)), HERE))
        for mod in ("wallet_pnl_tg", "holder_tracker_tg"):
            self.assertIn(mod, guided_tools.TOOL_MODULES)


if __name__ == "__main__":
    unittest.main(verbosity=2)
