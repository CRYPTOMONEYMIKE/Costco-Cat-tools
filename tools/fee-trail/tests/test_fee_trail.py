#!/usr/bin/env python3
"""Offline unit tests for Fee Trail Telegram port (mirrors fee-trail web v2 tests + Telegram hardening)."""
import base64
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ft import render as R  # noqa: E402
from ft.base58 import decode_base58, encode_base58  # noqa: E402
from ft.check import run_check  # noqa: E402
from ft.constants import (DEFAULT_PUBKEY, PUMP_FEES_PROGRAM_ID, PUMP_PROGRAM_ID, RPC_ERROR_MESSAGE,  # noqa: E402
                          BONDING_CURVE_DISCRIMINATOR, SHARING_CONFIG_DISCRIMINATOR)
from ft.decode import decode_bonding_curve, decode_sharing_config  # noqa: E402
from ft.demos import build_demo_report  # noqa: E402
from ft.guard import inspect_fee_trail_input  # noqa: E402
from ft.market import pick_best_pair  # noqa: E402
from ft.net import FeeTrailClient, RpcReadError, rpc_attempt_order  # noqa: E402
from ft.pda import bonding_curve_pda, creator_vault_pda, decode_public_key, sharing_config_pda  # noqa: E402
from ft.rent import rent_exempt_lamports, unclaimed_lamports  # noqa: E402
from ft.scan import scan_mint  # noqa: E402

WSOL = "So11111111111111111111111111111111111111112"


def key(fill):
    return encode_base58(bytes([fill]) * 32)


def w64(buf, off, v):
    buf[off:off + 8] = int(v).to_bytes(8, "little")


def build_curve(length, creator=None, complete=False, mayhem=False, cashback=False, holder=False, creator_fee=0):
    d = bytearray(length)
    d[:8] = BONDING_CURVE_DISCRIMINATOR
    for i, off in enumerate((8, 16, 24, 32, 40)):
        w64(d, off, (i + 1) * 1000)
    d[48] = 1 if complete else 0
    if length >= 81 and creator:
        d[49:81] = decode_public_key(creator)
    if length >= 82:
        d[81] = 1 if mayhem else 0
    if length >= 83:
        d[82] = 1 if cashback else 0
    if length >= 125:
        d[124] = 1 if holder else 0
    if length >= 141:
        w64(d, 125, creator_fee)
    return bytes(d)


def build_sharing(mint, admin, revoked, holders, status=1, length=1024):
    d = bytearray(length)
    d[:8] = SHARING_CONFIG_DISCRIMINATOR
    d[8], d[9], d[10] = 255, 2, status
    d[11:43] = decode_public_key(mint)
    d[43:75] = decode_public_key(admin)
    d[75] = 1 if revoked else 0
    d[76:80] = len(holders).to_bytes(4, "little")
    off = 80
    for addr, bps in holders:
        d[off:off + 32] = decode_public_key(addr)
        d[off + 32:off + 34] = bps.to_bytes(2, "little")
        off += 34
    return bytes(d)


def acct(data, owner, lamports, space=None):
    return {"lamports": lamports, "owner": owner, "data": [base64.b64encode(data).decode(), "base64"],
            "executable": False, "space": len(data) if space is None else space}


class Fake:
    """Fake transport: accounts dict keyed by address; records every call."""

    def __init__(self, accounts=None, down=False, rent=329_600, market=None, fail_hosts=()):
        self.accounts = accounts or {}
        self.down = down
        self.rent = rent
        self.market = market if market is not None else []
        self.fail_hosts = set(fail_hosts)
        self.calls = []

    def __call__(self, url, payload, timeout):
        self.calls.append((url, payload))
        if "dexscreener" in url:
            return self.market
        if "coingecko" in url:
            return {"solana": {"usd": 150}}
        host = url.split("/")[2]
        if self.down or host in self.fail_hosts:
            raise RpcReadError("down")
        if payload["method"] == "getMinimumBalanceForRentExemption":
            return {"result": self.rent}
        addr = payload["params"][0]
        return {"result": {"value": self.accounts.get(addr)}}

    def requested_accounts(self):
        out = []
        for _url, p in self.calls:
            if p and p.get("method") == "getAccountInfo":
                out.append(p["params"][0])
        return out


MINT = key(11)
CREATOR = key(12)


class TestBase58(unittest.TestCase):
    def test_default_pubkey_roundtrip(self):
        # Kepler #2 v1 blocker: all-zero key must be exactly 32 '1's and decode to 32 bytes.
        self.assertEqual(encode_base58(bytes(32)), DEFAULT_PUBKEY)
        self.assertEqual(len(decode_base58(DEFAULT_PUBKEY)), 32)
        self.assertEqual(decode_public_key(DEFAULT_PUBKEY), bytes(32))

    def test_roundtrip_random(self):
        for fill in (1, 7, 200, 255):
            self.assertEqual(encode_base58(decode_base58(key(fill))), key(fill))


class TestDecode(unittest.TestCase):
    def test_layouts(self):
        self.assertEqual(decode_bonding_curve(build_curve(49))["layout"], "classic-49")
        self.assertIsNone(decode_bonding_curve(build_curve(49))["creator"])
        c = decode_bonding_curve(build_curve(166, CREATOR, mayhem=True, cashback=True))
        self.assertEqual(c["layout"], "v166")
        self.assertEqual(c["creator"], CREATOR)
        self.assertTrue(c["is_mayhem_mode"])
        self.assertTrue(c["is_cashback_coin"])
        self.assertIsNone(c["created_at_slot"])
        v = decode_bonding_curve(build_curve(206, CREATOR, complete=True, holder=True))
        self.assertEqual(v["layout"], "v206")
        self.assertTrue(v["complete"])
        self.assertTrue(v["is_holder_reward"])
        self.assertEqual(v["created_at_slot"], 0)

    def test_all_zero_creator_is_unknown(self):
        d = bytearray(build_curve(81))
        self.assertEqual(decode_bonding_curve(bytes(d))["creator"], None)

    def test_non_curve(self):
        self.assertIsNone(decode_bonding_curve(bytes(81)))
        self.assertIsNone(decode_bonding_curve(bytes(10)))

    def test_sharing(self):
        s = decode_sharing_config(build_sharing(key(3), key(4), True, [(key(5), 6000), (key(6), 4000)]))
        self.assertEqual(s["mint"], key(3))
        self.assertEqual(s["admin"], key(4))
        self.assertTrue(s["admin_revoked"])
        self.assertEqual(s["status"], "active")
        self.assertEqual(s["shareholders"], [{"address": key(5), "share_bps": 6000}, {"address": key(6), "share_bps": 4000}])
        self.assertFalse(decode_sharing_config(build_sharing(key(3), key(4), False, [(key(5), 10000)]))["admin_revoked"])
        self.assertEqual(decode_sharing_config(build_sharing(key(3), key(4), False, [], status=0))["status"], "paused")


class TestPdaRent(unittest.TestCase):
    def test_pdas_distinct_stable(self):
        mint = "4dZiccXcNN3NJ9kCMb9vdccntHQYDPibGYCowXvKpump"
        curve = bonding_curve_pda(mint)
        self.assertEqual(curve, bonding_curve_pda(mint))
        self.assertNotEqual(curve[0], mint)
        self.assertTrue(0 <= curve[1] <= 255)
        vault = creator_vault_pda(key(42))
        sharing = sharing_config_pda(mint)
        self.assertEqual(len({curve[0], vault[0], sharing[0]}), 3)
        self.assertNotEqual(bonding_curve_pda(key(1))[0], bonding_curve_pda(key(2))[0])

    def test_rent(self):
        self.assertEqual(rent_exempt_lamports(0), 890_880)
        self.assertEqual(unclaimed_lamports(890_880, 0), 0)


class TestMarket(unittest.TestCase):
    def test_quote_only_returns_none(self):
        pairs = [{"baseToken": {"address": "OTHER", "name": "Other", "symbol": "OTH"},
                  "quoteToken": {"address": MINT}, "priceUsd": "1.23", "liquidity": {"usd": 9000}}]
        self.assertIsNone(pick_best_pair(pairs, MINT))

    def test_highest_liquidity(self):
        pairs = [{"baseToken": {"address": MINT}, "priceUsd": "0.01", "liquidity": {"usd": 10}},
                 {"baseToken": {"address": MINT}, "priceUsd": "0.02", "liquidity": {"usd": 500}}]
        self.assertEqual(pick_best_pair(pairs, MINT)["priceUsd"], "0.02")


class TestRpc(unittest.TestCase):
    def test_round_robin(self):
        self.assertEqual(rpc_attempt_order(["a", "b"])[:4], ["a", "b", "a", "b"])
        f = Fake(down=True)
        c = FeeTrailClient(transport=f)
        with self.assertRaises(RpcReadError):
            c.rpc("getAccountInfo", [MINT, {}])
        hosts = [h for h, _ in c.calls]
        self.assertEqual(hosts[:4], ["solana-rpc.publicnode.com", "solana.api.pocket.network",
                                     "solana-rpc.publicnode.com", "solana.api.pocket.network"])

    def test_fallback_used(self):
        f = Fake(fail_hosts={"solana-rpc.publicnode.com"})
        c = FeeTrailClient(transport=f)
        self.assertIsNone(c.rpc("getAccountInfo", [MINT, {}])["value"])

    def test_write_method_refused(self):
        c = FeeTrailClient(transport=Fake())
        with self.assertRaises(RpcReadError):
            c.rpc("sendTransaction", [])


class TestScan(unittest.TestCase):
    def test_not_pump(self):
        out = scan_mint(FeeTrailClient(transport=Fake()), MINT)
        self.assertEqual(out["status"], "not_pump")

    def test_wrong_owner_not_pump(self):
        f = Fake({bonding_curve_pda(MINT)[0]: acct(build_curve(166, CREATOR), key(77), 1)})
        self.assertEqual(scan_mint(FeeTrailClient(transport=f), MINT)["status"], "not_pump")

    def test_rpc_down_never_fake_zero(self):
        out = scan_mint(FeeTrailClient(transport=Fake(down=True)), MINT)
        self.assertEqual(out["status"], "rpc_error")
        self.assertEqual(out["message"], RPC_ERROR_MESSAGE)
        text = R.render(out)
        self.assertNotIn("$0", text)
        self.assertNotIn("no fees", text.lower())

    def test_single_creator_subtracts_rent_and_skips_sharing_fetch(self):
        curve_pda = bonding_curve_pda(MINT)[0]
        vault = creator_vault_pda(CREATOR)[0]
        sharing = sharing_config_pda(MINT)[0]
        f = Fake({curve_pda: acct(build_curve(166, CREATOR), PUMP_PROGRAM_ID, 2_000_000),
                  vault: acct(b"", DEFAULT_PUBKEY, 1_284_000_000 + 329_600, space=0)},
                 market=[{"baseToken": {"address": MINT, "name": "Trail", "symbol": "TRL"},
                          "quoteToken": {"address": WSOL}, "priceUsd": "0.01", "priceNative": "0.0001",
                          "liquidity": {"usd": 1000}}])
        out = scan_mint(FeeTrailClient(transport=f), MINT)
        self.assertEqual(out["status"], "ok")
        r = out["report"]
        self.assertEqual(r["fee_mode"], "single")
        self.assertEqual(r["creator"], CREATOR)
        self.assertEqual(r["recipients"][0]["share_bps"], 10_000)
        self.assertEqual(r["unclaimed_lamports"], 1_284_000_000)
        self.assertEqual(r["token_symbol"], "TRL")
        self.assertAlmostEqual(r["unclaimed_usd"], 1.284 * 100, places=3)
        self.assertNotIn(sharing, f.requested_accounts())

    def test_missing_vault_is_zero_unclaimed(self):
        f = Fake({bonding_curve_pda(MINT)[0]: acct(build_curve(81, CREATOR), PUMP_PROGRAM_ID, 1)})
        r = scan_mint(FeeTrailClient(transport=f), MINT)["report"]
        self.assertEqual(r["unclaimed_lamports"], 0)

    def test_unknown_creator_old_curve(self):
        f = Fake({bonding_curve_pda(MINT)[0]: acct(build_curve(49), PUMP_PROGRAM_ID, 1)})
        r = scan_mint(FeeTrailClient(transport=f), MINT)["report"]
        self.assertEqual(r["fee_mode"], "unknown-creator")
        self.assertIsNone(r["unclaimed_lamports"])
        self.assertIn("older curve", R.render_report(r))

    def test_all_zero_creator_does_not_crash(self):
        f = Fake({bonding_curve_pda(MINT)[0]: acct(build_curve(81), PUMP_PROGRAM_ID, 1)})
        out = scan_mint(FeeTrailClient(transport=f), MINT)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["report"]["fee_mode"], "unknown-creator")

    def test_holder_rewards(self):
        f = Fake({bonding_curve_pda(MINT)[0]: acct(build_curve(206, CREATOR, holder=True), PUMP_PROGRAM_ID, 1)})
        r = scan_mint(FeeTrailClient(transport=f), MINT)["report"]
        self.assertEqual(r["fee_mode"], "holder-rewards")
        self.assertIn("holder-rewards vault", R.render_report(r))

    def _sharing_fake(self, sharing_mint, revoked=False, owner=PUMP_FEES_PROGRAM_ID):
        sp = sharing_config_pda(MINT)[0]
        accounts = {bonding_curve_pda(MINT)[0]: acct(build_curve(206, sp, complete=True), PUMP_PROGRAM_ID, 1),
                    sp: acct(build_sharing(sharing_mint, key(33), revoked, [(key(31), 6000), (key(32), 4000)]),
                             owner, 1_000_000),
                    creator_vault_pda(sp)[0]: acct(b"", DEFAULT_PUBKEY, 329_600, space=0)}
        return Fake(accounts)

    def test_sharing_split(self):
        out = scan_mint(FeeTrailClient(transport=self._sharing_fake(MINT)), MINT)
        r = out["report"]
        self.assertEqual(r["fee_mode"], "sharing")
        self.assertFalse(r["admin_revoked"])
        self.assertEqual([x["share_bps"] for x in r["recipients"]], [6000, 4000])
        text = R.render_report(r)
        self.assertIn("split can still change", text)
        self.assertIn("60%", text)

    def test_sharing_locked(self):
        r = scan_mint(FeeTrailClient(transport=self._sharing_fake(MINT, revoked=True)), MINT)["report"]
        self.assertIn("locked split", R.render_report(r))
        self.assertIn("Admin revoked", R.render_report(r))

    def test_sharing_mint_mismatch_is_rpc_error(self):
        out = scan_mint(FeeTrailClient(transport=self._sharing_fake(key(99))), MINT)
        self.assertEqual(out["status"], "rpc_error")

    def test_sharing_wrong_owner_is_rpc_error(self):
        out = scan_mint(FeeTrailClient(transport=self._sharing_fake(MINT, owner=key(5))), MINT)
        self.assertEqual(out["status"], "rpc_error")

    def test_market_failure_does_not_fail_scan(self):
        class NoMarket(Fake):
            def __call__(self, url, payload, timeout):
                if "dexscreener" in url or "coingecko" in url:
                    raise RpcReadError("market down")
                return super().__call__(url, payload, timeout)
        f = NoMarket({bonding_curve_pda(MINT)[0]: acct(build_curve(166, CREATOR), PUMP_PROGRAM_ID, 1)})
        out = scan_mint(FeeTrailClient(transport=f), MINT)
        self.assertEqual(out["status"], "ok")
        self.assertIsNone(out["report"]["unclaimed_usd"])

    def test_quote_only_market_does_not_borrow_name(self):
        f = Fake({bonding_curve_pda(MINT)[0]: acct(build_curve(166, CREATOR), PUMP_PROGRAM_ID, 1)},
                 market=[{"baseToken": {"address": key(50), "name": "Other", "symbol": "OTH"},
                          "quoteToken": {"address": MINT}, "priceUsd": "2", "liquidity": {"usd": 5}}])
        r = scan_mint(FeeTrailClient(transport=f), MINT)["report"]
        self.assertIsNone(r["token_name"])


SEED = " ".join(["abandon"] * 11 + ["about"])
SECRETS = {
    "12-word": SEED,
    "15-word": " ".join(["abandon"] * 14 + ["about"]),
    "18-word": " ".join(["abandon"] * 17 + ["about"]),
    "21-word": " ".join(["abandon"] * 20 + ["about"]),
    "24-word": " ".join(["abandon"] * 23 + ["about"]),
    "numbered": " ".join("%d. abandon" % i for i in range(1, 12)) + " 12. about",
    "numbered-tight": " ".join("%d)abandon" % i for i in range(1, 12)) + " 12)about",
    "13-word": " ".join(["abandon"] * 13),
    "prose": "my seed phrase is " + SEED,
    "prefixed": "seed: " + SEED,
    "64-hex": "a" * 64,
    "0x-64-hex": "0x" + "b" * 64,
    "128-hex": "c" * 128,
    "json-keypair": json.dumps(list(range(64))),
    "json-quoted": json.dumps([str(i) for i in range(64)]),
    "bare-bytes": " ".join(str(i) for i in range(64)),
    "pem": "-" * 5 + "BEGIN OPENSSH PRIVATE KEY" + "-" * 5,
    "xprv": "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
    "nsec1": "nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5",
    "base58-64": encode_base58(bytes(range(64))),
    "hex-in-link": "https://solscan.io/token/" + "a" * 64,
}


class Exploding:
    def __call__(self, *a, **k):
        raise AssertionError("network call attempted")


class TestGuard(unittest.TestCase):
    def test_secrets_refused_before_network(self):
        for label, s in SECRETS.items():
            with self.subTest(label):
                g = inspect_fee_trail_input(s)
                self.assertFalse(g["ok"], label)
                self.assertTrue(g["refused_private"], label)
                out = run_check(s, FeeTrailClient(transport=Exploding()))
                self.assertEqual(out["status"], "secret")
                text = R.render(out)
                self.assertNotIn(s[:16], text)

    def test_mint_and_links(self):
        mint = "4dZiccXcNN3NJ9kCMb9vdccntHQYDPibGYCowXvKpump"
        for raw in (mint, "https://pump.fun/coin/" + mint, "pump.fun/" + mint,
                    "https://dexscreener.com/solana/" + mint, "https://solscan.io/token/" + mint,
                    "https://solscan.io/account/" + mint + "?cluster=mainnet"):
            g = inspect_fee_trail_input(raw)
            self.assertEqual(g.get("mint"), mint, raw)

    def test_invalid(self):
        for raw in ("hello there", "BONK", "0x" + "a" * 40, "1234"):
            g = inspect_fee_trail_input(raw)
            self.assertFalse(g["ok"], raw)
            self.assertFalse(g["refused_private"], raw)

    def test_usage_and_demos(self):
        self.assertEqual(inspect_fee_trail_input("")["kind"], "usage")
        self.assertEqual(inspect_fee_trail_input("demo")["demo"], "list")
        self.assertEqual(inspect_fee_trail_input("demo locked")["demo"], "sharing-locked")


class TestRenderDemos(unittest.TestCase):
    def test_demos_offline(self):
        for q, want in (("demo single", "100% of creator fees go to one wallet"),
                        ("demo sharing", "split can still change"),
                        ("demo locked", "locked split")):
            out = run_check(q, FeeTrailClient(transport=Exploding()))
            text = R.render(out)
            self.assertIn(want, text)
            self.assertIn("DEMO", text)

    def test_demo_rent(self):
        self.assertEqual(build_demo_report("single")["vault_rent_lamports"], 890_880)

    def test_label_safe_and_cleaned_names(self):
        r = build_demo_report("single")
        r["token_name"] = "@evil https://scam.example <b>"  # noqa: S105  # nosec B105 - fake token name for the label-safety test, not a secret
        text = R.render_report(r)
        self.assertNotIn("@", text)
        self.assertNotIn("http", text)
        self.assertNotIn("<", text)
        self.assertIn("Not financial advice", text)

    def test_many_recipients_plus_more(self):
        r = build_demo_report("sharing-locked")
        r["recipients"] = [{"address": key(i + 1), "share_bps": 1000} for i in range(10)]
        self.assertIn("+2 more", R.render_report(r))

    def test_curve_waiting_quote_units(self):
        r = build_demo_report("single")
        r["curve_creator_fee_lamports"] = 5000
        r["flags"]["quote_mint"] = key(9)
        self.assertIn("5000 quote-token units", R.render_report(r))
        r["flags"]["quote_mint"] = WSOL
        self.assertIn("curve waiting: 0.000005 SOL", R.render_report(r))


if __name__ == "__main__":
    unittest.main(verbosity=2)
