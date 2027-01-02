#!/usr/bin/env python3
"""Tests for Wallet Age & Funder Check (/walletage) and the guided /tools router. Network is mocked."""
import os
import tempfile
os.environ.setdefault("BAG_WATCH_DB", os.path.join(tempfile.mkdtemp(prefix="bwtest_"), "bw.sqlite"))   # never the live DB
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bag_watch_tg as BW  # noqa: E402
import dm_waiting  # noqa: E402
import guided_base as GB  # noqa: E402
import guided_tools as G  # noqa: E402
import wallet_age_tg as W  # noqa: E402
from walletage import core as C  # noqa: E402
from walletage import render as R  # noqa: E402

NOW = 1798531325.0
WALLET = "HyK6iUXzRqyFmDn9pX2FAiAgHmEDndSjrnVd3jDD98ad"
FUNDER = "J8UdKSem6pX2YRr3t8qtp9RhzNyKk8nhqN7H33ck1Hrd"
MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
SEED = " ".join(["aban" + "don"] * 11 + ["ab" + "out"])   # public BIP39 test vector, built at runtime
OTHERS = ["7cRktf2DMBVGNTutKFfRW8EeVu8TnHWpiN7x9i5wjJWE", "63AaQCC4cveZNH1MschY9xhKeSHRoJmP8sMXu7gRXgpT",
          "21v2p92xmWyjhtErdtMWqwMPgVDEt97vRyRNtincUPyY", "4PQ6do9VJsezttTJzxHM2JRbzy3Bwo9p9kuXzs7wLJWZ",
          "HiMQuwbQiq8QgLPv4u2afXC2agsLanmPjkVHFZNw135", "sWZSiqF3fTuHyraXk5yb3Ht7qBREEKQW8Rs1zDAQ7KZ"]


def tx(transfers, bt):
    return {"blockTime": bt, "meta": {"err": None, "preBalances": [], "postBalances": [], "innerInstructions": []},
            "transaction": {"message": {"accountKeys": [], "instructions": [
                {"program": "system", "parsed": {"type": "transfer", "info": {"source": s, "destination": d, "lamports": lam}}}
                for s, d, lam in transfers]}}}


def make_transport(wallet_age_h=2, funder_age_h=5, factory=True, busy=False, mint=False, fail=False, down=(), null_tx=(),
                   overrides=None):
    """transport(provider, method, params). down: providers that raise; null_tx: {(provider, sig)} returning None."""
    def t(prov, method, params):
        if fail or prov in down:
            raise C.net.RpcError("down", True)
        if overrides and (prov, method, params[0]) in overrides:
            return overrides[(prov, method, params[0])](params)
        a = params[0]
        if method == "getAccountInfo":
            if mint and a == MINT:
                return {"value": {"owner": C.SPL_TOKEN_PROGRAM, "data": {"parsed": {"type": "mint"}}}}
            return {"value": {"owner": "11111111111111111111111111111111", "data": ["", "base64"]}}
        if method == "getSignaturesForAddress":
            lim = params[1].get("limit", 1000)
            if a == WALLET:
                if busy:
                    return [{"signature": "b%d" % i, "blockTime": NOW - 86400 * 30} for i in range(lim)]
                return [{"signature": "w2", "blockTime": NOW - 600}, {"signature": "w1", "blockTime": NOW - wallet_age_h * 3600}]
            if a == FUNDER:
                if lim < 1000:
                    return [{"signature": "f%d" % i, "blockTime": NOW - 60} for i in range(3)]
                return [{"signature": "fx", "blockTime": NOW - 60}, {"signature": "f0", "blockTime": NOW - funder_age_h * 3600}]
            return []
        if method == "getTransaction":
            sig = params[0]
            if (prov, sig) in null_tx or ("*", sig) in null_tx:
                return None
            if sig == "w1":
                return tx([(FUNDER, WALLET, 2_500_000_000)], NOW - wallet_age_h * 3600)
            if sig == "w2":
                return tx([(OTHERS[0], WALLET, 9_000_000_000)], NOW - 600)
            if sig.startswith("f") and factory:
                i = int(sig[1:]) if sig[1:].isdigit() else 0
                return tx([(FUNDER, OTHERS[2 * i % 6], 1_000_000_000), (FUNDER, OTHERS[(2 * i + 1) % 6], 1_000_000_000)], NOW - 60)
            return tx([], NOW - 60)
        raise AssertionError(method)
    return t


class FakeB:
    DRY_RUN = False
    CHAT_ID = -100
    PRIV = False

    def __init__(self):
        self.sent, self.acts, self.logs = [], [], []

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append({"text": text, "why": why, "chat_id": chat_id, "thread": thread, "markup": reply_markup,
                          "reply_to": reply_to})
        return {"ok": True}

    def act(self, method, why, **kw):
        self.acts.append((method, why, kw))
        return {"ok": True}

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def redact(self, s):
        return s

    def msg_thread(self, msg):
        return msg.get("message_thread_id")

    def is_privileged(self, msg):
        return self.PRIV


def dm(text, uid=11, doc=None, photo=False):
    m = {"message_id": 5, "from": {"id": uid}, "chat": {"id": uid, "type": "private"}}
    if photo:
        m["photo"] = [{"file_id": "x"}]
        m["caption"] = text
    else:
        m["text"] = text
    if doc:
        m["document"] = doc
    return m


def group(text, uid=3, thread=7):
    return {"message_id": 9, "from": {"id": uid}, "chat": {"id": -100, "type": "supergroup"}, "message_thread_id": thread,
            "text": text}


class Base(unittest.TestCase):
    def setUp(self):
        W.SYNC = True
        W.TRANSPORT = None
        W.cfg = lambda: {"mode": "public", "user_cooldown_seconds": 0}
        W.COOL.clear()
        W.JOBS = GB.Jobs(2, 4)
        dm_waiting.CLOCK = time.monotonic
        with dm_waiting._lock:
            dm_waiting._state.clear()
        G.TOOL_MODULES = ("wallet_age_tg",)
        G._mods.clear()
        G._mods["wallet_age_tg"] = W
        C._cex["map"] = {}
        C._cex["mtime"] = os.path.getmtime(C.CEX_FILE) if os.path.exists(C.CEX_FILE) else None
        C._cex["checked"] = time.monotonic()

    def check(self, **kw):
        return C.check(WALLET, make_transport(**kw), now=NOW)


class Engine(Base):
    def test_fresh_factory(self):
        r = self.check()
        self.assertEqual(r["funder"], FUNDER)
        self.assertAlmostEqual(r["fund_sol"], 2.5)
        self.assertLess(r["age_days"], 1)
        self.assertGreaterEqual(r["factory"]["wallets_funded"], 5)
        self.assertEqual(r["factory"]["read"], r["factory"]["asked"])
        out = R.render(r)
        self.assertIn("FRESH / THROWAWAY SIGNS", out)
        self.assertIn("making many fresh wallets", out)
        self.assertIn("2.500 SOL", out)
        self.assertIn("from mainnet-beta", out)

    def test_old_wallet(self):
        out = R.render(self.check(wallet_age_h=24 * 400, funder_age_h=24 * 800, factory=False))
        self.assertIn("OLDER WALLET, NO THROWAWAY SIGNS", out)

    def test_busy_wallet_capped(self):
        r = self.check(busy=True)
        self.assertEqual(r["history"]["status"], "capped")
        self.assertIsNone(r["funder"])
        self.assertIn("BUSY WALLET", R.render(r))

    def test_exchange_funder_label(self):
        C._cex["map"] = {FUNDER: "Binance (hot/main wallet)"}
        r = self.check(factory=True)
        self.assertIsNone(r.get("factory"))
        out = R.render(r)
        self.assertIn("Binance", out)
        self.assertNotIn("making many fresh wallets", out)

    def test_mint_redirect(self):
        self.assertIn("/coinage", R.render(C.check(MINT, make_transport(mint=True), now=NOW)))

    def test_rpc_down_is_could_not_check(self):
        r = C.check(WALLET, make_transport(fail=True), now=NOW)
        self.assertEqual(r["kind"], "unknown")
        self.assertIn("COULD NOT CHECK", R.render(r))

    def test_pocket_only_history_is_never_complete(self):
        # HIGH 1: mainnet and Helius down, Pocket answers a short page -> partial, no age, no funder, not green
        r = self.check(down=("mainnet-beta", "helius"), wallet_age_h=2)
        self.assertEqual(r["history"]["status"], "partial")
        self.assertEqual(r["history"]["provider"], "pocket")
        self.assertIsNone(r["age_days"])
        self.assertIsNone(r["funder"])
        out = R.render(r)
        self.assertIn("COULD NOT CONFIRM THE FULL HISTORY", out)
        self.assertNotIn("\U0001F7E2", out)

    def test_history_restarts_on_next_provider(self):
        # HIGH 1: mainnet serves a full first page then fails; the walk restarts on Helius (no mixed pages, no double count)
        calls = {"n": 0}

        def mainnet_sigs(params):
            calls["n"] += 1
            if calls["n"] == 1:
                return [{"signature": "m%d" % i, "blockTime": NOW - 60} for i in range(1000)]
            raise C.net.RpcError("down", True)
        r = self.check(overrides={("mainnet-beta", "getSignaturesForAddress", WALLET): mainnet_sigs})
        self.assertEqual(r["history"]["provider"], "helius")
        self.assertEqual(r["history"]["count"], 2)
        self.assertEqual(r["history"]["status"], "complete")
        self.assertEqual(r["funder"], FUNDER)

    def test_non_list_reply_is_not_empty_history(self):
        r = self.check(overrides={("mainnet-beta", "getSignaturesForAddress", WALLET): lambda p: None,
                                  ("helius", "getSignaturesForAddress", WALLET): lambda p: {"error": 1}},
                       down=("pocket",))
        self.assertEqual(r["history"]["status"], "failed")
        self.assertIn("COULD NOT CHECK", R.render(r))

    def test_null_transaction_falls_back(self):
        r = self.check(null_tx={("mainnet-beta", "w1")})
        self.assertEqual(r["funder"], FUNDER)

    def test_unreadable_earliest_tx_names_no_later_funder(self):
        r = self.check(null_tx={("*", "w1")})
        self.assertIsNone(r["funder"])
        self.assertEqual(r["funder_status"], "incomplete")
        out = R.render(r)
        self.assertNotIn(C.__name__, out)
        self.assertNotIn("7cRk", out)
        self.assertIn("isn't shown", out)
        self.assertNotIn("NO THROWAWAY SIGNS FOUND", out)

    def test_execution_order_and_failed_tx(self):
        failed = tx([(OTHERS[1], WALLET, 5)], NOW - 7200)
        failed["meta"]["err"] = {"InstructionError": [0, "x"]}
        ordered = {"blockTime": NOW - 3600, "meta": {"err": None, "innerInstructions": [{"index": 0, "instructions": [
            {"program": "system", "parsed": {"type": "transfer", "info": {"source": FUNDER, "destination": WALLET, "lamports": 7}}}]}]},
            "transaction": {"message": {"accountKeys": [], "instructions": [
                {"program": "spl-memo", "parsed": "hi"},
                {"program": "system", "parsed": {"type": "transfer", "info": {"source": OTHERS[2], "destination": WALLET, "lamports": 9}}}]}}}
        sigs = [{"signature": "w2", "blockTime": NOW - 600}, {"signature": "ok", "blockTime": NOW - 3600},
                {"signature": "bad", "blockTime": NOW - 7200, "err": {"x": 1}}]
        tr = make_transport(overrides={("mainnet-beta", "getSignaturesForAddress", WALLET): lambda p: sigs,
                                       ("mainnet-beta", "getTransaction", "ok"): lambda p: ordered,
                                       ("mainnet-beta", "getTransaction", "bad"): lambda p: failed})
        r = C.check(WALLET, tr, now=NOW)
        self.assertEqual(r["funder"], FUNDER)
        self.assertTrue(r["funder_exact"])

    def test_fee_payer_fallback_is_labelled_possible(self):
        fee = {"blockTime": NOW - 3600, "meta": {"err": None, "preBalances": [9, 0], "postBalances": [5, 3]},
               "transaction": {"message": {"accountKeys": [FUNDER, WALLET], "instructions": []}}}
        tr = make_transport(overrides={("mainnet-beta", "getTransaction", "w1"): lambda p: fee})
        r = C.check(WALLET, tr, now=NOW)
        self.assertFalse(r["funder_exact"])
        self.assertIn("possible funder", R.render(r))

    def test_dust_not_counted_as_factory(self):
        def dusty(params):
            return tx([(FUNDER, o, 1000) for o in OTHERS], NOW - 60)
        ov = {("mainnet-beta", "getTransaction", "f%d" % i): dusty for i in range(3)}
        r = self.check(overrides=ov)
        self.assertEqual(r["factory"]["wallets_funded"], 0)

    def test_classify(self):
        self.assertEqual(C.classify_input(SEED)[0], "secret")
        self.assertEqual(C.classify_input("https://solscan.io/account/" + WALLET)[1], WALLET)
        self.assertEqual(C.classify_input(WALLET)[0], "wallet")
        self.assertEqual(C.classify_input(WALLET + " " + WALLET)[0], "wallet")
        self.assertEqual(C.classify_input(WALLET + " " + FUNDER)[0], "multiple")
        self.assertEqual(C.classify_input("hello")[0], "invalid")
        self.assertEqual(C.classify_input("")[0], "empty")
        self.assertEqual(C.classify_input("x" * 30000)[0], "too_long")

    def test_render_limits_keep_nfa(self):
        self.assertTrue(R._fit("a\n" * 5000).endswith(R.NFA))
        self.assertLess(len(R.render(self.check())), 4000)

    def test_plural_and_timezone(self):
        self.assertEqual(R.age_words(1 / 24), "1 hour old")
        self.assertEqual(R.age_words(2), "2 days old")
        self.assertTrue(R.when(NOW).endswith(" PT"))


class Router(Base):
    def test_secret_refused_and_deleted_group(self):
        B = FakeB()
        W.TRANSPORT = make_transport(fail=True)
        W.run(B, group("/walletage " + SEED), SEED, False)
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts))
        self.assertIn("STOP", B.sent[-1]["text"])
        self.assertNotIn("aban" + "don", " ".join(s["text"] for s in B.sent) + repr(B.logs))

    def test_redact_for_log_any_separator(self):
        for sep in (" ", ",", "\n", ":", "-"):
            self.assertEqual(W.redact_for_log("/walletage" + sep + SEED), "/walletage [redacted potential secret]")
            self.assertEqual(G.redact_for_log("/whofunded" + sep + SEED), "/whofunded [redacted potential secret]")
        self.assertEqual(W.redact_for_log("/walletage " + WALLET), "/walletage " + WALLET)
        self.assertIsNone(W.redact_for_log("hello"))
        self.assertIsNone(W.redact_for_log("/walletagex " + SEED))

    def test_group_command_result(self):
        B = FakeB()
        W.TRANSPORT = make_transport()
        self.assertTrue(G.handles("walletage"))
        self.assertTrue(G.moderation_exempt(B, group("/walletage " + WALLET)))
        G.on_command(B, {}, group("/walletage " + WALLET), "walletage", WALLET)
        self.assertEqual(B.sent[-1]["thread"], 7)
        self.assertIn("Wallet HyK6", B.sent[-1]["text"])

    def test_invalid_input_replies_once(self):
        B = FakeB()
        G.on_command(B, {}, group("/walletage hello"), "walletage", "hello")
        G.on_command(B, {}, group("/walletage hello"), "walletage", "hello")
        self.assertEqual(len(B.sent), 1)
        self.assertIn("doesn't look like", B.sent[0]["text"])

    def test_busy_limit(self):
        B = FakeB()
        W.JOBS = GB.Jobs(1, 0)
        W.JOBS._open = 1
        W.TRANSPORT = make_transport()
        W.run(B, group("/walletage " + WALLET), WALLET, False)
        self.assertIn("busy", B.sent[-1]["text"])

    def test_off_mode(self):
        W.cfg = lambda: {"mode": "off"}
        self.assertFalse(G.handles("walletage"))
        self.assertFalse(G.moderation_exempt(FakeB(), group("/walletage " + WALLET)))
        self.assertEqual(G.menu_rows(), [])
        self.assertFalse(G.handle_private(FakeB(), dm("/start walletage")))

    def test_admins_mode(self):
        W.cfg = lambda: {"mode": "admins", "user_cooldown_seconds": 0}
        W.TRANSPORT = make_transport()
        self.assertEqual(G.menu_rows(), [])
        B = FakeB()
        self.assertFalse(G.on_command(B, {}, group("/walletage " + WALLET), "walletage", WALLET))
        self.assertFalse(G.handle_private(B, dm("/start walletage")))
        B.PRIV = True
        self.assertTrue(G.handle_private(B, dm("/start walletage")))
        self.assertTrue(G.on_command(B, {}, group("/walletage " + WALLET), "walletage", WALLET))

    def test_guided_dm_flow(self):
        B = FakeB()
        W.TRANSPORT = make_transport()
        self.assertTrue(G.handle_private(B, dm("/start walletage")))
        self.assertIn("Send me the PUBLIC Solana wallet", B.sent[-1]["text"])
        self.assertIn("/cancel", B.sent[-1]["text"])
        self.assertTrue(G.handle_private(B, dm(WALLET)))
        self.assertIn("Wallet HyK6", B.sent[-1]["text"])
        self.assertFalse(G.handle_private(B, dm("hello")))

    def test_cancel_and_plain_start(self):
        B = FakeB()
        G.handle_private(B, dm("/start walletage"))
        self.assertTrue(G.handle_private(B, dm("/cancel")))
        self.assertIn("Cancelled", B.sent[-1]["text"])
        self.assertFalse(G.handle_private(B, dm(WALLET)))
        G.handle_private(B, dm("/start walletage"))
        self.assertFalse(G.handle_private(B, dm("/start")))
        self.assertIsNone(dm_waiting.current(11))

    def test_guided_secret_in_dm(self):
        B = FakeB()
        G.handle_private(B, dm("/start walletage"))
        self.assertTrue(G.handle_private(B, dm(SEED)))
        self.assertIn("STOP", B.sent[-1]["text"])
        self.assertTrue(any(a[0] == "deleteMessage" and a[2]["chat_id"] == 11 for a in B.acts))

    def test_secret_deleted_even_if_tool_turned_off_while_waiting(self):
        B = FakeB()
        G.handle_private(B, dm("/start walletage"))
        W.cfg = lambda: {"mode": "off"}
        self.assertTrue(G.handle_private(B, dm(SEED)))
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts))

    def test_captioned_photo_passes_through(self):
        B = FakeB()
        G.handle_private(B, dm("/start walletage"))
        self.assertFalse(G.handle_private(B, dm("is this a scam?", photo=True)))
        self.assertEqual(dm_waiting.current(11), "walletage")
        self.assertTrue(G.handle_private(B, dm(SEED, photo=True)))
        self.assertTrue(any(a[0] == "deleteMessage" for a in B.acts))

    def test_group_chat_not_handled_as_dm(self):
        m = dm("/start walletage")
        m["chat"]["type"] = "supergroup"
        self.assertFalse(G.handle_private(FakeB(), m))

    def test_dm_command_without_input_prompts(self):
        B = FakeB()
        self.assertTrue(G.handle_private(B, dm("/walletage")))
        self.assertIn("Send me the PUBLIC", B.sent[-1]["text"])

    def test_wait_expires(self):
        B = FakeB()
        G.handle_private(B, dm("/start walletage"))
        dm_waiting.CLOCK = lambda: time.monotonic() + 10_000
        self.assertFalse(G.handle_private(B, dm(WALLET)))

    def test_unrelated_dm_not_captured(self):
        self.assertFalse(G.handle_private(FakeB(), dm("/watch abc")))
        self.assertFalse(G.handle_private(FakeB(), dm("/start")))
        self.assertFalse(G.handle_private(FakeB(), dm("gm")))

    def test_menu(self):
        self.assertEqual(G.menu_rows(), [[W.MENU_BUTTON]])
        self.assertTrue(G.owns_callback("walletage:open"))
        self.assertFalse(G.owns_callback("walletage:openx"))
        self.assertFalse(G.owns_callback("bagwatch:open"))
        B = FakeB()
        G.on_menu_callback(B, {"id": "q", "data": "walletage:open", "from": {"id": 3}})
        self.assertEqual(B.acts[0][2]["url"], "https://t.me/CostcopussycatCCAT_bot?start=walletage")

    def test_menu_fallback_uses_button_chat(self):
        class NoUrl(FakeB):
            def act(self, method, why, **kw):
                self.acts.append((method, why, kw))
                return {"ok": "url" not in kw}
        B = NoUrl()
        G.on_menu_callback(B, {"id": "q", "data": "walletage:open",
                               "message": {"message_id": 1, "message_thread_id": 4, "chat": {"id": -555}}})
        self.assertEqual(B.sent[-1]["markup"]["inline_keyboard"][0][0]["url"], G.deep_link("walletage"))
        self.assertEqual(B.sent[-1]["chat_id"], -555)

    def test_other_bot_mention_ignored(self):
        self.assertFalse(G.handle_private(FakeB(), dm("/walletage@OtherBot " + WALLET)))


class SharedWaiting(Base):
    """HIGH 2: Bag Watch and guided tools share one per-user waiting state; the newest prompt wins."""

    def setUp(self):
        super().setUp()
        self.taken = []
        self.flag = {"on": False}
        self._bw = {k: getattr(BW, k) for k in ("mode", "user_state", "_allowed_mode", "_is_admin", "_take_address",
                                                "clear_awaiting", "_delete")}
        BW.mode = lambda: "public"
        BW.user_state = lambda uid: {"awaiting_until": BW.CLOCK() + 1000 if self.flag["on"] else 0}
        BW.clear_awaiting = lambda uid: self.flag.update(on=False)
        self.deleted = []
        BW._delete = lambda B, msg, why: self.deleted.append(why)
        BW._allowed_mode = lambda B, frm: True
        BW._is_admin = lambda B, frm: False
        BW._take_address = lambda *a, **k: self.taken.append(a)

    def tearDown(self):
        for k, v in self._bw.items():
            setattr(BW, k, v)

    def test_guided_prompt_after_bagwatch_prompt_wins(self):
        B = FakeB()
        W.TRANSPORT = make_transport()
        dm_waiting.set_waiting(11, "bagwatch", 1800)       # Bag Watch asked first
        self.flag["on"] = True
        self.assertTrue(G.handle_private(B, dm("/start walletage")))   # then the guided tool asked
        self.assertTrue(G.handle_private(B, dm(WALLET)))
        self.assertIn("Wallet HyK6", B.sent[-1]["text"])
        self.assertFalse(BW.handle_private(B, dm(WALLET)))            # Bag Watch no longer captures it
        self.assertEqual(self.taken, [])

    def test_bagwatch_prompt_after_guided_prompt_wins(self):
        B = FakeB()
        G.handle_private(B, dm("/start walletage"))
        dm_waiting.set_waiting(11, "bagwatch", 1800)       # what BW.set_awaiting does
        self.flag["on"] = True
        self.assertFalse(G.handle_private(B, dm(WALLET)))            # guided tool does not capture
        self.assertTrue(BW.handle_private(B, dm(WALLET)))
        self.assertEqual(len(self.taken), 1)

    def test_bagwatch_prompt_survives_restart(self):
        # N2: after a restart dm_waiting is empty but the DB prompt is still valid -> address taken, secret deleted
        B = FakeB()
        self.flag["on"] = True
        self.assertTrue(BW.handle_private(B, dm(WALLET)))
        self.assertEqual(len(self.taken), 1)
        self.assertTrue(BW.handle_private(B, dm(SEED)))
        self.assertTrue(self.deleted)

    def test_no_db_flag_no_capture(self):
        self.assertFalse(BW.handle_private(FakeB(), dm(WALLET)))

    def test_waiting_cap_and_sweep(self):
        old = dm_waiting.MAX_ENTRIES
        dm_waiting.MAX_ENTRIES = 50
        try:
            for i in range(200):
                dm_waiting.set_waiting(1000 + i, "walletage", 600)
            self.assertLessEqual(dm_waiting.size(), 50)
        finally:
            dm_waiting.MAX_ENTRIES = old


class ModerationExempt(Base):
    """N1: only a plain command + exactly one address / validated explorer link, from an allowed member, is exempt."""

    def ok(self, text, **kw):
        m = group(text)
        m.update(kw)
        return G.moderation_exempt(FakeB(), m)

    def test_accepts_single_address_and_explorer_links(self):
        for good in (WALLET, "https://solscan.io/account/" + WALLET, "https://www.solscan.io/token/" + WALLET,
                     "https://explorer.solana.com/address/" + WALLET + "?cluster=mainnet-beta",
                     "https://dexscreener.com/solana/" + WALLET, "https://gmgn.ai/sol/token/" + WALLET,
                     # DH-L3 / P8-L6: approved P5-H1 allows one official Solana explorer link of any kind
                     "https://solscan.io/account/" + WALLET + "?ref=x", "https://solscan.io/tx/" + WALLET,
                     "https://solscan.io/account/" + WALLET + "/extra"):
            self.assertTrue(self.ok("/walletage " + good), good)
        self.assertTrue(self.ok("/whofunded@CostcopussycatCCAT_bot " + WALLET))

    def test_everything_else_moderated(self):
        bad = ["/walletage " + WALLET + " https://scam.example/claim", "/walletage https://scam.example/claim",
               "/walletage join t.me/+abcdef", "/walletage send 1 SOL to claim your airdrop", "/walletage " + WALLET + " " + FUNDER,
               "/walletage http://solscan.io/account/" + WALLET, "/walletage https://solscan.io.evil.com/account/" + WALLET,
               "/walletage https://user@solscan.io/account/" + WALLET, "/walletage https://solscan.io:444/account/" + WALLET,
               "/walletage", "/walletage@OtherBot " + WALLET,
               "/walletagex " + WALLET]
        for text in bad:
            self.assertFalse(self.ok(text), text)

    def test_hidden_links_captions_edits_buttons_moderated(self):
        self.assertFalse(self.ok("/walletage " + WALLET, entities=[{"type": "text_link", "offset": 0, "length": 5, "url": "https://x"}]))
        self.assertFalse(self.ok("/walletage " + WALLET, edit_date=123))
        self.assertFalse(self.ok("/walletage " + WALLET, reply_markup={"inline_keyboard": [[{"text": "x", "url": "https://x"}]]}))
        cap = {"message_id": 9, "from": {"id": 3}, "chat": {"id": -100}, "caption": "/walletage " + WALLET, "photo": [{}]}
        self.assertFalse(G.moderation_exempt(FakeB(), cap))

    def test_admins_mode_non_admin_moderated_and_unknown_mode_off(self):
        W.cfg = lambda: {"mode": "admins"}
        self.assertFalse(self.ok("/walletage " + WALLET))
        B = FakeB()
        B.PRIV = True
        self.assertTrue(G.moderation_exempt(B, group("/walletage " + WALLET)))
        W.cfg = lambda: {"mode": "pubic"}   # typo = off
        self.assertFalse(self.ok("/walletage " + WALLET))
        self.assertFalse(G.handles("walletage"))
        self.assertFalse(W.run(FakeB(), group("/walletage " + WALLET), WALLET, False))

    def test_importlist_never_exempt(self):
        import import_list_tg as IL
        G.TOOL_MODULES = ("wallet_age_tg", "import_list_tg")
        G._mods["import_list_tg"] = IL
        old = IL.cfg
        IL.cfg = lambda: {"mode": "public"}
        try:
            self.assertFalse(self.ok("/importlist " + WALLET))
            self.assertFalse(self.ok("/cielo " + WALLET))
        finally:
            IL.cfg = old


class Review2(Base):
    def test_pocket_capped_is_partial_not_green(self):
        r = self.check(busy=True, down=("mainnet-beta", "helius"))
        self.assertEqual(r["history"]["status"], "partial")
        self.assertNotIn("\U0001F7E2", R.render(r))

    def test_factory_skips_failed_transactions(self):
        def failed(params):
            t_ = tx([(FUNDER, o, 1_000_000_000) for o in OTHERS], NOW - 60)
            t_["meta"]["err"] = {"x": 1}
            return t_
        ov = {("mainnet-beta", "getTransaction", "f%d" % i): failed for i in range(3)}
        r = self.check(overrides=ov)
        self.assertEqual(r["factory"]["wallets_funded"], 0)

    def test_malformed_replies_move_on(self):
        r = self.check(overrides={("mainnet-beta", "getAccountInfo", WALLET): lambda p: {},
                                  ("mainnet-beta", "getTransaction", "w1"): lambda p: {}})
        self.assertEqual(r["kind"], "wallet")
        self.assertEqual(r["funder"], FUNDER)   # helius supplied the real transaction
        r2 = self.check(overrides={("mainnet-beta", "getSignaturesForAddress", WALLET): lambda p: [{"blockTime": 1}] * 1000})
        self.assertEqual(r2["history"]["provider"], "helius")

    def test_cooldown_keeps_prompt(self):
        W.cfg = lambda: {"mode": "public", "user_cooldown_seconds": 999}
        W.TRANSPORT = make_transport()
        B = FakeB()
        G.handle_private(B, dm("/start walletage"))
        G.handle_private(B, dm(WALLET))
        G.handle_private(B, dm("/start walletage"))
        G.handle_private(B, dm(WALLET))
        self.assertIn("One check at a time", B.sent[-1]["text"])
        self.assertEqual(dm_waiting.current(11), "walletage")

    def test_thread_start_failure_frees_slot(self):
        J = GB.Jobs(1, 0)
        import threading
        orig = threading.Thread.start

        def boom(self_):
            raise RuntimeError("can't start new thread")
        threading.Thread.start = boom
        try:
            self.assertFalse(J.try_start(lambda: None, ()))
        finally:
            threading.Thread.start = orig
        self.assertEqual(J._open, 0)


class ReviewV3(Base):
    """Kepler #2 v3 review of the guided router (Dec 29 2026)."""

    def setUp(self):
        super().setUp()
        BW._db_ready.clear()
        if os.path.exists(BW.DB_PATH):
            os.remove(BW.DB_PATH)
        self.assertNotEqual(os.path.basename(os.path.dirname(BW.DB_PATH)), "telegram")

    def test_1_cancel_clears_bagwatch_prompt_after_restart(self):
        B = FakeB()
        BW.set_awaiting(11)
        with dm_waiting._lock:
            dm_waiting._state.clear()        # like a restart: only the DB remembers the prompt
        self.assertTrue(G.handle_private(B, dm("/cancel")))
        self.assertIn("Cancelled", B.sent[-1]["text"])
        self.assertFalse((BW.user_state(11) or {}).get("awaiting_until"))

    def test_1_cancel_without_prompt_not_answered(self):
        self.assertFalse(G.handle_private(FakeB(), dm("/cancel")))

    def test_4_other_command_ends_both_prompts(self):
        BW.set_awaiting(11)
        self.assertFalse(G.handle_private(FakeB(), dm("/help")))
        self.assertIsNone(dm_waiting.current(11))
        self.assertFalse((BW.user_state(11) or {}).get("awaiting_until"))
        BW.set_awaiting(12)
        self.assertFalse(G.handle_private(FakeB(), dm("/start", uid=12)))
        self.assertFalse((BW.user_state(12) or {}).get("awaiting_until"))

    def test_4_bagwatch_command_left_to_bagwatch(self):
        BW.set_awaiting(11)
        self.assertFalse(G.handle_private(FakeB(), dm("/bagwatch")))
        self.assertTrue((BW.user_state(11) or {}).get("awaiting_until"))

    def test_5_restore_needs_a_take_in_this_request(self):
        self.assertFalse(dm_waiting.restore(11, "walletage", 600))
        self.assertIsNone(dm_waiting.current(11))
        dm_waiting.set_waiting(11, "walletage", 600)
        self.assertTrue(dm_waiting.take(11, "walletage"))
        dm_waiting.end_take(11)
        self.assertFalse(dm_waiting.restore(11, "walletage", 600))
        self.assertIsNone(dm_waiting.current(11))

    def test_5_direct_command_cooldown_does_not_revive_old_prompt(self):
        B = FakeB()
        W.cfg = lambda: {"mode": "public", "user_cooldown_seconds": 600}
        W.TRANSPORT = make_transport()
        G.handle_private(B, dm("/walletage"))
        G.handle_private(B, dm(WALLET))                      # prompt consumed, check runs
        self.assertIsNone(dm_waiting.current(11))
        G.handle_private(B, dm("/walletage " + WALLET))      # direct command hits the cooldown
        self.assertIsNone(dm_waiting.current(11))            # the old prompt does not come back

    def test_5_cooldown_on_prompt_reply_keeps_prompt(self):
        B = FakeB()
        W.cfg = lambda: {"mode": "public", "user_cooldown_seconds": 600}
        W.TRANSPORT = make_transport()
        G.handle_private(B, dm("/walletage " + WALLET))
        G.handle_private(B, dm("/walletage"))
        self.assertTrue(G.handle_private(B, dm(WALLET)))     # reply to the prompt, but on cooldown
        self.assertEqual(dm_waiting.current(11), "walletage")

    def test_12_busy_keeps_prompt(self):
        B = FakeB()
        W.JOBS = GB.Jobs(1, 0)
        W.JOBS._open = 1
        G.handle_private(B, dm("/walletage"))
        self.assertTrue(G.handle_private(B, dm(WALLET)))
        self.assertIn("busy", B.sent[-1]["text"])
        self.assertEqual(dm_waiting.current(11), "walletage")

    def test_6_prompt_not_sent_if_bagwatch_clear_fails(self):
        B = FakeB()
        old = BW.clear_awaiting

        def boom(uid):
            raise RuntimeError("db locked")
        BW.clear_awaiting = boom
        try:
            self.assertTrue(G.handle_private(B, dm("/walletage")))
        finally:
            BW.clear_awaiting = old
        self.assertIsNone(dm_waiting.current(11))
        self.assertIn("went wrong", B.sent[-1]["text"])
        self.assertTrue(any(a == "guided_bagwatch_clear_failed" for a, _ in B.logs))

    def test_7_strict_canonical_inputs(self):
        ok = G.single_input_ok
        self.assertTrue(ok(" " + WALLET))
        self.assertTrue(ok(" https://solscan.io/account/" + WALLET))
        self.assertTrue(ok(" https://www.solscan.io/account/" + WALLET + "/"))
        self.assertTrue(ok(" https://solscan.io/account/" + WALLET + "?cluster=mainnet"))
        self.assertTrue(ok(" https://gmgn.ai/sol/token/" + WALLET))
        for bad in (WALLET,                                                   # no whitespace after the command
                    "\u00a0" + WALLET,                                        # non-breaking space
                    " " + WALLET.replace("H", "\uff28", 1),                   # full-width letter
                    " https://solscan.io//account/" + WALLET,                 # doubled slash
                    " https://solscan.io/account/" + WALLET + "//",
                    " https://solscan.io/account/" + WALLET + "?",            # empty query
                    " https://solscan.io/account/" + WALLET + "#",            # empty fragment
                    " https://solscan.io/account/" + WALLET + "?x=1",
                    " https://a@solscan.io/account/" + WALLET,
                    " https://solscan.io:443/account/" + WALLET,
                    " http://solscan.io/account/" + WALLET,
                    " HTTPS://SOLSCAN.IO/account/" + WALLET,
                    " https://solscan.io/account/" + WALLET + " x",
                    " https://evil.com/solscan.io/account/" + WALLET):
            self.assertFalse(ok(bad), repr(bad))
        self.assertFalse(G.moderation_exempt(FakeB(), group("/walletage\u00a0" + WALLET)))

    def test_8_queue_time_counts(self):
        B = FakeB()
        W.TRANSPORT = make_transport()
        W._work(B, group("/walletage " + WALLET), WALLET, False, time.monotonic() - C.DEADLINE_SECONDS)
        self.assertIn("too busy", B.sent[-1]["text"])
        seen = {}
        real = C.check
        C.check = lambda w, t=None, now=None, deadline=None: seen.update(d=deadline) or real(w, t, now=NOW)
        try:
            W._work(B, group("/walletage " + WALLET), WALLET, False, time.monotonic() - 10)
        finally:
            C.check = real
        self.assertLess(seen["d"], C.DEADLINE_SECONDS - 9)

    def test_8_hard_deadline_abandons_slow_request(self):
        import threading
        gate = threading.Event()
        real = C.net.rpc_request
        C.net.rpc_request = lambda *a, **k: gate.wait(5) and None
        C._tl.deadline = time.monotonic() + 0.3
        t0 = time.monotonic()
        try:
            with self.assertRaises(C.CheckError):
                C.call(("p", "https://x", True), "getHealth", [])
        finally:
            C.net.rpc_request = real
            C._tl.deadline = None
            gate.set()
        self.assertLess(time.monotonic() - t0, 2)

    def test_9_nested_empty_objects_move_on(self):
        good = make_transport()
        bad_tx = {"transaction": {}, "meta": {}}

        def t(prov, method, params):
            if prov == "mainnet-beta" and method == "getTransaction":
                return bad_tx
            if prov == "mainnet-beta" and method == "getAccountInfo":
                return {"value": {}}
            return good(prov, method, params)
        r = C.check(WALLET, t, now=NOW)
        self.assertEqual(r["kind"], "wallet")
        self.assertEqual(r.get("funder"), FUNDER)
        self.assertFalse(C._tx_ok({"transaction": {"message": {"instructions": [], "accountKeys": []}}, "meta": {}}))
        self.assertTrue(C._tx_ok({"transaction": {"message": {"instructions": [], "accountKeys": []}}, "meta": {"err": None}}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
