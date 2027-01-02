#!/usr/bin/env python3
"""Offline unit tests for Stake Check (fixtures = live mainnet accounts captured Dec 25 2026)."""
import copy
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from stk import fmt  # noqa: E402
from stk.base58 import decode_base58, encode_base58, is_solana_pubkey  # noqa: E402
from stk.guard import inspect_stake_input, looks_like_secret  # noqa: E402
from stk.lookup import run_check  # noqa: E402
from stk.net import NetworkUnavailableError, StakeClient  # noqa: E402
from stk.stake import (authorities_match, classify_account_kind, classify_stake_state, is_lockup_active,  # noqa: E402
                      parse_stake_account)
from stk.validator import score_validator_health  # noqa: E402
from stk.verdict import build_stake_verdict  # noqa: E402

FIX = os.path.join(ROOT, "fixtures")
STAKES = json.load(open(os.path.join(FIX, "live-stake-samples.json")))
VOTES = json.load(open(os.path.join(FIX, "live-vote-accounts.json")))
STAKE = "1vqy1P5Dc867hPrH4vHkwgpxFy6qabwfTb38E3hWT7"
WALLET = "FFxLbZifXEnjiqUjJmtNuk8L4mzH4dnucusCQJ1A6bf1"
HELIUS_VOTE = "he1iusunGwqrNtafDtLdhsUQDFvo13z9sUa36PauBtk"
HELIUS_NODE = "HEL1USMZKAL2odpNBj2oCjffnFGaYwmbGmyewGv1e2TU"
TRAP_VOTE = "2PEyBgsPYBQ8pMdXQtEaPGNqWQHE9GCnmV2tTVN4GMru"
DELINQ_VOTE = "H2tJNyMHnRF6ahCQLQ1sSycM4FGchymuzyYzUqKEuydk"
U64 = "18446744073709551615"
NOW = 1_798_000_000
SEED = " ".join(["abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract", "absurd", "abuse",
                 "access", "accident"])  # public BIP39 test vector, not a real wallet
EPOCH = 1124


def stake_acct(activation="908", deactivation=U64, staker=WALLET, withdrawer=WALLET, lock_epoch=0, lock_unix=0,
               voter=HELIUS_VOTE, typ="delegated"):
    a = copy.deepcopy(STAKES[STAKE])
    info = a["data"]["parsed"]["info"]
    a["data"]["parsed"]["type"] = typ
    info["meta"]["authorized"] = {"staker": staker, "withdrawer": withdrawer}
    info["meta"]["lockup"] = {"custodian": "11111111111111111111111111111111", "epoch": lock_epoch,
                              "unixTimestamp": lock_unix}
    info["stake"]["delegation"].update({"activationEpoch": activation, "deactivationEpoch": deactivation, "voter": voter})
    return a


def wallet_acct():
    return {"data": ["", "base64"], "owner": "11111111111111111111111111111111", "lamports": 2327883}


def vote_acct():
    return {"data": ["", "base64"], "owner": "Vote111111111111111111111111111111111111111", "lamports": 1}


def token_acct():
    return {"data": ["", "base64"], "owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "lamports": 1}


class Fake:
    def __init__(self, accounts=None, wallet_stakes=None, fail=False, gpa_fail=False, price=61.0, votes=None):
        self.accounts = dict(accounts or {})
        for v in (votes or VOTES)["current"] + (votes or VOTES)["delinquent"]:
            self.accounts.setdefault(v["votePubkey"], vote_acct())
        self.wallet_stakes = wallet_stakes or {}
        self.fail = fail
        self.gpa_fail = gpa_fail
        self.price = price
        self.votes = votes or VOTES
        self.calls = []

    def _chk(self):
        if self.fail:
            raise NetworkUnavailableError("down")

    def get_account(self, a):
        self.calls.append(("getAccountInfo", a))
        self._chk()
        return copy.deepcopy(self.accounts.get(a))

    def get_epoch(self):
        self.calls.append(("getEpochInfo", None))
        self._chk()
        return EPOCH

    def get_vote_accounts(self, vote_pubkey=None):
        self.calls.append(("getVoteAccounts", vote_pubkey))
        self._chk()
        if vote_pubkey:
            return {"current": [v for v in self.votes["current"] if v["votePubkey"] == vote_pubkey],
                    "delinquent": [v for v in self.votes["delinquent"] if v["votePubkey"] == vote_pubkey]}
        return copy.deepcopy(self.votes)

    def get_wallet_stake_accounts(self, w):
        self.calls.append(("getProgramAccounts", w))
        self._chk()
        if self.gpa_fail:
            raise NetworkUnavailableError("gpa down")
        return copy.deepcopy(self.wallet_stakes.get(w, []))

    def get_sol_usd(self):
        self.calls.append(("price", None))
        return self.price


class TestBase58(unittest.TestCase):
    def test_valid(self):
        self.assertTrue(is_solana_pubkey(STAKE))
        self.assertTrue(is_solana_pubkey("11111111111111111111111111111111"))

    def test_invalid_chars(self):
        self.assertFalse(is_solana_pubkey("0OIl" + STAKE[4:]))

    def test_wrong_length(self):
        self.assertFalse(is_solana_pubkey(STAKE[:-3]))
        self.assertFalse(is_solana_pubkey(""))

    def test_roundtrip(self):
        self.assertEqual(encode_base58(decode_base58(HELIUS_VOTE)), HELIUS_VOTE)
        self.assertEqual(decode_base58("111abc")[:3], b"\x00\x00\x00")


class TestStakeParsing(unittest.TestCase):
    def st(self, **kw):
        return classify_stake_state(parse_stake_account(stake_acct(**kw)), 1100)

    def test_active(self):
        self.assertEqual(self.st(activation="900"), "Active")

    def test_activating(self):
        self.assertEqual(self.st(activation="1100"), "Activating")

    def test_deactivating(self):
        self.assertEqual(self.st(activation="900", deactivation="1100"), "Deactivating")

    def test_inactive(self):
        self.assertEqual(self.st(activation="900", deactivation="1090"), "Inactive")

    def test_uninitialized(self):
        a = {"lamports": 1, "owner": "Stake11111111111111111111111111111111111111",
             "data": {"program": "stake", "parsed": {"type": "uninitialized", "info": {}}}}
        self.assertEqual(classify_stake_state(parse_stake_account(a), 1100), "Uninitialized")

    def test_initialized_not_delegated(self):
        a = stake_acct(typ="initialized")
        self.assertEqual(classify_stake_state(parse_stake_account(a), 1100), "Inactive")

    def test_wallet_kind(self):
        self.assertEqual(classify_account_kind(wallet_acct()), "wallet")
        self.assertEqual(classify_account_kind(None), "missing")
        self.assertEqual(classify_account_kind(token_acct()), "other")

    def test_authorities(self):
        self.assertFalse(authorities_match("A", "B"))
        self.assertTrue(authorities_match("A", "A"))
        self.assertIsNone(authorities_match(None, "A"))

    def test_lockup(self):
        self.assertTrue(is_lockup_active({"epoch": 1200, "unixTimestamp": 0}, 1100, NOW))
        self.assertTrue(is_lockup_active({"epoch": 0, "unixTimestamp": NOW + 10}, 1100, NOW))
        self.assertFalse(is_lockup_active({"epoch": 0, "unixTimestamp": 0}, 1100, NOW))
        self.assertFalse(is_lockup_active({"epoch": 1000, "unixTimestamp": NOW - 10}, 1100, NOW))

    def test_live_fixture_parses(self):
        p = parse_stake_account(STAKES[STAKE])
        self.assertEqual(p["votePubkey"], HELIUS_VOTE)
        self.assertEqual(p["staker"], WALLET)
        self.assertEqual(p["rentExemptReserveLamports"], 2282880)


class TestValidatorScoring(unittest.TestCase):
    def test_healthy(self):
        self.assertEqual(score_validator_health(5, False), {"level": "healthy", "flags": []})

    def test_above_10(self):
        s = score_validator_health(15, False)
        self.assertEqual(s["level"], "caution")
        self.assertIn("higher than 10%", " ".join(s["flags"]))

    def test_exactly_10(self):
        self.assertEqual(score_validator_health(10, False)["level"], "healthy")

    def test_100(self):
        s = score_validator_health(100, False)
        self.assertEqual(s["level"], "critical")
        self.assertIn("100% Commission Trap", " ".join(s["flags"]))

    def test_delinquent(self):
        s = score_validator_health(5, True)
        self.assertEqual(s["level"], "critical")
        self.assertIn("0% staking rewards", " ".join(s["flags"]))


def draft(**kw):
    d = {"kind": "stake", "source": "live", "stakeState": "Active", "votePubkey": HELIUS_VOTE, "validator": None,
         "validatorMissing": False, "authoritiesMatch": True, "lockup": None}
    d.update(kw)
    return d


CRIT = {"health": "critical", "healthFlags": ["Zero-Reward / 100% Commission Trap: the validator keeps every reward."]}


class TestVerdictFixes(unittest.TestCase):
    def test_missing_validator_not_healthy(self):
        v = build_stake_verdict(draft(validatorMissing=True))
        self.assertEqual(v["title"], "Caution")

    def test_missing_validator_keeps_authority_check(self):
        # Kepler #2 v1 fix 1
        v = build_stake_verdict(draft(validatorMissing=True, authoritiesMatch=False))
        self.assertEqual(v["title"], "Action Needed")
        self.assertIn("withdraw authority is different", " ".join(v["reasons"]))

    def test_missing_validator_keeps_lockup_check(self):
        v = build_stake_verdict(draft(validatorMissing=True, lockup={"active": True}))
        self.assertIn("active lockup", " ".join(v["reasons"]))

    def test_inactive_historical_trap_not_action(self):
        # Kepler #2 v1 fix 7
        v = build_stake_verdict(draft(stakeState="Inactive", validator=CRIT))
        self.assertNotEqual(v["title"], "Action Needed")
        self.assertIn("historical", " ".join(v["reasons"]))

    def test_inactive_with_active_lockup_copy(self):
        # Kepler #2 v2 must-fix
        v = build_stake_verdict(draft(stakeState="Inactive", lockup={"active": True}))
        self.assertEqual(v["title"], "Caution")
        self.assertEqual(v["summary"], "This stake is inactive, but an active lockup can still block withdrawals until "
                                       "it expires or the custodian signs.")
        self.assertNotIn("withdraw it when you are ready", v["summary"])

    def test_inactive_unlocked(self):
        v = build_stake_verdict(draft(stakeState="Inactive"))
        self.assertIn("withdraw it when you are ready", v["summary"])

    def test_active_trap_action(self):
        self.assertEqual(build_stake_verdict(draft(validator=CRIT))["title"], "Action Needed")

    def test_healthy(self):
        self.assertEqual(build_stake_verdict(draft(validator={"health": "healthy", "healthFlags": []}))["title"],
                         "Healthy")

    def test_mismatch_action(self):
        self.assertEqual(build_stake_verdict(draft(authoritiesMatch=False))["title"], "Action Needed")


class TestGuard(unittest.TestCase):
    def refused(self, text):
        g = inspect_stake_input(text)
        self.assertFalse(g["ok"], text[:12])
        self.assertTrue(g["refused_private"], text[:12])

    def test_seed_12(self):
        self.refused(SEED)

    def test_seed_numbered(self):
        self.refused(" ".join("%d. %s" % (i + 1, w) for i, w in enumerate(SEED.split())))

    def test_seed_13(self):
        self.refused(SEED + " zoo")

    def test_seed_leading_prose(self):
        self.refused("my seed phrase is " + SEED)

    def test_prefixed_phrase(self):
        self.refused("seed: " + SEED)

    def test_json_keypair(self):
        self.refused(json.dumps(list(range(64))))

    def test_json_quoted_numbers(self):
        self.refused("[" + ",".join('"%d"' % (i * 3 % 256) for i in range(64)) + "]")

    def test_bare_numbers(self):
        self.refused(",".join(str(i * 3 % 256) for i in range(64)))

    def test_hex64(self):
        self.refused("a" * 64)

    def test_0x_hex(self):
        self.refused("0x" + "b1" * 32)

    def test_hex128(self):
        self.refused("c3" * 64)

    def test_pem(self):
        self.refused("-" * 5 + "BEGIN PRIVATE KEY" + "-" * 5 + " abc " + "-" * 5 + "END PRIVATE KEY" + "-" * 5)

    def test_xprv(self):
        self.refused("xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi")

    def test_nsec(self):
        self.refused("nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5")

    def test_base58_private_key(self):
        raw = bytes(range(64))
        self.refused(encode_base58(raw))

    def test_public_ok(self):
        g = inspect_stake_input(STAKE)
        self.assertTrue(g["ok"])
        self.assertEqual(g["address"], STAKE)
        self.assertFalse(looks_like_secret(WALLET))

    def test_modes(self):
        self.assertEqual(inspect_stake_input("validator " + HELIUS_VOTE)["mode"], "validator")
        self.assertEqual(inspect_stake_input("wallet " + WALLET)["mode"], "wallet")
        self.assertEqual(inspect_stake_input("")["address"], None)

    def test_solscan_link(self):
        g = inspect_stake_input("https://solscan.io/account/" + STAKE)
        self.assertEqual(g["address"], STAKE)

    def test_garbage_invalid_not_secret(self):
        g = inspect_stake_input("hello world")
        self.assertFalse(g["ok"])
        self.assertFalse(g["refused_private"])


class TestLookups(unittest.TestCase):
    def test_secret_zero_network(self):
        f = Fake()
        r = run_check(SEED, f)
        self.assertEqual(r["kind"], "secret-blocked")
        self.assertEqual(f.calls, [])
        self.assertNotIn("abandon", fmt.render(r))

    def test_usage(self):
        self.assertEqual(run_check("", Fake())["kind"], "usage")

    def test_live_stake_healthy(self):
        f = Fake(accounts={STAKE: STAKES[STAKE]})
        r = run_check(STAKE, f, now_unix_seconds=NOW)
        self.assertEqual(r["kind"], "stake")
        self.assertEqual(r["stakeState"], "Active")
        self.assertEqual(r["verdict"]["title"], "Healthy")
        self.assertEqual(r["validator"]["commission"], 0)
        self.assertGreater(r["validator"]["activatedStakeShare"], 0.01)
        t = fmt.render(r)
        self.assertIn("Healthy", t)
        self.assertIn("Not financial advice", t)

    def test_stake_on_trap_validator(self):
        f = Fake(accounts={STAKE: stake_acct(voter=TRAP_VOTE)})
        r = run_check(STAKE, f, now_unix_seconds=NOW)
        self.assertEqual(r["verdict"]["title"], "Action Needed")
        self.assertIn("How to move stake", fmt.render(r))

    def test_validator_vote(self):
        r = run_check(HELIUS_VOTE, Fake(), now_unix_seconds=NOW)
        self.assertEqual(r["kind"], "validator")
        self.assertEqual(r["verdict"]["title"], "Healthy")
        self.assertEqual(r["validator"]["rank"], 2)
        self.assertTrue(any("Concentration" in x for x in r["concentration"]))

    def test_validator_trap_and_delinquent(self):
        self.assertEqual(run_check(TRAP_VOTE, Fake())["verdict"]["title"], "Action Needed")
        r = run_check(DELINQ_VOTE, Fake())
        self.assertEqual(r["verdict"]["title"], "Action Needed")
        self.assertIn("delinquent", " ".join(r["verdict"]["reasons"]))

    def test_forced_validator_unknown(self):
        r = run_check("validator " + STAKE, Fake())
        self.assertEqual(r["kind"], "missing")
        self.assertIn("vote account was not", r["verdict"]["summary"])

    def test_forced_stake_mode_vote_is_other(self):
        r = run_check("stake " + HELIUS_VOTE, Fake(accounts={HELIUS_VOTE: vote_acct()}))
        self.assertEqual(r["kind"], "other")
        self.assertTrue(r["isVoteAccount"])

    def test_token_account_other(self):
        r = run_check(STAKE, Fake(accounts={STAKE: token_acct()}))
        self.assertEqual(r["kind"], "other")
        self.assertFalse(r["isVoteAccount"])

    def test_wallet_lists_stakes(self):
        f = Fake(accounts={WALLET: wallet_acct()},
                 wallet_stakes={WALLET: [{"pubkey": STAKE, "account": STAKES[STAKE]}]})
        r = run_check(WALLET, f, now_unix_seconds=NOW)
        self.assertEqual(r["kind"], "wallet-stakes")
        self.assertEqual(r["total"], 1)
        t = fmt.render(r)
        self.assertIn("Found 1 native stake account", t)
        self.assertLessEqual(len(t), 4096)

    def test_wallet_no_stakes(self):
        r = run_check(WALLET, Fake(accounts={WALLET: wallet_acct()}))
        self.assertEqual(r["kind"], "wallet")
        self.assertIn("no native stake accounts", fmt.render(r))

    def test_wallet_gpa_unavailable(self):
        r = run_check(WALLET, Fake(accounts={WALLET: wallet_acct()}, gpa_fail=True))
        self.assertEqual(r["kind"], "wallet")
        self.assertTrue(r["stakeListUnavailable"])
        self.assertIn("could not be listed", fmt.render(r))

    def test_identity_address_shows_validator(self):
        r = run_check(HELIUS_NODE, Fake(accounts={HELIUS_NODE: wallet_acct()}))
        self.assertEqual(r["kind"], "validator")
        self.assertEqual(r["matchedIdentity"], HELIUS_NODE)
        self.assertEqual(r["validator"]["votePubkey"], HELIUS_VOTE)

    def test_missing(self):
        r = run_check(STAKE, Fake(accounts={}))
        self.assertEqual(r["kind"], "missing")

    def test_rpc_down_never_healthy(self):
        for q in (STAKE, "validator " + HELIUS_VOTE):
            r = run_check(q, Fake(fail=True))
            self.assertEqual(r["kind"], "rpc-unavailable")
            self.assertNotIn("Healthy", fmt.render(r).replace("Not", ""))

    def test_price_failure_ok(self):
        r = run_check(STAKE, Fake(accounts={STAKE: STAKES[STAKE]}, price=None))
        self.assertEqual(r["kind"], "stake")
        self.assertIsNone(r["solUsd"])

    def test_wallet_many_stakes_capped(self):
        rows = [{"pubkey": STAKE[:-2] + "%02d" % i, "account": stake_acct(voter=TRAP_VOTE if i % 2 else HELIUS_VOTE)}
                for i in range(14)]
        r = run_check(WALLET, Fake(accounts={WALLET: wallet_acct()}, wallet_stakes={WALLET: rows}), now_unix_seconds=NOW)
        self.assertEqual(r["kind"], "wallet-stakes")
        self.assertEqual(r["stakes"][0]["verdict"]["level"], "action")
        t = fmt.render(r)
        self.assertIn("Showing the 10", t)


class TestNet(unittest.TestCase):
    def test_method_allowlist(self):
        c = StakeClient(fetch=lambda *a, **k: {})
        with self.assertRaises(NetworkUnavailableError):
            c.rpc("sendTransaction", [])

    def test_fallback_on_rpc_error(self):
        seen = []

        def fetch(url, payload=None, timeout=None):
            seen.append(url)
            if "publicnode" in url:
                return {"error": {"message": "Indexed requests require a personal token"}}
            return {"result": {"epoch": 5}}
        c = StakeClient(fetch=fetch)
        self.assertEqual(c.get_epoch(), 5)
        self.assertEqual(len(seen), 2)

    def test_all_fail(self):
        def fetch(url, payload=None, timeout=None):
            raise NetworkUnavailableError("down")
        with self.assertRaises(NetworkUnavailableError):
            StakeClient(fetch=fetch).get_epoch()

    def test_price_bad_payload(self):
        c = StakeClient(fetch=lambda *a, **k: {"solana": {"usd": "x"}})
        self.assertIsNone(c.get_sol_usd())

    def test_url_allowlist(self):
        from stk.net import http_json
        with self.assertRaises(NetworkUnavailableError):
            http_json("https://evil.example.com/", {})
        with self.assertRaises(NetworkUnavailableError):
            http_json("http://api.mainnet-beta.solana.com", {})


class TestFormat(unittest.TestCase):
    def test_sol_trailing_zeros_kept_in_integer_part(self):
        self.assertEqual(fmt.fmt_sol(32_330_000_000_000, 0), "32,330.00 SOL")
        self.assertEqual(fmt.fmt_sol(1_191_048_473), "1.191 SOL")

    def test_label_safe(self):
        import re
        for q, f in (("", Fake()), (STAKE, Fake(accounts={STAKE: STAKES[STAKE]})), (HELIUS_VOTE, Fake())):
            t = fmt.render(run_check(q, f))
            self.assertIsNone(re.search(r"@[A-Za-z0-9_]", t))
            self.assertNotIn("http", t)


if __name__ == "__main__":
    unittest.main(verbosity=2)
