"""Comprehensive test suite for Phase 14A (/hlwallet, /copytrap, /polycheck).

Covers:
  * Strict canonical IPv4/IPv6 SSRF & redirect protection
  * Secret-paste Stop! guard checked BEFORE truncation (zero echo)
  * Over-length input warning (never silently truncate)
  * Telegram <= 3,900-char cap & standing-rule compliance
  * Unit & mocked-API tests for /hlwallet, /copytrap, /polycheck
  * Adversarial inputs (hostile names, banned words, huge position lists)
  * Non-flaky live-smoke tests against public free APIs
"""

from __future__ import annotations

import socket
import unittest
from unittest.mock import patch
import urllib.request

from phase14a import check_copytrap, check_hlwallet, check_polycheck
from phase14a.net import HttpError, _SafeRedirectHandler, validate_url
from phase14a.safety import (
    MAX_TELEGRAM_CHARS,
    SECRET_WARNING,
    check_output_compliance,
    detect_secret_paste,
    enforce_telegram_cap,
    guard_input,
    is_valid_evm_address,
    is_valid_solana_address,
)

SAMPLE_EVM = "0x1111111111111111111111111111111111111111"
SAMPLE_SOL_WALLET = "9xQeWvG816bUx9EPjHmaT23yvVM2ZWbrrpZb9PusVFin"
SAMPLE_MINT_A = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
SAMPLE_MINT_B = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
SAMPLE_FUNDER_1 = "4Nd1mBQtrMJVYVfKf2PJy9NZUZdTAsp7D4xWLs4gDB4T"
SAMPLE_FUNDER_2 = "5Q544fKrFoe6tsEbD7S8EmxGTJYAKtTVhAW5Q5pge4j1"
SAMPLE_FUNDER_3 = "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8"


def _make_b58_64bytes() -> str:
    """Construct a deterministic 64-byte Base58 string (fake Solana secret key for testing)."""
    alphabet = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
    raw = bytes([(i * 7 + 13) % 256 for i in range(64)])
    num = int.from_bytes(raw, "big")
    chars = []
    while num > 0:
        num, rem = divmod(num, 58)
        chars.append(alphabet[rem])
    return "".join(reversed(chars))


class TestSSRFAndNet(unittest.TestCase):
    """Canonical IPv4/IPv6 SSRF and redirect guard tests."""

    def test_rejects_noncanonical_ipv4_literals(self):
        bad_urls = [
            "https://0x7f000001/info",
            "https://0x7f.0.0.1/info",
            "https://2130706433/info",
            "https://127.1/info",
            "https://127.0.1/info",
            "https://0177.0.0.1/info",
            "https://017700000001/info",
            "https://10.1/info",
        ]
        for url in bad_urls:
            with self.subTest(url=url):
                with self.assertRaises(HttpError) as ctx:
                    validate_url(url, resolve_dns=False)
                self.assertEqual(ctx.exception.code, "ssrf_blocked")

    def test_rejects_private_loopback_linklocal_ipv6_and_local_hosts(self):
        bad_urls = [
            "https://127.0.0.1/info",
            "https://10.0.0.5/info",
            "https://172.16.0.1/info",
            "https://192.168.1.1/info",
            "https://169.254.169.254/latest/meta-data/",
            "https://100.64.0.1/info",
            "https://0.0.0.0/info",
            "https://[::1]/info",
            "https://[::ffff:127.0.0.1]/info",
            "https://localhost/info",
            "https://metadata.internal/info",
            "https://printer.local/info",
        ]
        for url in bad_urls:
            with self.subTest(url=url):
                with self.assertRaises(HttpError) as ctx:
                    validate_url(url, resolve_dns=False)
                self.assertEqual(ctx.exception.code, "ssrf_blocked")

    def test_rejects_bad_schemes_and_credentials_and_unlisted_hosts(self):
        for url in [
            "http://api.hyperliquid.xyz/info",
            "file:///etc/passwd",
            "ftp://api.hyperliquid.xyz/info",
            "https://user:pass@api.hyperliquid.xyz/info",
        ]:
            with self.subTest(url=url):
                with self.assertRaises(HttpError) as ctx:
                    validate_url(url, allowed_hosts={"api.hyperliquid.xyz"}, resolve_dns=False)
                self.assertEqual(ctx.exception.code, "ssrf_blocked")

        with self.assertRaises(HttpError) as ctx:
            validate_url("https://evil.example.com/info", allowed_hosts={"api.hyperliquid.xyz"}, resolve_dns=False)
        self.assertEqual(ctx.exception.code, "ssrf_blocked")

    def test_rejects_post_dns_resolution_to_private_ip(self):
        fake_infos = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))]
        with patch("phase14a.net.socket.getaddrinfo", return_value=fake_infos):
            with self.assertRaises(HttpError) as ctx:
                validate_url("https://api.hyperliquid.xyz/info", allowed_hosts={"api.hyperliquid.xyz"}, resolve_dns=True)
            self.assertEqual(ctx.exception.code, "ssrf_blocked")

    def test_allows_public_dns_resolution_on_allowlisted_host(self):
        fake_infos = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        with patch("phase14a.net.socket.getaddrinfo", return_value=fake_infos):
            parsed = validate_url("https://api.hyperliquid.xyz/info", allowed_hosts={"api.hyperliquid.xyz"}, resolve_dns=True)
            self.assertEqual(parsed.hostname, "api.hyperliquid.xyz")

    def test_safe_redirect_handler_blocks_ssrf_and_too_many_hops(self):
        handler = _SafeRedirectHandler(allowed_hosts={"api.hyperliquid.xyz"}, max_redirects=2)
        req = urllib.request.Request("https://api.hyperliquid.xyz/info", method="GET")

        with self.assertRaises(HttpError) as ctx:
            handler.redirect_request(req, None, 302, "Found", {}, "https://0x7f000001/secret")
        self.assertEqual(ctx.exception.code, "ssrf_blocked")

        handler2 = _SafeRedirectHandler(allowed_hosts={"api.hyperliquid.xyz"}, max_redirects=1)
        fake_infos = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        with patch("phase14a.net.socket.getaddrinfo", return_value=fake_infos):
            new_req = handler2.redirect_request(req, None, 302, "Found", {}, "https://api.hyperliquid.xyz/v2")
            self.assertEqual(new_req.get_method(), "GET")
            with self.assertRaises(HttpError) as ctx2:
                handler2.redirect_request(req, None, 302, "Found", {}, "https://api.hyperliquid.xyz/v3")
            self.assertEqual(ctx2.exception.code, "ssrf_blocked")


class TestSafetyGuards(unittest.TestCase):
    """Secret-paste Stop!, over-length warning, and Telegram cap tests."""

    def test_secret_paste_seed_phrase_even_when_padded_past_4000_chars(self):
        seed = "abandon ability able about above absent absorb abstract absurd abuse access accident"
        padded = ("hello " * 800) + seed
        self.assertGreater(len(padded), 4000)
        self.assertTrue(detect_secret_paste(padded))

        for fn in (check_hlwallet, check_copytrap, check_polycheck):
            with self.subTest(fn=fn.__name__):
                res = fn(padded)
                self.assertFalse(res["ok"])
                self.assertTrue(res.get("blocked"))
                self.assertEqual(res["text"], SECRET_WARNING)
                self.assertNotIn("abandon", res["text"])
                self.assertNotIn("accident", res["text"])

    def test_secret_paste_hex_key_b58_key_and_json_keypair_zero_echo(self):
        hex_key = "0x" + "ab" * 32
        b58_key = _make_b58_64bytes()
        json_kp = "[" + ",".join(str((i * 3) % 255) for i in range(64)) + "]"

        for secret in (hex_key, b58_key, json_kp):
            with self.subTest(kind=secret[:10]):
                warn = guard_input(secret)
                self.assertEqual(warn, SECRET_WARNING)
                self.assertNotIn(secret[:12], warn)

    def test_overlength_benign_input_warns_never_truncates(self):
        long_benign = "Z" * 2500
        for fn in (check_hlwallet, check_copytrap, check_polycheck):
            with self.subTest(fn=fn.__name__):
                res = fn(long_benign)
                self.assertFalse(res["ok"])
                self.assertTrue(res.get("blocked"))
                self.assertIn("too long", res["text"].lower())

    def test_enforce_telegram_cap_preserves_nfa(self):
        huge = "Line item data\n" * 600
        capped = enforce_telegram_cap(huge)
        self.assertLessEqual(len(capped), MAX_TELEGRAM_CHARS)
        self.assertIn("Not financial advice (NFA)", capped)

    def test_address_validators(self):
        self.assertTrue(is_valid_evm_address(SAMPLE_EVM))
        self.assertFalse(is_valid_evm_address("0x1234"))
        self.assertFalse(is_valid_evm_address(SAMPLE_SOL_WALLET))
        self.assertTrue(is_valid_solana_address(SAMPLE_SOL_WALLET))
        self.assertFalse(is_valid_solana_address(SAMPLE_EVM))
        self.assertFalse(is_valid_solana_address("0OIl_not_base58"))


class TestHLWallet(unittest.TestCase):
    """Unit & mocked-API tests for /hlwallet."""

    def test_high_risk_whale_positions_and_flags(self):
        def fake_fetch(payload):
            t = payload["type"]
            if t == "clearinghouseState":
                return {
                    "marginSummary": {
                        "accountValue": "100000.0",
                        "totalNtlPos": "1500000.0",
                        "totalMarginUsed": "82000.0",
                    },
                    "withdrawable": "18000.0",
                    "assetPositions": [
                        {
                            "type": "oneWay",
                            "position": {
                                "coin": "BTC",
                                "szi": "12.0",
                                "entryPx": "100000.0",
                                "positionValue": "1200000.0",
                                "unrealizedPnl": "-15000.0",
                                "liquidationPx": "97000.0",
                                "leverage": {"type": "cross", "value": 25},
                            },
                        },
                        {
                            "type": "oneWay",
                            "position": {
                                "coin": "ETH",
                                "szi": "-100.0",
                                "entryPx": "3000.0",
                                "positionValue": "300000.0",
                                "unrealizedPnl": "8500.0",
                                "liquidationPx": "3600.0",
                                "leverage": {"type": "isolated", "value": 10},
                            },
                        },
                    ],
                }
            if t == "userFills":
                return [
                    {"coin": "BTC", "closedPnl": "4200.5", "time": 1766000000000},
                    {"coin": "ETH", "closedPnl": "-1200.0", "time": 1766003600000},
                ]
            if t == "spotClearinghouseState":
                return {
                    "balances": [
                        {"coin": "USDC", "total": "25000.0"},
                        {"coin": "HYPE", "total": "500.0"},
                    ]
                }
            raise AssertionError(f"Unexpected payload {t}")

        res = check_hlwallet(f"/hlwallet {SAMPLE_EVM}", fetcher=fake_fetch)
        self.assertTrue(res["ok"])
        self.assertIn("HIGH RISK", res["risk_badge"])
        self.assertEqual(len(res["positions"]), 2)
        self.assertEqual(res["positions"][0]["coin"], "BTC")
        self.assertEqual(res["positions"][0]["side"], "LONG")
        self.assertAlmostEqual(res["positions"][0]["dist_liq_pct"], 3.0, places=2)
        self.assertTrue(any("Extreme leverage" in f for f in res["risk_flags"]))
        self.assertTrue(any("Near liquidation" in f for f in res["risk_flags"]))
        self.assertTrue(any("High concentration" in f for f in res["risk_flags"]))
        self.assertTrue(any("Heavy margin use" in f for f in res["risk_flags"]))
        self.assertEqual(check_output_compliance(res["text"]), [])

    def test_partial_coverage_when_fills_timeout(self):
        def fake_fetch(payload):
            if payload["type"] == "clearinghouseState":
                return {
                    "marginSummary": {"accountValue": "500.0", "totalNtlPos": "0", "totalMarginUsed": "0"},
                    "withdrawable": "500.0",
                    "assetPositions": [],
                }
            if payload["type"] == "userFills":
                raise HttpError("timeout", "API request timed out.")
            return {"balances": []}

        res = check_hlwallet(SAMPLE_EVM, fetcher=fake_fetch)
        self.assertTrue(res["ok"])
        self.assertIn("FLAT", res["risk_badge"])
        self.assertIn("Partial Coverage", res["text"])
        self.assertEqual(check_output_compliance(res["text"]), [])

    def test_hostile_coin_names_and_many_positions_stay_compliant(self):
        def fake_fetch(payload):
            if payload["type"] == "clearinghouseState":
                pos = []
                for i in range(25):
                    pos.append({
                        "position": {
                            "coin": f"SCAM_RUG_{i}",
                            "szi": "10",
                            "entryPx": "100",
                            "positionValue": str(1000 + i),
                            "unrealizedPnl": "50",
                            "liquidationPx": "50",
                            "leverage": {"type": "cross", "value": 5},
                        }
                    })
                return {
                    "marginSummary": {"accountValue": "50000", "totalNtlPos": "30000", "totalMarginUsed": "6000"},
                    "withdrawable": "44000",
                    "assetPositions": pos,
                }
            return [] if payload["type"] == "userFills" else {"balances": []}

        res = check_hlwallet(SAMPLE_EVM, fetcher=fake_fetch)
        self.assertTrue(res["ok"])
        self.assertEqual(check_output_compliance(res["text"]), [])

    def test_invalid_address_rejected(self):
        res = check_hlwallet(SAMPLE_SOL_WALLET)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "invalid_address")
        self.assertEqual(check_output_compliance(res["text"]), [])


class TestCopyTrap(unittest.TestCase):
    """Unit & mocked-API tests for /copytrap."""

    @staticmethod
    def _make_swap_tx(wallet: str, mint: str, pre_amt: float, post_amt: float, block_time: int, sol_delta_lamports: int):
        return {
            "blockTime": block_time,
            "transaction": {"message": {"accountKeys": [{"pubkey": wallet}], "instructions": []}},
            "meta": {
                "err": None,
                "preBalances": [10_000_000_000],
                "postBalances": [10_000_000_000 + sol_delta_lamports],
                "preTokenBalances": [{"owner": wallet, "mint": mint, "uiTokenAmount": {"uiAmount": pre_amt}}] if pre_amt > 0 else [],
                "postTokenBalances": [{"owner": wallet, "mint": mint, "uiTokenAmount": {"uiAmount": post_amt}}] if post_amt > 0 else [],
            },
        }

    @staticmethod
    def _make_fund_tx(wallet: str, funder: str, block_time: int, lamports: int = 500_000_000):
        return {
            "blockTime": block_time,
            "transaction": {
                "message": {
                    "accountKeys": [{"pubkey": funder}, {"pubkey": wallet}],
                    "instructions": [
                        {"parsed": {"type": "transfer", "info": {"source": funder, "destination": wallet, "lamports": lamports}}}
                    ],
                }
            },
            "meta": {
                "err": None,
                "preBalances": [2_000_000_000, 1_000_000_000],
                "postBalances": [2_000_000_000 - lamports, 1_000_000_000 + lamports],
                "preTokenBalances": [],
                "postTokenBalances": [],
            },
        }

    def test_high_trap_risk_repeated_ultrashort_flips_and_micro_lp(self):
        txs = {
            "sig1": self._make_swap_tx(SAMPLE_SOL_WALLET, SAMPLE_MINT_A, 0.0, 1000.0, 1766000000, -1_000_000_000),
            "sig2": self._make_swap_tx(SAMPLE_SOL_WALLET, SAMPLE_MINT_A, 1000.0, 0.0, 1766000045, +1_400_000_000),
            "sig3": self._make_swap_tx(SAMPLE_SOL_WALLET, SAMPLE_MINT_B, 0.0, 5000.0, 1766000200, -1_000_000_000),
            "sig4": self._make_swap_tx(SAMPLE_SOL_WALLET, SAMPLE_MINT_B, 5000.0, 0.0, 1766000230, +1_300_000_000),
            "sig5": self._make_fund_tx(SAMPLE_SOL_WALLET, SAMPLE_FUNDER_1, 1765999000),
            "sig6": self._make_fund_tx(SAMPLE_SOL_WALLET, SAMPLE_FUNDER_2, 1765999100),
            "sig7": self._make_fund_tx(SAMPLE_SOL_WALLET, SAMPLE_FUNDER_3, 1765999200),
        }

        def fake_rpc(method, params):
            if method == "getSignaturesForAddress":
                return [{"signature": s, "err": None} for s in txs]
            if method == "getTransaction":
                return txs[params[0]]
            raise AssertionError(method)

        def fake_dex(mints):
            return {
                "pairs": [
                    {
                        "chainId": "solana",
                        "dexId": "raydium",
                        "baseToken": {"address": SAMPLE_MINT_A, "symbol": "THIN1"},
                        "liquidity": {"usd": 6500.0},
                        "fdv": 42000.0,
                    },
                    {
                        "chainId": "solana",
                        "dexId": "pumpfun",
                        "baseToken": {"address": SAMPLE_MINT_B, "symbol": "THIN2"},
                        "liquidity": {"usd": 9800.0},
                        "fdv": 60000.0,
                    },
                ]
            }

        res = check_copytrap(
            f"/copytrap {SAMPLE_SOL_WALLET} {SAMPLE_MINT_A}",
            rpc_fetcher=fake_rpc,
            dex_fetcher=fake_dex,
        )
        self.assertTrue(res["ok"])
        self.assertIn("HIGH TRAP RISK", res["risk_badge"])
        self.assertEqual(len(res["ultra_short_flips"]), 2)
        self.assertEqual(len(res["micro_lp_buys"]), 2)
        self.assertEqual(res["funders_count"], 3)
        self.assertIn("based on last 7 parsed transaction(s)", res["text"])
        self.assertIn("never guesses or invents unseen side-wallet links", res["text"])
        self.assertEqual(check_output_compliance(res["text"]), [])

    def test_clean_wallet_and_partial_rpc_coverage(self):
        txs = {
            "sig1": self._make_swap_tx(SAMPLE_SOL_WALLET, SAMPLE_MINT_A, 0.0, 500.0, 1766000000, -1_000_000_000),
            "sig2": self._make_swap_tx(SAMPLE_SOL_WALLET, SAMPLE_MINT_A, 500.0, 0.0, 1766007200, +1_100_000_000),
        }

        def fake_rpc(method, params):
            if method == "getSignaturesForAddress":
                return [{"signature": "sig1", "err": None}, {"signature": "sig2", "err": None}, {"signature": "sig3", "err": None}]
            if method == "getTransaction":
                if params[0] == "sig3":
                    raise HttpError("rate_limited", "RPC rate-limited.")
                return txs[params[0]]
            raise AssertionError(method)

        def fake_dex(mints):
            return {
                "pairs": [{
                    "chainId": "solana",
                    "dexId": "orca",
                    "baseToken": {"address": SAMPLE_MINT_A, "symbol": "DEEP"},
                    "liquidity": {"usd": 450000.0},
                    "fdv": 5000000.0,
                }]
            }

        res = check_copytrap(SAMPLE_SOL_WALLET, rpc_fetcher=fake_rpc, dex_fetcher=fake_dex)
        self.assertTrue(res["ok"])
        self.assertIn("NO OBVIOUS TRAP PATTERN", res["risk_badge"])
        self.assertEqual(res["sample_window"]["txs_parsed"], 2)
        self.assertEqual(res["sample_window"]["txs_failed"], 1)
        self.assertIn("Partial Coverage", res["text"])
        self.assertEqual(check_output_compliance(res["text"]), [])

    def test_invalid_wallet_and_invalid_token_ca(self):
        r1 = check_copytrap("not-a-wallet")
        self.assertFalse(r1["ok"])
        self.assertEqual(r1["error"], "invalid_wallet")
        r2 = check_copytrap(f"{SAMPLE_SOL_WALLET} bad_ca")
        self.assertFalse(r2["ok"])
        self.assertEqual(r2["error"], "invalid_token_ca")


class TestPolyCheck(unittest.TestCase):
    """Unit & mocked-API tests for /polycheck."""

    def test_market_url_with_thin_lp_ambiguity_concentration_and_fresh_trader(self):
        cond = "0x" + "aa" * 32
        fresh_w = "0x2222222222222222222222222222222222222222"
        now_ts = 1766100000.0

        def fake_fetch(url):
            if "/markets/slug/sample-event-slug" in url:
                return {
                    "slug": "sample-event-slug",
                    "question": "Will Project X ship v2 before July?",
                    "conditionId": cond,
                    "outcomes": '["Yes", "No"]',
                    "outcomePrices": '["0.62", "0.38"]',
                    "volumeNum": 95000.0,
                    "liquidityNum": 12000.0,
                    "endDate": "2027-07-01T00:00:00Z",
                    "resolutionSource": "",
                    "description": "Resolves Yes based on consensus of credible reporting at its discretion.",
                }
            if "/v2/holders?condition=" in url:
                return {
                    "data": [{
                        "token_id": "1",
                        "holders": [
                            {"proxy_wallet": fresh_w, "amount": 50000.0, "outcome_index": 0},
                            {"proxy_wallet": SAMPLE_EVM, "amount": 10000.0, "outcome_index": 0},
                            {"proxy_wallet": "0x3333333333333333333333333333333333333333", "amount": 5000.0, "outcome_index": 0},
                        ],
                    }]
                }
            if "/v2/trades?condition=" in url:
                return {
                    "data": [
                        {"proxy_wallet": fresh_w, "size": 5000.0, "price": 0.62, "timestamp": int(now_ts - 3600)},
                    ]
                }
            if f"/v2/activity?user={fresh_w}" in url:
                return {
                    "data": [
                        {"timestamp": int(now_ts - 7200), "type": "TRADE"},
                        {"timestamp": int(now_ts - 3600), "type": "TRADE"},
                    ]
                }
            raise AssertionError(f"Unexpected URL: {url}")

        res = check_polycheck(
            "https://polymarket.com/event/sample-event-slug",
            fetcher=fake_fetch,
            now_ts=now_ts,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "market")
        self.assertTrue(any("Thin liquidity" in f for f in res["risk_flags"]))
        self.assertTrue(any("Resolution-rule" in f for f in res["risk_flags"]))
        self.assertTrue(any("Concentrated holder" in f for f in res["risk_flags"]))
        self.assertTrue(any("Fresh-wallet" in f for f in res["risk_flags"]))
        self.assertEqual(check_output_compliance(res["text"]), [])

    def test_event_slug_fallback_when_market_slug_404(self):
        cond = "0x" + "bb" * 32

        def fake_fetch(url):
            if "/markets/slug/multi-event" in url:
                raise HttpError("not_found", "Not found (HTTP 404).", status=404)
            if "/events?slug=multi-event" in url:
                return [{
                    "slug": "multi-event",
                    "markets": [
                        {
                            "slug": "sub-low",
                            "question": "Low vol sub?",
                            "conditionId": cond,
                            "outcomes": ["Yes", "No"],
                            "outcomePrices": ["0.1", "0.9"],
                            "volumeNum": 1000.0,
                            "liquidityNum": 50000.0,
                            "resolutionSource": "https://official.example.com",
                            "description": "Clear official data source.",
                        },
                        {
                            "slug": "sub-high",
                            "question": "High vol sub?",
                            "conditionId": cond,
                            "outcomes": ["Yes", "No"],
                            "outcomePrices": ["0.55", "0.45"],
                            "volumeNum": 500000.0,
                            "liquidityNum": 120000.0,
                            "resolutionSource": "https://official.example.com",
                            "description": "Clear official data source.",
                        },
                    ],
                }]
            if "/v2/holders" in url:
                return {"data": []}
            if "/v2/trades" in url:
                return {"data": []}
            raise AssertionError(url)

        res = check_polycheck("multi-event", fetcher=fake_fetch)
        self.assertTrue(res["ok"])
        self.assertIn("High vol sub?", res["text"])
        self.assertIn("2 sub-markets", res["text"])
        self.assertEqual(check_output_compliance(res["text"]), [])

    def test_wallet_mode_fresh_and_single_market_concentrated(self):
        now_ts = 1766100000.0

        def fake_fetch(url):
            if "/v2/positions?user=" in url:
                return {
                    "data": [{
                        "condition_id": "0x" + "cc" * 32,
                        "title": "Big Binary Outcome?",
                        "outcome": "Yes",
                        "current_value": 15000.0,
                        "entry_cost_usdc": 14000.0,
                        "avg_price": 0.70,
                        "current_price": 0.75,
                        "unrealized_pnl": 1000.0,
                        "realized_pnl": 0.0,
                        "status": "OPEN",
                    }]
                }
            if "/v2/activity?user=" in url:
                return {
                    "data": [
                        {"timestamp": int(now_ts - 86400), "type": "TRADE"},
                        {"timestamp": int(now_ts - 3600), "type": "TRADE"},
                    ]
                }
            raise AssertionError(url)

        res = check_polycheck(SAMPLE_EVM, fetcher=fake_fetch, now_ts=now_ts)
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "wallet")
        self.assertTrue(any("Fresh / low-history" in f for f in res["risk_flags"]))
        self.assertTrue(any("Single-market concentration" in f for f in res["risk_flags"]))
        self.assertEqual(check_output_compliance(res["text"]), [])

    def test_rejects_non_polymarket_url(self):
        res = check_polycheck("https://evil.example.com/event/foo")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "non_polymarket_url")
        self.assertEqual(check_output_compliance(res["text"]), [])


class TestLiveSmoke(unittest.TestCase):
    """Non-flaky live-smoke checks against real public free APIs."""

    def test_live_hlwallet_smoke(self):
        res = check_hlwallet("0x0000000000000000000000000000000000000000")
        self.assertIn("text", res)
        self.assertLessEqual(len(res["text"]), MAX_TELEGRAM_CHARS)
        self.assertEqual(check_output_compliance(res["text"]), [])
        if res["ok"]:
            self.assertIn("Hyperliquid Wallet Check", res["text"])

    def test_live_polycheck_market_smoke(self):
        res = check_polycheck("xi-jinping-out-before-2027")
        self.assertIn("text", res)
        self.assertLessEqual(len(res["text"]), MAX_TELEGRAM_CHARS)
        self.assertEqual(check_output_compliance(res["text"]), [])
        if res["ok"]:
            self.assertEqual(res["mode"], "market")
            self.assertIn("Implied Odds", res["text"])

    def test_live_copytrap_smoke(self):
        # Use a small tx budget so public RPC stays fast & non-flaky
        res = check_copytrap(SAMPLE_SOL_WALLET, sig_limit=3, max_txs=2)
        self.assertIn("text", res)
        self.assertLessEqual(len(res["text"]), MAX_TELEGRAM_CHARS)
        self.assertEqual(check_output_compliance(res["text"]), [])


if __name__ == "__main__":
    unittest.main()
