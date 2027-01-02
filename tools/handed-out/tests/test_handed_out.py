#!/usr/bin/env python3
"""Unit tests for Handed-Out Supply Check (offline; network replaced by fakes)."""
import base64
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from handedout import check, demos, inputs, render, scan  # noqa: E402
from handedout import ata  # noqa: E402
from handedout.base58 import encode_base58  # noqa: E402

TOKEN = ata.SPL_TOKEN_PROGRAM
SYSTEM = scan.SYSTEM
PUMPSWAP = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"


def addr(tag):
    return encode_base58(hashlib.sha256(("handed-" + tag).encode()).digest())


MINT = addr("mint")
CREATOR = addr("creator")
FEE = addr("fee")
POOL = addr("pool")


def tb(idx, mint, owner, amount, decimals=6):
    return {"accountIndex": idx, "mint": mint, "owner": owner,
            "uiTokenAmount": {"amount": str(int(amount * 10 ** decimals)), "decimals": decimals,
                              "uiAmountString": str(amount)}}


def buy_tx(wallet, slot=10, sol_spent=200_000_000):
    keys = [{"pubkey": wallet, "signer": True}, {"pubkey": POOL, "signer": False}, {"pubkey": PUMPSWAP, "signer": False}]
    return {"slot": slot, "blockTime": 1798000000 + slot, "meta": {
        "err": None, "fee": 5000,
        "preBalances": [1_000_000_000, 5, 1], "postBalances": [1_000_000_000 - sol_spent - 5000, 5, 1],
        "preTokenBalances": [tb(1, MINT, POOL, 1000)],
        "postTokenBalances": [tb(1, MINT, POOL, 900), tb(0, MINT, wallet, 100)],
        "logMessages": ["Program log: Instruction: Buy"],
        "innerInstructions": [{"index": 0, "instructions": [
            {"program": "spl-token", "programId": TOKEN, "parsed": {"type": "transferChecked", "info": {
                "source": "poolsrc", "destination": "wdst", "mint": MINT}}}]}]},
        "transaction": {"message": {"accountKeys": keys, "instructions": [
            {"programId": PUMPSWAP, "accounts": [], "data": "x"}]}}}


def transfer_tx(sender, wallet, slot=10, amount=500):
    src, dst = addr("src-" + sender), addr("dst-" + wallet)
    keys = [{"pubkey": sender, "signer": True}, {"pubkey": src, "signer": False},
            {"pubkey": dst, "signer": False}, {"pubkey": wallet, "signer": False}]
    return {"slot": slot, "blockTime": 1798000000 + slot, "meta": {
        "err": None, "fee": 5000, "preBalances": [10_000_000, 1, 1, 2_000_000],
        "postBalances": [9_995_000, 1, 1, 2_000_000],
        "preTokenBalances": [tb(1, MINT, sender, 10 + amount)],
        "postTokenBalances": [tb(2, MINT, wallet, amount), tb(1, MINT, sender, 10)],
        "logMessages": ["Program log: Instruction: TransferChecked"],
        "innerInstructions": []},
        "transaction": {"message": {"accountKeys": keys, "instructions": [
            {"program": "spl-token", "programId": TOKEN, "parsed": {"type": "transferChecked", "info": {
                "source": src, "destination": dst, "mint": MINT, "authority": sender}}}]}}}


def sig(name, slot):
    return {"signature": "sig-" + name, "slot": slot, "err": None, "blockTime": 1798000000 + slot}


class Fake:
    """Fake RPC + HTTP. holders: list of dicts describing top holders."""

    def __init__(self, holders, creators=None, fee_owner=None, skipped=None, creator_transfers=None,
                 funders=None, kinds=None):
        self.holders = holders
        self.creators = creators or {"jupiter": CREATOR, "rugcheck": CREATOR}
        self.fee_owner = fee_owner
        self.skipped = skipped or []
        self.creator_transfers = creator_transfers or {}
        self.funders = funders or {}
        self.kinds = kinds or {}
        self.txs = {}
        self.hist = {}
        self.calls = []

    # ---- HTTP
    def get(self, url):
        if "rugcheck" in url:
            top = []
            known = {POOL: {"name": "Pump Fun AMM", "type": "AMM"}}
            for h in self.skipped:
                top.append({"address": h["ta"], "owner": h["owner"], "pct": h["pct"]})
                known[h["owner"]] = h.get("known") or {"name": "Pump Fun AMM", "type": "AMM"}
            for h in self.holders:
                top.append({"address": h["ta"], "owner": h["owner"], "pct": h["pct"]})
            return {"creator": self.creators.get("rugcheck"), "topHolders": top, "knownAccounts": known,
                    "tokenMeta": {"name": "Fake Coin", "symbol": "FAKE"}, "markets": [], "lockers": {}}
        if "jup.ag" in url:
            return [{"id": MINT, "dev": self.creators.get("jupiter"), "name": "Fake Coin", "symbol": "FAKE"}]
        if "geckoterminal" in url:
            return {"data": {"attributes": {"developer_address": self.creators.get("gecko")}}}
        if "dexscreener" in url:
            return {"pairs": []}
        raise AssertionError(url)

    # ---- RPC
    def rpc(self, method, params):
        self.calls.append(method)
        if method == "getAccountInfo":
            a = params[0]
            if a == MINT:
                return {"value": {"owner": TOKEN, "lamports": 1, "data": {"parsed": {"type": "mint", "info": {
                    "decimals": 6, "supply": "1000000000000000"}}}}}
            k = self.kinds.get(a)
            if k == "wallet":
                return {"value": {"owner": SYSTEM, "lamports": 1, "data": ["", "base64"]}}
            return {"value": None}
        if method == "getMultipleAccounts":
            out = []
            for a in params[0]:
                if a == self.creators.get("rugcheck") and self.fee_owner:
                    out.append({"owner": self.fee_owner, "lamports": 1, "data": ["", "base64"]})
                elif a in self.kinds and self.kinds[a] == "program":
                    out.append({"owner": "magnaSHyv8zzKJJmr8NSz5JXmtdGDTTFPEADmvNAwbj", "lamports": 1,
                                "data": ["", "base64"]})
                elif a in self.kinds and self.kinds[a] == "missing":
                    out.append(None)
                else:
                    out.append({"owner": SYSTEM, "lamports": 1, "data": ["", "base64"]})
            return {"value": out}
        if method == "getTokenAccountsByOwner":
            return {"value": []}
        if method == "getSignaturesForAddress":
            a = params[0]
            rows = self.hist.get(a, [])
            return list(rows)
        if method == "getTransaction":
            return self.txs.get(params[0])
        raise AssertionError(method)

    def add_holder_history(self, h, tx, slot=10, extra=0):
        rows = [sig(h["ta"] + "-%d" % i, slot + 1 + i) for i in range(extra)]
        rows.append(sig(h["ta"], slot))
        self.hist[h["ta"]] = rows
        self.txs["sig-" + h["ta"]] = tx


def holder(i, pct, owner=None):
    return {"ta": addr("ta-%d" % i), "owner": owner or addr("holder-%d" % i), "pct": pct}


class TestInputs(unittest.TestCase):
    def test_mint(self):
        self.assertEqual(inputs.parse_input(MINT)["kind"], "address")

    def test_link(self):
        p = inputs.parse_input("https://solscan.io/token/" + MINT)
        self.assertEqual((p["kind"], p["address"]), ("address", MINT))

    def test_pump_link(self):
        self.assertEqual(inputs.parse_input("https://pump.fun/coin/" + MINT)["address"], MINT)

    def test_ticker(self):
        self.assertEqual(inputs.parse_input("$BONK")["kind"], "ticker")

    def test_empty(self):
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input("help")["kind"], "empty")

    def test_invalid(self):
        self.assertEqual(inputs.parse_input("not an address here")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("https://example.com/claim")["kind"], "invalid")

    def test_demos(self):
        for d in demos.DEMO_ORDER:
            self.assertEqual(inputs.parse_input("demo " + d), {"kind": "demo", "demo": d})
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")

    def test_seed_is_secret(self):
        self.assertEqual(inputs.parse_input(" ".join(["abandon"] * 11 + ["about"]))["kind"], "secret")

    def test_base58_keypair_secret(self):
        kp = encode_base58(bytes(range(64)))
        self.assertEqual(inputs.parse_input(kp)["kind"], "secret")

    def test_base64_keypair_in_link_secret(self):
        plus = None
        for i in range(3000):
            cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
            if "+" in cand and "/" in cand:
                plus = cand
                break
        self.assertIsNotNone(plus)
        self.assertEqual(inputs.parse_input("https://solscan.io/token/" + plus)["kind"], "secret")
        self.assertTrue(inputs.secret_in_link("https://solscan.io/account/" + plus.replace("/", "%2F")))

    def test_public_mint_not_secret(self):
        self.assertNotEqual(inputs.parse_input("https://dexscreener.com/solana/" + MINT)["kind"], "secret")


class TestParsing(unittest.TestCase):
    def test_buy_classified_bought(self):
        w = addr("w1")
        p = scan.parse_tx("s", buy_tx(w), w, MINT)
        self.assertEqual(scan.classify_arrival(p)[0], "bought")
        self.assertGreater(p["mint_delta"], 0)

    def test_transfer_classified_received_with_sender(self):
        w = addr("w2")
        p = scan.parse_tx("s", transfer_tx(CREATOR, w), w, MINT)
        self.assertEqual(scan.classify_arrival(p)[0], "received")
        self.assertIn(CREATOR, p["senders"])

    def test_transfer_receivers_from_sender_view(self):
        w = addr("w3")
        p = scan.parse_tx("s", transfer_tx(CREATOR, w), CREATOR, MINT)
        self.assertLess(p["mint_delta"], 0)
        self.assertIn(w, p["receivers"])

    def test_unreadable(self):
        self.assertIsNone(scan.parse_tx("s", None, CREATOR, MINT))
        self.assertIsNone(scan.parse_tx("s", {"meta": None}, CREATOR, MINT))

    def test_versioned_loaded_addresses(self):
        w = addr("w4")
        tx = transfer_tx(CREATOR, w)
        keys = tx["transaction"]["message"]["accountKeys"]
        tx["transaction"]["message"]["accountKeys"] = keys[:3]
        tx["meta"]["loadedAddresses"] = {"writable": [keys[3]["pubkey"]], "readonly": []}
        p = scan.parse_tx("s", tx, w, MINT)
        self.assertIsNotNone(p)


class TestLabels(unittest.TestCase):
    def test_pool_excluded(self):
        lab = scan.label_holder({"address": "x", "owner": POOL}, {"knownAccounts": {POOL: {"name": "Pump Fun AMM",
                                                                                        "type": "AMM"}}})
        self.assertTrue(scan.is_excluded(lab))

    def test_creator_label_kept(self):
        lab = scan.label_holder({"address": "x", "owner": CREATOR}, {"knownAccounts": {CREATOR: {"name": "Creator",
                                                                                              "type": "CREATOR"}}})
        self.assertFalse(scan.is_excluded(lab))

    def test_exchange(self):
        lab = scan.label_holder({"address": "x", "owner": "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9"}, {})
        self.assertTrue(scan.is_exchange(lab))
        self.assertFalse(scan.is_excluded(lab))

    def test_locker(self):
        lab = scan.label_holder({"address": "L", "owner": "O"}, {"lockers": {"L": {}}})
        self.assertTrue(scan.is_excluded(lab))

    def test_market_vault(self):
        lab = scan.label_holder({"address": "V", "owner": "O"}, {"markets": [{"liquidityA": "V"}]})
        self.assertTrue(scan.is_excluded(lab))

    def test_owner_wallet_rules(self):
        self.assertTrue(scan.owner_is_wallet("A", None, "TA"))
        self.assertTrue(scan.owner_is_wallet("A", {"owner": SYSTEM}, "TA"))
        self.assertFalse(scan.owner_is_wallet("A", {"owner": TOKEN}, "TA"))
        self.assertFalse(scan.owner_is_wallet("TA", None, "TA"))
        self.assertFalse(scan.owner_is_wallet("A", {"owner": SYSTEM, "executable": True}, "TA"))

    def test_program_owner_label(self):
        self.assertIn("Magna", scan.program_owner_label({"owner": "magnaSHyv8zzKJJmr8NSz5JXmtdGDTTFPEADmvNAwbj"}))
        self.assertIn("not a wallet", scan.program_owner_label({"owner": "xyz"}))

    def test_clean_text(self):
        self.assertNotIn("@", scan.clean_text("hi @bob https://x.com"))
        self.assertNotIn("http", scan.clean_text("https://x.com"))


class TestCreators(unittest.TestCase):
    def test_fee_account_split(self):
        cands = [("Jupiter", CREATOR), ("RugCheck", FEE)]
        creators, fees, src = scan.split_creators(cands, {CREATOR: {"owner": SYSTEM},
                                                          FEE: {"owner": "pfeeUxB6jkeY1Hxd7CsFCAjcbHA9rWtchMGdZ6VojVZ"}})
        self.assertEqual(creators, [CREATOR])
        self.assertEqual(fees, [FEE])

    def test_missing_account_is_wallet(self):
        creators, fees, _ = scan.split_creators([("Jupiter", CREATOR)], {CREATOR: None})
        self.assertEqual(creators, [CREATOR])
        self.assertEqual(fees, [])


def _rep(holders, creators=(CREATOR,), fees=()):
    rep = {"holders": holders, "creators": list(creators), "fee_accounts": list(fees), "top_available": True}
    return scan.decide(rep)


def _h(pct, status="ok", how="bought", link=None, **kw):
    d = {"pct": pct, "status": status, "how": how, "link": link, "exchange": False}
    d.update(kw)
    return d


class TestDecide(unittest.TestCase):
    def test_all_bought(self):
        self.assertEqual(_rep([_h(3), _h(2), _h(1)])["verdict"], "all_bought")

    def test_some_handed_other(self):
        self.assertEqual(_rep([_h(3), _h(2, how="received", link="other")])["verdict"], "some_handed")

    def test_small_dev_link_yellow(self):
        r = _rep([_h(3, how="received", link="creator"), _h(2)])
        self.assertEqual(r["verdict"], "some_handed")

    def test_big_dev_link_red(self):
        r = _rep([_h(6, how="received", link="linked"), _h(2)])
        self.assertEqual(r["verdict"], "dev_side_bags")
        self.assertAlmostEqual(r["dev_linked_pct"], 6)

    def test_fee_link_counts_as_dev(self):
        r = _rep([_h(7, how="received", link="fee"), _h(2)], fees=(FEE,))
        self.assertEqual(r["verdict"], "dev_side_bags")

    def test_exchange_not_counted(self):
        r = _rep([_h(9, how="received", link="creator", exchange=True), _h(2), _h(1)])
        self.assertEqual(r["verdict"], "all_bought")

    def test_creator_row_ignored(self):
        r = _rep([_h(40, status="creator", is_creator=True), _h(2), _h(1)])
        self.assertEqual(r["verdict"], "all_bought")
        self.assertEqual(r["n_listed"], 2)

    def test_mostly_unchecked(self):
        r = _rep([_h(3, status="too_long"), _h(2, status="too_long"), _h(1)])
        self.assertEqual(r["verdict"], "could_not_check")

    def test_none_checked(self):
        self.assertEqual(_rep([_h(3, status="unreadable")])["verdict"], "could_not_check")

    def test_no_holders(self):
        self.assertEqual(_rep([])["verdict"], "could_not_check")

    def test_creator_unknown(self):
        self.assertEqual(_rep([_h(3), _h(2)], creators=())["verdict"], "creator_unknown")

    def test_handed_beats_unknown_creator(self):
        self.assertEqual(_rep([_h(3, how="received", link="other")], creators=())["verdict"], "some_handed")


class TestDemosAndRender(unittest.TestCase):
    WANT = {"all-bought": "BIG HOLDERS BOUGHT THEIR COINS", "some-handed": "SOME COINS WERE HANDED OUT",
            "dev-side-bags": "CREATOR HANDED SUPPLY TO SIDE WALLETS",
            "fee-account-sender": "CREATOR HANDED SUPPLY TO SIDE WALLETS", "history-too-long": "COULD NOT CHECK"}

    def test_demo_verdicts(self):
        for d, want in self.WANT.items():
            t = render.render_report(demos.demo_report(d), demo=True)
            self.assertIn(want, t, d)
            self.assertIn("DEMO", t)
            self.assertLess(t.index(want), t.index("Details:"))

    def test_demo_label_safe(self):
        for d in demos.DEMO_ORDER:
            t = render.render_report(demos.demo_report(d), demo=True)
            self.assertNotIn("http", t)
            self.assertNotRegex(t, r"@[A-Za-z0-9_]")
            self.assertIn("NFA", t)
            self.assertLessEqual(len(t.encode("utf-16-le")) // 2, 4096)

    def test_unknown_demo(self):
        with self.assertRaises(KeyError):
            demos.demo_report("nope")

    def test_usage(self):
        u = render.usage()
        self.assertIn("/handedout", u)
        self.assertIn("/devside", u)
        self.assertIn("Never paste a seed phrase", u)

    def test_blocked(self):
        self.assertIn("STOP", render.blocked())

    def test_check_run_offline(self):
        t, secret = check.run("demo all-bought")
        self.assertFalse(secret)
        self.assertIn("BIG HOLDERS BOUGHT", t)
        t, secret = check.run(" ".join(["abandon"] * 11 + ["about"]))
        self.assertTrue(secret)
        self.assertIn("STOP", t)
        self.assertIn("Handed-Out Supply Check", check.run("")[0])
        self.assertIn("demo all-bought", check.run("demo")[0])
        self.assertIn("not a Solana token address", check.run("zzz zzz zzz")[0])


class TestScanFake(unittest.TestCase):
    def scan(self, fake):
        return scan.scan_token(MINT, None, fake.rpc, fake.get, use_cache=False)

    def test_all_bought(self):
        hs = [holder(i, p) for i, p in enumerate([3.0, 2.0, 1.0])]
        f = Fake(hs)
        for h in hs:
            f.add_holder_history(h, buy_tx(h["owner"]))
        rep = self.scan(f)
        self.assertEqual(rep["verdict"], "all_bought")
        self.assertEqual(rep["n_checked"], 3)
        self.assertEqual(rep["creators"], [CREATOR])

    def test_creator_transfer_red(self):
        hs = [holder(0, 8.0), holder(1, 2.0), holder(2, 1.0)]
        f = Fake(hs)
        f.add_holder_history(hs[0], transfer_tx(CREATOR, hs[0]["owner"]))
        f.add_holder_history(hs[1], buy_tx(hs[1]["owner"]))
        f.add_holder_history(hs[2], buy_tx(hs[2]["owner"]))
        rep = self.scan(f)
        self.assertEqual(rep["verdict"], "dev_side_bags")
        self.assertEqual(rep["holders"][0]["link"], "creator")
        self.assertIn("CREATOR HANDED SUPPLY", render.render_report(rep))

    def test_other_sender_yellow(self):
        hs = [holder(0, 3.0), holder(1, 2.0)]
        f = Fake(hs)
        f.add_holder_history(hs[0], transfer_tx(addr("stranger"), hs[0]["owner"]))
        f.add_holder_history(hs[1], buy_tx(hs[1]["owner"]))
        rep = self.scan(f)
        self.assertEqual(rep["verdict"], "some_handed")
        self.assertEqual(rep["holders"][0]["link"], "other")

    def test_fee_account_sender(self):
        hs = [holder(0, 7.0), holder(1, 2.0)]
        f = Fake(hs, creators={"jupiter": CREATOR, "rugcheck": FEE},
                 fee_owner="pfeeUxB6jkeY1Hxd7CsFCAjcbHA9rWtchMGdZ6VojVZ")
        f.add_holder_history(hs[0], transfer_tx(FEE, hs[0]["owner"]))
        f.add_holder_history(hs[1], buy_tx(hs[1]["owner"]))
        rep = self.scan(f)
        self.assertEqual(rep["fee_accounts"], [FEE])
        self.assertEqual(rep["creators"], [CREATOR])
        self.assertEqual(rep["holders"][0]["link"], "fee")
        self.assertEqual(rep["verdict"], "dev_side_bags")
        self.assertIn("Creator fee-sharing account", render.render_report(rep))

    def test_pools_and_program_accounts_skipped(self):
        hs = [holder(0, 3.0), holder(1, 20.0)]
        f = Fake(hs, skipped=[{"ta": addr("poolta"), "owner": POOL, "pct": 60.0}], kinds={hs[1]["owner"]: "program"})
        f.add_holder_history(hs[0], buy_tx(hs[0]["owner"]))
        rep = self.scan(f)
        self.assertEqual([h["owner"] for h in rep["holders"]], [hs[0]["owner"]])
        skips = " ".join(s["skip"] for s in rep["skipped"])
        self.assertIn("Pump Fun AMM", skips)
        self.assertIn("Magna", skips)

    def test_history_too_long(self):
        hs = [holder(i, 3.0) for i in range(3)]
        f = Fake(hs)
        for h in hs[:2]:
            f.hist[h["ta"]] = [sig("%s-%d" % (h["ta"], i), 5000 - i) for i in range(1000)]
        f.add_holder_history(hs[2], buy_tx(hs[2]["owner"]))
        rep = self.scan(f)
        self.assertEqual(rep["n_too_long"], 2)
        self.assertEqual(rep["verdict"], "could_not_check")

    def test_creator_wallet_row(self):
        hs = [holder(0, 30.0, owner=CREATOR), holder(1, 2.0)]
        f = Fake(hs)
        f.add_holder_history(hs[1], buy_tx(hs[1]["owner"]))
        rep = self.scan(f)
        self.assertTrue(rep["holders"][0].get("is_creator"))
        self.assertAlmostEqual(rep["creator_pct"], 30.0)
        self.assertEqual(rep["verdict"], "all_bought")

    def test_wallet_input_rejected(self):
        f = Fake([])
        w = addr("somewallet")
        f.kinds[w] = "wallet"
        with self.assertRaises(scan.NotToken):
            scan.scan_token(w, None, f.rpc, f.get, use_cache=False)
        t, _ = check.run(w, f.rpc, f.get)
        self.assertIn("looks like a wallet", t)

    def test_render_live_shape_label_safe(self):
        hs = [holder(0, 3.0)]
        f = Fake(hs)
        f.add_holder_history(hs[0], buy_tx(hs[0]["owner"]))
        t = render.render_report(self.scan(f))
        self.assertNotIn("http", t)
        self.assertIn("Checked 1 of 1", t)


if __name__ == "__main__":
    unittest.main(verbosity=1)
