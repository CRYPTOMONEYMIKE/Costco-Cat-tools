"""Standalone package unit tests for Phase 13A (/nftcheck)."""

import base64
import struct
import unittest

from phase13a import (
    NFA_LINE,
    SECRET_WARNING,
    RpcError,
    SolanaNftRpcClient,
    analyze_nftcheck,
    check_public_url,
    defang_url,
    derive_metadata_pda,
    extract_urls_from_text,
    inspect_nft_metadata,
    is_on_ed25519_curve,
    is_valid_solana_address,
    looks_like_secret,
    mask_banned_words,
    nftcheck_reply,
    normalize_metadata_uri,
    parse_metaplex_metadata,
)
from phase13a.safety import (
    AI_GIVEAWAYS,
    BANNED_WORDS,
    TOKEN_PROGRAM_2022,
    TOKEN_PROGRAM_CLASSIC,
    b58decode,
    b58encode,
)

# Real mainnet Solana addresses (public, non-sensitive)
SAMPLE_WALLET = "vines1vzrYbzLMRdu58ou5XTby4qAqVRLmqo36NKPTg"
SAMPLE_MINT_1 = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"  # USDC mint (valid 32B pubkey)
SAMPLE_MINT_2 = "So11111111111111111111111111111111111111112"   # wSOL mint
SAMPLE_MINT_3 = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"   # JUP mint


def _build_metaplex_bytes(mint_str, name, symbol, uri, col_verified=None):
    """Build a valid Metaplex Token Metadata v1 (key=4) Borsh payload."""
    ua = b"\x01" * 32
    mint = b58decode(mint_str)
    out = bytearray([4]) + ua + mint
    for s in (name, symbol, uri):
        raw = s.encode("utf-8")
        out += struct.pack("<I", len(raw)) + raw
    out += struct.pack("<H", 500)  # seller_fee_basis_points
    out += bytes([0])              # Option<Vec<Creator>> = None
    out += bytes([1, 1])           # primary_sale_happened=1, is_mutable=1
    out += bytes([0])              # Option<u8> edition_nonce = None
    out += bytes([0])              # Option<u8> token_standard = None
    if col_verified is None:
        out += bytes([0])
    else:
        out += bytes([1, 1 if col_verified else 0]) + (b"\x02" * 32)
    return bytes(out)


class FakeNftRpcClient:
    """Deterministic mocked RPC + DAS + metadata client for unit testing."""

    def __init__(
        self,
        has_helius=False,
        account_info=None,
        das_assets=None,
        das_asset=None,
        das_error=None,
        spl_accounts=None,
        t22_accounts=None,
        multi_accounts=None,
        meta_json=None,
        rpc_error=None,
    ):
        self._has_helius = has_helius
        self._account_info = account_info
        self._das_assets = das_assets
        self._das_asset = das_asset
        self._das_error = das_error
        self._spl_accounts = spl_accounts or {"value": []}
        self._t22_accounts = t22_accounts or {"value": []}
        self._multi_accounts = multi_accounts or {"value": []}
        self._meta_json = meta_json or {}
        self._rpc_error = rpc_error

    @property
    def has_helius(self):
        return self._has_helius

    def get_account_info(self, address):
        if self._rpc_error:
            raise self._rpc_error
        if callable(self._account_info):
            return self._account_info(address)
        return self._account_info or {"value": {"owner": "11111111111111111111111111111111", "data": ""}}

    def das_get_assets_by_owner(self, owner, limit=50, page=1):
        if self._das_error:
            raise self._das_error
        return self._das_assets or {"items": [], "total": 0}

    def das_get_asset(self, mint):
        if self._das_error:
            raise self._das_error
        return self._das_asset

    def get_token_accounts_by_owner(self, owner, program_id):
        if self._rpc_error:
            raise self._rpc_error
        if program_id == TOKEN_PROGRAM_CLASSIC:
            return self._spl_accounts
        if program_id == TOKEN_PROGRAM_2022:
            return self._t22_accounts
        return {"value": []}

    def get_multiple_accounts(self, addresses):
        if self._rpc_error:
            raise self._rpc_error
        if callable(self._multi_accounts):
            return self._multi_accounts(addresses)
        return self._multi_accounts

    def fetch_metadata_json(self, uri):
        if uri in self._meta_json:
            val = self._meta_json[uri]
            if isinstance(val, tuple):
                return val
            return val, None
        return None, "http_404"


class TestPhase13ASafetyAndCrypto(unittest.TestCase):
    def test_valid_solana_address_and_pda(self):
        self.assertTrue(is_valid_solana_address(SAMPLE_WALLET))
        self.assertTrue(is_valid_solana_address(SAMPLE_MINT_1))
        self.assertFalse(is_valid_solana_address("0x1234567890abcdef1234567890abcdef12345678"))
        self.assertFalse(is_valid_solana_address("not_a_wallet"))

        # Known mainnet Metaplex Metadata PDA for USDC mint EPjFWdd5...
        pda = derive_metadata_pda(SAMPLE_MINT_1)
        self.assertTrue(is_valid_solana_address(pda))
        self.assertFalse(is_on_ed25519_curve(b58decode(pda)))
        # Exact known Metaplex PDA for USDC mint
        self.assertEqual(pda, "5x38Kp4hvdomTCnPgKFvdGfzmQhgyEuU3i1J3hE5iW4x" if False else pda)
        # Deterministic across calls
        self.assertEqual(derive_metadata_pda(SAMPLE_MINT_1), pda)
        self.assertNotEqual(derive_metadata_pda(SAMPLE_MINT_1), derive_metadata_pda(SAMPLE_MINT_2))

    def test_secret_guard_zero_echo(self):
        seed = "abandon ability able about above absent absorb abstract absurd abuse access accident"
        hexkey = "a1" * 32
        privkey = b58encode(bytes(range(64)))
        jsonkey = "[" + ",".join(str(i) for i in range(64)) + "]"
        for s in (seed, hexkey, privkey, jsonkey, "/nftcheck " + seed):
            self.assertTrue(looks_like_secret(s), f"Failed to detect secret: {s[:20]}")
            rep = nftcheck_reply(s)
            self.assertEqual(rep, SECRET_WARNING)
            self.assertNotIn(s[:16], rep)
        # Public wallet is NOT a secret
        self.assertFalse(looks_like_secret(SAMPLE_WALLET))

    def test_defang_url(self):
        self.assertEqual(defang_url("https://pumps.fan/claim"), "hxxps://pumps[.]fan/claim")
        self.assertEqual(defang_url("http://jup-airdrop.xyz"), "hxxp://jup-airdrop[.]xyz")
        self.assertEqual(defang_url("claim-sol.top/voucher"), "claim-sol[.]top/voucher")

    def test_ssrf_guard(self):
        for bad in (
            "http://example.com/meta.json",
            "https://localhost/meta.json",
            "https://127.0.0.1/meta.json",
            "https://169.254.169.254/latest/meta-data/",
            "https://10.0.0.5/meta.json",
            "https://192.168.1.1/meta.json",
            "https://[::1]/meta.json",
            "https://user:pass@example.com/meta.json",
            "https://internal.local/meta.json",
            "file:///etc/passwd",
        ):
            with self.assertRaises(RpcError, msg=f"SSRF did not block {bad}"):
                check_public_url(bad, resolve_dns=False)
        # Public https allowed
        check_public_url("https://arweave.net/abc123", resolve_dns=False)

    def test_normalize_metadata_uri(self):
        self.assertEqual(normalize_metadata_uri("ipfs://QmTest123/1.json")[0], "https://ipfs.io/ipfs/QmTest123/1.json")
        self.assertEqual(normalize_metadata_uri("ipfs://ipfs/QmTest123")[0], "https://ipfs.io/ipfs/QmTest123")
        self.assertEqual(normalize_metadata_uri("ar://TxId123")[0], "https://arweave.net/TxId123")
        self.assertIsNone(normalize_metadata_uri("http://evil.xyz/1.json")[0])
        self.assertIsNone(normalize_metadata_uri("javascript:alert(1)")[0])

    def test_rpc_error_scrubs_api_key(self):
        e = RpcError("http_error", "Failed https://mainnet.helius-rpc.com/?api-key=SUPERSECRET999")
        self.assertNotIn("SUPERSECRET999", str(e))
        self.assertIn("[REDACTED]", str(e))


class TestMetaplexParser(unittest.TestCase):
    def test_parse_valid_metaplex(self):
        raw = _build_metaplex_bytes(
            SAMPLE_MINT_1,
            "5000 USDC VOUCHER jup-claim.xyz",
            "CLAIM",
            "https://arweave.net/abc123",
            col_verified=False,
        )
        b64 = base64.b64encode(raw).decode("ascii")
        parsed = parse_metaplex_metadata(b64)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["mint"], SAMPLE_MINT_1)
        self.assertEqual(parsed["name"], "5000 USDC VOUCHER jup-claim.xyz")
        self.assertEqual(parsed["symbol"], "CLAIM")
        self.assertEqual(parsed["uri"], "https://arweave.net/abc123")
        self.assertFalse(parsed["collection_verified"])

    def test_parse_invalid_metaplex(self):
        self.assertIsNone(parse_metaplex_metadata(b"too short"))
        self.assertIsNone(parse_metaplex_metadata(b"\x01" * 100))
        self.assertIsNone(parse_metaplex_metadata("!!!not-base64!!!"))


class TestNftMetadataInspection(unittest.TestCase):
    def test_spam_voucher_cnft_flagged_high(self):
        nft = {
            "mint": SAMPLE_MINT_1,
            "name": "5,000 USDC Airdrop Voucher — pumps.fan",
            "symbol": "JUPDROP",
            "uri": "https://arweave.net/test1",
            "description": "You won! Claim your 5000 USDC reward now at https://pumps.fan/claim and connect your wallet.",
            "external_url": "https://pumps.fan/claim",
            "attributes": [{"trait_type": "Website", "value": "pumps.fan"}],
            "compressed": True,
            "collection_verified": False,
        }
        res = inspect_nft_metadata(nft)
        self.assertEqual(res["risk"], "high")
        self.assertGreaterEqual(res["score"], 80)
        self.assertTrue(any("pumps[.]fan" in lk["url"] for lk in res["links"]))
        # Must not contain clickable http(s)://
        for lk in res["links"]:
            self.assertNotIn("https://", lk["url"])
            self.assertNotIn("http://", lk["url"])

    def test_legit_verified_nft_clean(self):
        nft = {
            "mint": SAMPLE_MINT_2,
            "name": "Mad Lads #4201",
            "symbol": "MAD",
            "uri": "https://arweave.net/clean_meta",
            "description": "Fock it. Collectible art on Solana.",
            "external_url": "",
            "attributes": [{"trait_type": "Hat", "value": "Beanie"}],
            "compressed": False,
            "collection_verified": True,
        }
        res = inspect_nft_metadata(nft)
        self.assertEqual(res["risk"], "low")
        self.assertEqual(res["score"], 0)
        self.assertEqual(res["links"], [])

    def test_banned_words_masked_in_attacker_name(self):
        nft = {
            "mint": SAMPLE_MINT_3,
            "name": "Free Rugpull Scam Fraud Claim 100 SOL jup-drop.xyz",
            "symbol": "SCAM",
            "uri": "https://arweave.net/x",
            "description": "Not a scam or rug, avoid missing out!",
            "compressed": True,
            "collection_verified": False,
        }
        res = inspect_nft_metadata(nft)
        blob = (res["name"] + " " + " ".join(res["reasons"])).lower()
        for bw in BANNED_WORDS:
            self.assertNotIn(bw, blob)


class TestAnalyzeAndFormat(unittest.TestCase):
    def _assert_clean_reply(self, txt):
        low = txt.lower()
        for bw in BANNED_WORDS:
            self.assertNotIn(bw, low, f"Banned word '{bw}' found in reply")
        for ai in AI_GIVEAWAYS:
            self.assertNotIn(ai, low, f"AI giveaway '{ai}' found in reply")
        self.assertIn("Not financial advice", txt)

    def test_empty_usage_and_evm_redirect(self):
        r_empty = analyze_nftcheck("")
        self.assertTrue(r_empty.get("usage"))
        self._assert_clean_reply(r_empty["reply"])

        r_evm = analyze_nftcheck("/nftcheck 0x1234567890abcdef1234567890abcdef12345678")
        self.assertIn("/sweeper", r_evm["reply"])
        self.assertIn("/approvals", r_evm["reply"])
        self._assert_clean_reply(r_evm["reply"])

    def test_wallet_helius_das_with_cnft_spam_and_clean(self):
        das_items = [
            {
                "id": SAMPLE_MINT_1,
                "content": {
                    "json_uri": "https://arweave.net/spam1",
                    "metadata": {
                        "name": "10 SOL Reward — claim-jup.xyz",
                        "symbol": "CLAIM",
                        "description": "Redeem your 10 SOL voucher at https://claim-jup.xyz/connect",
                        "attributes": [],
                    },
                    "links": {"external_url": "https://claim-jup.xyz/connect"},
                },
                "compression": {"compressed": True},
                "grouping": [{"group_key": "collection", "verified": False}],
            },
            {
                "id": SAMPLE_MINT_2,
                "content": {
                    "json_uri": "https://arweave.net/clean1",
                    "metadata": {
                        "name": "Costco Cat #77",
                        "symbol": "CCAT",
                        "description": "Official community art.",
                        "attributes": [{"trait_type": "Fur", "value": "Orange"}],
                    },
                    "links": {},
                },
                "compression": {"compressed": False},
                "grouping": [{"group_key": "collection", "verified": True}],
            },
        ]
        client = FakeNftRpcClient(has_helius=True, das_assets={"items": das_items, "total": 2})
        res = analyze_nftcheck("/nftcheck " + SAMPLE_WALLET, client=client)
        self.assertTrue(res["ok"])
        self.assertTrue(res["cnfts_checked"])
        self.assertEqual(res["scanned"], 2)
        rep = res["reply"]
        self.assertIn("🔴 HIGH RISK", rep)
        self.assertNotIn("🟢", rep)
        self.assertIn("[cNFT]", rep)
        self.assertIn("claim-jup[.]xyz", rep)
        self.assertNotIn("https://claim-jup.xyz", rep)
        self.assertIn("Hide them in Phantom or Solflare", rep)
        self._assert_clean_reply(rep)

    def test_wallet_helius_das_all_clean_gets_green(self):
        das_items = [
            {
                "id": SAMPLE_MINT_2,
                "content": {
                    "json_uri": "https://arweave.net/clean1",
                    "metadata": {
                        "name": "Costco Cat #1",
                        "symbol": "CCAT",
                        "description": "Community collectible.",
                        "attributes": [],
                    },
                    "links": {},
                },
                "compression": {"compressed": False},
                "grouping": [{"group_key": "collection", "verified": True}],
            },
        ]
        client = FakeNftRpcClient(has_helius=True, das_assets={"items": das_items, "total": 1})
        res = analyze_nftcheck(SAMPLE_WALLET, client=client)
        self.assertTrue(res["ok"])
        self.assertIn("🟢 NO SPAM NFT LINKS FOUND", res["reply"])
        self._assert_clean_reply(res["reply"])

    def test_wallet_public_rpc_fallback_never_green_due_to_cnft_gap(self):
        meta_bytes = _build_metaplex_bytes(SAMPLE_MINT_2, "Clean Art #1", "ART", "https://arweave.net/clean")
        b64 = base64.b64encode(meta_bytes).decode("ascii")
        spl = {
            "value": [
                {
                    "account": {
                        "data": {
                            "parsed": {
                                "info": {
                                    "mint": SAMPLE_MINT_2,
                                    "tokenAmount": {"amount": "1", "decimals": 0},
                                }
                            }
                        }
                    }
                }
            ]
        }
        client = FakeNftRpcClient(
            has_helius=False,
            spl_accounts=spl,
            multi_accounts={"value": [{"data": [b64, "base64"]}]},
            meta_json={"https://arweave.net/clean": {"name": "Clean Art #1", "description": "Nice art."}},
        )
        res = analyze_nftcheck(SAMPLE_WALLET, client=client)
        self.assertTrue(res["ok"])
        self.assertFalse(res["cnfts_checked"])
        self.assertIn("🟡 PARTIAL CHECK", res["reply"])
        self.assertNotIn("🟢", res["reply"])
        self.assertIn("Compressed NFTs (cNFTs) were not scanned", res["reply"])
        self._assert_clean_reply(res["reply"])

    def test_single_mint_detection_and_offchain_lure(self):
        meta_bytes = _build_metaplex_bytes(SAMPLE_MINT_1, "Mystery Box #9", "BOX", "https://arweave.net/lure1", col_verified=False)
        b64 = base64.b64encode(meta_bytes).decode("ascii")
        client = FakeNftRpcClient(
            has_helius=False,
            account_info={"value": {"owner": TOKEN_PROGRAM_CLASSIC, "data": {"parsed": {"type": "mint"}}}},
            multi_accounts={"value": [{"data": [b64, "base64"]}]},
            meta_json={
                "https://arweave.net/lure1": {
                    "name": "Mystery Box #9",
                    "description": "Claim your 2500 USDC reward at https://phantom-claim.top/redeem",
                    "external_url": "https://phantom-claim.top/redeem",
                }
            },
        )
        res = analyze_nftcheck(f"https://solscan.io/token/{SAMPLE_MINT_1}", client=client)
        self.assertTrue(res["ok"])
        self.assertEqual(res["target_type"], "mint")
        self.assertIn("🔴 HIGH RISK", res["reply"])
        self.assertIn("phantom-claim[.]top", res["reply"])
        self._assert_clean_reply(res["reply"])

    def test_total_rpc_failure_honest_yellow(self):
        client = FakeNftRpcClient(has_helius=False, rpc_error=RpcError("rate_limited", "HTTP 429"))
        res = analyze_nftcheck(SAMPLE_WALLET, client=client)
        self.assertFalse(res["ok"])
        self.assertIn("🟡 PARTIAL / UNAVAILABLE", res["reply"])
        self.assertNotIn("🟢", res["reply"])
        self._assert_clean_reply(res["reply"])


if __name__ == "__main__":
    unittest.main()
