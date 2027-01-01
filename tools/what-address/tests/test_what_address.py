#!/usr/bin/env python3
"""Unit tests for What Is This Address? (offline; network replaced by fakes)."""
import base64
import hashlib
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from whataddress import check, demos, inputs, scan  # noqa: E402
from whataddress.ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM  # noqa: E402
from whataddress.base58 import decode_base58, encode_base58  # noqa: E402


def addr(tag):
    return encode_base58(hashlib.sha256(("whataddress-" + tag).encode()).digest())


MINT = addr("mint")
MINT22 = addr("mint22")
POOL = addr("pool")
CURVE = addr("curve")
WALLET = addr("wallet")
EMPTY = addr("empty")
TA = addr("token-account")
TA_POOL = addr("pool-vault")
FEE = addr("fee")
META = addr("meta")
NONCE = addr("nonce")
STAKE = addr("stake")
UNKNOWN_POOL = addr("unknown-pool")
OWNER = addr("owner")
SYS = scan.SYSTEM
WSOL = scan.WSOL
PUMPSWAP = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"


def mpl_bytes(mint, name, symbol):
    def s(x):
        b = x.encode()
        return struct.pack("<I", len(b)) + b
    return (bytes([4]) + bytes(32) + decode_base58(mint) + s(name) + s(symbol) + s("https://example.invalid/x.json")
            + bytes(3))


def fee_bytes(mint):
    return scan.PUMP_FEE_DISC + bytes([254, 2, 1]) + decode_base58(mint) + bytes(900)


class FakeRpc:
    def __init__(self):
        self.accounts = {}
        self.raw = {}
        self.vaults = {}
        self.fail = False
        self.calls = []

    def put(self, a, owner, parsed=None, executable=False, lamports=1, space=0, raw=None):
        data = {"parsed": parsed, "program": "x"} if parsed is not None else ["", "base64"]
        self.accounts[a] = {"owner": owner, "executable": executable, "lamports": lamports, "space": space,
                            "data": data}
        if raw is not None:
            self.raw[a] = (raw, owner)

    def add_mint(self, mint, program="spl", decimals=6, supply="1000000000", t22_meta=None, mint_auth=None,
                 freeze=None):
        info = {"decimals": decimals, "supply": supply, "mintAuthority": mint_auth, "freezeAuthority": freeze}
        if t22_meta:
            info["extensions"] = [{"extension": "tokenMetadata", "state": t22_meta}]
        self.put(mint, SPL_TOKEN_PROGRAM if program == "spl" else TOKEN_2022_PROGRAM,
                 {"type": "mint", "info": info}, space=82)

    def add_ta(self, a, mint, owner, amount="12.5", state="initialized", program="spl"):
        self.put(a, SPL_TOKEN_PROGRAM if program == "spl" else TOKEN_2022_PROGRAM,
                 {"type": "account", "info": {"mint": mint, "owner": owner, "state": state,
                                              "tokenAmount": {"uiAmountString": amount}}}, space=165)

    def __call__(self, method, params):
        self.calls.append((method, params[0] if params else None))
        if self.fail:
            raise scan.net.RpcError("network error", True)
        if method == "getAccountInfo":
            a = params[0]
            enc = (params[1] or {}).get("encoding")
            if enc == "base64":
                if a in self.raw:
                    raw, owner = self.raw[a]
                    return {"value": {"owner": owner, "data": [base64.b64encode(raw).decode(), "base64"]}}
                return {"value": self.accounts.get(a)}
            return {"value": self.accounts.get(a)}
        if method == "getTokenAccountsByOwner":
            pool, prog = params[0], params[1]["programId"]
            return {"value": self.vaults.get((pool, prog), [])}
        raise AssertionError("unexpected rpc " + method)


class FakeGet:
    def __init__(self, pairs=None, jup=None, dex_tokens=None):
        self.pairs = pairs or {}
        self.jup = jup or {}
        self.dex_tokens = dex_tokens or {}
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        if "dex/pairs/solana/" in url:
            a = url.rsplit("/", 1)[1]
            p = self.pairs.get(a)
            return {"pairs": [p] if p else None}
        if "tokens/v2/search" in url:
            q = url.split("query=", 1)[1]
            t = self.jup.get(q)
            return [t] if t else []
        if "dex/tokens/" in url:
            a = url.rsplit("/", 1)[1]
            return {"pairs": self.dex_tokens.get(a)}
        raise AssertionError("unexpected url " + url)


def pair(pool, base, bsym, quote, qsym, liq=1000.0, dex="pumpswap"):
    return {"chainId": "solana", "pairAddress": pool, "dexId": dex, "labels": [],
            "baseToken": {"address": base, "symbol": bsym, "name": bsym},
            "quoteToken": {"address": quote, "symbol": qsym, "name": qsym},
            "liquidity": {"usd": liq}}


def world():
    rpc = FakeRpc()
    rpc.add_mint(MINT, "spl")
    pda = scan.metadata_pda(MINT)
    rpc.raw[pda] = (mpl_bytes(MINT, "Test Cat", "TCAT"), scan.METAPLEX)
    rpc.accounts[pda] = {"owner": scan.METAPLEX, "data": ["", "base64"]}
    rpc.add_mint(MINT22, "token2022", t22_meta={"name": "Pump Cat", "symbol": "PCAT"}, supply="5000000000")
    rpc.put(WALLET, SYS, lamports=2_500_000_000)
    rpc.put(POOL, PUMPSWAP, space=301)
    rpc.put(CURVE, scan.PUMP_CURVE_PROGRAM, space=206)
    rpc.add_ta(TA, MINT, OWNER)
    rpc.put(OWNER, SYS)
    rpc.add_ta(TA_POOL, MINT22, POOL, amount="900", program="token2022")
    rpc.put(FEE, scan.PUMP_FEE_PROGRAM, space=1024, raw=fee_bytes(MINT22))
    rpc.put(scan.SPL_TOKEN_PROGRAM, "BPFLoaderUpgradeab1e11111111111111111111111", executable=True, space=36)
    rpc.put(META, scan.METAPLEX, space=679, raw=mpl_bytes(MINT, "Test Cat", "TCAT"))
    rpc.put(NONCE, SYS, {"type": "nonce", "info": {"authority": OWNER}}, space=80)
    rpc.put(STAKE, "Stake11111111111111111111111111111111111111", space=200)
    rpc.put(UNKNOWN_POOL, addr("weird-program"), space=500)
    get = FakeGet(pairs={
        POOL: pair(POOL, MINT, "TCAT", WSOL, "SOL", 12345.0),
        CURVE: pair(CURVE, MINT22, "PCAT", WSOL, "SOL", 3000.0, dex="pumpfun"),
        UNKNOWN_POOL: pair(UNKNOWN_POOL, MINT, "TCAT", WSOL, "SOL", 50.0, dex="newdex"),
    })
    return rpc, get


def run(text, rpc, get):
    return check.run(text, rpc, get)[0]


class TestInputs(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input("help")["kind"], "empty")

    def test_address(self):
        p = inputs.parse_input(MINT)
        self.assertEqual((p["kind"], p["address"]), ("address", MINT))

    def test_links(self):
        for link, hint in (("https://solscan.io/account/" + POOL, "account"),
                           ("https://solscan.io/token/" + MINT, "token"),
                           ("https://explorer.solana.com/address/" + POOL, "account"),
                           ("https://dexscreener.com/solana/" + POOL, "dexpair"),
                           ("https://pump.fun/coin/" + MINT, "token"),
                           ("https://birdeye.so/token/" + MINT + "?chain=solana", "token")):
            p = inputs.parse_input(link)
            self.assertEqual(p["kind"], "address", link)
            self.assertEqual(p["hint"], hint, link)

    def test_sol_names(self):
        for t, name in (("bonfida.sol", "bonfida"), ("@toly.sol", "toly"), ("Bonfida.SOL", "bonfida"),
                        ("sub.bonfida.sol", "sub.bonfida"), ("abc.sns", "abc")):
            p = inputs.parse_input(t)
            self.assertEqual(p["kind"], "solname", t)
            self.assertEqual(p["name"], name, t)

    def test_evm(self):
        self.assertEqual(inputs.parse_input("0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045")["kind"], "evm")

    def test_invalid(self):
        for t in ("hello world", "https://example.com/claim", "notanaddress", "$BONK", "abc"):
            self.assertEqual(inputs.parse_input(t)["kind"], "invalid", t)

    def test_demos(self):
        for d in demos.DEMO_ORDER:
            self.assertEqual(inputs.parse_input("demo " + d), {"kind": "demo", "demo": d})
            self.assertEqual(inputs.parse_input("demo-" + d), {"kind": "demo", "demo": d})
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")

    def test_secrets(self):
        seed = " ".join(["abandon"] * 11 + ["about"])
        self.assertEqual(inputs.parse_input(seed)["kind"], "secret")
        self.assertEqual(inputs.parse_input(",".join(seed.split()))["kind"], "secret")
        kp = base64.b64encode(bytes(range(64))).decode()
        self.assertEqual(inputs.parse_input(kp)["kind"], "secret")
        self.assertEqual(inputs.parse_input("a3" * 32)["kind"], "secret")
        plus = None
        for i in range(2000):
            cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
            if "+" in cand and "/" in cand:
                plus = cand
                break
        self.assertIsNotNone(plus)
        for link in ("https://solscan.io/account/" + plus, "https://solscan.io/token/" + plus.replace("/", "%2F"),
                     "https://solscan.io/token/" + plus.replace("+", "%2B")):
            self.assertEqual(inputs.parse_input(link)["kind"], "secret", link[:40])

    def test_public_not_secret(self):
        self.assertNotEqual(inputs.parse_input(MINT)["kind"], "secret")
        self.assertNotEqual(inputs.parse_input("https://dexscreener.com/solana/" + MINT)["kind"], "secret")


class TestClassify(unittest.TestCase):
    def setUp(self):
        self.rpc, self.get = world()

    def scan(self, a):
        return scan.scan_address(a, self.rpc, self.get, use_cache=False)

    def test_spl_mint_metaplex_name(self):
        r = self.scan(MINT)
        self.assertEqual(r["kind"], "mint")
        self.assertEqual(r["coin"]["symbol"], "TCAT")
        self.assertEqual(r["coin"]["name_source"], "Metaplex metadata")
        self.assertEqual(r["coin"]["supply"], 1000.0)

    def test_token2022_mint(self):
        r = self.scan(MINT22)
        self.assertEqual(r["kind"], "mint")
        self.assertEqual(r["coin"]["symbol"], "PCAT")
        self.assertEqual(r["coin"]["program"], "token2022")
        self.assertEqual(r["coin"]["supply"], 5000.0)

    def test_mint_name_fallback_jupiter(self):
        m = addr("noname")
        self.rpc.add_mint(m)
        self.get.jup[m] = {"id": m, "name": "Jup Name", "symbol": "JUPN"}
        r = self.scan(m)
        self.assertEqual(r["coin"]["symbol"], "JUPN")
        self.assertEqual(r["coin"]["name_source"], "Jupiter")

    def test_wallet(self):
        r = self.scan(WALLET)
        self.assertEqual(r["kind"], "wallet")
        self.assertEqual(r["lamports"], 2_500_000_000)

    def test_empty(self):
        self.assertEqual(self.scan(EMPTY)["kind"], "empty")

    def test_pool_dexscreener(self):
        r = self.scan(POOL)
        self.assertEqual(r["kind"], "pool")
        self.assertEqual(r["pool_program"], "PumpSwap")
        self.assertEqual(r["pool_pair"]["coin_mint"], MINT)
        self.assertEqual(r["coin"]["symbol"], "TCAT")
        self.assertEqual(r["quote"]["symbol"], "SOL")

    def test_curve(self):
        r = self.scan(CURVE)
        self.assertEqual(r["kind"], "pool")
        self.assertTrue(r["is_curve"])

    def test_pool_base_is_sol_swaps_to_coin(self):
        self.get.pairs[POOL] = pair(POOL, WSOL, "SOL", MINT, "TCAT")
        r = self.scan(POOL)
        self.assertEqual(r["pool_pair"]["coin_mint"], MINT)

    def test_pool_vault_fallback_without_dexscreener(self):
        self.get.pairs.pop(POOL)
        self.rpc.vaults[(POOL, SPL_TOKEN_PROGRAM)] = [
            {"pubkey": addr("v1"), "account": {"data": {"parsed": {"type": "account", "info": {
                "mint": MINT, "owner": POOL, "tokenAmount": {"uiAmountString": "5"}}}}}},
            {"pubkey": addr("v2"), "account": {"data": {"parsed": {"type": "account", "info": {
                "mint": WSOL, "owner": POOL, "tokenAmount": {"uiAmountString": "7"}}}}}},
        ]
        r = self.scan(POOL)
        self.assertEqual(r["kind"], "pool")
        self.assertEqual(r["pool_confirmed_by"], "pool vaults")
        self.assertEqual(r["pool_pair"]["coin_mint"], MINT)
        self.assertEqual(r["quote"]["symbol"], "SOL")

    def test_pool_unknown_program_confirmed_by_dexscreener(self):
        r = self.scan(UNKNOWN_POOL)
        self.assertEqual(r["kind"], "pool")
        self.assertEqual(r["pool_confirmed_by"], "DexScreener")

    def test_token_account_wallet_owner(self):
        r = self.scan(TA)
        self.assertEqual(r["kind"], "token_account")
        self.assertEqual(r["holder_kind"], "wallet")
        self.assertEqual(r["token_account"]["owner"], OWNER)
        self.assertEqual(r["coin"]["symbol"], "TCAT")

    def test_token_account_pool_owner(self):
        r = self.scan(TA_POOL)
        self.assertEqual(r["kind"], "token_account")
        self.assertEqual(r["holder_kind"], "pool")
        self.assertEqual(r["holder_program"], "PumpSwap")

    def test_token_account_frozen(self):
        self.rpc.add_ta(TA, MINT, OWNER, state="frozen")
        t = run(TA, self.rpc, self.get)
        self.assertIn("FROZEN", t)

    def test_fee_account(self):
        r = self.scan(FEE)
        self.assertEqual(r["kind"], "fee_account")
        self.assertEqual(r["fee_mint"], MINT22)
        self.assertEqual(r["coin"]["symbol"], "PCAT")

    def test_fee_account_bad_data(self):
        self.assertIsNone(scan.fee_account_mint(b"\x00" * 100))
        self.assertIsNone(scan.fee_account_mint(None))

    def test_program(self):
        r = self.scan(scan.SPL_TOKEN_PROGRAM)
        self.assertEqual(r["kind"], "program")
        self.assertEqual(r["program_name"], "SPL Token Program")

    def test_metadata_account(self):
        r = self.scan(META)
        self.assertEqual(r["kind"], "other")
        self.assertEqual(r["other_type"], "Metaplex metadata account")
        self.assertEqual(r["metadata_mint"], MINT)

    def test_nonce(self):
        r = self.scan(NONCE)
        self.assertEqual(r["kind"], "other")
        self.assertEqual(r["other_type"], "nonce account")

    def test_stake(self):
        r = self.scan(STAKE)
        self.assertEqual(r["kind"], "other")
        self.assertEqual(r["other_type"], "stake account")

    def test_unknown_program_account(self):
        a = addr("mystery")
        self.rpc.put(a, addr("mystery-program"), space=10)
        r = self.scan(a)
        self.assertEqual(r["kind"], "other")
        self.assertEqual(r["other_type"], "program-owned account")

    def test_rpc_failure(self):
        self.rpc.fail = True
        t = run(MINT, self.rpc, self.get)
        self.assertIn("COULD NOT CHECK", t)

    def test_multisig(self):
        a = addr("multisig")
        self.rpc.put(a, SPL_TOKEN_PROGRAM, {"type": "multisig", "info": {}})
        self.assertEqual(self.scan(a)["other_type"], "token multisig account")


class TestSolName(unittest.TestCase):
    def setUp(self):
        self.rpc, self.get = world()
        self.saved = scan.NAME_RESOLVER

    def tearDown(self):
        scan.NAME_RESOLVER = self.saved

    def test_resolved_wallet(self):
        scan.NAME_RESOLVER = lambda n: {"status": "resolved", "address": WALLET}
        t = run("mycat.sol", self.rpc, self.get)
        self.assertIn("THIS IS A WALLET", t)
        self.assertIn("mycat[.]sol", t)

    def test_resolved_mint(self):
        scan.NAME_RESOLVER = lambda n: {"status": "resolved", "address": MINT}
        self.assertIn("THIS IS A COIN", run("mycat.sol", self.rpc, self.get))

    def test_not_registered(self):
        scan.NAME_RESOLVER = lambda n: {"status": "not_registered", "address": None}
        t = run("nosuchname123.sol", self.rpc, self.get)
        self.assertIn("COULD NOT CHECK", t)
        self.assertIn("not registered", t)

    def test_resolver_failure(self):
        def boom(n):
            raise scan.LookupFailed("down")
        scan.NAME_RESOLVER = boom
        self.assertIn("COULD NOT CHECK", run("mycat.sol", self.rpc, self.get))


class TestRender(unittest.TestCase):
    def safe(self, t):
        self.assertNotIn("http", t)
        self.assertNotRegex(t, r"@[A-Za-z0-9_]")
        self.assertIn("NFA", t)
        self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)

    def test_demos(self):
        want = {"mint": "THIS IS A COIN", "pool": "THIS IS A POOL, NOT THE COIN", "wallet": "THIS IS A WALLET",
                "token-account": "THIS IS A TOKEN ACCOUNT", "fee-account": "PUMP FEE ACCOUNT, NOT A DEV WALLET",
                "program": "THIS IS A PROGRAM", "empty": "THIS IS AN EMPTY WALLET"}
        for d, w in want.items():
            t = check.run("demo " + d)[0]
            self.assertIn("DEMO", t)
            self.assertIn(w, t)
            self.assertIn("Details:", t)
            self.assertLess(t.index(w), t.index("Details:"))
            self.safe(t)

    def test_usage_and_lists(self):
        t = check.run("")[0]
        self.assertIn("What Is This Address?", t)
        self.assertIn("Alias: /addresstype", t)
        t = check.run("demo")[0]
        for d in demos.DEMO_ORDER:
            self.assertIn("demo " + d, t)

    def test_evm_message(self):
        t = check.run("0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045")[0]
        self.assertIn("EVM ADDRESS", t)
        self.assertIn("/evm", t)
        self.assertNotIn("0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045", t)

    def test_invalid(self):
        self.assertIn("not a Solana address", check.run("hello world")[0])

    def test_secret_blocked(self):
        t, s = check.run(" ".join(["abandon"] * 11 + ["about"]))
        self.assertTrue(s)
        self.assertIn("STOP", t)
        self.assertNotIn("abandon", t)

    def test_addresses_truncated(self):
        rpc, get = world()
        for a in (MINT, POOL, TA, FEE, WALLET):
            t = run(a, rpc, get)
            self.assertNotIn(a, t)
            self.safe(t)

    def test_hostile_name_cleaned(self):
        rpc, get = world()
        rpc.add_mint(MINT22, "token2022", t22_meta={"name": "@evil https://scam.example", "symbol": "X\u200bY"})
        t = run(MINT22, rpc, get)
        self.safe(t)

    def test_pool_without_coin(self):
        rpc, get = world()
        get.pairs.pop(POOL)
        t = run(POOL, rpc, get)
        self.assertIn("THIS IS A POOL, NOT THE COIN", t)
        self.assertIn("could not be found", t)

    def test_metadata_pda_matches_known(self):
        self.assertEqual(scan.metadata_pda("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"),
                         "5x38Kp4hvdomTCnCrAny4UtMUt5rQBdB6px2K1Ui45Wq")

    def test_parse_metaplex(self):
        md = scan.parse_metaplex(mpl_bytes(MINT, "Hello", "HLO"))
        self.assertEqual((md["name"], md["symbol"]), ("Hello", "HLO"))
        self.assertIsNone(scan.parse_metaplex(b"\x01"))

    def test_clean_text(self):
        self.assertNotIn("@", scan.clean_text("@abc"))
        self.assertNotIn("https://", scan.clean_text("https://x.y"))


class TestNet(unittest.TestCase):
    def test_only_read_methods(self):
        for m in ("sendTransaction", "requestAirdrop"):
            with self.assertRaises(scan.net.RpcError):
                scan.net.rpc_post(scan.net.POCKET_RPC, m, [])

    def test_allowlist(self):
        with self.assertRaises(scan.net.RpcError):
            scan.net.http_get_json("https://evil.example/x")
        with self.assertRaises(scan.net.RpcError):
            scan.net.rpc_post("http://solana.api.pocket.network", "getAccountInfo", [])

    def test_account_read_order_pocket_first(self):
        order = scan._rpc_order(False)
        self.assertEqual(order[0], scan.net.POCKET_RPC)


if __name__ == "__main__":
    unittest.main()
