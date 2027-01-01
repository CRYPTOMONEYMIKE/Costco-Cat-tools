"""v4 regression tests: strict getTransaction / owner validation, short() hardening,
host_of trailing dot, getProgramAccounts empty account dict, Unicode dots / bare home.arpa."""
from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from phase16_nonce import noncecheck as nc  # noqa: E402
from phase16_nonce import rpc as rpcmod  # noqa: E402
from phase16_nonce import telegram_handler as th  # noqa: E402
from phase16_nonce.rpc import RpcClient, RpcError  # noqa: E402
from phase16_nonce.safety import SYSTEM_PROGRAM, short  # noqa: E402

from test_noncecheck import (  # noqa: E402
    DRAINER, FakeChain, N1, OTHER, W, nonce_acct_value, sig, sys_ix, tx, wallet_value,
)
from test_v3_rpc_validation import MAIN, PUB, RawClient, reply, routed  # noqa: E402


def danger_chain():
    """Wallet W signed an advanceNonce on nonce N1 whose authority is OTHER -> DANGER."""
    chain = FakeChain()
    chain.accounts[W] = wallet_value()
    chain.sigs[W] = [sig("s1")]
    chain.txs["s1"] = tx([(W, True), (OTHER, False)], [
        sys_ix("advanceNonce", {"nonceAccount": N1, "nonceAuthority": OTHER})])
    chain.accounts[N1] = nonce_acct_value(OTHER)
    chain.sigs[N1] = [sig("s1")]
    return chain


def danger_transport(overrides):
    """overrides: {(host_substr, method): result}. Else the DANGER chain answers."""
    chain = danger_chain()

    def tr(url, payload):
        m = json.loads(payload)["method"]
        for (host, method), res in overrides.items():
            if host in url and method == m:
                return reply(res)
        return chain.transport(url, payload)
    return tr


class RawDanger:
    """Bypasses rpc.py validation on the DANGER chain."""

    def __init__(self, overrides):
        self.chain = danger_chain()
        self.overrides = overrides

    def call(self, method, params, deadline=None):
        if method in self.overrides:
            return self.overrides[method]
        return json.loads(self.chain.transport(MAIN, json.dumps({"method": method, "params": params})))["result"]


GOOD_TX = tx([(W, True)], [sys_ix("transfer", {})])

BAD_TXS = [
    None,
    {"transaction": None},
    {"transaction": None, "meta": None},
    "x",
    [],
    5,
    True,
    {},
    {"meta": {}},
    {"transaction": {}},
    {"transaction": {"message": None}},
    {"transaction": {"message": {}}},
    {"transaction": {"message": "x"}},
    {"transaction": {"message": {"instructions": "x"}}},
    {"transaction": {"message": {"instructions": None}}},
    {"transaction": ["AQID", "base64"], "meta": {}},          # unparsed base64
    {"transaction": {"message": {"instructions": []}}, "meta": "x"},
    {"transaction": {"message": {"instructions": []}}, "meta": []},
]


class TestV4Baseline(unittest.TestCase):
    def test_danger_fixture_is_danger(self):
        res = nc.analyze(W, client=danger_chain().client())
        self.assertEqual(res["verdict"], "DANGER")


class TestV4TransactionValidation(unittest.TestCase):
    def test_rpc_rejects_malformed_transactions(self):
        for bad in BAD_TXS:
            with self.subTest(bad=bad):
                c = RpcClient(endpoints=[MAIN], transport=lambda u, p, b=bad: reply(b))
                with self.assertRaises(RpcError) as cm:
                    c.call("getTransaction", ["s1", {}])
                self.assertEqual(cm.exception.code, "bad_response")

    def test_rpc_accepts_parsed_transactions(self):
        good = [GOOD_TX,
                {"transaction": {"message": {"instructions": []}}},                # meta missing
                {"transaction": {"message": {"instructions": []}}, "meta": None}]  # meta null
        for g in good:
            with self.subTest(g=g):
                c = RpcClient(endpoints=[MAIN], transport=lambda u, p, gg=g: reply(gg))
                self.assertEqual(c.call("getTransaction", ["s1", {}]), g)

    def test_malformed_history_tx_never_turns_danger_into_clean(self):
        for bad in BAD_TXS:
            with self.subTest(bad=bad):
                c = RpcClient(endpoints=[MAIN], transport=danger_transport({("mainnet", "getTransaction"): bad}))
                res = nc.analyze(W, client=c)
                out = nc.format_result(res)
                self.assertNotEqual(res.get("verdict"), "NONE_FOUND", (bad, res))
                self.assertTrue(res.get("partial"), (bad, res))
                self.assertEqual(res.get("history_failed"), 1)
                self.assertNotIn("No durable nonce accounts", out)

    def test_malformed_history_tx_fails_over_to_good_host(self):
        for bad in BAD_TXS:
            with self.subTest(bad=bad):
                c = RpcClient(endpoints=[MAIN, PUB], transport=danger_transport({("mainnet", "getTransaction"): bad}))
                res = nc.analyze(W, client=c)
                self.assertEqual(res["verdict"], "DANGER", (bad, res))
                self.assertFalse(res.get("partial"))

    def test_raw_client_malformed_tx_is_partial_not_clean(self):
        for bad in BAD_TXS:
            with self.subTest(bad=bad):
                res = nc.analyze(W, client=RawDanger({"getTransaction": bad}))
                self.assertNotEqual(res.get("verdict"), "NONE_FOUND")
                self.assertTrue(res.get("partial"))

    def test_malformed_creation_tx_marks_detail_partial(self):
        # Wallet W is the authority of nonce N1; N1's oldest (creation) tx comes back malformed.
        for bad in ({"transaction": None}, {"transaction": ["AQID", "base64"]}, {}, {"transaction": {"message": {}}}):
            with self.subTest(bad=bad):
                chain = FakeChain()
                chain.accounts[W] = wallet_value()
                chain.nonce_by_auth[W] = [(N1, W)]
                chain.sigs[N1] = [sig("c1")]
                chain.txs["c1"] = tx([(W, True), (N1, True)], [
                    sys_ix("createAccount", {"source": W, "newAccount": N1}),
                    sys_ix("initializeNonce", {"nonceAccount": N1, "nonceAuthority": W})])
                ok = nc.analyze(W, client=chain.client())
                self.assertFalse(ok.get("partial"), ok)
                c = RpcClient(endpoints=[MAIN], transport=lambda u, p, b=bad: (
                    reply(b) if json.loads(p)["method"] == "getTransaction" else chain.transport(u, p)))
                res = nc.analyze(W, client=c)
                self.assertTrue(res.get("partial"), (bad, res))
                self.assertTrue(any(n.get("detail_error") for n in res["nonce_accounts"]), (bad, res))

    def test_async_handler_malformed_tx_not_clean(self):
        for bad in BAD_TXS:
            with self.subTest(bad=bad):
                c = RpcClient(endpoints=[MAIN, PUB], transport=danger_transport(
                    {("mainnet", "getTransaction"): bad, ("publicnode", "getTransaction"): bad}))
                out = asyncio.run(th.handle_nonce_command_async("/nonce " + W, client=c))
                self.assertIsInstance(out, str)
                self.assertNotIn("No durable nonce accounts", out)


BAD_OWNERS = [{}, {"owner": None}, {"owner": 5}, {"owner": ""}, {"owner": "   "}, {"owner": []},
              {"owner": {}}, {"owner": True}, {"lamports": 1, "data": ["", "base64"]}]


class TestV4AccountOwner(unittest.TestCase):
    def test_rpc_rejects_account_without_valid_owner(self):
        for v in BAD_OWNERS:
            with self.subTest(v=v):
                c = RpcClient(endpoints=[MAIN], transport=lambda u, p, b=v: reply({"value": b}))
                with self.assertRaises(RpcError) as cm:
                    c.call("getAccountInfo", [W, {}])
                self.assertEqual(cm.exception.code, "bad_response")

    def test_rpc_rejects_multiple_accounts_item_without_owner(self):
        for v in BAD_OWNERS:
            with self.subTest(v=v):
                c = RpcClient(endpoints=[MAIN], transport=lambda u, p, b=v: reply({"value": [wallet_value(), b]}))
                with self.assertRaises(RpcError) as cm:
                    c.call("getMultipleAccounts", [[W, N1], {}])
                self.assertEqual(cm.exception.code, "bad_response")

    def test_rpc_accepts_real_accounts_and_null(self):
        for v in (None, wallet_value(), nonce_acct_value(OTHER),
                  {"lamports": 1, "owner": DRAINER, "data": ["", "base64"]}):
            c = RpcClient(endpoints=[MAIN], transport=lambda u, p, b=v: reply({"value": b}))
            self.assertEqual(c.call("getAccountInfo", [W, {}]), {"value": v})

    def test_missing_owner_all_hosts_is_unavailable_not_program_account(self):
        for v in BAD_OWNERS:
            with self.subTest(v=v):
                _, tr = routed({})

                def tr2(url, payload, b=v):
                    if json.loads(payload)["method"] == "getAccountInfo":
                        return reply({"value": b})
                    return tr(url, payload)
                c = RpcClient(endpoints=[MAIN, PUB], transport=tr2)
                res = nc.analyze(W, client=c)
                out = nc.format_result(res)
                self.assertEqual(res["status"], "unavailable")
                self.assertNotEqual(res.get("kind"), "program_account")
                self.assertIn("NOT a clean result", out)

    def test_missing_owner_fails_over_to_good_host(self):
        for v in BAD_OWNERS:
            with self.subTest(v=v):
                c = RpcClient(endpoints=[MAIN, PUB], transport=danger_transport(
                    {("mainnet", "getAccountInfo"): {"value": v}}))
                res = nc.analyze(W, client=c)
                self.assertEqual(res["status"], "ok")
                self.assertEqual(res["verdict"], "DANGER")

    def test_raw_client_missing_owner_guarded(self):
        for v in BAD_OWNERS:
            with self.subTest(v=v):
                res = nc.analyze(W, client=RawClient({"getAccountInfo": {"value": v}}))
                self.assertEqual(res["status"], "unavailable")


class TestV4ShortHardening(unittest.TestCase):
    def test_short_non_string_never_raises(self):
        self.assertEqual(short(None), "")
        self.assertEqual(short(5), "5")
        self.assertEqual(short(123456789012345), "1234…2345")
        for odd in (True, [], {}, ["a"], {"a": 1}, b"abc", 1.5):
            with self.subTest(odd=odd):
                self.assertIsInstance(short(odd), str)

    def test_short_strings_unchanged(self):
        self.assertEqual(short(W, 4), W[:4] + "…" + W[-4:])
        self.assertEqual(short("abc"), "abc")

    def test_format_result_with_non_string_owner_never_raises(self):
        for owner in (5, [], {}, True, 1.5):
            for kind in ("program_account", "reassigned", "wallet"):
                with self.subTest(owner=owner, kind=kind):
                    res = {"status": "ok", "address": W, "kind": kind, "owner_program": owner,
                           "verdict": "TAKEOVER" if kind == "reassigned" else "NONE_FOUND",
                           "errors": [], "nonce_accounts": [], "signed_nonce_txs": []}
                    out = nc.format_result(res)
                    self.assertIsInstance(out, str)

    def test_format_result_odd_result_never_raises(self):
        for res in (None, [], "x", {"status": "ok"}, {"status": "ok", "address": W, "nonce_accounts": [None]}):
            with self.subTest(res=res):
                self.assertIsInstance(nc.format_result(res), str)

    def test_async_handler_non_string_owner(self):
        for v in ({"owner": 5}, {"owner": []}):
            with self.subTest(v=v):
                _, tr = routed({})

                def tr2(url, payload, b=v):
                    if json.loads(payload)["method"] == "getAccountInfo":
                        return reply({"value": b})
                    return tr(url, payload)
                c = RpcClient(endpoints=[MAIN, PUB], transport=tr2)
                out = asyncio.run(th.handle_nonce_command_async("/nonce " + W, client=c))
                self.assertIn("NOT a clean result", out)
                # raw client path (rpc validation bypassed)
                out2 = asyncio.run(th.handle_nonce_command_async(
                    "/nonce " + W, client=RawClient({"getAccountInfo": {"value": v}})))
                self.assertIn("NOT a clean result", out2)


class TestV4LowNotes(unittest.TestCase):
    def test_host_of_strips_trailing_dot(self):
        self.assertEqual(RpcClient.host_of("https://solana-rpc.publicnode.com./x"), "solana-rpc.publicnode.com")
        self.assertEqual(RpcClient.host_of(PUB), "solana-rpc.publicnode.com")
        self.assertEqual(RpcClient.host_of("https://SOLANA-RPC.PUBLICNODE.COM"), "solana-rpc.publicnode.com")

    def test_publicnode_trailing_dot_empty_history_not_trusted(self):
        dot = "https://solana-rpc.publicnode.com."
        for bad in (None, []):
            with self.subTest(bad=bad):
                c = RpcClient(endpoints=[dot], transport=lambda u, p, b=bad: reply(b))
                with self.assertRaises(RpcError):
                    c.call("getSignaturesForAddress", [W, {}])
        c = RpcClient(endpoints=[dot], transport=lambda u, p: reply(None))
        with self.assertRaises(RpcError):
            c.call("getTransaction", ["s1", {}])

    def test_gpa_empty_or_ownerless_account_is_bad_response(self):
        for acct in ({}, {"lamports": 1}, {"owner": None}, {"owner": 5}, {"owner": ""}):
            with self.subTest(acct=acct):
                c = RpcClient(endpoints=[MAIN], transport=lambda u, p, a=acct: reply([{"pubkey": N1, "account": a}]))
                with self.assertRaises(RpcError) as cm:
                    c.call("getProgramAccounts", [SYSTEM_PROGRAM, {}])
                self.assertEqual(cm.exception.code, "bad_response")

    def test_gpa_valid_items_accepted(self):
        good = [{"pubkey": N1, "account": nonce_acct_value(OTHER)}]
        c = RpcClient(endpoints=[MAIN], transport=lambda u, p: reply(good))
        self.assertEqual(c.call("getProgramAccounts", [SYSTEM_PROGRAM, {}]), good)
        c = RpcClient(endpoints=[MAIN], transport=lambda u, p: reply([]))
        self.assertEqual(c.call("getProgramAccounts", [SYSTEM_PROGRAM, {}]), [])

    def test_gpa_empty_account_dict_is_partial_not_notice(self):
        for acct in ({}, {"lamports": 1}, {"owner": None}):
            with self.subTest(acct=acct):
                item = [{"pubkey": N1, "account": acct}]
                _, tr = routed({("mainnet", "getProgramAccounts"): item})
                res = nc.analyze(W, client=RpcClient(endpoints=[MAIN], transport=tr))
                self.assertTrue(res.get("partial"))
                self.assertFalse(res.get("authority_lookup_ok"))
                self.assertNotEqual(res.get("verdict"), "NOTICE")
                res2 = nc.analyze(W, client=RawClient({"getProgramAccounts": item}))
                self.assertTrue(res2.get("partial"))
                self.assertFalse(res2.get("authority_lookup_ok"))

    def test_unicode_dots_normalized(self):
        for dot in ("\u3002", "\uff0e", "\uff61"):
            for h in (f"localhost{dot}", f"x{dot}local", f"a{dot}home{dot}arpa", f"home{dot}arpa"):
                with self.subTest(h=h):
                    self.assertTrue(rpcmod.is_local_hostname(h))
                    self.assertFalse(rpcmod._host_ok(f"https://{h}", {h}))
            env = {"SOLANA_NONCE_RPC_EXTRA_HOSTS": f"localhost{dot},a{dot}local,ok{dot}example{dot}com"}
            self.assertEqual(rpcmod.env_extra_hosts(env), {"ok.example.com"})

    def test_bare_home_arpa_blocked(self):
        for h in ("home.arpa", "HOME.ARPA", "home.arpa.", "x.home.arpa"):
            with self.subTest(h=h):
                self.assertTrue(rpcmod.is_local_hostname(h))
                self.assertFalse(rpcmod._host_ok(f"https://{h}", {h}))
        self.assertEqual(rpcmod.env_extra_hosts({"SOLANA_NONCE_RPC_EXTRA_HOSTS": "home.arpa,ok.example.com"}),
                         {"ok.example.com"})

    def test_normal_hosts_still_allowed(self):
        self.assertTrue(rpcmod._host_ok(MAIN))
        self.assertTrue(rpcmod._host_ok("https://api.mainnet-beta.solana.com."))
        self.assertTrue(rpcmod._host_ok("https://ok.example.com", {"ok.example.com"}))
        self.assertFalse(rpcmod.is_local_hostname("home.arpa.example.com"))


if __name__ == "__main__":
    unittest.main()
