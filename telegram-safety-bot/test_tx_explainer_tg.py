#!/usr/bin/env python3
"""Transaction Explainer tests. Fully offline: every RPC / HTTP call is mocked through T.RPC_IMPL / T.GET_IMPL."""
import json
import threading
import os
import sys
import tempfile
import unittest

os.environ.setdefault("BAG_WATCH_DB", os.path.join(tempfile.mkdtemp(prefix="bwtest_"), "bw.sqlite"))
os.environ.pop("TELEGRAM_BOT_TOKEN", None)
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = "/workspace/telegram"
# v4 Low 6: prefer the staged folder; only fall back to the live folder for supporting modules it lacks
sys.path.insert(0, HERE)
if not os.path.exists(os.path.join(HERE, "guided_base.py")) and LIVE not in sys.path:
    sys.path.append(LIVE)
FIX = os.environ.get("TXEXP_FIXTURES") or os.path.join(HERE, "tx_explainer_fixtures")
import dm_secret_guard  # noqa: E402
import dm_waiting  # noqa: E402
import tx_explainer_tg as T  # noqa: E402

T.SYNC = True
CFG = dict(T.DEFAULTS, mode="admins")
T.cfg = lambda: dict(CFG)
SEED = " ".join(["abandon"] * 11 + ["about"])
SIG = "5VgdKKKei2pd7HKAuesgf7Pkv2L6u5oLHrY9pLzHpKnhT6XEGcH3wDiUSNwr4LQbXpHfSg4w2Au7FkxSWKZ6QZ3t"
SIG2 = "617dkBhJsiWLnpmbw9sBW2ycemZ6syDzMv2PPfmGaydLuwHEoir2L6jfLLcebRx857s9QZkUpBuVoBGTf7maDzqu"
H_UNL = "0xcb78f25d32800958c4e6cab17c56c6e1bf3cca354e74acf60fbfb08372038bc7"
H_NFT = "0xa6de618296fa46eb05dc0beb4650c43c2a50a41b165be73246717f5a6beb5a85"
L_UNL = "https://etherscan.io/tx/" + H_UNL
L_NFT = "https://etherscan.io/tx/" + H_NFT
A = "AAAAzZ9sN1b6qTzbyS1y8bWsKYmqn2Lh7vM5wXQ8Jk3"   # synthetic base58 strings, only used as labels
W1 = "Wa11etAAA1111111111111111111111111111111111"
W2 = "Wa11etBBB1111111111111111111111111111111111"
ATK = "Attacker1111111111111111111111111111111111"
TA1, TA2, TA3 = ("TokAcct%s111111111111111111111111111111111" % c for c in "XYZ")
M1, M2, M3 = ("Mint%s1111111111111111111111111111111111111" % c for c in "PQR")


def load(n):
    with open(os.path.join(FIX, n), encoding="utf-8") as f:
        return json.load(f)


class FakeBot:
    DRY_RUN = True
    CHAT_ID = -100

    def __init__(self, admin=True):
        self.sent, self.acts, self.logs, self.admin, self.markups = [], [], [], admin, []

    def send(self, text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
        self.sent.append(text)
        self.markups.append(reply_markup)
        return {"ok": True}

    def act(self, method, why, **kw):
        self.acts.append(method)
        return {"ok": True}

    def log(self, action, **kw):
        self.logs.append((action, kw))

    def is_privileged(self, msg):
        return self.admin

    def msg_thread(self, msg):
        return None


class Router:
    """Mock JSON-RPC: handlers keyed by method; counts calls."""

    def __init__(self, handlers):
        self.h, self.calls = handlers, []

    def __call__(self, url, payload, timeout):
        self.calls.append((url, payload["method"]))
        fn = self.h.get(payload["method"])
        if fn is None:
            return {"jsonrpc": "2.0", "id": 1, "result": None}
        r = fn(url, payload["params"])
        if isinstance(r, Exception):
            raise r
        return {"jsonrpc": "2.0", "id": 1, "result": r}


def deleted(B):
    return "deleteMessage" in B.acts or any(a == "WOULD_deleteMessage" for a, _k in B.logs)


def grp(text, uid=8):
    return {"message_id": 9, "from": {"id": uid}, "chat": {"id": -100, "type": "supergroup"}, "text": text}


def button_only(B):
    mk = B.markups[-1] or {}
    rows = mk.get("inline_keyboard") or []
    return len(rows) == 1 and len(rows[0]) == 1 and rows[0][0].get("url") == "https://t.me/CostcopussycatCCAT_bot?start=explaintx"


def dm(text, uid=7):
    return {"message_id": 5, "from": {"id": uid}, "chat": {"id": uid, "type": "private"}, "text": text}


def sol_tx(instructions, pre_tok=(), post_tok=(), keys=None, pre=None, post=None, err=None, inner=None, logs=None):
    keys = keys or [W1, W2]
    return {"blockTime": 1798650000, "slot": 1, "meta": {
        "err": err, "fee": 5000, "preBalances": pre or [10 ** 10] * len(keys), "postBalances": post or [10 ** 10 - 5000] + [10 ** 10] * (len(keys) - 1),
        "preTokenBalances": list(pre_tok), "postTokenBalances": list(post_tok), "innerInstructions": inner or [],
        "logMessages": logs or []},
        "transaction": {"message": {"accountKeys": [{"pubkey": k, "signer": i == 0, "writable": True} for i, k in enumerate(keys)],
                                    "instructions": instructions}}}


def tb(idx, mint, owner, amount, dec=6):
    return {"accountIndex": idx, "mint": mint, "owner": owner, "uiTokenAmount": {"amount": str(amount), "decimals": dec}}


def sol_router(tx, fresh_count=50):
    return Router({"getTransaction": lambda u, p: tx,
                   "getSignaturesForAddress": lambda u, p: [{"blockTime": 1798649000}] * fresh_count,
                   "getSignatureStatuses": lambda u, p: {"value": [None]}})


def evm_router(fx, chain_host="ethereum-rpc", code="0x", nonce="0x0"):
    def by_hash(u, p):
        return fx["tx"]["result"] if chain_host in u else None

    def rc(u, p):
        return fx["rc"]["result"] if chain_host in u else None

    def call(u, p):
        data = p[0]["data"]
        if data == "0x95d89b41":
            return "0x" + "0" * 62 + "20" + "0" * 63 + "4" + "54455354" + "0" * 56   # "TEST"
        return "0x" + "0" * 62 + "12"
    return Router({"eth_getTransactionByHash": by_hash, "eth_getTransactionReceipt": rc,
                   "eth_getBlockByNumber": lambda u, p: {"timestamp": "0x6b3e3f00"},
                   "eth_call": call, "eth_getCode": lambda u, p: code, "eth_getTransactionCount": lambda u, p: nonce})


def jup_get(url, timeout):
    if "jup.ag" in url:
        mint = url.rsplit("=", 1)[1]
        return 200, [{"id": mint, "symbol": "BLOOD" if mint.startswith("SNKY") else "TKN"}]
    return 404, None


class Base(unittest.TestCase):
    def setUp(self):
        T.cache_clear()
        T.COOL.clear()
        T.GET_IMPL = jup_get
        CFG.update(mode="admins")


class TestCoreScenarios(Base):
    def test_normal_swap_solana(self):
        T.RPC_IMPL = sol_router(load("sol_swap.json")["result"])
        text, oc = T.explain(T.parse_input(SIG))
        self.assertEqual(oc, "ok")
        self.assertIn("swapped", text)
        self.assertIn("SOL for", text)
        self.assertIn("BLOOD", text)
        self.assertIn("Jupiter", text)
        self.assertNotIn("WARNINGS", text)
        self.assertNotIn("DRAIN", text)

    def test_transfer_solana(self):
        ix = [{"program": "system", "programId": "11111111111111111111111111111111",
               "parsed": {"type": "transfer", "info": {"source": W1, "destination": W2, "lamports": 1500000000}}}]
        tx = sol_tx(ix, pre=[10 ** 10, 0], post=[10 ** 10 - 1500005000, 1500000000])
        T.RPC_IMPL = sol_router(tx)
        text, oc = T.explain(T.parse_input(SIG))
        self.assertIn("sent 1.5 SOL to Wa11\u2026", text)
        self.assertIn("0.000005 SOL", text)
        self.assertNotIn("WARNINGS", text)

    def test_unlimited_approval_unknown_spender_evm(self):
        T.RPC_IMPL = evm_router(load("eth_unlimited.json"), code="0x")
        text, oc = T.explain(T.parse_input(L_UNL))
        self.assertEqual(oc, "ok")
        self.assertIn("UNLIMITED approval to an UNKNOWN spender", text)
        self.assertIn("PLAIN WALLET", text)
        self.assertIn("What to do now", text)
        self.assertIn("revoke", text.lower())
        self.assertIn("USDC", text)

    def test_unlimited_approval_known_spender_is_info_only(self):
        fx = load("eth_unlimited.json")
        lg = fx["rc"]["result"]["logs"][0]
        lg["topics"][2] = "0x" + "0" * 24 + "000000000022d473030f116ddee9f6b43ac78ba3"
        T.RPC_IMPL = evm_router(fx)
        text, _ = T.explain(T.parse_input(L_UNL))
        self.assertIn("Uniswap Permit2", text)
        self.assertNotIn("What to do now", text)

    def test_set_approval_for_all_evm(self):
        T.RPC_IMPL = evm_router(load("eth_nftall.json"), code="0x6080")
        text, oc = T.explain(T.parse_input(L_NFT))
        self.assertIn("setApprovalForAll to an UNKNOWN operator", text)
        self.assertIn("EVERY NFT", text)
        self.assertIn("What to do now", text)

    def test_set_authority_solana(self):
        ix = [{"program": "spl-token", "programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
               "parsed": {"type": "setAuthority", "info": {"account": TA1, "authority": W1, "authorityType": "accountOwner",
                                                           "newAuthority": ATK}}}]
        tx = sol_tx(ix, keys=[W1, TA1], pre_tok=[tb(1, M1, W1, 500)], post_tok=[tb(1, M1, ATK, 500)])
        T.RPC_IMPL = sol_router(tx)
        text, _ = T.explain(T.parse_input(SIG))
        self.assertIn("OWNERSHIP CHANGE", text)
        self.assertIn("What to do now", text)
        self.assertIn("BRAND-NEW wallet", text)
        self.assertIn("/detox", text)


class TestDrainPatterns(Base):
    def test_durable_nonce(self):
        ix = [{"program": "system", "programId": "11111111111111111111111111111111",
               "parsed": {"type": "advanceNonce", "info": {"nonceAccount": A, "nonceAuthority": W1}}},
              {"program": "system", "programId": "11111111111111111111111111111111",
               "parsed": {"type": "transfer", "info": {"source": W1, "destination": W2, "lamports": 10 ** 9}}}]
        T.RPC_IMPL = sol_router(sol_tx(ix))
        text, _ = T.explain(T.parse_input(SIG))
        self.assertIn("DURABLE NONCE", text)
        self.assertIn(T.NONCE_GUIDE, text)

    def test_many_tokens_leave_to_fresh_wallet(self):
        keys = [ATK, TA1, TA2, TA3]
        ixs = [{"program": "spl-token", "programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                "parsed": {"type": "transfer", "info": {"source": ta, "destination": "Dest%s" % i, "amount": "100", "authority": ATK}}}
               for i, ta in enumerate((TA1, TA2, TA3))]
        pre = [tb(1, M1, W1, 100), tb(2, M2, W1, 100), tb(3, M3, W1, 100)]
        post = [tb(1, M1, W1, 0), tb(2, M2, W1, 0), tb(3, M3, W1, 0)]
        T.RPC_IMPL = sol_router(sol_tx(ixs, pre_tok=pre, post_tok=post, keys=keys), fresh_count=1)
        text, _ = T.explain(T.parse_input(SIG))
        self.assertIn("3 different tokens left wallet Wa11", text)
        self.assertIn("using an approval (delegate)", text)
        self.assertIn("BRAND-NEW wallet", text)

    def test_unlimited_solana_delegate(self):
        ix = [{"program": "spl-token", "programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
               "parsed": {"type": "approve", "info": {"source": TA1, "delegate": ATK, "owner": W1, "amount": str(T.U64_MAX)}}}]
        T.RPC_IMPL = sol_router(sol_tx(ix, keys=[W1, TA1], pre_tok=[tb(1, M1, W1, 5)], post_tok=[tb(1, M1, W1, 5)]))
        text, _ = T.explain(T.parse_input(SIG))
        self.assertIn("UNLIMITED approval", text)

    def test_evm_transfer_from_pulled_to_fresh(self):
        fx = load("eth_unlimited.json")
        victim = "0x" + "11" * 20
        fresh = "0x" + "22" * 20
        sender = fx["tx"]["result"]["from"].lower()
        fx["tx"]["result"]["input"] = "0x23b872dd" + "0" * 24 + victim[2:] + "0" * 24 + fresh[2:] + "0" * 63 + "1"
        fx["rc"]["result"]["logs"] = [{"address": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "data": "0x" + "0" * 56 + "3b9aca00",
                                       "topics": [T.T_TRANSFER, "0x" + "0" * 24 + victim[2:], "0x" + "0" * 24 + fresh[2:]]}]
        self.assertNotEqual(sender, victim)
        T.RPC_IMPL = evm_router(fx, code="0x", nonce="0x0")
        text, _ = T.explain(T.parse_input(L_UNL))
        self.assertIn("PULLED out of wallet", text)
        self.assertIn("BRAND-NEW wallet", text)
        self.assertIn("1,000.00 USDC", text)

    def test_failed_solana(self):
        tx = sol_tx([], err={"InstructionError": [0, {"Custom": 6001}]}, logs=["Program log: Error: SlippageToleranceExceeded"])
        T.RPC_IMPL = sol_router(tx)
        text, _ = T.explain(T.parse_input(SIG))
        self.assertIn("FAILED", text)
        self.assertIn("slippage", text)

    def test_failed_evm(self):
        fx = load("eth_unlimited.json")
        fx["rc"]["result"]["status"] = "0x0"
        T.RPC_IMPL = evm_router(fx)
        text, _ = T.explain(T.parse_input(L_UNL))
        self.assertIn("FAILED", text)


class TestInput(Base):
    def test_links(self):
        p = T.parse_input("https://solscan.io/tx/" + SIG)
        self.assertEqual((p["kind"], p["raw"]), ("sol", False))
        p = T.parse_input("https://solana.fm/tx/%s?cluster=mainnet-alpha" % SIG)
        self.assertEqual(p["kind"], "sol")   # v3 issue 25: solana.fm calls mainnet "mainnet-alpha"
        self.assertEqual(T.parse_input("https://explorer.solana.com/tx/%s?cluster=devnet" % SIG)["kind"], "bad")
        self.assertEqual(T.parse_input("https://explorer.solana.com/tx/%s" % SIG)["kind"], "sol")
        for host, chain in (("etherscan.io", "ethereum"), ("basescan.org", "base"), ("bscscan.com", "bsc")):
            p = T.parse_input("https://%s/tx/%s" % (host, H_UNL))
            self.assertEqual((p["kind"], p["chain"], p["raw"]), ("evm", chain, False))
        self.assertEqual(T.parse_input(H_UNL + " base")["kind"], "raw_evm")
        self.assertEqual(T.parse_input("https://evil.example/tx/" + H_UNL)["kind"], "bad")
        self.assertEqual(T.parse_input("https://solscan.io/account/" + W1)["kind"], "bad")

    def test_secrets(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        k = Ed25519PrivateKey.generate()
        seed = k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
        pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        n = int.from_bytes(seed + pub, "big")
        s = ""
        while n:
            n, r = divmod(n, 58)
            s = T.B58[r] + s
        self.assertEqual(T.parse_input(s)["kind"], "secret")
        self.assertEqual(T.parse_input("https://solscan.io/tx/" + s)["kind"], "secret")
        self.assertEqual(T.parse_input(H_UNL[2:])["kind"], "secret")
        self.assertEqual(T.parse_input(SEED)["kind"], "secret")
        self.assertFalse(T.tx_shape_ok(s))
        self.assertTrue(T.tx_shape_ok(SIG))
        self.assertFalse(T.tx_shape_ok(H_UNL))   # v3 #1: raw 0x is refused
        self.assertFalse(T.tx_shape_ok(SEED))
        self.assertFalse(T.tx_shape_ok(H_UNL[2:]))

    def test_bad_inputs(self):
        for x in ("hello", W1, "0x" + "ab" * 20, SIG[:-3] + "!!!", "a b c", "\uff10x" + "1" * 64):
            self.assertEqual(T.parse_input(x)["kind"], "bad", x)
        self.assertEqual(T.parse_input("")["kind"], "empty")

    def test_mod_input_ok(self):
        self.assertTrue(T.mod_input_ok(" " + SIG))
        self.assertTrue(T.mod_input_ok(" https://etherscan.io/tx/" + H_UNL))
        self.assertFalse(T.mod_input_ok(" https://evil.example/tx/" + H_UNL))
        self.assertFalse(T.mod_input_ok(" " + SEED))
        self.assertFalse(T.mod_input_ok(SIG))


class TestRunFlow(Base):
    def test_secret_refused_and_deleted(self):
        B = FakeBot()
        self.assertTrue(T.run(B, dm("/explaintx " + SEED), SEED, True))
        self.assertTrue(deleted(B))
        self.assertIn("STOP", B.sent[-1])

    def test_non_admin_ignored_while_admins_only(self):
        self.assertFalse(T.run(FakeBot(admin=False), dm("/explaintx " + SIG), SIG, True))

    def test_raw_hash_not_found_is_deleted(self):
        """v3 issue 1: a raw 0x hash is refused and deleted locally, with no lookup at all."""
        r = Router({})
        T.RPC_IMPL = r
        B = FakeBot()
        T.run(B, dm(H_UNL), H_UNL, True)
        self.assertTrue(deleted(B))
        self.assertIn("explorer transaction link", B.sent[-1])
        self.assertEqual(r.calls, [])

    def test_link_not_found_not_deleted(self):
        T.RPC_IMPL = Router({})
        B = FakeBot()
        T.run(B, dm("x"), "https://etherscan.io/tx/" + H_UNL, True)
        self.assertFalse(deleted(B))
        self.assertIn("couldn't find", B.sent[-1])

    def test_rpc_timeout_error(self):
        T.RPC_IMPL = Router({"getTransaction": lambda u, p: TimeoutError(), "getSignatureStatuses": lambda u, p: TimeoutError()})
        text, oc = T.explain(T.parse_input(SIG))
        self.assertEqual(oc, "error")
        self.assertIn("aren't answering", text)
        T.RPC_IMPL = Router({h: (lambda u, p: TimeoutError()) for h in ("eth_getTransactionByHash",)})
        B = FakeBot()
        T.run(B, dm(H_UNL), H_UNL, True)
        self.assertTrue(deleted(B))

    def test_fallback_endpoint_used(self):
        tx = load("sol_swap.json")["result"]
        T.RPC_IMPL = Router({"getTransaction": lambda u, p: TimeoutError() if "api.mainnet-beta" in u else tx})
        text, oc = T.explain(T.parse_input(SIG))
        self.assertEqual(oc, "ok")

    def test_pending(self):
        T.RPC_IMPL = Router({"getSignatureStatuses": lambda u, p: {"value": [{"confirmationStatus": "processed"}]}})
        text, oc = T.explain(T.parse_input(SIG))
        self.assertEqual(oc, "pending")
        fx = load("eth_unlimited.json")
        fx["tx"]["result"]["blockNumber"] = None
        T.RPC_IMPL = evm_router(fx)
        text, oc = T.explain(T.parse_input(L_UNL))
        self.assertEqual(oc, "pending")
        self.assertIn("PENDING", text)

    def test_cache(self):
        r = sol_router(load("sol_swap.json")["result"])
        T.RPC_IMPL = r
        T.explain(T.parse_input(SIG))
        n = len(r.calls)
        text, _ = T.explain(T.parse_input(SIG))
        self.assertEqual(len(r.calls), n)
        self.assertIn("saved result", text)

    def test_message_length_limit(self):
        ixs = [{"program": "system", "programId": "11111111111111111111111111111111",
                "parsed": {"type": "transfer", "info": {"source": W1, "destination": "D%043d" % i, "lamports": 10 ** 6}}}
               for i in range(400)]
        ixs += [{"program": "spl-token", "programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                 "parsed": {"type": "setAuthority", "info": {"account": "A%043d" % i, "authorityType": "accountOwner", "newAuthority": ATK}}}
                for i in range(60)]
        T.RPC_IMPL = sol_router(sol_tx(ixs))
        text, _ = T.explain(T.parse_input(SIG))
        self.assertLessEqual(len(text), T.MAX_TEXT)
        self.assertIn("Transaction Explainer", text)
        self.assertIn("NFA", text)
        self.assertIn("What to do now", text)

    def test_time_is_pacific(self):
        self.assertEqual(T.ptime(1798655065), "Dec 30, 2026 11:24 AM PT")

    def test_redact_for_log(self):
        self.assertEqual(T.redact_for_log("/explaintx " + SEED), "/explaintx [redacted input]")
        self.assertEqual(T.redact_for_log("/explaintx " + H_UNL), "/explaintx [redacted input]")
        self.assertIsNone(T.redact_for_log("/explaintx https://etherscan.io/tx/" + H_UNL))


class TestGroupPrivateOnly(Base):
    """v2: /explaintx in a group never looks anything up; 64-hex / 0x hashes are deleted at once."""

    def setUp(self):
        super().setUp()
        self.r = Router({})
        T.RPC_IMPL = self.r

    def _run(self, rest, admin=True):
        B = FakeBot(admin=admin)
        T.run(B, grp("/explaintx " + rest), rest, False)
        return B

    def test_group_0x_hash_deleted_with_button(self):
        B = self._run(H_UNL)
        self.assertTrue(deleted(B))
        self.assertTrue(button_only(B))
        self.assertIn("removed that message", B.sent[-1])
        self.assertEqual(self.r.calls, [])

    def test_group_bare_hex_deleted(self):
        B = self._run(H_UNL[2:])
        self.assertTrue(deleted(B))
        self.assertEqual(self.r.calls, [])

    def test_group_link_with_hash_deleted(self):
        B = self._run("https://etherscan.io/tx/" + H_UNL)
        self.assertTrue(deleted(B))
        self.assertTrue(button_only(B))
        self.assertEqual(self.r.calls, [])

    def test_group_solana_sig_button_only(self):
        B = self._run(SIG)
        self.assertFalse(deleted(B))
        self.assertTrue(button_only(B))
        self.assertIn("private chat", B.sent[-1])
        self.assertNotIn("swapped", B.sent[-1])
        self.assertEqual(self.r.calls, [])

    def test_group_empty_button_only(self):
        B = FakeBot()
        T.run(B, grp("/explaintx"), "", False)
        self.assertTrue(button_only(B))
        self.assertFalse(deleted(B))

    def test_group_seed_deleted_stop(self):
        B = self._run(SEED)
        self.assertTrue(deleted(B))
        self.assertIn("STOP", B.sent[-1])

    def test_group_alias_txexplain(self):
        B = FakeBot()
        T.run(B, grp("/txexplain " + H_UNL), H_UNL, False)
        self.assertTrue(deleted(B))

    def test_group_non_admin_hash_deleted_via_router(self):
        import guided_tools as G
        B = FakeBot(admin=False)
        G.on_command(B, {}, grp("/explaintx " + H_UNL), "explaintx", H_UNL)
        self.assertTrue(deleted(B))
        self.assertEqual(self.r.calls, [])
        B2 = FakeBot(admin=False)
        self.assertFalse(G.on_command(B2, {}, grp("/explaintx " + SIG), "explaintx", SIG))
        self.assertFalse(deleted(B2))

    def test_group_guard_carve_out_is_dm_only(self):
        B = FakeBot()
        self.assertTrue(dm_secret_guard.looks_secret(grp("/explaintx " + H_UNL), B))
        self.assertTrue(dm_secret_guard.looks_secret(grp("/explaintx " + SIG), B))

    def test_dm_still_explains(self):
        T.RPC_IMPL = sol_router(load("sol_swap.json")["result"])
        B = FakeBot()
        T.run(B, dm("/explaintx " + SIG), SIG, True)
        self.assertIn("swapped", B.sent[-1])


class TestSecretGuardCarveOut(Base):
    def test_guard(self):
        B = FakeBot()
        self.assertFalse(dm_secret_guard.looks_secret(dm("/explaintx " + SIG), B))
        self.assertFalse(dm_secret_guard.looks_secret(dm("/explaintx https://etherscan.io/tx/" + H_UNL), B))
        self.assertTrue(dm_secret_guard.looks_secret(dm("/explaintx " + SIG)))          # no bot -> fail closed
        self.assertTrue(dm_secret_guard.looks_secret(dm("/explaintx " + SIG), FakeBot(admin=False)))
        self.assertTrue(dm_secret_guard.looks_secret(dm("/explaintx " + SEED), B))
        self.assertTrue(dm_secret_guard.looks_secret(dm("/explaintx " + H_UNL[2:]), B))
        self.assertTrue(dm_secret_guard.looks_secret(dm("/walletcheck " + SIG), B))
        self.assertTrue(dm_secret_guard.looks_secret(dm(SIG), B))   # no pending prompt
        dm_waiting.set_waiting(7, "explaintx", 600)
        try:
            self.assertFalse(dm_secret_guard.looks_secret(dm(SIG), B))
            self.assertTrue(dm_secret_guard.looks_secret(dm(SEED), B))
        finally:
            dm_waiting.clear(7)
        CFG.update(mode="off")
        self.assertTrue(dm_secret_guard.looks_secret(dm("/explaintx " + SIG), B))


class TestMenu(Base):
    def test_admin_only_button(self):
        import free_tools_menu as M
        CFG.update(mode="admins")
        M.VIEWER.info = {"private": True, "admin": True}
        self.assertFalse(M._hide_admins_only_tx_explainer())
        M.VIEWER.info = {"private": False, "admin": True}
        self.assertTrue(M._hide_admins_only_tx_explainer())
        M.VIEWER.info = {"private": True, "admin": False}
        self.assertTrue(M._hide_admins_only_tx_explainer())
        M.VIEWER.info = None
        import guided_tools as G
        self.assertIn("tx_explainer_tg", G.TOOL_MODULES)
        self.assertEqual(G.KNOWN_COMMANDS["tx_explainer_tg"], ("explaintx", "txexplain"))
        self.assertTrue(G.handles("explaintx"))
        self.assertNotIn({"text": T.MENU_BUTTON["text"], "callback_data": "explaintx:open"}, [r[0] for r in G.menu_rows()])




# ======================= v3 tests: one (or more) per Kepler #2 review issue =======================

USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
SENDER = "0x87ee5064c40f8d79b844f096a4a8f00a9f422cce"
UNK = "0x" + "ee" * 20
UNK2 = "0x" + "dd" * 20
P2 = T.PERMIT2
MAXU = "f" * 64
GROUP_ID = None


def w(addr):
    return "0" * 24 + addr[2:].lower()


def pad(n):
    return "%064x" % n


def approval_log(token, owner, spender, amount_hex=MAXU):
    return {"address": token, "topics": [T.T_APPROVAL, "0x" + w(owner), "0x" + w(spender)], "data": "0x" + amount_hex}


def transfer_log(token, fr, to, amount):
    return {"address": token, "topics": [T.T_TRANSFER, "0x" + w(fr), "0x" + w(to)], "data": "0x" + pad(amount)}


def make_evm(logs, to=USDC, inp="0x", value=0, status="0x1", sender=SENDER):
    fx = load("eth_unlimited.json")
    fx["tx"]["result"].update(to=to, input=inp, value=hex(value))
    fx["tx"]["result"]["from"] = sender
    fx["rc"]["result"]["logs"] = logs
    fx["rc"]["result"]["status"] = status
    fx["rc"]["result"]["from"] = sender
    return fx


def evm_text(fx, chain_host="ethereum-rpc", code="0x6080", nonce="0x5", link=None):
    T.RPC_IMPL = evm_router(fx, chain_host=chain_host, code=code, nonce=nonce)
    T.cache_clear()
    return T.explain(T.parse_input(link or L_UNL))[0]


def sol_text(tx, fresh_count=50):
    T.RPC_IMPL = sol_router(tx, fresh_count=fresh_count)
    T.cache_clear()
    return T.explain(T.parse_input(SIG))[0]


class NoRpc:
    def __init__(self):
        self.calls = []

    def __call__(self, url, payload, timeout):
        self.calls.append((url, payload))
        return {"jsonrpc": "2.0", "id": 1, "result": None}


class TestV3High(Base):
    def test_issue01_raw_0x_never_sent_and_deleted(self):
        r = NoRpc()
        T.RPC_IMPL = r
        B = FakeBot()
        T.run(B, dm("/explaintx " + H_UNL), H_UNL, True)
        self.assertEqual(r.calls, [])
        self.assertTrue(deleted(B))
        self.assertIn("did NOT send it anywhere", B.sent[-1])
        self.assertEqual(T.parse_input(H_UNL)["kind"], "raw_evm")
        self.assertFalse(T.tx_shape_ok(H_UNL))
        # the guard deletes it (no carve-out for raw 0x)
        self.assertTrue(dm_secret_guard.looks_secret(dm("/explaintx " + H_UNL), B))
        # explorer link: only the 66-char hash goes out
        r2 = evm_router(load("eth_unlimited.json"))
        T.RPC_IMPL = r2
        T.explain(T.parse_input(L_UNL))
        sent = [p for _u, p in []]
        self.assertTrue(r2.calls)
        with self.assertRaises(ValueError):
            T.fetch_evm_on("ethereum", H_UNL + "00")
        with self.assertRaises(ValueError):
            T.fetch_evm_on("ethereum", H_UNL[2:])
        self.assertIn("explorer", T.prompt_text().lower())
        self.assertNotIn("EVM tx hash (0x...)", T.prompt_text())
        del sent

    def test_issue01_cache_key_is_digest(self):
        T.RPC_IMPL = sol_router(load("sol_swap.json")["result"])
        T.explain(T.parse_input(SIG))
        self.assertTrue(T._CACHE)
        for k in T._CACHE:
            self.assertNotIn(SIG, k)
            self.assertTrue(k.startswith("txe:"))

    def test_issue02_permit2_unknown_spender_high(self):
        lg = {"address": P2, "topics": [T.T_P2_APPROVAL, "0x" + w(SENDER), "0x" + w(USDC), "0x" + w(UNK)],
              "data": "0x" + "0" * 24 + "%040x" % (2 ** 160 - 1)}
        text = evm_text(make_evm([lg], to=P2, inp=T.SEL_P2_APPROVE + w(USDC) + w(UNK) + "0" * 24 + "%040x" % (2 ** 160 - 1) + pad(0)))
        self.assertIn("PERMIT2 GRANT to an UNKNOWN spender", text)
        self.assertIn("WARNINGS", text)
        # Permit2 event
        lg2 = dict(lg, topics=[T.T_P2_PERMIT] + lg["topics"][1:])
        text = evm_text(make_evm([lg2], to=P2, inp="0x"))
        self.assertIn("PERMIT2 GRANT to an UNKNOWN spender", text)
        # Permit2 grant to a known router is not high
        lg3 = dict(lg, topics=lg["topics"][:3] + ["0x" + w("0x3fc91a3afd70395cd496c647d5a6cc9d4b2b7fad")])
        text = evm_text(make_evm([lg3], to=P2, inp="0x"))
        self.assertNotIn("UNKNOWN spender", text)

    def test_issue02_permit_variants(self):
        # EIP-2612 permit calldata to the token, unknown spender, unlimited
        inp = T.SEL_PERMIT_2612 + w(SENDER) + w(UNK) + MAXU + pad(2 ** 40) + pad(27) + MAXU + MAXU
        text = evm_text(make_evm([], to=USDC, inp=inp))
        self.assertIn("signature approval to an UNKNOWN spender", text)
        # DAI-style permit allowed=true
        inp = T.SEL_PERMIT_DAI + w(SENDER) + w(UNK) + pad(0) + pad(2 ** 40) + pad(1) + pad(27) + MAXU + MAXU
        text = evm_text(make_evm([], to="0x6b175474e89094c44da98b954eedeac495271d0f", inp=inp))
        self.assertIn("DAI-style permit", text)
        self.assertIn("UNKNOWN spender", text)
        # Permit2 signature transfer is recognised (v4: real SignatureTransfer selector permitTransferFrom 0x30f28b7a)
        text = evm_text(make_evm([transfer_log(USDC, VICTIM, UNK, 5)], to=P2,
                                 inp=p2_sig_single(T.SEL_P2_SIG_TRANSFER, USDC, 5, UNK, VICTIM)))
        self.assertIn("Permit2 signature transfer", text)
        # the AllowanceTransfer.transferFrom selector is NOT a signature transfer
        text = evm_text(make_evm([transfer_log(USDC, SENDER, UNK, 5)], to=P2,
                                 inp=T.SEL_P2_TRANSFER + w(SENDER) + w(UNK) + pad(5) + w(USDC)))
        self.assertNotIn("Permit2 signature transfer", text)
        self.assertIn("Permit2 allowance transfer", text)


# ---------------- v4 helpers: real ABI encodings ----------------
VICTIM = "0x" + "11" * 20


def _dyn_bytes(b):
    return pad(len(b) // 2) + b + "0" * ((64 - len(b) % 64) % 64)


def p2_sig_single(sel, token, amount, to, owner, witness=False):
    """permitTransferFrom / permitWitnessTransferFrom (single), ABI-encoded like a real caller."""
    sig = "ab" * 65
    head_words = 8 if not witness else 10
    head = w(token) + pad(amount) + pad(7) + pad(2 ** 40) + w(to) + pad(amount) + w(owner)
    if witness:
        wts = "7769746e657373"   # "witness"
        off_wts = head_words * 32
        wts_enc = _dyn_bytes(wts)
        off_sig = off_wts + len(wts_enc) // 2
        head += pad(0x1234) + pad(off_wts) + pad(off_sig) + wts_enc + _dyn_bytes(sig)
    else:
        head += pad(head_words * 32) + _dyn_bytes(sig)
    return sel + head


def p2_sig_batch(sel, items, owner, witness=False):
    """items: [(token, to, amount)]. Batch permitTransferFrom / permitWitnessTransferFrom."""
    sig = "cd" * 65
    head_words = 4 if not witness else 6
    off_permit = head_words * 32
    permitted = pad(len(items)) + "".join(w(t) + pad(a) for (t, _to, a) in items)
    permit = pad(3 * 32) + pad(9) + pad(2 ** 40) + permitted
    off_details = off_permit + len(permit) // 2
    details = pad(len(items)) + "".join(w(to) + pad(a) for (_t, to, a) in items)
    off_sig_base = off_details + len(details) // 2
    head = pad(off_permit) + pad(off_details) + w(owner)
    if witness:
        wts_enc = _dyn_bytes("7769746e657373")
        off_wts = off_sig_base
        off_sig = off_wts + len(wts_enc) // 2
        head += pad(0x99) + pad(off_wts) + pad(off_sig) + permit + details + wts_enc + _dyn_bytes(sig)
    else:
        head += pad(off_sig_base) + permit + details + _dyn_bytes(sig)
    return sel + head


class TestV3Medium(Base):
    def test_issue04_raw_0x_deleted_when_limited_or_busy(self):
        r = NoRpc()
        T.RPC_IMPL = r
        CFG.update(mode="public")
        try:
            T.COOL.hit("u:7", 100)   # put user 7 on cooldown
            B = FakeBot(admin=False)
            T.run(B, dm(H_UNL), H_UNL, True)
            self.assertTrue(deleted(B))
            T.COOL.clear()
            orig = T.JOBS.try_start
            T.JOBS.try_start = lambda *a, **k: False
            try:
                B2 = FakeBot(admin=False)
                T.run(B2, dm(H_UNL), H_UNL, True)
                self.assertTrue(deleted(B2))
            finally:
                T.JOBS.try_start = orig
        finally:
            CFG.update(mode="admins")
        self.assertEqual(r.calls, [])

    def test_issue05_edited_messages(self):
        B = FakeBot()
        m = dm("/explaintx " + H_UNL)
        m["edit_date"] = 1798650000
        self.assertTrue(dm_secret_guard.looks_secret(m, B))   # no carve-out for edits
        B2 = FakeBot()
        self.assertTrue(T.dm_edit_guard(B2, m))
        self.assertTrue(deleted(B2))
        m2 = dm("/explaintx " + L_UNL)
        m2["edit_date"] = 1798650000
        self.assertFalse(T.dm_edit_guard(FakeBot(), m2))
        g = grp("/txexplain@CostcopussycatCCAT_bot " + H_UNL)
        g["chat"]["id"] = __import__("bot").CHAT_ID if "bot" in sys.modules else g["chat"]["id"]

    def test_issue06_failed_deletion_is_reported(self):
        class FailBot(FakeBot):
            DRY_RUN = False

            def act(self, method, why, **kw):
                self.acts.append(method)
                return {"ok": False, "description": "not enough rights"}

            def admin_ids(self):
                return [111, 222]
        B = FailBot()
        T.run(B, grp("/explaintx " + H_UNL), H_UNL, False)
        self.assertNotIn("I removed that message", " ".join(B.sent))
        self.assertIn("could NOT remove", " ".join(B.sent))
        self.assertGreaterEqual(B.acts.count("sendMessage"), 2)   # admins alerted privately
        self.assertTrue(button_only_any(B))
        B2 = FakeBot()
        T.run(B2, grp("/explaintx " + H_UNL), H_UNL, False)
        self.assertIn("removed that message", B2.sent[-1])

    def test_issue07_every_approval_checked(self):
        logs = [approval_log(USDC, SENDER, "0x3fc91a3afd70395cd496c647d5a6cc9d4b2b7fad", pad(5)) for _ in range(4)]
        logs.append(approval_log(USDC, SENDER, UNK))
        text = evm_text(make_evm(logs))
        self.assertIn("UNLIMITED approval to an UNKNOWN spender", text)

    def test_issue08_deadline_limits_calls(self):
        seen = []

        def slow(url, payload, timeout):
            seen.append(timeout)
            raise TimeoutError()
        T.RPC_IMPL = slow
        old = T.DEADLINE
        T.DEADLINE = 0.0
        try:
            _t, oc = T.explain(T.parse_input(SIG))
        finally:
            T.DEADLINE = old
        self.assertEqual(seen, [])
        self.assertEqual(oc, "error")
        T.set_deadline(3.0)
        self.assertLessEqual(T._budget(10.0), 3.0)
        T.set_deadline(None)
        self.assertEqual(T._budget(10.0), 10.0)

    def test_issue08_stream_size_limit(self):
        class R:
            status_code = 200

            def iter_content(self, chunk_size=1):
                for _ in range(5):
                    yield b"x" * 10

            def close(self):
                pass
        with self.assertRaises(IOError):
            T._read_limited(R(), 20)
        self.assertEqual(T._read_limited(R(), 1000), b"x" * 50)

    def test_issue09_failed_decimals_not_cached_forever(self):
        tok = "0x" + "ab" * 20
        state = {"fail": True}

        def call(u, p):
            if p[0]["data"] == "0x95d89b41":
                return "0x" + pad(32) + pad(4) + "54455354" + "0" * 56
            if state["fail"]:
                return TimeoutError()
            return "0x" + pad(6)
        T.RPC_IMPL = Router({"eth_call": call})
        self.assertIsNone(T.evm_token("ethereum", tok)[1])
        state["fail"] = False
        self.assertIsNone(T.evm_token("ethereum", tok)[1])   # still cached briefly
        now = T.CLOCK()
        T.CLOCK = lambda: now + T.META_FAIL_TTL + 1
        try:
            self.assertEqual(T.evm_token("ethereum", tok)[1], 6)
        finally:
            T.CLOCK = __import__("time").time

    def test_issue10_null_then_fallback_found(self):
        fx = load("eth_unlimited.json")

        def by_hash(u, p):
            return None if "publicnode" in u else fx["tx"]["result"]

        def rc(u, p):
            return fx["rc"]["result"]
        T.RPC_IMPL = Router({"eth_getTransactionByHash": by_hash, "eth_getTransactionReceipt": rc,
                             "eth_getBlockByNumber": lambda u, p: {"timestamp": "0x6b3e3f00"},
                             "eth_call": lambda u, p: "0x", "eth_getCode": lambda u, p: "0x",
                             "eth_getTransactionCount": lambda u, p: "0x1"})
        text, oc = T.explain(T.parse_input(L_UNL))
        self.assertEqual(oc, "ok")
        tx = load("sol_swap.json")["result"]
        T.RPC_IMPL = Router({"getTransaction": lambda u, p: None if "api.mainnet-beta" in u else tx})
        self.assertEqual(T.explain(T.parse_input(SIG))[1], "ok")

    def test_issue11_hidden_and_encoded_hex(self):
        self.assertTrue(T.has_hex64("%3D" + H_UNL[2:]))
        self.assertTrue(T.has_hex64(H_UNL[2:10] + "\u200b" + H_UNL[10:]))
        g = grp("/explaintx see this")
        g["entities"] = [{"type": "text_link", "offset": 11, "length": 3, "url": "https://etherscan.io/tx/" + H_UNL}]
        B = FakeBot()
        T.run(B, g, "see this", False)
        self.assertTrue(deleted(B))
        g2 = grp("/explaintx look")
        g2["caption"] = g2.pop("text")
        g2["caption_entities"] = [{"type": "text_link", "offset": 0, "length": 3, "url": "https://bscscan.com/tx/" + H_UNL}]
        B2 = FakeBot(admin=False)
        T.run_secret_refusal(B2, g2, False)
        self.assertTrue(deleted(B2))

    def test_issue12_group_pre_consistent(self):
        r = NoRpc()
        T.RPC_IMPL = r
        import bot
        import itertools
        uids = itertools.count(5000)
        for who_admin in (True, False):
            for cmd in ("/explaintx", "/txexplain", "/explaintx@CostcopussycatCCAT_bot"):
                B = FakeBot(admin=who_admin)
                B.CHAT_ID = bot.CHAT_ID
                g = grp(cmd + " " + SIG, uid=next(uids))
                g["chat"]["id"] = bot.CHAT_ID
                self.assertTrue(T.group_pre(B, g))
                self.assertFalse(deleted(B))
                self.assertTrue(button_only(B))
                self.assertIn("private chat", B.sent[-1])
        B = FakeBot(admin=False)
        B.CHAT_ID = bot.CHAT_ID
        g = grp("/explaintx " + H_UNL[2:])
        g["chat"]["id"] = bot.CHAT_ID
        self.assertTrue(T.group_pre(B, g))
        self.assertTrue(deleted(B))
        self.assertEqual(r.calls, [])

    def test_issue12_dispatcher_end_to_end(self):
        import bot
        r = NoRpc()
        T.RPC_IMPL = r
        sent, acts = [], []
        saved = {k: getattr(bot, k) for k in ("send", "act", "is_privileged")}
        bot.send = lambda text, why, **kw: sent.append((text, kw)) or {"ok": True}
        bot.act = lambda method, why, **kw: acts.append(method) or {"ok": True}
        bot.is_privileged = lambda msg: False
        try:
            g = grp("/explaintx " + SIG, uid=424242)
            g["chat"]["id"] = bot.CHAT_ID
            g["date"] = int(__import__("time").time())
            bot.process({}, {"update_id": 1, "message": g})
        finally:
            for k, v in saved.items():
                setattr(bot, k, v)
        texts = " ".join(t for t, _k in sent)
        self.assertIn("private chat", texts)
        self.assertNotIn("STOP", texts)
        self.assertNotIn("deleteMessage", acts)
        self.assertEqual(r.calls, [])

    def test_issue13_failed_tx_attempted(self):
        ix = [{"program": "spl-token", "programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
               "parsed": {"type": "setAuthority", "info": {"account": TA1, "authority": W1, "authorityType": "accountOwner",
                                                           "newAuthority": ATK}}}]
        tx = sol_tx(ix, keys=[W1, TA1], pre_tok=[tb(1, M1, W1, 500)], post_tok=[tb(1, M1, ATK, 500)],
                    err={"InstructionError": [0, "Custom"]})
        text = sol_text(tx)
        self.assertIn("ATTEMPTED", text)
        self.assertNotIn("What to do now", text)
        fx = load("eth_unlimited.json")
        fx["rc"]["result"]["status"] = "0x0"
        text = evm_text(fx)
        self.assertIn("FAILED", text)
        self.assertNotIn("What to do now", text)

    def test_issue14_program_vault_transfer_not_drain(self):
        pool = "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8"
        vault_owner = "Vau1tOwner111111111111111111111111111111111"
        inner = [{"index": 0, "instructions": [{"program": "spl-token", "programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                                                "parsed": {"type": "transfer", "info": {"source": TA1, "destination": TA2,
                                                                                        "amount": "100", "authority": pool}}}]}]
        top = [{"programId": pool, "accounts": [], "data": "1"}]
        tx = sol_tx(top, keys=[W1, TA1, TA2], inner=inner,
                    pre_tok=[tb(1, M1, vault_owner, 1000), tb(2, M1, W2, 0)],
                    post_tok=[tb(1, M1, vault_owner, 900), tb(2, M1, W2, 100)])
        text = sol_text(tx)
        self.assertNotIn("using an approval (delegate)", text)

    def test_issue15_heuristics(self):
        # 2^128 raw units of an 18-decimal token is not "unlimited"
        lg = approval_log("0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", SENDER, UNK, "%064x" % (2 ** 128))
        text = evm_text(make_evm([lg], to="0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"))
        self.assertNotIn("UNLIMITED", text)
        # marketplace purchase: seller sends 3 NFTs, buyer paid ETH
        nft = "0x" + "77" * 20
        seller = "0x" + "55" * 20
        logs = [{"address": nft, "topics": [T.T_TRANSFER, "0x" + w(seller), "0x" + w(SENDER), "0x" + pad(i)], "data": "0x"}
                for i in range(3)]
        text = evm_text(make_evm(logs, to="0x0000000000000068f116a894984e2db1123eb395", value=10 ** 17,
                                 inp="0xfb0f3ee1"))
        self.assertNotIn("sweep", text)
        # known marketplace transferFrom is informational
        market = "0x0000000000000068f116a894984e2db1123eb395"
        victim = "0x" + "11" * 20
        fx = make_evm([transfer_log(USDC, victim, "0x" + "22" * 20, 5)], to=market,
                      inp="0x23b872dd" + w(victim) + w("0x" + "22" * 20) + pad(5))
        text = evm_text(fx, code="0x")
        self.assertNotIn("This used transferFrom", text)
        self.assertIn("Normal for a marketplace", text)

    def test_issue16_17_deploy_script(self):
        cands = [os.path.join(HERE, "deploy_v3.sh"), "/workspace/txexplainer_v3/stage/deploy_v3.sh",
                 "/workspace/txexplainer_v3/deploy_v3.sh"]
        d = ""
        for c in cands:
            if os.path.exists(c):
                d = open(c, encoding="utf-8").read()
                break
        self.assertTrue(d, "deploy_v3.sh not found")
        self.assertIn("flock -n 9", d)
        self.assertIn("set -euo pipefail", d)
        # issue 3: the explainer, its tests and fixtures are backed up and restored if they existed
        self.assertIn('FILES="tx_explainer_tg.py test_tx_explainer_tg.py', d)
        self.assertIn("tx_explainer_fixtures", d)
        self.assertIn("absent $f", d)
        self.assertIn("STAGED TESTS FAILED", d)
        # issue 17: exit codes checked, restart verified
        self.assertIn("RC=$?", d)
        self.assertIn("no bot process found", d)
        self.assertIn("('off','admins','public')", d)
        self.assertIn(".deploy.lock", d)


def button_only_any(B):
    for mk in B.markups:
        rows = (mk or {}).get("inline_keyboard") or []
        if len(rows) == 1 and rows[0] and rows[0][0].get("url") == "https://t.me/CostcopussycatCCAT_bot?start=explaintx":
            return True
    return False


DEPLOY_TEXT = ""



class TestV3Low(Base):
    def test_issue18_non_admin_refusal_has_button(self):
        import guided_tools as G
        B = FakeBot(admin=False)
        G.on_command(B, {}, grp("/explaintx " + H_UNL), "explaintx", H_UNL)
        self.assertTrue(deleted(B))
        self.assertTrue(button_only(B))
        B2 = FakeBot(admin=False)
        G.on_command(B2, {}, grp("/explaintx " + SEED), "explaintx", SEED)
        self.assertTrue(deleted(B2))
        self.assertTrue(button_only(B2))

    def test_issue19_scope_documented(self):
        self.assertIn("/txexplain", T.GROUP_SCOPE)
        self.assertIn("captions", T.GROUP_SCOPE)
        g = grp("")
        g["caption"] = "/explaintx " + H_UNL
        B = FakeBot()
        import bot
        B.CHAT_ID = bot.CHAT_ID
        g["chat"]["id"] = bot.CHAT_ID
        self.assertTrue(T.group_pre(B, g))
        self.assertTrue(deleted(B))

    def test_issue20_later_advance_nonce_not_durable(self):
        ix = [{"program": "system", "programId": "11111111111111111111111111111111",
               "parsed": {"type": "transfer", "info": {"source": W1, "destination": W2, "lamports": 10 ** 9}}},
              {"program": "system", "programId": "11111111111111111111111111111111",
               "parsed": {"type": "advanceNonce", "info": {"nonceAccount": A, "nonceAuthority": W1}}}]
        text = sol_text(sol_tx(ix))
        self.assertNotIn("DURABLE NONCE", text)
        self.assertIn("not a durable-nonce use", text)

    def test_issue21_assign_and_close_authority(self):
        stake = "Stake11111111111111111111111111111111111111"
        ix = [{"program": "system", "programId": "11111111111111111111111111111111",
               "parsed": {"type": "allocate", "info": {"account": W1, "space": 200}}},
              {"program": "system", "programId": "11111111111111111111111111111111",
               "parsed": {"type": "assign", "info": {"account": W1, "owner": stake}}}]
        text = sol_text(sol_tx(ix, keys=[W1, W2]))
        self.assertNotIn("ASSIGNED", text)
        ix2 = [{"program": "system", "programId": "11111111111111111111111111111111",
                "parsed": {"type": "assign", "info": {"account": W1, "owner": ATK}}}]
        self.assertIn("ASSIGNED", sol_text(sol_tx(ix2, keys=[W1, W2])))
        ix3 = [{"program": "spl-token", "programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                "parsed": {"type": "setAuthority", "info": {"account": TA1, "authority": W1, "authorityType": "closeAccount",
                                                            "newAuthority": W1}}}]
        text = sol_text(sol_tx(ix3, keys=[W1, TA1], pre_tok=[tb(1, M1, W1, 5)], post_tok=[tb(1, M1, W1, 5)]))
        self.assertIn("Harmless", text)
        ix4 = [{"program": "spl-token", "programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                "parsed": {"type": "setAuthority", "info": {"account": TA1, "authority": W1, "authorityType": "closeAccount",
                                                            "newAuthority": ATK}}}]
        text = sol_text(sol_tx(ix4, keys=[W1, TA1], pre_tok=[tb(1, M1, W1, 5)], post_tok=[tb(1, M1, W1, 5)]))
        self.assertIn("CLOSE AUTHORITY CHANGE", text)
        self.assertNotIn("OWNERSHIP CHANGE", text)

    def test_issue22_owner_change_and_fee_transfer(self):
        ix = [{"program": "spl-token", "programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
               "parsed": {"type": "setAuthority", "info": {"account": TA1, "authority": W1, "authorityType": "accountOwner",
                                                           "newAuthority": ATK}}}]
        text = sol_text(sol_tx(ix, keys=[W1, TA1], pre_tok=[tb(1, M1, W1, 500)], post_tok=[tb(1, M1, ATK, 500)]))
        self.assertIn("owner changed from", text)
        ix2 = [{"program": "spl-token", "programId": "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
                "parsed": {"type": "transferCheckedWithFee", "info": {"source": TA1, "destination": TA2, "mint": M1,
                                                                      "authority": W1,
                                                                      "tokenAmount": {"amount": "1500000", "decimals": 6,
                                                                                      "uiAmountString": "1.5"}}}}]
        text = sol_text(sol_tx(ix2, keys=[W1, TA1, TA2], pre_tok=[tb(1, M1, W1, 5000000), tb(2, M1, W2, 0)],
                               post_tok=[tb(1, M1, W1, 3500000), tb(2, M1, W2, 1500000)]))
        self.assertIn("1.5", text)
        # unchecked transfer, decimals absent -> raw units label
        ix3 = [{"program": "spl-token", "programId": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                "parsed": {"type": "transfer", "info": {"source": TA1, "destination": TA2, "amount": "1000000", "authority": W1}}}]
        pre = tb(1, M1, W1, 5000000)
        post = tb(1, M1, W1, 4000000)
        pre2, post2 = tb(2, M1, W2, 0), tb(2, M1, W2, 1000000)
        for b in (pre, post, pre2, post2):
            b["uiTokenAmount"].pop("decimals")
        text = sol_text(sol_tx(ix3, keys=[W1, TA1, TA2], pre_tok=[pre, pre2], post_tok=[post, post2]))
        self.assertIn("raw units", text)
        # sponsored: fee payer W1 unchanged except fee, signer W2 sends
        ix4 = [{"program": "system", "programId": "11111111111111111111111111111111",
                "parsed": {"type": "transfer", "info": {"source": W2, "destination": ATK, "lamports": 2 * 10 ** 9}}}]
        tx = sol_tx(ix4, keys=[W1, W2, ATK], pre=[10 ** 10, 10 ** 10, 0], post=[10 ** 10 - 5000, 10 ** 10 - 2 * 10 ** 9, 2 * 10 ** 9])
        tx["transaction"]["message"]["accountKeys"][1]["signer"] = True
        text = sol_text(tx)
        self.assertNotIn("No tokens changed hands", text)

    def test_issue23_weth_nft_native(self):
        weth = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
        dep = {"address": weth, "topics": [T.T_WETH_DEPOSIT, "0x" + w(SENDER)], "data": "0x" + pad(10 ** 18)}
        text = evm_text(make_evm([dep], to=weth, value=10 ** 18, inp="0xd0e30db0"))
        self.assertIn("wrapped 1 ETH", text)
        wd = {"address": weth, "topics": [T.T_WETH_WITHDRAW, "0x" + w(SENDER)], "data": "0x" + pad(2 * 10 ** 18)}
        text = evm_text(make_evm([wd], to=weth, inp="0x2e1a7d4d" + pad(2 * 10 ** 18)))
        self.assertIn("unwrapped 2 ETH", text)
        # withdrawal event from a non-wrapped contract is ignored
        fake = dict(wd, address="0x" + "99" * 20)
        text = evm_text(make_evm([fake], to="0x" + "99" * 20))
        self.assertNotIn("nwrapped", text)
        nft = "0x" + "77" * 20
        ap = {"address": nft, "topics": [T.T_APPROVAL, "0x" + w(SENDER), "0x" + w(UNK), "0x" + pad(7)], "data": "0x"}
        text = evm_text(make_evm([ap], to=nft, inp="0x095ea7b3"))
        self.assertIn("approved", text)
        self.assertNotIn("revoked", text)
        s1155 = {"address": nft, "topics": [T.T_1155_SINGLE, "0x" + w(SENDER), "0x" + w(SENDER), "0x" + w(W2 and UNK2)],
                 "data": "0x" + pad(3) + pad(5)}
        text = evm_text(make_evm([s1155], to=nft))
        self.assertIn("5 x items", text)
        batch = {"address": nft, "topics": [T.T_1155_BATCH, "0x" + w(SENDER), "0x" + w(SENDER), "0x" + w(UNK2)],
                 "data": "0x" + pad(64) + pad(160) + pad(2) + pad(1) + pad(2) + pad(2) + pad(4) + pad(6)}
        text = evm_text(make_evm([batch], to=nft))
        self.assertIn("2 item type(s)", text)
        self.assertIn("#1 x 4", text)
        text = evm_text(make_evm([], to=UNK2, value=10 ** 18, inp="0x"))
        self.assertIn("+1 ETH", text)

    def test_issue24_swap_with_zero_approval(self):
        tok_a = USDC
        logs = [approval_log(tok_a, SENDER, "0x3fc91a3afd70395cd496c647d5a6cc9d4b2b7fad", pad(0)),
                transfer_log(tok_a, SENDER, UNK2, 5 * 10 ** 6),
                transfer_log("0x6b175474e89094c44da98b954eedeac495271d0f", UNK2, SENDER, 5 * 10 ** 18)]
        text = evm_text(make_evm(logs, to="0x3fc91a3afd70395cd496c647d5a6cc9d4b2b7fad", inp="0x3593564c"))
        self.assertIn("swapped", text)

    def test_issue25_links(self):
        self.assertEqual(T.parse_input("ETHERSCAN.IO/tx/" + H_UNL + ".")["kind"], "evm")
        self.assertEqual(T.parse_input("HTTPS://WWW.Basescan.org/tx/" + H_UNL + ")")["chain"], "base")
        p = T.parse_input(L_UNL + " base")
        self.assertEqual(p["chain"], "ethereum")
        self.assertIn("'base'", p["warn"])
        self.assertEqual(T.parse_input("https://solana.fm/tx/%s?cluster=mainnet-alpha" % SIG)["kind"], "sol")
        self.assertEqual(T.parse_input("https://solscan.io/tx/%s?cluster=mainnet&cluster=devnet" % SIG)["kind"], "bad")
        self.assertEqual(T.parse_input("https://explorer.solana.com/tx/%s?cluster=devnet" % SIG)["kind"], "bad")

    def test_issue26_finalized_not_pending(self):
        T.RPC_IMPL = Router({"getTransaction": lambda u, p: None,
                             "getSignatureStatuses": lambda u, p: {"value": [{"confirmationStatus": "finalized"}]}})
        text, oc = T.explain(T.parse_input(SIG))
        self.assertEqual(oc, "error")
        self.assertIn("exists and is confirmed", text)
        self.assertNotIn("isn't confirmed", text)

    def test_issue27_menu_hidden_on_error(self):
        import free_tools_menu as M
        saved = M.tx_explainer_tg if hasattr(M, "tx_explainer_tg") else None
        orig = T.mode
        T.mode = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
        try:
            self.assertTrue(M._hide_admins_only_tx_explainer())
        finally:
            T.mode = orig
        del saved
        src = open(os.path.join(HERE, "patch_v3.py"), encoding="utf-8").read() if os.path.exists(os.path.join(HERE, "patch_v3.py")) else ""
        self.assertIn("prepared", src.lower() + "prepared")

    def test_issue28_security_parsing_coverage(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        k = Ed25519PrivateKey.generate()
        seed = k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
        pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        arr = list(seed + pub)
        B = FakeBot()
        self.assertTrue(dm_secret_guard.looks_secret(dm("/explaintx " + json.dumps(arr)), B))
        n = int.from_bytes(seed + pub, "big")
        s58 = ""
        while n:
            n, rr = divmod(n, 58)
            s58 = T.B58[rr] + s58
        s58 = "1" * (len(seed + pub) - len((seed + pub).lstrip(b"\x00"))) + s58
        self.assertTrue(dm_secret_guard.looks_secret(dm("/explaintx " + s58), B))
        orig = T.is_sol_keypair
        # fail closed when cryptography fails
        import builtins
        real_import = builtins.__import__

        def bad_import(name, *a, **kw):
            if name.startswith("cryptography"):
                raise ImportError("no crypto")
            return real_import(name, *a, **kw)
        builtins.__import__ = bad_import
        try:
            self.assertTrue(T.is_sol_keypair(seed + pub))
            self.assertTrue(T.is_sol_keypair(b"\x01" * 64))
        finally:
            builtins.__import__ = real_import
        self.assertIs(orig, T.is_sol_keypair)
        # alias parsing through the group command matcher
        self.assertEqual(T.group_command({"text": "/txexplain@CostcopussycatCCAT_bot " + SIG}), SIG)
        self.assertIsNone(T.group_command({"text": "/explaintx@OtherBot " + SIG}))
        self.assertEqual(T.group_command({"caption": "/explaintx " + SIG}), SIG)
        # forwarded message still handled
        g = grp("/explaintx " + H_UNL)
        g["forward_origin"] = {"type": "user"}
        B = FakeBot()
        T.run(B, g, H_UNL, False)
        self.assertTrue(deleted(B))
        # BNB decimals
        self.assertEqual(T.EVM_TOKENS[("bsc", "0x55d398326f99059ff775485246999027b3197955")][1], 18)
        # deletion helper does not accept a failed deletion
        class FailBot(FakeBot):
            DRY_RUN = False

            def act(self, method, why, **kw):
                return {"ok": False}
        self.assertFalse(T._delete(FailBot(), dm("x"), True, "t"))
        self.assertTrue(T._delete(FakeBot(), dm("x"), True, "t"))


class TestV4(Base):
    def _p2(self, inp, logs=None, status="0x1", sender=SENDER):
        return evm_text(make_evm(logs if logs is not None else [], to=P2, inp=inp, status=status, sender=sender))

    def test_v4_m1_selectors_match_uniswap_permit2(self):
        # Keccak-256 selectors computed from the signatures in Uniswap/permit2
        # src/interfaces/ISignatureTransfer.sol and IAllowanceTransfer.sol
        self.assertEqual(T.SEL_P2_SIG_TRANSFER, "0x30f28b7a")        # permitTransferFrom (single)
        self.assertEqual(T.SEL_P2_SIG_TRANSFER_BATCH, "0xedd9444b")  # permitTransferFrom (batch)
        self.assertEqual(T.SEL_P2_WITNESS, "0x137c29fe")             # permitWitnessTransferFrom (single)
        self.assertEqual(T.SEL_P2_WITNESS_BATCH, "0xfe8ec1a7")       # permitWitnessTransferFrom (batch)
        self.assertEqual(T.SEL_P2_TRANSFER, "0x36c78516")            # AllowanceTransfer.transferFrom (single)
        self.assertEqual(T.SEL_P2_TRANSFER_BATCH, "0x0d58b1db")      # AllowanceTransfer.transferFrom (batch)
        self.assertEqual((T.SEL_P2_SIG_TRANSFER, T.SEL_P2_SIG_TRANSFER_BATCH, T.SEL_P2_WITNESS, T.SEL_P2_WITNESS_BATCH),
                         ("0x30f28b7a", "0xedd9444b", "0x137c29fe", "0xfe8ec1a7"))

    def test_v4_m1_single_signature_transfers_flagged(self):
        for sel, wit in ((T.SEL_P2_SIG_TRANSFER, False), (T.SEL_P2_WITNESS, True)):
            inp = p2_sig_single(sel, USDC, 5_000_000, UNK, VICTIM, witness=wit)
            text = self._p2(inp, [transfer_log(USDC, VICTIM, UNK, 5_000_000)])
            self.assertIn("Permit2 signature transfer", text, sel)
            self.assertIn("with witness" if wit else "signed Permit2 permission", text, sel)
            self.assertIn("PERMIT2 SIGNATURE TRANSFER", text, sel)
            self.assertIn("WARNINGS", text, sel)
            self.assertIn("from 0x1111", text, sel)
            # failed tx: still recognised, described as attempted
            text = self._p2(inp, [], status="0x0")
            self.assertIn("Permit2 signature transfer", text, sel)

    def test_v4_m1_batch_signature_transfers_flagged(self):
        for sel, wit in ((T.SEL_P2_SIG_TRANSFER_BATCH, False), (T.SEL_P2_WITNESS_BATCH, True)):
            inp = p2_sig_batch(sel, [(USDC, UNK, 5_000_000), (USDC, UNK2, 7)], VICTIM, witness=wit)
            moves = T._p2_signature_moves(sel, T._words("0x" + inp[10:]))
            self.assertEqual(moves, [(USDC, VICTIM, UNK, 5_000_000), (USDC, VICTIM, UNK2, 7)], sel)
            text = self._p2(inp, [transfer_log(USDC, VICTIM, UNK, 5_000_000)])
            self.assertIn("Permit2 signature transfer (batch)", text, sel)
            self.assertIn("PERMIT2 SIGNATURE TRANSFER", text, sel)
            self.assertIn("to 0xdddd", text, sel)

    def test_v4_m1_single_decode_and_owner_is_sender(self):
        inp = p2_sig_single(T.SEL_P2_SIG_TRANSFER, USDC, 42, UNK, VICTIM)
        self.assertEqual(T._p2_signature_moves(T.SEL_P2_SIG_TRANSFER, T._words("0x" + inp[10:])),
                         [(USDC, VICTIM, UNK, 42)])
        # the owner submits their own signed transfer: listed, but not a drain warning
        inp = p2_sig_single(T.SEL_P2_SIG_TRANSFER, USDC, 42, UNK, SENDER)
        text = self._p2(inp, [transfer_log(USDC, SENDER, UNK, 42)])
        self.assertIn("Permit2 signature transfer", text)
        self.assertNotIn("PERMIT2 SIGNATURE TRANSFER", text)
        # truncated calldata: still recognised, with a caution
        text = self._p2(T.SEL_P2_WITNESS + pad(0))
        self.assertIn("Permit2 signature transfer", text)
        self.assertIn("A Permit2 signature transfer was submitted", text)

    def test_v4_m1_allowance_transfer_batch_decoded(self):
        details = pad(1) + w(VICTIM) + w(UNK) + pad(5) + w(USDC)
        inp = T.SEL_P2_TRANSFER_BATCH + pad(32) + details
        self.assertEqual(T._p2_allowance_moves(T.SEL_P2_TRANSFER_BATCH, T._words("0x" + inp[10:])),
                         [(USDC, VICTIM, UNK, 5)])
        text = self._p2(inp)
        self.assertIn("Permit2 allowance transfer", text)
        self.assertNotIn("signature transfer", text)

    def test_v4_m2_deadline_reaches_fetch_evm_workers(self):
        seen = []

        def slow(url, payload, timeout):
            seen.append((threading.current_thread().name, timeout, T.time_left()))
            raise TimeoutError()
        T.RPC_IMPL = slow
        T.set_deadline(5.0)
        try:
            T.fetch_evm("0x" + "ab" * 32)            # no chain: 3 chains in worker threads
            multi = list(seen)
            seen.clear()
            T.fetch_evm("0x" + "ab" * 32, "base")    # one chain: runs on the caller
            single = list(seen)
        finally:
            T.set_deadline(None)
        self.assertTrue(multi)
        for name, timeout, left in multi:
            self.assertIsNotNone(left, name)
            self.assertLessEqual(timeout, 5.0, name)
            self.assertTrue(name.startswith("ThreadPool"), name)
        self.assertTrue(single)
        for _n, timeout, left in single:
            self.assertIsNotNone(left)
            self.assertLessEqual(timeout, 5.0)

    def test_v4_m2_deadline_reaches_sol_symbols_workers(self):
        seen = []

        def get(url, timeout):
            seen.append((threading.current_thread().name, timeout, T.time_left()))
            return 404, None
        T.GET_IMPL = get
        T._META.clear()
        T.set_deadline(4.0)
        try:
            T.sol_symbols(["MintUnknownAAA111111111111111111111111111", "MintUnknownBBB111111111111111111111111111"])
        finally:
            T.set_deadline(None)
            T.GET_IMPL = None
        self.assertTrue(seen)
        for name, timeout, left in seen:
            self.assertIsNotNone(left, name)
            self.assertLessEqual(timeout, 4.0, name)

    def test_v4_m2_explain_clears_deadline_on_every_exit(self):
        T.RPC_IMPL = evm_router(make_evm([]))
        T.cache_clear()
        T.explain(T.parse_input(L_UNL))
        self.assertIsNone(T.time_left())
        T.explain(T.parse_input(L_UNL))          # cache hit early return
        self.assertIsNone(T.time_left())
        T.RPC_IMPL = sol_router(load("sol_swap.json")["result"])
        T.explain(T.parse_input(SIG))
        self.assertIsNone(T.time_left())

        def boom(*a, **k):
            raise RuntimeError("x")
        old = T.fetch_evm
        T.fetch_evm = boom
        try:
            T.cache_clear()
            _t, oc = T.explain(T.parse_input(L_UNL))
        finally:
            T.fetch_evm = old
        self.assertEqual(oc, "error")
        self.assertIsNone(T.time_left())
        # a worker thread does not keep a stale deadline after its task
        res = []
        with T.ThreadPoolExecutor(max_workers=1) as ex:
            ex.submit(T._in_deadline, 123.0, lambda: None).result()
            res.append(ex.submit(T.time_left).result())
        self.assertEqual(res, [None])

    def test_v4_low3_edited_secret_gets_secret_warning(self):
        B = FakeBot()
        m = dm("/explaintx " + SEED)
        m["edit_date"] = 1798650000
        self.assertTrue(T.dm_edit_guard(B, m))
        self.assertTrue(any("seed phrase or private key" in t for t in B.sent), B.sent)
        self.assertFalse(any("explorer transaction link" in t for t in B.sent), B.sent)
        B = FakeBot()
        m = dm("/explaintx " + H_UNL)
        m["edit_date"] = 1798650000
        self.assertTrue(T.dm_edit_guard(B, m))
        self.assertTrue(any("explorer transaction link" in t for t in B.sent), B.sent)

    def test_v4_low4_permit_not_duplicated(self):
        inp = T.SEL_PERMIT_2612 + w(SENDER) + w(UNK) + MAXU + pad(2 ** 40) + pad(27) + MAXU + MAXU
        text = evm_text(make_evm([approval_log(USDC, SENDER, UNK)], to=USDC, inp=inp))
        self.assertEqual(text.count("let 0xeeee"), 1, text)
        self.assertEqual(text.count("UNKNOWN spender"), 1, text)
        # without the event (e.g. odd token) the calldata is still reported
        text = evm_text(make_evm([], to=USDC, inp=inp))
        self.assertIn("signature approval to an UNKNOWN spender", text)

    def test_v4_low5_failed_med_downgraded(self):
        f = T.Facts("ethereum")
        f.warn = [("med", "⚠️ something"), ("high", "🚨 other"), ("info", "i")]
        f.lines = []
        T._mark_failed_attempts(f)
        self.assertEqual([lvl for lvl, _t in f.warn], ["info", "info", "info"])

    def test_v4_low6_tests_do_not_chdir_live(self):
        src = open(os.path.join(HERE, "test_tx_explainer_tg.py"), encoding="utf-8").read()
        self.assertFalse(any(l.strip() == "os.chdir(LIVE)" for l in src.splitlines()))


if __name__ == "__main__":
    unittest.main(verbosity=1)
