#!/usr/bin/env python3
"""Unit tests for Bought or Gifted Check (offline; network replaced by fakes)."""
import base64
import hashlib
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from giftcheck import ata, check, demos, inputs, render, scan  # noqa: E402
from giftcheck.base58 import encode_base58  # noqa: E402

ALPH = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def det_bytes(seed, i, n):
    """Deterministic pseudo-random bytes for test data (not security-related)."""
    out = b""
    k = 0
    while len(out) < n:
        out += hashlib.sha256(("%s-%d-%d" % (seed, i, k)).encode()).digest()
        k += 1
    return out[:n]


def addr(tag):
    return encode_base58(hashlib.sha256(("gift-" + tag).encode()).digest())


WALLET = addr("wallet")
SENDER = addr("sender")
DEV = addr("dev")
FUNDER = addr("funder")
M_BUY = addr("mint-buy")
M_GIFT = addr("mint-gift")
M_DEV = addr("mint-dev")
M_SPAM = addr("mint-spam")
M_FUND = addr("mint-fund")
USDC = scan.USDC
JUP = "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4"
PUMPSWAP = "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA"
TOKEN = ata.SPL_TOKEN_PROGRAM
SYSTEM = scan.SYSTEM_PROGRAM


def tb(idx, mint, owner, amount, decimals=6):
    return {"accountIndex": idx, "mint": mint, "owner": owner,
            "uiTokenAmount": {"amount": str(int(amount * 10 ** decimals)), "decimals": decimals,
                              "uiAmountString": str(amount)}}


def buy_tx(wallet, mint, slot=10, sol_spent=200_000_000, program=PUMPSWAP, signer=True):
    keys = [{"pubkey": wallet, "signer": signer}, {"pubkey": addr("pool"), "signer": False},
            {"pubkey": program, "signer": False}]
    return {"slot": slot, "blockTime": 1798000000 + slot, "meta": {
        "err": None, "fee": 5000, "preBalances": [1_000_000_000, 5, 1], "postBalances": [1_000_000_000 - sol_spent - 5000, 5, 1],
        "preTokenBalances": [tb(1, mint, keys[1]["pubkey"], 1000)],
        "postTokenBalances": [tb(1, mint, keys[1]["pubkey"], 900), tb(0, mint, wallet, 100)],
        "innerInstructions": [{"index": 0, "instructions": [
            {"program": "spl-token", "programId": TOKEN, "parsed": {"type": "transferChecked", "info": {
                "source": "poolsrc", "destination": "wdst", "mint": mint}}}]}]},
        "transaction": {"message": {"accountKeys": keys, "instructions": [
            {"programId": program, "accounts": [], "data": "x"}]}}}


def gift_tx(wallet, mint, sender=SENDER, slot=10, amount=500, recipients=0, create_only=False):
    keys = [{"pubkey": sender, "signer": True}, {"pubkey": addr("src-" + sender), "signer": False},
            {"pubkey": addr("dst-" + wallet + mint), "signer": False}, {"pubkey": wallet, "signer": False}]
    transfer = {"program": "spl-token", "programId": TOKEN, "parsed": {"type": "transfer", "info": {
        "source": keys[1]["pubkey"], "destination": keys[2]["pubkey"], "authority": sender}}}
    pre = [] if create_only else [tb(1, mint, sender, 10 + amount)]
    post = [] if create_only else [tb(2, mint, wallet, amount), tb(1, mint, sender, 10)]
    for i in range(recipients):
        post.append(tb(10 + i, mint, addr("rcpt-%d" % i), 5))
    ins = [{"program": "spl-associated-token-account", "programId": ata.ATA_PROGRAM,
            "parsed": {"type": "create", "info": {}}}]
    if not create_only:
        ins.append(transfer)
    return {"slot": slot, "blockTime": 1798000000 + slot,
            "meta": {"err": None, "fee": 5000, "preBalances": [10_000_000, 1, 1, 2_000_000],
                     "postBalances": [10_000_000 - 5000 - 2_039_280, 1, 2_039_280, 2_000_000],
                     "preTokenBalances": pre, "postTokenBalances": post, "innerInstructions": []},
            "transaction": {"message": {"accountKeys": keys, "instructions": ins}}}


def sell_tx(wallet, mint, slot=50):
    tx = buy_tx(wallet, mint, slot=slot)
    tx["meta"]["preTokenBalances"] = [tb(0, mint, wallet, 100)]
    tx["meta"]["postTokenBalances"] = [tb(0, mint, wallet, 20)]
    tx["meta"]["postBalances"][0] = tx["meta"]["preBalances"][0] + 50_000_000
    return tx


class Fake:
    """Fake Solana RPC + market APIs."""

    def __init__(self):
        self.accounts = {}      # address -> account info
        self.tokens = {}        # wallet -> list of (account, mint, amount, program)
        self.sigs = {}          # address -> newest-first list of signature rows
        self.txs = {}           # signature -> tx
        self.market = {}        # mint -> dict(price, liquidity, symbol, dev)
        self.creators = {}      # mint -> creator
        self.calls = []
        self.fail_tokens = False

    def add_wallet(self, wallet):
        self.accounts[wallet] = {"owner": SYSTEM, "lamports": 2_000_000_000, "executable": False,
                                 "data": ["", "base64"]}

    def add_coin(self, wallet, mint, amount, history, price=1.0, liquidity=50000.0, symbol="COIN", dev=None,
                 program=TOKEN):
        acc = ata.associated_token_address(wallet, mint, program)
        self.tokens.setdefault(wallet, []).append((acc, mint, amount, program))
        rows = []
        for i, tx in enumerate(history):
            sig = "sig-%s-%d" % (mint[:6], i)
            self.txs[sig] = tx
            rows.append({"signature": sig, "slot": tx["slot"], "blockTime": tx["blockTime"], "err": None})
        rows.sort(key=lambda r: -r["slot"])
        self.sigs[acc] = rows
        self.market[mint] = {"price": price, "liquidity": liquidity, "symbol": symbol, "dev": dev}
        if dev:
            self.creators[mint] = dev
        return acc

    def rpc(self, method, params):
        self.calls.append(method)
        if method == "getAccountInfo":
            a = params[0]
            if a in self.accounts:
                return {"value": self.accounts[a]}
            for lst in self.tokens.values():
                for _acc, mint, _amt, prog in lst:
                    if mint == a:
                        return {"value": {"owner": prog, "lamports": 1, "executable": False,
                                          "data": {"parsed": {"type": "mint"}}}}
            return {"value": None}
        if method == "getTokenAccountsByOwner":
            if self.fail_tokens:
                raise scan.net.RpcError("unavailable")
            owner, flt = params[0], params[1]
            out = []
            for acc, mint, amt, prog in self.tokens.get(owner, []):
                if prog != flt["programId"]:
                    continue
                out.append({"pubkey": acc, "account": {"data": {"parsed": {"info": {
                    "mint": mint, "tokenAmount": {"uiAmountString": str(amt)}}}}}})
            return {"value": out}
        if method == "getSignaturesForAddress":
            rows = self.sigs.get(params[0], [])
            opts = params[1]
            if opts.get("before"):
                idx = [r["signature"] for r in rows].index(opts["before"])
                rows = rows[idx + 1:]
            return rows[:opts.get("limit", 1000)]
        if method == "getTransaction":
            return self.txs.get(params[0])
        raise scan.net.RpcError("unexpected " + method)

    def get(self, url):
        self.calls.append(url.split("/")[2])
        if "dexscreener" in url:
            mints = url.rsplit("/", 1)[1].split(",")
            out = []
            for m in mints:
                mk = self.market.get(m)
                if mk and mk.get("listed", True):
                    out.append({"baseToken": {"address": m, "symbol": mk["symbol"]},
                                "quoteToken": {"address": USDC, "symbol": "USDC"},
                                "priceUsd": None if mk["price"] is None else str(mk["price"]),
                                "liquidity": {"usd": mk["liquidity"]}, "pairCreatedAt": 1797000000000})
            return out
        if "jup.ag" in url:
            mints = url.split("query=")[1].split(",")
            return [{"id": m, "symbol": self.market[m]["symbol"], "usdPrice": self.market[m]["price"],
                     "liquidity": self.market[m]["liquidity"], "dev": self.market[m]["dev"]}
                    for m in mints if m in self.market]
        if "rugcheck" in url:
            m = url.split("/tokens/")[1].split("/")[0]
            return {"creator": self.creators.get(m)}
        if "geckoterminal" in url:
            return {"data": {"attributes": {}}}
        raise scan.net.RpcError("bad url")


def run(fake, rest):
    return check.run(rest, fake.rpc, fake.get)


class InputTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(inputs.parse_input("")["kind"], "empty")
        self.assertEqual(inputs.parse_input("help")["kind"], "empty")

    def test_wallet(self):
        p = inputs.parse_input(WALLET)
        self.assertEqual((p["kind"], p["address"], p["mint"]), ("address", WALLET, None))

    def test_wallet_and_mint(self):
        p = inputs.parse_input(WALLET + " " + M_BUY)
        self.assertEqual((p["kind"], p["address"], p["mint"]), ("address", WALLET, M_BUY))

    def test_account_link_and_token_link(self):
        p = inputs.parse_input("https://solscan.io/account/%s https://solscan.io/token/%s" % (WALLET, M_BUY))
        self.assertEqual((p["kind"], p["address"], p["mint"]), ("address", WALLET, M_BUY))
        p = inputs.parse_input("%s https://pump.fun/coin/%s" % (WALLET, M_BUY))
        self.assertEqual(p["mint"], M_BUY)

    def test_token_link_alone_is_not_wallet(self):
        p = inputs.parse_input("https://solscan.io/token/" + M_BUY)
        self.assertEqual(p["kind"], "invalid")

    def test_too_many(self):
        self.assertEqual(inputs.parse_input(" ".join([WALLET, M_BUY, M_GIFT]))["kind"], "invalid")

    def test_invalid(self):
        self.assertEqual(inputs.parse_input("hello")["kind"], "invalid")
        self.assertEqual(inputs.parse_input("https://example.com/claim")["kind"], "invalid")

    def test_demos(self):
        for d in demos.DEMO_ORDER:
            self.assertEqual(inputs.parse_input("demo " + d), {"kind": "demo", "demo": d})
        self.assertEqual(inputs.parse_input("demo-devgift")["kind"], "demo")
        self.assertEqual(inputs.parse_input("demo")["kind"], "demo_list")
        self.assertEqual(inputs.parse_input("demo nope")["kind"], "demo_unknown")

    def test_secret_seed(self):
        self.assertEqual(inputs.parse_input(" ".join(["abandon"] * 11 + ["about"]))["kind"], "secret")

    def test_secret_base64_in_link(self):
        kp = base64.b64encode(bytes(range(64))).decode()
        self.assertEqual(inputs.parse_input("https://solscan.io/account/" + kp)["kind"], "secret")
        plus = None
        for i in range(2000):
            cand = base64.b64encode(bytes([(i * 7 + j * 13) % 256 for j in range(64)])).decode()
            if "+" in cand and "/" in cand:
                plus = cand
                break
        self.assertIsNotNone(plus)
        for v in (plus, plus.replace("+", "%2B"), plus.replace("/", "%2F")):
            self.assertEqual(inputs.parse_input("https://solscan.io/account/" + v)["kind"], "secret", v)

    def test_secret_hex(self):
        self.assertEqual(inputs.parse_input("a3" * 32)["kind"], "secret")

    def test_pair_flagged_by_guard_becomes_tentative(self):
        found = 0
        for _ in range(300):
            a = encode_base58(det_bytes("t", _, 32))
            b = encode_base58(det_bytes("u", _, 32))
            p = inputs.parse_input(a + " " + b)
            if p["kind"] == "pair_check":
                found += 1
                self.assertEqual((p["address"], p["mint"]), (a, b))
            else:
                self.assertEqual(p["kind"], "address")
        self.assertGreater(found, 20)

    def test_split_private_key_refused(self):
        f = Fake()
        f.add_wallet(WALLET)
        for _ in range(60):
            s = encode_base58(det_bytes("k", _, 64))
            cut = len(s) // 2
            text, secret = run(f, s[:cut] + " " + s[cut:])
            self.assertTrue(secret, s)
            self.assertIn("STOP", text)
            self.assertNotIn(s[:cut], text)


class AtaTests(unittest.TestCase):
    def test_known_ata(self):
        self.assertEqual(ata.associated_token_address("DY9RKPbpY3Ygt5NqyUGeyWMAzcSyHDBUnWnx5MsBzj5G", USDC),
                         "HnN5QzWZLJkukUEFTLmuymGWPZCfqw43VYtAbb2uVPez")


class ClassifyTests(unittest.TestCase):
    def test_buy_with_swap_program(self):
        p = scan.parse_tx("s", buy_tx(WALLET, M_BUY), WALLET, M_BUY)
        self.assertEqual(scan.classify_arrival(p, WALLET)[0], "bought")

    def test_buy_paid_in_sol_without_known_program(self):
        p = scan.parse_tx("s", buy_tx(WALLET, M_BUY, program=addr("unknown-dex")), WALLET, M_BUY)
        self.assertEqual(scan.classify_arrival(p, WALLET)[0], "bought")

    def test_gift_plain_transfer(self):
        p = scan.parse_tx("s", gift_tx(WALLET, M_GIFT), WALLET, M_GIFT)
        self.assertGreater(p["mint_delta"], 0)
        self.assertEqual(scan.classify_arrival(p, WALLET)[0], "gifted")
        self.assertEqual(p["senders"], [SENDER])

    def test_rent_payment_is_not_a_buy(self):
        tx = gift_tx(WALLET, M_GIFT, sender=WALLET)
        tx["transaction"]["message"]["accountKeys"][0] = {"pubkey": WALLET, "signer": True}
        tx["meta"]["preBalances"][0] = 1_000_000_000
        tx["meta"]["postBalances"][0] = 1_000_000_000 - 5000 - 2_039_280
        p = scan.parse_tx("s", tx, WALLET, M_GIFT)
        self.assertEqual(scan.classify_arrival(p, WALLET)[0], "gifted")


def wallet_fake():
    f = Fake()
    f.add_wallet(WALLET)
    return f


class ScanTests(unittest.TestCase):
    def test_mostly_bought(self):
        f = wallet_fake()
        f.add_coin(WALLET, M_BUY, 100, [buy_tx(WALLET, M_BUY)], symbol="BUYC")
        f.add_coin(WALLET, M_GIFT, 50, [buy_tx(WALLET, M_GIFT, program=JUP)], symbol="BUY2")
        text, secret = run(f, WALLET)
        self.assertFalse(secret)
        self.assertIn("MOSTLY BOUGHT", text)
        self.assertIn("BUYC", text)

    def test_some_gifts(self):
        f = wallet_fake()
        f.add_coin(WALLET, M_BUY, 100, [buy_tx(WALLET, M_BUY)], symbol="BUYC")
        f.add_coin(WALLET, M_GIFT, 500, [gift_tx(WALLET, M_GIFT)], price=2.0, symbol="GIFT")
        text, _ = run(f, WALLET)
        self.assertIn("SOME GIFTS", text)
        self.assertIn("1 coin in this wallet was sent for free", text)
        self.assertIn("sender " + render.short_addr(SENDER), text)

    def test_gifted_by_creator(self):
        f = wallet_fake()
        f.add_coin(WALLET, M_BUY, 100, [buy_tx(WALLET, M_BUY)])
        f.add_coin(WALLET, M_DEV, 500, [gift_tx(WALLET, M_DEV, sender=DEV)], price=2.0, symbol="PLANT", dev=DEV)
        text, _ = run(f, WALLET)
        self.assertIn("GIFTED BY THE CREATOR", text)
        self.assertIn("= creator", text)

    def test_gifted_by_creator_funder(self):
        f = wallet_fake()
        f.add_coin(WALLET, M_FUND, 500, [gift_tx(WALLET, M_FUND, sender=SENDER)], price=2.0, symbol="PLANT", dev=DEV)
        fund_sig = "fund-1"
        f.sigs[SENDER] = [{"signature": fund_sig, "slot": 1, "blockTime": 1, "err": None}]
        f.txs[fund_sig] = {"slot": 1, "blockTime": 1, "meta": {"err": None, "fee": 5000,
                           "preBalances": [5, 0], "postBalances": [4, 1], "innerInstructions": []},
                           "transaction": {"message": {"accountKeys": [{"pubkey": DEV, "signer": True},
                                                                       {"pubkey": SENDER, "signer": False}],
                                                       "instructions": [{"program": "system", "programId": SYSTEM,
                                                                         "parsed": {"type": "transfer", "info": {
                                                                             "source": DEV, "destination": SENDER,
                                                                             "lamports": 1}}}]}}}
        text, _ = run(f, WALLET + " " + M_FUND)
        self.assertIn("GIFTED BY THE CREATOR", text)
        self.assertIn("first funded by the coin's creator", text)

    def test_spam_gift_not_some_gifts(self):
        f = wallet_fake()
        f.add_coin(WALLET, M_BUY, 100, [buy_tx(WALLET, M_BUY)])
        f.add_coin(WALLET, M_SPAM, 500, [gift_tx(WALLET, M_SPAM)], price=None, liquidity=None, symbol="JUNK")
        f.market[M_SPAM]["listed"] = False
        text, _ = run(f, WALLET)
        self.assertIn("MOSTLY BOUGHT", text)
        self.assertNotIn("SOME GIFTS", text)
        self.assertIn("junk/spam token", text)

    def test_dust_gift_not_some_gifts(self):
        f = wallet_fake()
        f.add_coin(WALLET, M_BUY, 100, [buy_tx(WALLET, M_BUY)])
        f.add_coin(WALLET, M_GIFT, 0.1, [gift_tx(WALLET, M_GIFT, amount=0.1)], price=1.0, symbol="DUST")
        text, _ = run(f, WALLET)
        self.assertIn("MOSTLY BOUGHT", text)
        self.assertIn("dust", text)

    def test_only_junk(self):
        f = wallet_fake()
        f.add_coin(WALLET, M_SPAM, 500, [gift_tx(WALLET, M_SPAM)], price=None, liquidity=None)
        f.market[M_SPAM]["listed"] = False
        text, _ = run(f, WALLET)
        self.assertIn("ONLY JUNK GIFTS", text)

    def test_single_mint_bought(self):
        f = wallet_fake()
        f.add_coin(WALLET, M_BUY, 100, [buy_tx(WALLET, M_BUY)], symbol="BUYC")
        text, _ = run(f, WALLET + " " + M_BUY)
        self.assertIn("\u2705 BOUGHT.", text)

    def test_single_mint_gifted(self):
        f = wallet_fake()
        f.add_coin(WALLET, M_GIFT, 500, [gift_tx(WALLET, M_GIFT)], price=2.0)
        text, _ = run(f, WALLET + " " + M_GIFT)
        self.assertIn("GIFTED.", text)
        self.assertNotIn("CREATOR", text.split("\n")[2])

    def test_single_mint_sold_and_closed(self):
        f = wallet_fake()
        acc = ata.associated_token_address(WALLET, M_BUY)
        tx = buy_tx(WALLET, M_BUY)
        f.txs["s1"] = tx
        f.sigs[acc] = [{"signature": "s1", "slot": 10, "blockTime": 10, "err": None}]
        f.market[M_BUY] = {"price": 1.0, "liquidity": 1000.0, "symbol": "SOLD", "dev": None}
        text, _ = run(f, WALLET + " " + M_BUY)
        self.assertIn("BOUGHT.", text)
        self.assertIn("does not hold that coin right now", text)

    def test_account_created_empty_then_gifted(self):
        f = wallet_fake()
        first = gift_tx(WALLET, M_GIFT, slot=5, create_only=True)
        second = gift_tx(WALLET, M_GIFT, slot=9)
        f.add_coin(WALLET, M_GIFT, 500, [first, second], price=2.0)
        text, _ = run(f, WALLET + " " + M_GIFT)
        self.assertIn("GIFTED.", text)

    def test_history_too_long_is_not_green(self):
        f = wallet_fake()
        acc = f.add_coin(WALLET, M_BUY, 100, [buy_tx(WALLET, M_BUY)])
        f.sigs[acc] = [{"signature": "x%d" % i, "slot": 10000 - i, "err": None} for i in range(1000)]
        text, _ = run(f, WALLET)
        self.assertIn("COULD NOT CHECK", text)
        self.assertNotIn("MOSTLY BOUGHT", text)

    def test_sold_later_noted(self):
        f = wallet_fake()
        f.add_coin(WALLET, M_BUY, 20, [buy_tx(WALLET, M_BUY, slot=10), sell_tx(WALLET, M_BUY, slot=50)])
        text, _ = run(f, WALLET)
        self.assertIn("sold some later", text)

    def test_token_mint_rejected(self):
        f = wallet_fake()
        f.add_coin(WALLET, M_BUY, 100, [buy_tx(WALLET, M_BUY)])
        text, _ = run(f, M_BUY)
        self.assertIn("token mint", text)

    def test_empty_wallet(self):
        f = wallet_fake()
        text, _ = run(f, WALLET)
        self.assertIn("holds no coins", text)

    def test_holdings_unavailable(self):
        f = wallet_fake()
        f.fail_tokens = True
        text, _ = run(f, WALLET)
        self.assertIn("COULD NOT CHECK", text)

    def test_exchange_wallet(self):
        ex = "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9"
        f = Fake()
        f.add_wallet(ex)
        f.add_coin(ex, M_GIFT, 500, [gift_tx(ex, M_GIFT)], price=2.0)
        text, _ = run(f, ex)
        self.assertIn("EXCHANGE WALLET", text)
        self.assertNotIn("SOME GIFTS", text)

    def test_pair_confirmed_only_if_mint(self):
        f = wallet_fake()
        f.add_coin(WALLET, M_BUY, 100, [buy_tx(WALLET, M_BUY)])
        pair = None
        for _ in range(500):
            b = encode_base58(det_bytes("u", _, 32))
            if inputs.parse_input(WALLET + " " + b)["kind"] == "pair_check":
                pair = b
                break
        self.assertIsNotNone(pair)
        text, secret = run(f, WALLET + " " + pair)
        self.assertTrue(secret)
        self.assertIn("STOP", text)


class RenderTests(unittest.TestCase):
    def test_demos_render(self):
        want = {"bought": "MOSTLY BOUGHT", "gifted": "SOME GIFTS", "devgift": "GIFTED BY THE CREATOR",
                "spam": "ONLY JUNK GIFTS", "partial": "could not be checked"}
        for d, w in want.items():
            text = check.run("demo " + d)[0]
            self.assertIn(w, text, d)
            self.assertIn("DEMO", text)
            self.assertIn("NFA", text)
            self.assertIn("Read-only", text)
            self.assertNotRegex(text, r"@[A-Za-z0-9_]")
            self.assertNotIn("http", text)
            self.assertLessEqual(len(text.encode("utf-16-le")) // 2, 4096)

    def test_usage_and_secret(self):
        u = check.run("")[0]
        self.assertIn("/giftcheck", u)
        self.assertIn("/boughtor", u)
        b = check.run(" ".join(["abandon"] * 11 + ["about"]))
        self.assertTrue(b[1])
        self.assertIn("STOP", b[0])

    def test_live_output_label_safe(self):
        f = wallet_fake()
        f.add_coin(WALLET, M_GIFT, 500, [gift_tx(WALLET, M_GIFT)], price=2.0)
        text, _ = run(f, WALLET)
        self.assertNotRegex(text, r"@[A-Za-z0-9_]")
        self.assertNotIn("http", text)
        self.assertIn("Not a buy or sell signal", text)


if __name__ == "__main__":
    unittest.main(verbosity=1)
