"""v3 regression tests: RPC reply-shape validation, local-host blocking, deadline clamp, DANGER copy."""
from __future__ import annotations

import asyncio
import json
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from phase16_nonce import noncecheck as nc  # noqa: E402
from phase16_nonce import rpc as rpcmod  # noqa: E402
from phase16_nonce import telegram_handler as th  # noqa: E402
from phase16_nonce.rpc import RpcClient, RpcError  # noqa: E402
from phase16_nonce.safety import SYSTEM_PROGRAM  # noqa: E402

from test_noncecheck import (  # noqa: E402
    FakeChain, N1, OTHER, W, nonce_acct_value, sig, sys_ix, tx, wallet_value,
)

MAIN = "https://api.mainnet-beta.solana.com"
PUB = "https://solana-rpc.publicnode.com"
MISSING = object()


def reply(result):
    if result is MISSING:
        return json.dumps({"jsonrpc": "2.0", "id": 1}).encode()
    return json.dumps({"jsonrpc": "2.0", "id": 1, "result": result}).encode()


def routed(overrides):
    """overrides: {(host_substr, method): result}. Everything else goes to a normal FakeChain."""
    chain = FakeChain()
    chain.accounts[W] = wallet_value()
    chain.sigs[W] = [sig("s1")]
    chain.txs["s1"] = tx([(W, True)], [sys_ix("transfer", {})])

    def tr(url, payload):
        m = json.loads(payload)["method"]
        for (host, method), res in overrides.items():
            if host in url and method == m:
                return reply(res)
        return chain.transport(url, payload)
    return chain, tr


class RawClient:
    """Bypasses rpc.py validation, to prove noncecheck.py guards bad shapes on its own."""

    def __init__(self, overrides):
        self.chain, self.tr = routed({})
        self.overrides = overrides

    def call(self, method, params, deadline=None):
        if method in self.overrides:
            return self.overrides[method]
        return json.loads(self.chain.transport(MAIN, json.dumps({"method": method, "params": params})))["result"]


def clean_words(out):
    low = out.lower()
    return "nothing" in low or "no durable" in low or "clean" in low


class TestV3SignaturesNull(unittest.TestCase):
    BAD = [None, {}, "abc", 5, True]

    def _run(self, endpoints, overrides):
        _, tr = routed(overrides)
        c = RpcClient(endpoints=endpoints, transport=tr)
        res = nc.analyze(W, client=c)
        return res, nc.format_result(res)

    def test_publicnode_null_history_fails_over_not_clean(self):
        for bad in self.BAD + [[]]:
            with self.subTest(bad=bad):
                res, out = self._run([MAIN, PUB], {("mainnet", "getSignaturesForAddress"): {"error": 1} and None,
                                                  ("publicnode", "getSignaturesForAddress"): bad})
                # mainnet errored (result missing via None => bad_response) -> publicnode null/[] must not be trusted
                self.assertTrue(res.get("partial"), (bad, res))
                self.assertNotEqual(res.get("verdict"), "NONE_FOUND")

    def test_publicnode_only_null_history_is_partial(self):
        for bad in self.BAD + [[]]:
            with self.subTest(bad=bad):
                res, out = self._run([PUB], {("publicnode", "getSignaturesForAddress"): bad})
                self.assertTrue(res.get("partial"))
                self.assertNotEqual(res.get("verdict"), "NONE_FOUND")

    def test_normal_host_null_or_nonlist_is_bad_response_and_fails_over(self):
        for bad in self.BAD:
            with self.subTest(bad=bad):
                c = RpcClient(endpoints=[MAIN], transport=lambda u, p, b=bad: reply(b))
                with self.assertRaises(RpcError) as cm:
                    c.call("getSignaturesForAddress", [W, {}])
                self.assertEqual(cm.exception.code, "bad_response")
                res, out = self._run([MAIN, PUB], {("mainnet", "getSignaturesForAddress"): bad})
                # publicnode serves the real (empty) list here? FakeChain returns [] for W? No: sigs W has s1.
                self.assertEqual(res["history_scanned"], 1)
                self.assertFalse(res.get("partial"))

    def test_normal_host_empty_list_is_valid(self):
        c = RpcClient(endpoints=[MAIN], transport=lambda u, p: reply([]))
        self.assertEqual(c.call("getSignaturesForAddress", [W, {}]), [])

    def test_signature_items_must_be_dicts_with_signature(self):
        for bad in (["abc"], [{"no_sig": 1}], [None], [["x"]]):
            with self.subTest(bad=bad):
                c = RpcClient(endpoints=[MAIN], transport=lambda u, p, b=bad: reply(b))
                with self.assertRaises(RpcError) as cm:
                    c.call("getSignaturesForAddress", [W, {}])
                self.assertEqual(cm.exception.code, "bad_response")


class TestV3AccountInfo(unittest.TestCase):
    BAD = [None, [], {}, {"context": {}}, {"value": "x"}, {"value": []}, "str", 3]

    def test_rpc_rejects_malformed_account_info(self):
        for bad in self.BAD:
            with self.subTest(bad=bad):
                c = RpcClient(endpoints=[MAIN], transport=lambda u, p, b=bad: reply(b))
                with self.assertRaises(RpcError) as cm:
                    c.call("getAccountInfo", [W, {}])
                self.assertEqual(cm.exception.code, "bad_response")

    def test_valid_account_info(self):
        for good in ({"value": None}, {"value": wallet_value()}):
            c = RpcClient(endpoints=[MAIN], transport=lambda u, p, g=good: reply(g))
            self.assertEqual(c.call("getAccountInfo", [W, {}]), good)

    def test_malformed_account_info_all_hosts_is_unavailable_not_clean(self):
        for bad in self.BAD:
            with self.subTest(bad=bad):
                _, tr = routed({"": None})  # placeholder
                def tr2(url, payload, b=bad):
                    if json.loads(payload)["method"] == "getAccountInfo":
                        return reply(b)
                    return tr(url, payload)
                c = RpcClient(endpoints=[MAIN, PUB], transport=tr2)
                res = nc.analyze(W, client=c)
                self.assertEqual(res["status"], "unavailable")
                self.assertNotEqual(res.get("verdict"), "NONE_FOUND")

    def test_malformed_account_info_fails_over_to_good_host(self):
        _, tr = routed({("mainnet", "getAccountInfo"): None})
        c = RpcClient(endpoints=[MAIN, PUB], transport=tr)
        res = nc.analyze(W, client=c)
        self.assertEqual(res["status"], "ok")
        self.assertTrue(res["exists"])

    def test_raw_client_malformed_account_info_guarded(self):
        for bad in self.BAD:
            with self.subTest(bad=bad):
                res = nc.analyze(W, client=RawClient({"getAccountInfo": bad}))
                self.assertEqual(res["status"], "unavailable")


class TestV3MalformedShapes(unittest.TestCase):
    CASES = {
        "getSignaturesForAddress": [None, {}, "x", 1, ["s"], [None], [{"signature": 5}]],
        "getProgramAccounts": [None, {}, "x", [None], [{"pubkey": N1}], [{"pubkey": 1, "account": {}}],
                                [{"pubkey": N1, "account": None}]],
        "getMultipleAccounts": [None, [], {}, {"value": None}, {"value": "x"}, {"value": ["x"]}, {"value": [[]]}],
        "getTransaction": ["x", [], 5, True, {}],
    }

    def test_rpc_validates_each_method(self):
        for method, bads in self.CASES.items():
            for bad in bads:
                with self.subTest(method=method, bad=bad):
                    c = RpcClient(endpoints=[MAIN], transport=lambda u, p, b=bad: reply(b))
                    with self.assertRaises(RpcError) as cm:
                        c.call(method, [W, {}])
                    self.assertIn(cm.exception.code, ("bad_response",))

    def _history_client(self, overrides_by_host_method):
        _, tr = routed(overrides_by_host_method)
        return RpcClient(endpoints=[MAIN], transport=tr)

    def test_malformed_history_never_crashes_and_not_clean(self):
        for bad in self.CASES["getSignaturesForAddress"]:
            with self.subTest(bad=bad):
                res = nc.analyze(W, client=self._history_client({("mainnet", "getSignaturesForAddress"): bad}))
                self.assertTrue(res.get("partial"))
                self.assertNotEqual(res.get("verdict"), "NONE_FOUND")

    def test_malformed_program_accounts_is_partial(self):
        for bad in self.CASES["getProgramAccounts"]:
            with self.subTest(bad=bad):
                res = nc.analyze(W, client=self._history_client({("mainnet", "getProgramAccounts"): bad}))
                self.assertTrue(res.get("partial"))
                self.assertFalse(res.get("authority_lookup_ok"))

    def test_malformed_transactions_counted_as_failed(self):
        for bad in self.CASES["getTransaction"]:
            with self.subTest(bad=bad):
                res = nc.analyze(W, client=self._history_client({("mainnet", "getTransaction"): bad}))
                self.assertEqual(res["history_failed"], 1)
                self.assertTrue(res.get("partial"))

    def _linked_chain_client(self, multi):
        chain = FakeChain()
        chain.accounts[W] = wallet_value()
        chain.sigs[W] = [sig("s1")]
        chain.txs["s1"] = tx([(W, True), (OTHER, False)], [
            sys_ix("advanceNonce", {"nonceAccount": N1, "nonceAuthority": OTHER})])
        chain.accounts[N1] = nonce_acct_value(OTHER)

        def tr(url, payload):
            if json.loads(payload)["method"] == "getMultipleAccounts":
                return reply(multi)
            return chain.transport(url, payload)
        return RpcClient(endpoints=[MAIN], transport=tr), chain

    def test_malformed_multiple_accounts_is_partial_not_crash(self):
        for bad in self.CASES["getMultipleAccounts"] + [{"value": []}]:
            with self.subTest(bad=bad):
                c, _ = self._linked_chain_client(bad)
                res = nc.analyze(W, client=c)
                self.assertTrue(res.get("partial"), (bad, res))
                self.assertNotEqual(res.get("verdict"), "NONE_FOUND")

    def test_async_handler_survives_malformed_replies(self):
        async def go(c, text):
            return await th.handle_nonce_command_async(text, client=c)
        for method in ("getAccountInfo", "getSignaturesForAddress", "getProgramAccounts",
                       "getMultipleAccounts", "getTransaction"):
            for bad in self.CASES.get(method, [None, [], {}, "x"]):
                with self.subTest(method=method, bad=bad):
                    _, tr = routed({("mainnet", method): bad, ("publicnode", method): bad})
                    c = RpcClient(endpoints=[MAIN, PUB], transport=tr)
                    out = asyncio.run(go(c, "/nonce " + W))
                    self.assertIsInstance(out, str)

    def test_raw_client_odd_shapes_never_crash(self):
        odd = [None, [], {}, "x", 5, [None], ["s"], {"value": "x"}, {"value": ["x"]}, {"value": None},
               {"transaction": "x", "meta": []}, {"transaction": {"message": {"instructions": "x",
                "accountKeys": [None, 5, {"pubkey": 1}]}}}, {"value": {"owner": SYSTEM_PROGRAM, "data": {"program": "nonce", "parsed": "x"}}}]
        for method in ("getAccountInfo", "getSignaturesForAddress", "getProgramAccounts",
                       "getMultipleAccounts", "getTransaction"):
            for bad in odd:
                with self.subTest(method=method, bad=bad):
                    res = nc.analyze(W, client=RawClient({method: bad}))
                    out = nc.format_result(res)
                    self.assertIsInstance(out, str)
                    if method in ("getAccountInfo",) and not (isinstance(bad, dict) and "value" in bad and (bad["value"] is None or isinstance(bad["value"], dict))):
                        self.assertEqual(res["status"], "unavailable")


class TestV3LocalHosts(unittest.TestCase):
    def test_env_extra_hosts_block_local_names(self):
        env = {"SOLANA_NONCE_RPC_EXTRA_HOSTS":
               "localhost.localdomain,LOCALHOST.LOCALDOMAIN.,foo.local,bar.localhost,localhost,rpc.localdomain,ok.example.com"}
        self.assertEqual(rpcmod.env_extra_hosts(env), {"ok.example.com"})

    def test_host_ok_rejects_local_even_if_explicitly_allowed(self):
        for h in ("localhost.localdomain", "x.local", "x.localhost", "localhost"):
            with self.subTest(h=h):
                self.assertFalse(rpcmod._host_ok(f"https://{h}", {h}))
        self.assertTrue(rpcmod._host_ok("https://ok.example.com", {"ok.example.com"}))


class TestV3DeadlineClamp(unittest.TestCase):
    def _capture(self, remaining, timeout=12):
        seen = []
        c = RpcClient(endpoints=[MAIN], timeout=timeout,
                      transport=lambda u, p: reply({"value": 1}))

        def fake_post(url, payload, call_timeout=None):
            seen.append(call_timeout)
            return reply({"value": 1})
        c._post = fake_post
        base = 1000.0
        with mock.patch.object(rpcmod.time, "monotonic", return_value=base):
            try:
                c.call("getBalance", [W], deadline=base + remaining)
                err = None
            except RpcError as e:
                err = e
        return seen, err

    def test_small_remainder_not_bumped_up(self):
        seen, err = self._capture(0.35)
        self.assertIsNone(err)
        self.assertAlmostEqual(seen[0], 0.35, places=6)

    def test_never_exceeds_remaining(self):
        for rem in (0.25, 0.5, 1.0, 5.0, 30.0):
            with self.subTest(rem=rem):
                seen, err = self._capture(rem)
                self.assertLessEqual(seen[0], rem)
                self.assertEqual(seen[0], min(12, rem))

    def test_exhausted_budget_fails_cleanly(self):
        for rem in (0.19, 0.1, 0.0, -5.0):
            with self.subTest(rem=rem):
                seen, err = self._capture(rem)
                self.assertEqual(seen, [])
                self.assertEqual(err.code, "timeout")


class TestV3DangerCopy(unittest.TestCase):
    def test_authorize_danger_copy_does_not_say_used(self):
        chain = FakeChain()
        chain.accounts[W] = wallet_value()
        chain.sigs[W] = [sig("auth1")]
        chain.txs["auth1"] = tx([(W, True)], [
            sys_ix("authorizeNonce", {"nonceAccount": N1, "nonceAuthority": W, "newAuthorized": OTHER})])
        chain.accounts[N1] = nonce_acct_value(OTHER)
        res = nc.analyze(W, client=chain.client())
        out = nc.format_result(res)
        self.assertEqual(res["verdict"], "DANGER")
        self.assertNotIn("nonce account this wallet used", out)
        self.assertIn("HANDED CONTROL", out)

    def test_used_nonce_danger_copy_still_says_used(self):
        chain = FakeChain()
        chain.accounts[W] = wallet_value()
        chain.sigs[W] = [sig("s1")]
        chain.txs["s1"] = tx([(W, True), (OTHER, False)], [
            sys_ix("advanceNonce", {"nonceAccount": N1, "nonceAuthority": OTHER})])
        chain.accounts[N1] = nonce_acct_value(OTHER)
        res = nc.analyze(W, client=chain.client())
        out = nc.format_result(res)
        self.assertEqual(res["verdict"], "DANGER")
        self.assertIn("nonce account this wallet used", out)


if __name__ == "__main__":
    unittest.main()
