"""Unit tests for the Poison Radar Python port (offline)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pradar import addresses as A, demos, diff as DF, inputs, parse_tx as PT, poison as PZ, render, rpc  # noqa: E402
from pradar import rpc_validate as RV, secret_guard, web_secrets  # noqa: E402
from pradar.base58 import encode_base58  # noqa: E402

FX = demos.FIXTURES
REAL = FX["paste"]["solanaReal"]
SPOOF = FX["paste"]["solanaSpoof"]
OTHER = FX["paste"]["solanaOther"]
WALLET = FX["wallets"]["poisoned"]["wallet"]
FRIEND = REAL
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"
SOLKEY = encode_base58(bytes((i * 7 + 3) % 256 for i in range(64)))


def tx(cp, amount, asset="SOL"):
    return {"signature": "%s-%s" % (cp, amount), "counterparty": cp, "direction": "in", "asset": asset,
            "amount": amount, "rawAmount": str(amount), "dust": A.is_dust_amount(asset, amount)}


class Diff(unittest.TestCase):
    def test_exact(self):
        r = DF.compare_addresses(REAL, REAL)
        self.assertEqual(r["verdict"], "EXACT MATCH \u2014 SAFE TO SEND")
        self.assertTrue(all(c["kind"] == "match" for c in r["expectedCells"]))

    def test_spoof(self):
        r = DF.compare_addresses(REAL, SPOOF)
        self.assertEqual(r["verdict"], "SPOOF ALERT \u2014 MATCHING ENDS, DIFFERENT MIDDLE!")
        kinds = {c["kind"] for c in r["pastedCells"]}
        self.assertTrue({"diff", "prefix", "suffix"} <= kinds)

    def test_other(self):
        self.assertEqual(DF.compare_addresses(REAL, OTHER)["verdict"], "DIFFERENT ADDRESS")

    def test_evm(self):
        p = FX["paste"]
        self.assertEqual(DF.compare_addresses(p["evmReal"], p["evmReal"].lower())["verdict"],
                         "EXACT MATCH \u2014 SAFE TO SEND")
        self.assertEqual(DF.compare_addresses(p["evmReal"], p["evmSpoof"])["verdict"],
                         "SPOOF ALERT \u2014 MATCHING ENDS, DIFFERENT MIDDLE!")
        self.assertEqual(DF.compare_addresses(p["evmReal"], p["evmOther"])["verdict"], "DIFFERENT ADDRESS")


class Poison(unittest.TestCase):
    def test_lookalike(self):
        self.assertTrue(A.is_lookalike_address(REAL, SPOOF))
        self.assertFalse(A.is_lookalike_address(REAL, OTHER))
        self.assertFalse(A.is_lookalike_address(REAL, REAL))

    def test_spoof_pairs(self):
        pairs = PZ.find_spoof_pairs([tx(REAL, 2.5), tx(SPOOF, 0.000001), tx(OTHER, 0.000001)])
        self.assertEqual(len(pairs), 1)
        self.assertEqual((pairs[0]["realAddress"], pairs[0]["spoofAddress"]), (REAL, SPOOF))

    def test_dust(self):
        self.assertTrue(A.is_dust_amount("SOL", 0))
        self.assertTrue(A.is_dust_amount("SOL", 0.000999))
        self.assertFalse(A.is_dust_amount("SOL", 0.001))
        self.assertTrue(A.is_dust_amount("USDC", 0.009))
        self.assertFalse(A.is_dust_amount("USDC", 0.01))
        floods = PZ.find_dust_floods([tx(OTHER, 0.000001), tx(OTHER, 0), tx(REAL, 1.2)])
        self.assertEqual(len(floods), 1)
        self.assertEqual(floods[0]["count"], 2)

    def test_demos(self):
        r = demos.scan_demo_wallet("poisoned")
        self.assertEqual(r["verdict"], "HIGH RISK")
        self.assertEqual(len(r["spoofPairs"]), 3)
        self.assertRegex(r["headline"], "(?i)3 spoofed lookalike addresses")
        self.assertRegex(r["headline"], "(?i)do NOT copy addresses from your wallet history")
        r = demos.scan_demo_wallet("dust")
        self.assertEqual((r["verdict"], len(r["spoofPairs"]), r["dustPingCount"]), ("CAUTION", 0, 8))
        r = demos.scan_demo_wallet("clean")
        self.assertEqual((r["verdict"], len(r["spoofPairs"]), r["dustPingCount"]), ("CLEAN", 0, 0))
        for d in ("poisoned", "dust", "clean"):
            r = demos.scan_demo_wallet(d)
            blob = (r["headline"] + " " + " ".join(r["technical"])).lower()
            self.assertNotRegex(blob, "doxxed|doxed|zero minimum")


class ParseTx(unittest.TestCase):
    def test_sol_dust(self):
        transfers = PT.parse_transaction_transfers(WALLET, "sig1", {
            "slot": 1, "blockTime": 1,
            "transaction": {"message": {"accountKeys": [FRIEND, WALLET], "instructions": [
                {"program": "system", "parsed": {"type": "transfer", "info": {
                    "source": FRIEND, "destination": WALLET, "lamports": 1000}}}]}},
            "meta": {"err": None}})
        self.assertEqual(len(transfers), 1)
        self.assertEqual(transfers[0]["counterparty"], FRIEND)
        self.assertEqual(transfers[0]["amount"], 0.000001)
        self.assertTrue(transfers[0]["dust"])

    def test_plain_spl_transfer_dust_from_token_balances(self):
        # Plain SPL "transfer" (no tokenAmount) on a 6-decimal non-USDC mint with raw amount "1".
        mint = "So11111111111111111111111111111111111111112"
        src_ata = "SrcAta1111111111111111111111111111111111111"
        dst_ata = "DstAta1111111111111111111111111111111111111"
        transfers = PT.parse_transaction_transfers(WALLET, "sig_plain_spl", {
            "slot": 2, "blockTime": 2,
            "transaction": {"message": {"accountKeys": [SPOOF, src_ata, dst_ata], "instructions": [
                {"program": "spl-token", "parsed": {"type": "transfer", "info": {
                    "source": src_ata, "destination": dst_ata, "authority": SPOOF, "amount": "1"}}}]}},
            "meta": {
                "err": None,
                "preTokenBalances": [
                    {"accountIndex": 1, "mint": mint, "owner": SPOOF, "uiTokenAmount": {"decimals": 6}},
                ],
                "postTokenBalances": [
                    {"accountIndex": 2, "mint": mint, "owner": WALLET, "uiTokenAmount": {"decimals": 6}},
                ],
            }})
        self.assertEqual(len(transfers), 1)
        self.assertEqual(transfers[0]["counterparty"], SPOOF)
        self.assertAlmostEqual(transfers[0]["amount"], 0.000001)
        self.assertTrue(transfers[0]["dust"])
        rep = PZ.analyze_transfers(WALLET, [tx(REAL, 2.5), transfers[0]], {"source": "test"})
        self.assertEqual(rep["verdict"], "HIGH RISK")
        self.assertEqual(len(rep["spoofPairs"]), 1)

    def test_plain_spl_transfer_unknown_decimals_not_clean(self):
        # Plain SPL "transfer" with no token balances in meta -> unknown decimals must not be CLEAN.
        transfers = PT.parse_transaction_transfers(WALLET, "sig_unk_dec", {
            "slot": 3, "blockTime": 3,
            "transaction": {"message": {"accountKeys": [SPOOF, WALLET], "instructions": [
                {"program": "spl-token", "parsed": {"type": "transfer", "info": {
                    "source": SPOOF, "destination": WALLET, "authority": SPOOF, "amount": "1"}}}]}},
            "meta": {"err": None}})
        self.assertEqual(len(transfers), 1)
        self.assertTrue(transfers[0]["dust"])
        self.assertTrue(transfers[0].get("dustUnknown"))
        rep = PZ.analyze_transfers(WALLET, [tx(REAL, 2.5), transfers[0]], {"source": "test"})
        self.assertEqual(rep["verdict"], "HIGH RISK")

    def test_dest_owner_resolved_from_v0_loaded_addresses(self):
        # Versioned v0 tx: destination token account lives in meta.loadedAddresses.writable.
        mint = A.USDC_MINT
        src_ata = "SrcAta2222222222222222222222222222222222222"
        dst_ata = "DstAta2222222222222222222222222222222222222"
        transfers = PT.parse_transaction_transfers(WALLET, "sig_v0", {
            "slot": 4, "blockTime": 4,
            "transaction": {"message": {"accountKeys": [WALLET, src_ata], "instructions": [
                {"program": "spl-token", "parsed": {"type": "transfer", "info": {
                    "source": src_ata, "destination": dst_ata, "authority": WALLET, "amount": "5000000"}}}]}},
            "meta": {
                "err": None,
                "loadedAddresses": {"writable": [dst_ata], "readonly": []},
                "preTokenBalances": [
                    {"accountIndex": 1, "mint": mint, "owner": WALLET, "uiTokenAmount": {"decimals": 6}},
                ],
                "postTokenBalances": [
                    {"accountIndex": 2, "mint": mint, "owner": REAL, "uiTokenAmount": {"decimals": 6}},
                ],
            }})
        self.assertEqual(len(transfers), 1)
        self.assertEqual(transfers[0]["counterparty"], REAL)
        self.assertEqual(transfers[0]["direction"], "out")
        self.assertAlmostEqual(transfers[0]["amount"], 5.0)
        self.assertFalse(transfers[0]["dust"])

    def test_sol_balance_fallback_prefers_opposite_delta(self):
        # Fee payer or unrelated account is at index 0, actual sender is at index 2.
        transfers = PT.parse_transaction_transfers(WALLET, "sig_bal_fb", {
            "slot": 5, "blockTime": 5,
            "transaction": {"message": {"accountKeys": [OTHER, WALLET, SPOOF], "instructions": []}},
            "meta": {
                "err": None,
                "preBalances": [1000000, 5000000, 9000000],
                "postBalances": [1000000, 5001000, 8999000],
            }})
        self.assertEqual(len(transfers), 1)
        self.assertEqual(transfers[0]["counterparty"], SPOOF)
        self.assertEqual(transfers[0]["direction"], "in")
        self.assertTrue(transfers[0]["dust"])


class Guard(unittest.TestCase):
    def test_seed(self):
        r = web_secrets.inspect_secret_input(PHRASE)
        self.assertTrue(r["blocked"])
        self.assertEqual(r["kind"], "seed")

    def test_obfuscated(self):
        for s in ("\u200d".join(PHRASE.split(" ")), PHRASE.replace(" ", "-"), PHRASE.replace(" ", "/")):
            self.assertTrue(web_secrets.inspect_secret_input(s)["blocked"], repr(s))

    def test_labelled_and_json(self):
        self.assertEqual(web_secrets.inspect_secret_input("seed phrase: " + PHRASE)["kind"], "seed")
        kp = "[" + ",".join(str(i % 256) for i in range(64)) + "]"
        self.assertEqual(web_secrets.inspect_secret_input(kp)["kind"], "keypair")
        self.assertTrue(web_secrets.inspect_secret_input("keypair = " + kp)["blocked"])

    def test_base58_key(self):
        r = web_secrets.inspect_secret_input(FX["signatures"]["poisoned"][0])
        self.assertEqual((r["blocked"], r["kind"]), (True, "privateKey"))

    def test_public_allowed(self):
        for s in (REAL, FX["paste"]["evmReal"], FX["xprvPubkey"], FX["yprvPubkey"]):
            self.assertFalse(web_secrets.inspect_secret_input(s)["blocked"], s)
        self.assertIn("xprv", FX["xprvPubkey"])
        self.assertIn("yprv", FX["yprvPubkey"])

    def test_telegram_guard_extra(self):
        for s in (PHRASE, SOLKEY, "https://solscan.io/account/" + SOLKEY, B58_WIF, "[" + ",".join(["3"] * 64) + "]",
                  "0x" + "ab" * 32):
            self.assertTrue(secret_guard.is_secret(s), s[:20])
        for s in (REAL, A.USDC_MINT, "https://solscan.io/account/" + REAL):
            self.assertFalse(inputs.is_secret(s), s)


B58_WIF = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"


class RpcTests(unittest.TestCase):
    def test_secret_never_sent(self):
        calls = []

        def f(url, body, timeout_ms):
            calls.append(url)
            return 200, {"result": []}, False
        with self.assertRaises(rpc.RpcError) as cm:
            rpc.fetch_recent_transfers(PHRASE, {"fetchImpl": f, "retries": 1})
        self.assertEqual(cm.exception.code, "invalid")
        self.assertRegex(str(cm.exception), "(?i)secret")
        self.assertEqual(calls, [])

    def test_whitelist(self):
        self.assertTrue(RV.validate_rpc_body({"jsonrpc": "2.0", "id": 1, "method": "getSignaturesForAddress",
                                              "params": [REAL, {"limit": 40}]})["ok"])
        self.assertFalse(RV.validate_rpc_body({"jsonrpc": "2.0", "id": 1, "method": "sendTransaction",
                                               "params": ["nope"]})["ok"])

    def test_rate_limit(self):
        RV.reset_rate_limit_for_tests()
        for _ in range(40):
            self.assertTrue(RV.rate_limit("k", 40, 60000)["allowed"])
        self.assertFalse(RV.rate_limit("k", 40, 60000)["allowed"])

    def test_live_transport_blocks_other_hosts(self):
        with self.assertRaises(rpc.RpcError):
            rpc.live_fetch("https://example.com/", {}, 1000)


class Inputs(unittest.TestCase):
    def test_kinds(self):
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input(REAL)["kind"], "scan")
        self.assertEqual(inputs.parse_input("https://solscan.io/account/" + REAL)["wallet"], REAL)
        self.assertEqual(inputs.parse_input(REAL + " " + SPOOF)["kind"], "diff")
        self.assertEqual(inputs.parse_input("demo dust")["demo"], "dust")
        self.assertEqual(inputs.parse_input(PHRASE)["kind"], "secret")

    def test_render_label_safe(self):
        for s in ("", "demo", "demo poisoned", "demo dust", "demo clean", "demo solana", "demo evm", REAL + " " + SPOOF,
                  "@someone", "https://evil.example"):
            t, _ = render.run(s)
            self.assertNotIn("https://", t)
            self.assertNotRegex(t, r"@[A-Za-z0-9_]")
            self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)


if __name__ == "__main__":
    unittest.main()
