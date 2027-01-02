"""Unit tests for the Token-Account Hijack Check (offline, mocked RPC)."""
import base64
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hijackcheck import check, demos, inputs, net, render, scan  # noqa: E402

ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58(b):
    n = int.from_bytes(b, "big")
    s = ""
    while n:
        n, r = divmod(n, 58)
        s = ALPH[r] + s
    return s


def addr(tag):
    return b58(hashlib.sha256(("unit-" + tag).encode()).digest())


W, THIEF, PDA, PROG = addr("w"), addr("thief"), addr("pda"), addr("prog")
TA = [addr("ta%d" % i) for i in range(4)]
MINT = addr("mint")


def raw(slot, ins, pre_tb=(), post_tb=(), keys=None, failed=False, inner=()):
    keys = keys or [W]
    return {"slot": slot, "blockTime": 1798200000 + slot,
            "meta": {"err": {"x": 1} if failed else None, "fee": 5000,
                     "preTokenBalances": list(pre_tb), "postTokenBalances": list(post_tb),
                     "innerInstructions": [{"index": 0, "instructions": list(inner)}] if inner else []},
            "transaction": {"message": {"accountKeys": [{"pubkey": k, "signer": k == W} for k in keys],
                                        "instructions": list(ins)}}}


def tb(keys, acct, owner, amt, mint=MINT):
    return {"accountIndex": keys.index(acct), "owner": owner, "mint": mint, "uiTokenAmount": {"uiAmountString": str(amt)}}


def set_owner(acct, authority, new):
    return {"program": "spl-token", "programId": scan.SPL_TOKEN_PROGRAM, "parsed": {
        "type": "setAuthority", "info": {"account": acct, "authority": authority, "authorityType": "accountOwner",
                                         "newAuthority": new}}}


def set_close(acct, authority, new):
    return {"program": "spl-token", "programId": scan.SPL_TOKEN_PROGRAM, "parsed": {
        "type": "setAuthority", "info": {"account": acct, "authority": authority, "authorityType": "closeAccount",
                                         "newAuthority": new}}}


def assign(acct, owner):
    return {"program": "system", "programId": scan.SYSTEM_PROGRAM, "parsed": {
        "type": "assign", "info": {"account": acct, "owner": owner}}}


def close(acct, by):
    return {"program": "spl-token", "programId": scan.SPL_TOKEN_PROGRAM, "parsed": {
        "type": "closeAccount", "info": {"account": acct, "destination": by, "owner": by}}}


def transfer(src, auth):
    return {"program": "spl-token", "programId": scan.SPL_TOKEN_PROGRAM, "parsed": {
        "type": "transfer", "info": {"source": src, "destination": addr("dst"), "authority": auth, "amount": "5"}}}


def tok_acct(owner, amount="10", delegate=None, close_auth=None, state="initialized", delegated="5"):
    info = {"mint": MINT, "owner": owner, "state": state, "tokenAmount": {"uiAmountString": amount}}
    if delegate:
        info["delegate"] = delegate
        info["delegatedAmount"] = {"uiAmountString": delegated}
    if close_auth:
        info["closeAuthority"] = close_auth
    return {"account": {"owner": scan.SPL_TOKEN_PROGRAM, "data": {"parsed": {"type": "account", "info": info}}}}


class World:
    def __init__(self):
        self.txs = {}
        self.wallet_owner = scan.SYSTEM_PROGRAM
        self.wallet_exists = True
        self.wallet_data = ["", "base64"]
        self.kind = "wallet"
        self.token_accounts = []
        self.accounts = {}
        self.fail = set()
        self.calls = []

    def rpc(self, method, params):
        self.calls.append(method)
        if method in self.fail:
            raise net.RpcError("all endpoints failed", True)
        if method == "getAccountInfo":
            if not self.wallet_exists:
                return {"value": None}
            if self.kind == "mint":
                return {"value": {"owner": scan.SPL_TOKEN_PROGRAM, "lamports": 1,
                                  "data": {"parsed": {"type": "mint"}}}}
            return {"value": {"owner": self.wallet_owner, "lamports": 5, "executable": False, "data": self.wallet_data}}
        if method == "getSignaturesForAddress":
            return sorted([{"signature": s, "slot": r["slot"], "blockTime": r["blockTime"], "err": None}
                           for s, r in self.txs.items()], key=lambda r: -r["slot"])
        if method == "getTransaction":
            return self.txs.get(params[0])
        if method == "getTokenAccountsByOwner":
            if params[1]["programId"] == scan.SPL_TOKEN_PROGRAM:
                return {"value": list(self.token_accounts)}
            return {"value": []}
        if method == "getMultipleAccounts":
            return {"value": [self.accounts.get(a) for a in params[0]]}
        raise net.RpcError("unexpected " + method)


def token_state(owner, amt="10"):
    return {"owner": scan.SPL_TOKEN_PROGRAM, "data": {"parsed": {"type": "account", "info": {
        "owner": owner, "mint": MINT, "tokenAmount": {"uiAmountString": amt}}}}}


def system_wallet():
    return {"owner": scan.SYSTEM_PROGRAM, "executable": False, "data": ["", "base64"]}


def program_pda():
    return {"owner": PROG, "executable": False, "data": ["AAAA", "base64"]}


class TestDemos(unittest.TestCase):
    def test_demo_hijacked(self):
        rep = demos.demo_report("hijacked")
        self.assertEqual(rep["verdict"], "hijacked")
        self.assertEqual(len(rep["hijacked"]), 3)
        text = render.render_report(rep, demo=True)
        self.assertIn("HIJACKED", text)
        self.assertIn("brand-new wallet", text)
        self.assertIn("/firstaid", text)
        self.assertIn("DEMO", text)

    def test_demo_watch(self):
        rep = demos.demo_report("watch")
        self.assertEqual(rep["verdict"], "watch")
        self.assertIn("CHECK THIS", render.render_report(rep, demo=True))

    def test_demo_clean(self):
        rep = demos.demo_report("clean")
        self.assertEqual(rep["verdict"], "clean")
        self.assertIn("NO HIJACK SIGNS", render.render_report(rep, demo=True))

    def test_demo_commands(self):
        for arg, want in (("demo hijacked", "HIJACKED"), ("demo watch", "CHECK THIS"), ("demo clean", "NO HIJACK SIGNS"),
                          ("demo delegate", "CHECK THIS"), ("demo assign", "HIJACKED")):
            text, secret = check.run(arg)
            self.assertFalse(secret)
            self.assertIn(want, text, arg)
        self.assertIn("demo hijacked", check.run("demo")[0])
        self.assertIn("demo hijacked", check.run("demo nope")[0])
        self.assertIn("/hijackcheck <public wallet address>", check.run("")[0])


class TestInputs(unittest.TestCase):
    def test_wallet_and_links(self):
        self.assertEqual(inputs.parse_input(W)["kind"], "address")
        for link in ("https://solscan.io/account/" + W, "https://explorer.solana.com/address/" + W,
                     "solscan.io/account/" + W, "https://solana.fm/address/" + W + "?cluster=mainnet"):
            p = inputs.parse_input(link)
            self.assertEqual((p["kind"], p.get("address")), ("address", W), link)

    def test_invalid(self):
        self.assertEqual(inputs.parse_input("hello there")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("https://example.com/claim")["kind"], "invalid")
        self.assertIn("/hijackcheck", inputs.INVALID_MESSAGE)

    def test_secrets(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        kp = base64.b64encode(bytes(range(64))).decode()
        plus = None
        for i in range(3000):
            cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
            if "+" in cand and "/" in cand:
                plus = cand
                break
        self.assertIsNotNone(plus)
        for s in (seed, ",".join(seed.split()), kp, "a3" * 32, "https://solscan.io/account/" + kp,
                  "https://solscan.io/account/" + plus, "https://solscan.io/account/" + plus.replace("/", "%2F"),
                  "https://solscan.io/account/" + plus.replace("+", "%2B")):
            self.assertEqual(inputs.parse_input(s)["kind"], "secret", s[:20])
            text, secret = check.run(s)
            self.assertTrue(secret)
            self.assertIn("STOP", text)
            self.assertNotIn(s[:20], text)

    def test_guard_identical_to_sweeper(self):
        from pathlib import Path
        for f in ("secret_guard.py", "web_secrets.py"):
            a = hashlib.sha256(Path("/workspace/tools/hijack-check/hijackcheck/" + f).read_bytes()).hexdigest()
            b = hashlib.sha256(Path("/workspace/tools/sweeper-check/sweepercheck/" + f).read_bytes()).hexdigest()
            self.assertEqual(a, b, f)


class TestScan(unittest.TestCase):
    def run_world(self, w):
        return scan.scan_wallet(W, w.rpc)

    def test_clean(self):
        w = World()
        keys = [W, TA[0]]
        w.txs["s1"] = raw(10, [close(TA[0], W)], keys=keys)
        w.token_accounts = [tok_acct(W)]
        rep = self.run_world(w)
        self.assertEqual(rep["verdict"], "clean")
        self.assertEqual(rep["self_closed"], 1)

    def test_hijack_three_accounts(self):
        w = World()
        keys = [W] + TA[:3]
        inner = [set_owner(a, W, THIEF) for a in TA[:3]]
        w.txs["s1"] = raw(10, [], pre_tb=[tb(keys, a, W, 100) for a in TA[:3]], keys=keys, inner=inner)
        w.txs["s2"] = raw(20, [transfer(TA[0], THIEF)], pre_tb=[tb(keys, TA[0], THIEF, 100)], keys=keys)
        w.accounts = {TA[0]: token_state(THIEF, "0"), TA[1]: token_state(THIEF, "100"), TA[2]: None,
                      THIEF: system_wallet()}
        rep = self.run_world(w)
        self.assertEqual(rep["verdict"], "hijacked")
        self.assertEqual(len(rep["hijacked"]), 3)
        self.assertEqual(rep["same_new_owner"], 3)
        by = {h["account"]: h for h in rep["hijacked"]}
        self.assertEqual(by[TA[2]]["now"], "closed")
        self.assertEqual(by[TA[0]]["moved_after"], 1)
        text = render.render_report(rep)
        self.assertIn("HIJACKED", text)
        self.assertIn("same new owner controls 3", text)
        self.assertNotIn(W, text)

    def test_noop_same_owner_ignored(self):
        w = World()
        keys = [W, TA[0]]
        w.txs["s1"] = raw(10, [set_owner(TA[0], W, W)], pre_tb=[tb(keys, TA[0], W, 5)], keys=keys)
        self.assertEqual(self.run_world(w)["verdict"], "clean")

    def test_other_peoples_accounts_ignored(self):
        w = World()
        other = addr("other")
        keys = [W, TA[0]]
        w.txs["s1"] = raw(10, [set_owner(TA[0], other, THIEF)], pre_tb=[tb(keys, TA[0], other, 5)], keys=keys)
        self.assertEqual(self.run_world(w)["verdict"], "clean")

    def test_failed_tx_ignored(self):
        w = World()
        keys = [W, TA[0]]
        w.txs["s1"] = raw(10, [set_owner(TA[0], W, THIEF)], pre_tb=[tb(keys, TA[0], W, 5)], keys=keys, failed=True)
        self.assertEqual(self.run_world(w)["verdict"], "clean")

    def test_returned_to_wallet_is_watch(self):
        w = World()
        keys = [W, TA[0]]
        w.txs["s1"] = raw(10, [set_owner(TA[0], W, THIEF)], pre_tb=[tb(keys, TA[0], W, 5)], keys=keys)
        w.accounts = {TA[0]: token_state(W, "5"), THIEF: system_wallet()}
        rep = self.run_world(w)
        self.assertEqual(rep["verdict"], "watch")
        self.assertEqual(len(rep["recovered"]), 1)

    def test_program_pda_new_owner_is_watch_not_hijack(self):
        w = World()
        keys = [W, TA[0]]
        w.txs["s1"] = raw(10, [set_owner(TA[0], W, PDA)], pre_tb=[tb(keys, TA[0], W, 5)], keys=keys)
        w.accounts = {TA[0]: token_state(PDA, "5"), PDA: program_pda()}
        rep = self.run_world(w)
        self.assertEqual(rep["verdict"], "watch")
        self.assertEqual(len(rep["program_owned"]), 1)
        self.assertIn("program", render.render_report(rep))

    def test_wallet_assign_takeover(self):
        w = World()
        w.wallet_owner = PROG
        w.txs["s1"] = raw(10, [assign(W, PROG)], keys=[W])
        rep = self.run_world(w)
        self.assertEqual(rep["verdict"], "hijacked")
        self.assertTrue(rep["wallet_takeover"])
        self.assertIn("wallet account itself", render.render_report(rep))

    def test_assign_of_other_accounts_ignored(self):
        w = World()
        keys = [W, TA[0]]
        w.txs["s1"] = raw(10, [assign(TA[0], scan.SPL_TOKEN_PROGRAM)], keys=keys)
        self.assertEqual(self.run_world(w)["verdict"], "clean")

    def test_assign_then_back_to_system_is_watch(self):
        w = World()
        w.txs["s1"] = raw(10, [assign(W, PROG)], keys=[W])
        w.txs["s2"] = raw(20, [assign(W, scan.SYSTEM_PROGRAM)], keys=[W])
        self.assertEqual(self.run_world(w)["verdict"], "watch")

    def test_program_account_with_data_not_called_hijack(self):
        w = World()
        w.wallet_owner = PROG
        w.wallet_data = ["AAAABBBB", "base64"]
        rep = self.run_world(w)
        self.assertNotEqual(rep["verdict"], "hijacked")
        self.assertEqual(rep["wallet_program_note"], PROG)

    def test_delegate_is_watch(self):
        w = World()
        w.token_accounts = [tok_acct(W, delegate=THIEF)]
        rep = self.run_world(w)
        self.assertEqual(rep["verdict"], "watch")
        self.assertEqual(len(rep["delegates"]), 1)

    def test_zero_delegated_amount_ignored(self):
        w = World()
        w.token_accounts = [tok_acct(W, delegate=THIEF, delegated="0")]
        self.assertEqual(self.run_world(w)["verdict"], "clean")

    def test_foreign_close_authority_is_note_only(self):
        w = World()
        keys = [W, TA[0]]
        w.token_accounts = [tok_acct(W, close_auth=THIEF)]
        w.txs["s1"] = raw(10, [set_close(TA[0], W, THIEF)], pre_tb=[tb(keys, TA[0], W, 5)], keys=keys)
        rep = self.run_world(w)
        self.assertEqual(rep["verdict"], "clean")
        self.assertEqual(len(rep["closes"]), 1)
        self.assertIn("close authority", render.render_report(rep))

    def test_history_failure_never_green(self):
        w = World()
        w.fail.add("getSignaturesForAddress")
        rep = self.run_world(w)
        self.assertEqual(rep["verdict"], "unknown")
        self.assertIn("COULD NOT CHECK", render.render_report(rep))

    def test_token_accounts_failure_never_green(self):
        w = World()
        w.fail.add("getTokenAccountsByOwner")
        self.assertEqual(self.run_world(w)["verdict"], "unknown")

    def test_account_states_failure_never_green(self):
        w = World()
        keys = [W, TA[0]]
        w.txs["s1"] = raw(10, [set_owner(TA[0], W, THIEF)], pre_tb=[tb(keys, TA[0], W, 5)], keys=keys)
        w.fail.add("getMultipleAccounts")
        rep = self.run_world(w)
        self.assertEqual(rep["verdict"], "hijacked")  # the history itself proves the handover

    def test_rpc_down_friendly(self):
        w = World()
        w.fail.add("getAccountInfo")
        text, secret = check.run(W, w.rpc)
        self.assertFalse(secret)
        self.assertIn("COULD NOT CHECK", text)

    def test_mint_not_wallet(self):
        w = World()
        w.kind = "mint"
        self.assertIn("not a wallet", check.run(W, w.rpc)[0])

    def test_missing_wallet_ok(self):
        w = World()
        w.wallet_exists = False
        rep = self.run_world(w)
        self.assertEqual(rep["verdict"], "clean")
        self.assertIn("not on Solana", render.render_report(rep))

    def test_only_read_only_methods(self):
        w = World()
        keys = [W, TA[0]]
        w.txs["s1"] = raw(10, [set_owner(TA[0], W, THIEF)], keys=keys)
        w.accounts = {TA[0]: token_state(THIEF), THIEF: system_wallet()}
        self.run_world(w)
        self.assertLessEqual(set(w.calls), {"getAccountInfo", "getSignaturesForAddress", "getTransaction",
                                            "getTokenAccountsByOwner", "getMultipleAccounts"})

    def test_render_short_and_label_safe(self):
        for d in demos.DEMO_ORDER:
            t = render.render_report(demos.demo_report(d), demo=True)
            self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)
            self.assertNotIn("http", t)
            self.assertIn("NFA", t)
            self.assertIn("No wallet connect", t)


if __name__ == "__main__":
    unittest.main()
