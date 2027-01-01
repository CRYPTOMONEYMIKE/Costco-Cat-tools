#!/usr/bin/env python3
"""Unit tests for the Agent Shield engine (offline parts + secret guard)."""
import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from shieldapi import engine as E  # noqa: E402
from shieldapi.openapi import openapi_schema  # noqa: E402

SEED = " ".join(["abandon"] * 11 + ["about"])
HEXKEY = "a" * 64
B58KEY = "5" * 88
WALLET = "HQYw7QyYPgx89KpQCPQpMqxacJbMfyyekx6hcTLsR91T"


class GuardTests(unittest.TestCase):
    def test_seed_detected(self):
        self.assertTrue(E.looks_secret(SEED))

    def test_seed_inside_sentence(self):
        self.assertTrue(E.looks_secret("please check " + SEED + " thanks"))

    def test_hex_key(self):
        self.assertTrue(E.looks_secret(HEXKEY))

    def test_base58_key(self):
        self.assertTrue(E.looks_secret(B58KEY))

    def test_keypair_json(self):
        self.assertTrue(E.looks_secret(json.dumps(list(range(64)))))  # 64-byte keypair array
        self.assertTrue(E.looks_secret('{"secretKey": [1,2,3]}'))

    def test_normal_inputs_not_secret(self):
        for s in ("belemradio", "$PQC", "bonfida.sol", "USDC", WALLET, "is belemradio reliable?",
                  "guaranteed 10% daily AI trading bot"):
            self.assertFalse(E.looks_secret(s), s)

    def test_refusal_never_echoes(self):
        for fn in (E.caller, E.token, E.ask, E.botcheck, E.solname, E.peg, E.lendhealth):
            with self.assertRaises(E.ShieldError) as cm:
                fn(SEED)
            self.assertEqual(cm.exception.code, "secret_input_refused")
            self.assertNotIn("abandon", cm.exception.message)

    def test_lendhealth_secret_before_network(self):
        with mock.patch.object(E.LH, "check", side_effect=AssertionError("network called")) as m:
            for s in (SEED, HEXKEY, B58KEY, json.dumps(list(range(64)))):
                with self.assertRaises(E.ShieldError) as cm:
                    E.lendhealth(s)
                self.assertEqual(cm.exception.code, "secret_input_refused")
            self.assertFalse(m.called)


class LedgerTests(unittest.TestCase):
    def test_health(self):
        h = E.health()
        self.assertEqual(h["status"], "ok")
        self.assertTrue(h["read_only"])
        self.assertGreater(h["ledger"]["calls"], 0)
        self.assertTrue(all(h["modules"].values()))

    def test_caller_found(self):
        d = E.caller("@belemradio")
        self.assertTrue(d["found"])
        self.assertEqual(d["caller"]["handle"], "belemradio")
        json.dumps(d)

    def test_caller_not_found(self):
        d = E.caller("nobody_here_zz")
        self.assertFalse(d["found"])
        self.assertIn("does not mean", d["note"])

    def test_caller_bad(self):
        with self.assertRaises(E.ShieldError):
            E.caller("not a handle!!")
        with self.assertRaises(E.ShieldError):
            E.caller("")
        with self.assertRaises(E.ShieldError):
            E.caller("x" * 100)

    def test_token(self):
        d = E.token("$PQC")
        self.assertTrue(d["found"])
        self.assertTrue(d["matching_mints"])
        json.dumps(d)

    def test_token_missing(self):
        self.assertFalse(E.token("$ZZZQQQXX")["found"])

    def test_ask(self):
        d = E.ask("is belemradio reliable?")
        self.assertIn("CALLER LEDGER: belemradio", d["answer"])
        self.assertEqual(d["data"]["intent"], "caller")
        self.assertEqual(d["data"]["caller"]["handle"], "belemradio")

    def test_ask_token_and_stats(self):
        self.assertEqual(E.ask("what happened to $PQC")["data"]["intent"], "token")
        self.assertIn("stats", E.ask("how many calls are logged?")["data"])

    def test_ask_empty(self):
        with self.assertRaises(E.ShieldError):
            E.ask("")

    def test_control_chars(self):
        with self.assertRaises(E.ShieldError):
            E.caller("abc\x00def")


class ToolTests(unittest.TestCase):
    def test_botcheck_offline(self):
        d = E.botcheck("guaranteed 10% daily AI trading bot", fetch=False)
        self.assertEqual(d["result"]["band"], "High")
        json.dumps(d)

    def test_botcheck_bad(self):
        with self.assertRaises(E.ShieldError):
            E.botcheck("")
        with self.assertRaises(E.ShieldError):
            E.botcheck(123)

    def test_solname_invalid(self):
        with self.assertRaises(E.ShieldError):
            E.solname("bad name/.sol")

    def test_peg_invalid(self):
        with self.assertRaises(E.ShieldError):
            E.peg("!!!")

    def test_lendhealth_bad_wallet(self):
        with self.assertRaises(E.ShieldError) as cm:
            E.lendhealth("not-a-wallet")
        self.assertEqual(cm.exception.code, "bad_wallet")

    def test_lendhealth_ok_with_fake_fetcher(self):
        sample = os.path.join(E.MODULE_DIRS["lend_health"], "samples", "pos_%s.json" % WALLET)
        with open(sample, encoding="utf-8") as f:
            data = json.load(f)
        rows = data if isinstance(data, list) else data.get("positions", data)
        with mock.patch.object(E.LH.net, "fetch_positions", return_value=rows):
            d = E.lendhealth(WALLET)
        self.assertTrue(d["ok"])
        self.assertEqual(d["result"]["wallet"], WALLET)
        json.dumps(d)


class ClassifyTests(unittest.TestCase):
    def test_routes(self):
        self.assertEqual(E.classify(""), "status")
        self.assertEqual(E.classify(SEED), "secret")
        self.assertEqual(E.classify("bonfida.sol"), "solname")
        self.assertEqual(E.classify("USDC"), "peg")
        self.assertEqual(E.classify(WALLET), "wallet")
        self.assertEqual(E.classify("@belemradio"), "ledger")
        self.assertEqual(E.classify("$PQC"), "ledger")
        self.assertEqual(E.classify("guaranteed 10% daily AI bot"), "botcheck")
        self.assertEqual(E.classify("https://example.com/bot"), "botcheck")
        self.assertEqual(E.classify("is belemradio reliable?"), "ask")

    def test_combined_ledger(self):
        self.assertEqual(E.combined("@belemradio")[0], "caller")
        self.assertEqual(E.combined("$PQC")[0], "token")


class OpenApiTests(unittest.TestCase):
    def test_schema(self):
        s = openapi_schema()
        self.assertEqual(s["openapi"], "3.0.3")
        for p in ("/health", "/v1/caller/{handle}", "/v1/token/{query}", "/v1/ask", "/v1/botcheck",
                  "/v1/solname/{name_or_wallet}", "/v1/peg", "/v1/peg/{ticker_or_mint}",
                  "/v1/lendhealth/{public_wallet}", "/openapi.json"):
            self.assertIn(p, s["paths"])
        self.assertIn("post", s["paths"]["/v1/botcheck"])
        json.dumps(s)


if __name__ == "__main__":
    unittest.main(verbosity=2)
