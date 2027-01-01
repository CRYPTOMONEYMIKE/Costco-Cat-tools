"""Offline unit tests for sol-name-check (fake chain, no network)."""
import base64
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from snc.check import check as run_check  # noqa: E402
from snc import fmt  # noqa: E402
from snc import keys  # noqa: E402
from snc import lookalike  # noqa: E402
from snc import resolve as R  # noqa: E402
from snc import rpc as RPC  # noqa: E402

NAME_PROG = keys.b58encode(R.NAME_PROGRAM)
TOK_PROG = keys.b58encode(R.TOKENIZER)


def acct(data, owner=NAME_PROG):
    return {"data": [base64.b64encode(data).decode(), "base64"], "owner": owner, "lamports": 1}


def registry(owner, parent=R.ROOT):
    return acct(parent + keys.b58decode(owner) + bytes(32) + b"\0" * 8)


class Chain:
    """Tiny fake chain: base58 key -> account."""

    def __init__(self):
        self.acc = {}
        self.holders = {}   # mint -> token account owner
        self.calls = 0

    def add_domain(self, domain, owner, tokenized=False, holder=None, v2=None, v1=None, nft_tag=None):
        k, parent, _ = R.domain_key(domain)
        self.acc[keys.b58encode(k)] = registry(owner, parent)
        if tokenized or nft_tag is not None:
            tag = (2 if tokenized else 3) if nft_tag is None else nft_tag
            self.acc[keys.b58encode(R.nft_record_key(k))] = acct(bytes([tag]) + b"\0" * 97, TOK_PROG)
        if holder:
            mint = keys.b58encode(R.domain_mint(k))
            ta = keys.b58encode(keys.find_program_address([b"ta", k], R.TOKENIZER)[0])
            self.holders[mint] = ta
            self.acc[ta] = acct(bytes(32) + keys.b58decode(holder) + (1).to_bytes(8, "little") + bytes(93),
                                R.SPL_LEGACY_ID)
        if v2 is not None:
            self.acc[keys.b58encode(R.record_v2_key(domain))] = acct(v2)
        if v1 is not None:
            self.acc[keys.b58encode(R.record_v1_key(domain))] = acct(v1)
        return k

    def get_many(self, ks):
        self.calls += 1
        return [self.acc.get(k) for k in ks]


A = "Fw1ETanDZafof7xEULsnq9UY6o71Tpds89tNwPkWLb1v"
B = "86xCnPeV69n6t3DnyGvkKobf9FdN2H9oiVDdaMpo2MMY"
Cc = "3au4Q9ZP5bcr4uHhxC2yVGmDfjGznnTC8RubmLHHpeW5"


def v2_record(content, staleness_id, roa=None, sv=1, rv=1):
    roa = content if roa is None else roa
    hdr = sv.to_bytes(2, "little") + rv.to_bytes(2, "little") + (32).to_bytes(4, "little")
    return bytes(96) + hdr + staleness_id + roa + content


class TestKeys(unittest.TestCase):
    def test_known_domain_key(self):
        k, _, _ = R.domain_key("bonfida")
        self.assertEqual(keys.b58encode(k), "Crf8hzfthWGbGbLTVCiqRqV5MVnbpHB1L9KQMd6gsinb")

    def test_record_keys_match_sdk(self):
        # values from @bonfida/spl-name-service 4.0.1 getRecordV1Key / getRecordV2Key
        self.assertEqual(keys.b58encode(R.record_v1_key("bonfida")), "5WCZ6uhXPXJ7UrzBvXBnE9biZykq1ezJ6JhYe6CHgA7d")
        self.assertEqual(keys.b58encode(R.record_v2_key("bonfida")), "ETARvCjLwjyM6Jux1ndxuXuYEYy56Nf5uvU3abL1WyW6")
        self.assertEqual(keys.b58encode(R.record_v1_key("sub.bonfida")), "9hkGmoaK54JEZ5LSuvkgTJPacCEYyQCkd2NS8Qnu76yk")

    def test_b58_roundtrip(self):
        for s in (A, B, "11111111111111111111111111111111"):
            self.assertEqual(keys.b58encode(keys.b58decode(s)), s)

    def test_is_pubkey(self):
        self.assertTrue(keys.is_pubkey(A))
        self.assertFalse(keys.is_pubkey("bonfida"))
        self.assertFalse(keys.is_pubkey("0OIl" * 10))


class TestParse(unittest.TestCase):
    def test_names(self):
        for s, d in (("bonfida.sol", "bonfida"), ("Bonfida", "bonfida"), ("toly.sns", "toly"),
                     (" sub.bonfida.sol ", "sub.bonfida")):
            p = R.parse_input(s)
            self.assertEqual(p["kind"], "name", s)
            self.assertEqual(p["domain"], d)

    def test_wallet(self):
        self.assertEqual(R.parse_input(A)["kind"], "wallet")

    def test_invalid(self):
        for s in ("", "a b", "a.b.c.sol", "x" * 300, "bad/name"):
            self.assertEqual(R.parse_input(s)["kind"], "invalid", s)


class TestResolve(unittest.TestCase):
    def resolve(self, chain, d):
        return R.resolve_many([d], accounts_fn=chain.get_many)[0]

    def test_registry_owner(self):
        ch = Chain()
        ch.add_domain("alice", A)
        r = self.resolve(ch, "alice")
        self.assertEqual((r["status"], r["address"], r["via"]), ("resolved", A, "registry"))

    def test_not_registered(self):
        r = self.resolve(Chain(), "nobody")
        self.assertEqual(r["status"], "not_registered")
        self.assertFalse(r["registered"])

    def test_inactive_nft_record_uses_registry(self):
        ch = Chain()
        ch.add_domain("alice", A, nft_tag=3)
        r = self.resolve(ch, "alice")
        self.assertEqual(r["address"], A)
        self.assertFalse(r["tokenized"])

    def test_tokenized_uses_nft_holder(self):
        ch = Chain()
        ch.add_domain("alice", B, tokenized=True, holder=Cc)
        with mock.patch.object(RPC, "get_token_largest_accounts",
                               side_effect=lambda m: [{"address": ch.holders[m], "amount": "1"}]), \
                mock.patch.object(RPC, "get_multiple_accounts", side_effect=ch.get_many):
            r = self.resolve(ch, "alice")
        self.assertEqual((r["address"], r["via"], r["tokenized"]), (Cc, "nft", True))

    def test_tokenized_holder_unknown_is_unresolved(self):
        ch = Chain()
        ch.add_domain("alice", B, tokenized=True)
        with mock.patch.object(RPC, "get_token_largest_accounts", side_effect=RPC.RpcError("down")):
            r = self.resolve(ch, "alice")
        self.assertEqual(r["status"], "unresolved")
        self.assertIsNone(r["address"])

    def test_sol_record_v2_redirect(self):
        ch = Chain()
        ch.add_domain("alice", A, v2=v2_record(keys.b58decode(B), keys.b58decode(A)))
        r = self.resolve(ch, "alice")
        self.assertEqual((r["address"], r["via"]), (B, "sol_record_v2"))

    def test_stale_sol_record_v2_ignored(self):
        ch = Chain()
        ch.add_domain("alice", A, v2=v2_record(keys.b58decode(B), keys.b58decode(Cc)))
        r = self.resolve(ch, "alice")
        self.assertEqual((r["address"], r["via"]), (A, "registry"))

    def test_bad_roa_v2_unresolved(self):
        ch = Chain()
        ch.add_domain("alice", A, v2=v2_record(keys.b58decode(B), keys.b58decode(A), roa=keys.b58decode(Cc)))
        r = self.resolve(ch, "alice")
        self.assertEqual(r["status"], "unresolved")

    def _v1(self, domain, target, signer_seed):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives import serialization
        sk = Ed25519PrivateKey.from_private_bytes(signer_seed)
        pub = sk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        msg = (keys.b58decode(target) + R.record_v1_key(domain)).hex().encode()
        return keys.b58encode(pub), bytes(96) + keys.b58decode(target) + sk.sign(msg)

    def test_sol_record_v1_valid_signature(self):
        owner, rec = self._v1("alice", B, b"\x07" * 32)
        ch = Chain()
        ch.add_domain("alice", owner, v1=rec)
        r = self.resolve(ch, "alice")
        self.assertEqual((r["address"], r["via"]), (B, "sol_record_v1"))

    def test_sol_record_v1_bad_signature_ignored(self):
        owner, rec = self._v1("alice", B, b"\x07" * 32)
        ch = Chain()
        ch.add_domain("alice", A, v1=rec)   # signed by someone other than the owner
        r = self.resolve(ch, "alice")
        self.assertEqual((r["address"], r["via"]), (A, "registry"))
        self.assertTrue(any("invalid signature" in n for n in r["notes"]))

    def test_tokenized_beats_sol_record(self):
        ch = Chain()
        ch.add_domain("alice", A, tokenized=True, holder=Cc, v2=v2_record(keys.b58decode(B), keys.b58decode(A)))
        with mock.patch.object(RPC, "get_token_largest_accounts",
                               side_effect=lambda m: [{"address": ch.holders[m], "amount": "1"}]), \
                mock.patch.object(RPC, "get_multiple_accounts", side_effect=ch.get_many):
            r = self.resolve(ch, "alice")
        self.assertEqual(r["address"], Cc)

    def test_off_curve_owner_flagged(self):
        pda = keys.b58encode(R.domain_key("whatever")[0])
        self.assertFalse(keys.on_curve(keys.b58decode(pda)))
        ch = Chain()
        ch.add_domain("alice", pda)
        r = self.resolve(ch, "alice")
        self.assertTrue(r["off_curve"])

    def test_subdomain(self):
        ch = Chain()
        ch.add_domain("pay.alice", B)
        r = self.resolve(ch, "pay.alice")
        self.assertEqual(r["address"], B)
        self.assertTrue(r["is_sub"])


class TestLookalikes(unittest.TestCase):
    def test_variants_cover_spec_kinds(self):
        v = dict(lookalike.variants("toly"))
        self.assertIn("t0ly", v)
        self.assertIn("to1y", v)
        self.assertIn("toy", v)
        self.assertIn("tolly", v)
        self.assertIn("toly1", v)
        self.assertNotIn("toly", v)

    def test_limit(self):
        self.assertLessEqual(len(lookalike.variants("a" * 60)), lookalike.MAX_CANDIDATES)

    def test_different_wallet_flagged(self):
        ch = Chain()
        ch.add_domain("toly", A)
        ch.add_domain("to1y", B)
        ch.add_domain("tolly", A)
        res = run_check("toly.sol", accounts_fn=ch.get_many)
        la = res["lookalikes"]
        self.assertEqual([i["name"] for i in la["different"]], ["to1y"])
        self.assertEqual([i["name"] for i in la["same"]], ["tolly"])
        text = fmt.render(res)
        self.assertIn("LOOKALIKE WARNING", text)
        self.assertIn(B, text)

    def test_no_lookalikes_registered(self):
        ch = Chain()
        ch.add_domain("toly", A)
        text = fmt.render(run_check("toly", accounts_fn=ch.get_many))
        self.assertIn("Lookalike check: none", text)


class TestCheckAndFormat(unittest.TestCase):
    def test_not_registered_text(self):
        text = fmt.render(run_check("zzqqxx.sol", accounts_fn=Chain().get_many))
        self.assertIn("NOT registered", text)

    def test_invalid_text(self):
        res = run_check("a b")
        self.assertFalse(res["ok"])
        self.assertIn("doesn't look like", fmt.render(res))
        self.assertIn("Example", fmt.render(run_check("")))

    def test_rpc_error(self):
        def boom(_):
            raise RPC.RpcError("all down")
        res = run_check("toly", accounts_fn=boom)
        self.assertEqual(res["status"], "error")
        self.assertIn("try again", fmt.render(res))

    def test_label_safe(self):
        ch = Chain()
        ch.add_domain("toly", A)
        t = fmt.render(run_check("toly.sol", accounts_fn=ch.get_many))
        self.assertNotRegex(t, r"@[A-Za-z0-9_]")
        self.assertNotIn("http", t)
        self.assertNotIn("toly.sol", t)
        self.assertIn("Not financial advice", t)
        self.assertLess(len(t), 4096)

    def test_odd_chars_escaped(self):
        self.assertNotIn("\u202e", fmt.safe_name("ab\u202ecd"))
        self.assertIn("U+202E", fmt.safe_name("ab\u202ecd"))

    def test_reverse_primary(self):
        ch = Chain()
        k = ch.add_domain("couponvault", A)
        pk = keys.b58encode(R.primary_key(A))
        ch.acc[pk] = acct(bytes([4]) + k, keys.b58encode(R.NAME_OFFERS))
        rk = keys.b58encode(R.reverse_key(k))
        nm = b"couponvault"
        ch.acc[rk] = acct(bytes(96) + len(nm).to_bytes(4, "little") + nm)
        res = run_check(A, accounts_fn=ch.get_many)
        self.assertEqual((res["status"], res["primary"], res["stale"]), ("ok", "couponvault", False))
        self.assertIn("couponvault[.]sol", fmt.render(res))

    def test_reverse_no_primary(self):
        res = run_check(B, accounts_fn=Chain().get_many)
        self.assertEqual(res["status"], "no_primary")
        self.assertIn("has not set a primary", fmt.render(res))

    def test_reverse_stale(self):
        ch = Chain()
        k = ch.add_domain("couponvault", B)   # name now owned by someone else
        ch.acc[keys.b58encode(R.primary_key(A))] = acct(bytes([4]) + k, keys.b58encode(R.NAME_OFFERS))
        nm = b"couponvault"
        ch.acc[keys.b58encode(R.reverse_key(k))] = acct(bytes(96) + len(nm).to_bytes(4, "little") + nm)
        res = run_check(A, accounts_fn=ch.get_many)
        self.assertTrue(res["stale"])
        self.assertIn("out of date", fmt.render(res))


class TestRpcSafety(unittest.TestCase):
    def test_only_allowed_methods(self):
        with self.assertRaises(RPC.RpcError):
            RPC.call("sendTransaction", [])

    def test_endpoint_allowlist(self):
        for u in RPC.endpoints() + RPC.endpoints(indexed=True):
            RPC._check_url(u)
        for bad in ("http://solana-rpc.publicnode.com", "https://evil.example", "https://127.0.0.1"):
            with self.assertRaises(RPC.RpcError):
                RPC._check_url(bad)

    def test_env_override_must_be_allowed(self):
        with mock.patch.dict(os.environ, {"SOL_NAME_CHECK_RPC": "https://evil.example"}):
            self.assertNotIn("https://evil.example", RPC.endpoints())

    def test_timeout_set(self):
        self.assertLessEqual(RPC.TIMEOUT, 10)


if __name__ == "__main__":
    unittest.main()
