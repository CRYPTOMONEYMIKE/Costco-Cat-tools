#!/usr/bin/env python3
"""Wallet Health Check (/walletcheck) tests. Offline fixtures, dry-run, temp state, no network."""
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
import wallet_health_tg as W  # noqa: E402

_TEST_DIR = tempfile.mkdtemp(prefix="wallet_health_")
atexit.register(shutil.rmtree, _TEST_DIR, True)
atexit.register(shutil.rmtree, _BW, True)
for _name in ("RECENT_PATH", "MOD_PATH", "LOG_PATH", "STATE_PATH", "LOCK_PATH", "QUEUE_PATH", "LADDER_PATH"):
    if not hasattr(bot, _name):
        raise SystemExit("test setup: bot.%s is missing, refusing to run against live files" % _name)
    setattr(bot, _name, os.path.join(_TEST_DIR, os.path.basename(getattr(bot, _name))))
import features  # noqa: E402
features.POINTS_PATH = os.path.join(_TEST_DIR, "points.json")

W.SYNC = True
WALLET = "vines1vzrYbzLMRdu58ou5XTby4qAqVRLmqo36NKPTg"
OTHER = "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
DEAD = "FbvoNxSK7tcWhgk8B57DLYWEfLagZN2qBnaUDNi18ZAc"
THIN = "Fxgdfsy1Z5Mvh53o69s2Ev6TGxtAJ1RQ5RJ5moCpKmQZ"
NONCE = "SysvarRecentB1ockHashes11111111111111111111"  # any valid pubkey works as a fixture nonce account
SEED = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
SYSTEM = "11111111111111111111111111111111"

RPC_CALLS = []
DEX_CALLS = []
STATE = {}


def tok_acct(mint, amount="1000", delegate=None, delegated="0", owner=WALLET):
    info = {"mint": mint, "owner": owner, "tokenAmount": {"amount": amount, "uiAmountString": amount}, "state": "initialized"}
    if delegate:
        info["delegate"] = delegate
        info["delegatedAmount"] = {"amount": delegated, "uiAmountString": delegated}
    return {"pubkey": "A" + mint[:8], "account": {"owner": W.TOKEN_PROGRAM,
            "data": {"program": "spl-token", "parsed": {"type": "account", "info": info}}}}


def tx(keys, ixs=()):
    return {"blockTime": 1, "transaction": {"message": {"accountKeys": [{"pubkey": k} for k in keys],
                                                        "instructions": list(ixs)}}, "meta": {"innerInstructions": []}}


def nonce_ix(kind, nonce, authority=None, new=None):
    info = {"nonceAccount": nonce}
    if authority:
        info["nonceAuthority"] = authority
    if new:
        info["newAuthorized"] = new
    return {"program": "system", "programId": SYSTEM, "parsed": {"type": kind, "info": info}}


def nonce_acct(authority):
    return {"owner": SYSTEM, "data": {"program": "nonce", "parsed": {"type": "initialized", "info": {"authority": authority}}}}


def pair(mint, liq, mcap, sym="TKN"):
    return {"chainId": "solana", "baseToken": {"address": mint, "symbol": sym}, "quoteToken": {"address": USDC},
            "liquidity": {"usd": liq}, "marketCap": mcap}


def reset():
    RPC_CALLS.clear()
    DEX_CALLS.clear()
    STATE.clear()
    STATE["account"] = {"owner": SYSTEM, "lamports": 1000, "data": ["", "base64"]}
    STATE["spl"] = [tok_acct(USDC)]
    STATE["t22"] = []
    STATE["sigs"] = [{"signature": "sig1"}, {"signature": "sig2"}]
    STATE["txs"] = {"sig1": tx([WALLET, OTHER]), "sig2": tx([WALLET, USDC])}
    STATE["nonce_accounts"] = {}
    STATE["dex"] = [pair(USDC, 5_000_000, 60_000_000_000, "USDC")]
    STATE["fail"] = set()
    W.clear_cache()
    W.COOL.clear()


def fake_rpc(method, params):
    RPC_CALLS.append((method, params))
    if method in STATE["fail"]:
        raise OSError("down")
    if method == "getAccountInfo":
        return {"value": STATE["account"]}
    if method == "getTokenAccountsByOwner":
        prog = params[1]["programId"]
        return {"value": STATE["spl"] if prog == W.TOKEN_PROGRAM else STATE["t22"]}
    if method == "getSignaturesForAddress":
        return STATE["sigs"]
    if method == "getTransaction":
        v = STATE["txs"].get(params[0])
        if isinstance(v, Exception):
            raise v
        return v
    if method == "getMultipleAccounts":
        return {"value": [STATE["nonce_accounts"].get(a) for a in params[0]]}
    raise AssertionError(method)


def fake_dex(url):
    DEX_CALLS.append(url)
    if "dex" in STATE["fail"]:
        raise OSError("dex down")
    import json
    return json.dumps(STATE["dex"])


class Base(unittest.TestCase):
    def setUp(self):
        W.RPC_FN = fake_rpc
        W.DEX_FN = fake_dex
        reset()


class Unit(Base):
    def test_parse_input(self):
        self.assertEqual(W.parse_input(""), ("empty", ""))
        self.assertEqual(W.parse_input(WALLET), ("address", WALLET))
        self.assertEqual(W.parse_input("https://solscan.io/account/" + WALLET), ("address", WALLET))
        self.assertEqual(W.parse_input("https://explorer.solana.com/address/" + WALLET + "?cluster=mainnet"), ("address", WALLET))
        self.assertEqual(W.parse_input("hello")[0], "bad")
        self.assertEqual(W.parse_input("http://solscan.io/account/" + WALLET)[0], "bad")
        self.assertEqual(W.parse_input("1" * 32)[0], "address")  # system program is 32 zero bytes

    def test_clean_wallet_scores_100(self):
        t = W.answer(WALLET)
        self.assertIn("No warning signs found in these checks.", t)
        self.assertIn("Score: 100/100", t)
        self.assertIn("Token approvals: none found", t)
        self.assertIn(W.NONCE_POST, t)

    def test_delegate_lowers_score(self):
        STATE["spl"] = [tok_acct(USDC, delegate=OTHER, delegated="500")]
        t = W.answer(WALLET)
        self.assertIn("1 token account with a delegate", t)
        self.assertIn("Score: 80/100", t)
        self.assertIn("delegate " + W._short(OTHER), t)

    def test_nonce_external_authority(self):
        STATE["sigs"] = [{"signature": "n1"}]
        STATE["txs"] = {"n1": tx([WALLET, NONCE], [nonce_ix("advanceNonce", NONCE, OTHER)])}
        STATE["nonce_accounts"] = {NONCE: nonce_acct(OTHER)}
        t = W.answer(WALLET)
        self.assertIn("a nonce account is controlled by someone else", t)
        self.assertIn("(SOMEONE ELSE)", t)
        self.assertIn("Score: 65/100", t)
        self.assertIn("Warning", t)

    def test_nonce_activity_own_authority_is_smaller_warning(self):
        STATE["sigs"] = [{"signature": "n1"}]
        STATE["txs"] = {"n1": tx([WALLET, NONCE], [nonce_ix("advanceNonce", NONCE, WALLET)])}
        STATE["nonce_accounts"] = {NONCE: nonce_acct(WALLET)}
        t = W.answer(WALLET)
        self.assertIn("recent durable-nonce transactions", t)
        self.assertIn("Score: 85/100", t)
        self.assertIn("(this wallet)", t)

    def test_wallet_is_nonce_account_controlled_by_other(self):
        STATE["account"] = nonce_acct(OTHER)
        t = W.answer(WALLET)
        self.assertIn("itself a nonce account", t)
        self.assertIn("Score: 65/100", t)

    def test_takeover(self):
        STATE["account"] = {"owner": OTHER, "lamports": 5, "data": ["", "base64"]}
        t = W.answer(WALLET)
        self.assertIn("wallet takeover", t)
        self.assertIn("Score: 50/100", t)

    def test_dead_and_thin_tokens(self):
        STATE["spl"] = [tok_acct(USDC), tok_acct(DEAD), tok_acct(THIN)]
        STATE["dex"] = [pair(USDC, 5_000_000, 1e9, "USDC"), pair(THIN, 8200, 11395, "SI")]
        t = W.answer(WALLET)
        self.assertIn("1 dead, 1 thin or tiny, out of 3 held", t)
        self.assertIn("no DexScreener market found", t)
        self.assertIn("Score: 89/100", t)

    def test_zero_balance_not_counted_as_held(self):
        STATE["spl"] = [tok_acct(DEAD, amount="0")]
        t = W.answer(WALLET)
        self.assertIn("no tokens held", t)
        self.assertEqual(DEX_CALLS, [])

    def test_known_bad_interaction(self):
        bad = "42RLPACwZPx3vYYmxSueqsogfynBDqXK298EDsNoyoHi"
        STATE["txs"]["sig1"] = tx([WALLET, bad])
        t = W.answer(WALLET)
        self.assertIn("Known bad addresses: 1 match", t)
        self.assertIn("OFAC sanctioned", t)
        self.assertIn("Score: 50/100", t)

    def test_known_bad_delegate(self):
        bad = next(a for a, v in W.KNOWN_BAD.items() if "DEXX" in v)
        STATE["spl"] = [tok_acct(USDC, delegate=bad)]
        t = W.answer(WALLET)
        self.assertIn("a token delegate", t)
        self.assertIn("DEXX", t)

    def test_known_bad_list_loaded(self):
        self.assertTrue(W.KNOWN_BAD_LIST_OK)
        self.assertGreater(len(W.KNOWN_BAD), 8000)

    def test_rpc_down_is_unavailable_not_clean(self):
        STATE["fail"] = {"getAccountInfo", "getTokenAccountsByOwner", "getSignaturesForAddress"}
        t = W.answer(WALLET)
        self.assertIn("unknown", t)
        self.assertIn("Score: unknown", t)
        self.assertNotIn("100/100", t)

    def test_history_down_partial_score(self):
        STATE["fail"] = {"getSignaturesForAddress"}
        t = W.answer(WALLET)
        self.assertIn("recent transactions source unavailable", t)
        self.assertIn("partial", t)
        self.assertIn("some checks could not run", t)

    def test_one_tx_missing_partial(self):
        STATE["txs"]["sig2"] = None
        t = W.answer(WALLET)
        self.assertIn("1 of 2 recent transactions", t)
        self.assertIn("partial", t)

    def test_dex_down_unavailable(self):
        STATE["fail"] = {"dex"}
        t = W.answer(WALLET)
        self.assertIn("Rug or dead tokens: source unavailable", t)
        self.assertIn("partial", t)

    def test_results_cached(self):
        W.answer(WALLET)
        n = len(RPC_CALLS)
        W.answer(WALLET)
        self.assertEqual(len(RPC_CALLS), n)

    def test_secrets_refused_before_network(self):
        for s in (SEED, "1" * 0 + "5" * 88, "[3, 14, 15, 9, 26, 5, 35, 89, 79, 32, 38, 46, 26, 43, 38, 32, 79, 50, 28, 84, 19, 6, 24, 37, 3, 14, 15, 9, 26, 5, 35, 89, 79, 32, 38, 46, 26, 43, 38, 32, 79, 50, 28, 84, 19, 6, 24, 37, 3, 14, 15, 9, 26, 5, 35, 89, 79, 32, 38, 46, 26, 43, 38, 32]"):
            self.assertTrue(W._pasted_secret(s), s[:20])
            self.assertEqual(W.answer(s), W.SECRET_TEXT)
        self.assertEqual(RPC_CALLS, [])
        self.assertFalse(W._pasted_secret(WALLET))

    def test_redact_for_log(self):
        self.assertEqual(W.redact_for_log("/walletcheck " + SEED), "/walletcheck [redacted potential secret]")
        self.assertEqual(W.redact_for_log("/walletcheck " + WALLET), "/walletcheck " + WALLET)
        self.assertIsNone(W.redact_for_log("/coolingoff x"))

    def test_usage_and_bad(self):
        self.assertIn("Send /walletcheck", W.answer(""))
        self.assertIn("doesn't look like a public Solana wallet", W.answer("what?"))
        self.assertEqual(RPC_CALLS, [])

    def test_only_read_methods(self):
        with self.assertRaises(ValueError):
            W.rpc("sendTransaction", [])
        self.assertTrue(W._ok_url(W.RPC_URL, W.RPC_HOST))
        for bad in ("http://api.mainnet-beta.solana.com", "https://evil.example/", "https://api.mainnet-beta.solana.com:444"):
            self.assertFalse(W._ok_url(bad, W.RPC_HOST), bad)

    def test_mode_public(self):
        # public since Dec 30 2026: Kepler #2 approved Wallet Health Check
        self.assertEqual(W.mode(), "public")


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
            mock.patch.object(bot, "log", side_effect=lambda a_, **k: acts.append((a_, k.get("why")))), \
            mock.patch.object(bot, "send", side_effect=lambda t_, why, **k: sent.append((why, t_)) or {"ok": True}), \
            mock.patch.object(bot, "act", side_effect=lambda meth, why, **k: acts.append((meth, why)) or {"ok": True}), \
            mock.patch.object(bot, "api", side_effect=lambda meth, *a, **k: acts.append((meth, "api")) or {"ok": True, "result": {}}):
        bot.process({}, {"update_id": uid, "message": m})
    return acts, sent


class Integration(Base):
    def test_admin_command_answers(self):
        acts, sent = send_msg("/walletcheck " + WALLET, privileged=True)
        self.assertTrue(any("Wallet Health Check" in t for _, t in sent), sent)

    def test_non_admin_can_open_in_public_mode(self):
        acts, sent = send_msg("/walletcheck", private=True)
        self.assertTrue(any("Wallet Health Check" in t for _, t in sent), sent)
        acts, sent = send_msg("/walletcheck " + WALLET, private=True)
        self.assertTrue(any("Wallet Health" in t and "/100" in t for _, t in sent), sent)

    def test_non_admin_group_address_gets_dm_button_only(self):
        acts, sent = send_msg("/walletcheck " + WALLET)
        self.assertTrue(any("private chat" in t for _, t in sent), sent)
        self.assertFalse(any("/100" in t for _, t in sent), sent)

    def test_pasted_secret_deleted_not_echoed(self):
        for priv in (True, False):
            acts, sent = send_msg("/walletcheck " + SEED, privileged=priv)
            # KEP-591: in the group, Group Scam Guard deletes a seed/key paste first (admins too) and warns
            # the poster by private DM (gsg_seed_notice_dm); no STOP reply is posted in the group.
            self.assertTrue(any(a[0] == "deleteMessage" and "gsg_seed" in str(a[1]) for a in acts), (priv, acts))
            self.assertTrue(any(a[0] == "sendMessage" and "gsg_seed_notice" in str(a[1]) for a in acts), (priv, acts))
            self.assertFalse(any("abandon" in repr(a) for a in acts), (priv, acts))
            self.assertFalse(any("abandon" in t for _, t in sent), sent)
            self.assertTrue(any(a[0] in ("deleteMessage", "WOULD_deleteMessage") for a in acts), acts)
        self.assertEqual(RPC_CALLS, [])

    def test_dm_admin(self):
        acts, sent = send_msg("/walletcheck " + WALLET, private=True, privileged=True)
        self.assertTrue(any("Wallet Health Check" in t for _, t in sent), sent)

    def test_menu_button_shown_to_everyone_when_public(self):
        import free_tools_menu as M
        self.assertEqual(W.mode(), "public")
        for v in ({"private": False, "admin": True}, {"private": True, "admin": False},
                  {"private": False, "admin": False}, {"private": True, "admin": True}):
            texts = [b.get("text") for _c, _l, btns in M.grouped(v) for b in btns
                     if b.get("callback_data") == "walletcheck:open"]
            self.assertEqual(texts, ["\U0001FA7A Wallet Health Check"], (v, texts))



def _mint(i):
    alpha = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    return "Mint" + alpha[i // 58] + alpha[i % 58] + "1" * 36


class TestKepler2Dec30Notes(Base):
    """Kepler #2 review Dec 30 2026: W1-W10."""

    def test_w1_failed_dex_batch_is_unknown_not_dead(self):
        mints = [_mint(i) for i in range(31)]
        STATE["spl"] = [tok_acct(m) for m in mints]
        good = [pair(m, 100000, 1000000) for m in mints[:30]]

        def dex(url):
            DEX_CALLS.append(url)
            if mints[30] in url:
                raise OSError("batch down")
            import json
            return json.dumps(good)
        W.DEX_FN = dex
        try:
            r = W.analyse(WALLET)
        finally:
            W.DEX_FN = fake_dex
        rows = {x["mint"]: x["status"] for x in r["markets"]["rows"]}
        self.assertEqual(rows[mints[30]], "unknown")
        self.assertNotIn("dead", rows.values())
        sc, ded, missing = W.score(r)
        self.assertEqual(sc, 100)
        t = W.render(r)
        self.assertIn("partial", t)
        self.assertNotIn("dead, no DexScreener market found", t)

    def test_w2_pair_without_liquidity_is_unknown(self):
        STATE["spl"] = [tok_acct(DEAD)]
        p = pair(DEAD, 1, 1)
        del p["liquidity"]
        STATE["dex"] = [p]
        r = W.analyse(WALLET)
        self.assertEqual(r["markets"]["rows"][0]["status"], "unknown")
        self.assertEqual(W.score(r)[0], 100)
        STATE["dex"] = [pair(DEAD, 0, 1)]
        W.clear_cache()
        r = W.analyse(WALLET)
        self.assertEqual(r["markets"]["rows"][0]["status"], "dead")

    def test_w3_unparsed_token_account_marks_partial(self):
        STATE["spl"] = [tok_acct(USDC), {"pubkey": "bad", "account": {"owner": W.TOKEN_PROGRAM, "data": ["xx", "base64"]}}]
        r = W.analyse(WALLET)
        sc, ded, missing = W.score(r)
        self.assertTrue(any("could not be read" in m for m in missing), missing)
        self.assertIn("partial", W.render(r))

    def test_w5_token_mint_not_called_takeover(self):
        STATE["account"] = {"owner": W.TOKEN_PROGRAM, "lamports": 5, "executable": False,
                            "data": {"program": "spl-token", "parsed": {"type": "mint", "info": {}}}}
        t = W.answer(WALLET)
        self.assertIn("token mint", t)
        self.assertNotIn("Never send funds", t)

    def test_w7_retry_success_with_null_result(self):
        import urllib.error
        calls = []

        def fake_http(url, host, payload=None):
            calls.append(1)
            if len(calls) == 1:
                raise urllib.error.HTTPError(url, 429, "slow down", {}, None)
            return '{"jsonrpc":"2.0","id":1,"result":null}'
        W.RPC_FN = None
        old_sleep = W.time.sleep
        W.time.sleep = lambda s: None
        try:
            with mock.patch.object(W, "_http", side_effect=fake_http):
                W._deadline.at = time.monotonic() + 30
                res = W.rpc("getTransaction", ["sigX"], ttl=1)
        finally:
            W.time.sleep = old_sleep
            W.RPC_FN = fake_rpc
            W._deadline.at = None
        self.assertIsNone(res)
        self.assertEqual(len(calls), 2)

    def test_w9_moderation_exemption_for_single_address(self):
        self.assertTrue(W.mod_input_ok(" " + WALLET))
        self.assertFalse(W.mod_input_ok(" hello world"))
        import guided_tools
        msg = {"text": "/walletcheck " + WALLET, "chat": {"id": -1, "type": "supergroup"}, "from": {"id": 5}}
        self.assertTrue(guided_tools.moderation_exempt(bot, msg) or W.mode() != "public")

    def test_w6_cache_bounded_and_locks_not_shared_wrongly(self):
        W.clear_cache()
        for i in range(600):
            with W._lock:
                W._store("k%d" % i, ["x" * 100], 300)
        self.assertLessEqual(len(W._cache), W.CACHE_MAX_ENTRIES)
        a = W._key_lock("same")
        with W._key_locks_guard:
            for i in range(1100):
                W._key_locks["other%d" % i] = W._KeyLock()
        b = W._key_lock("same")
        self.assertIs(a, b)
        a.lock.acquire()
        W._key_unlock("same", a)
        with W._key_locks_guard:
            b.users -= 1
        W.clear_cache()



class TestN3DeepLink(Base):
    def test_n3_group_button_uses_configured_deep_link(self):
        import guided_tools
        old = guided_tools.BOT_USERNAME
        try:
            guided_tools.BOT_USERNAME = "OtherCatBot"
            self.assertEqual(W._dm_link(), "https://t.me/OtherCatBot?start=walletcheck")
        finally:
            guided_tools.BOT_USERNAME = old
        self.assertEqual(W._dm_link(), guided_tools.deep_link("walletcheck"))
        src = open(os.path.join(HERE, "wallet_health_tg.py"), encoding="utf-8").read()
        self.assertNotIn('"url": "https://t.me/', src)

if __name__ == "__main__":
    unittest.main(verbosity=2)
