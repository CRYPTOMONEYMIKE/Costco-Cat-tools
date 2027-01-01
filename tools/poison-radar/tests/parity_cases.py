"""Parity cases + Python outputs, compared with the Poison Radar web TypeScript reference (parity_ref.mjs)."""
import json
import math
import os
import random  # nosec B311 - deterministic fixtures only, not security
import subprocess  # noqa: S404  # nosec B404 - runs the local node reference only
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from pradar import addresses as A, base58 as B58, demos as DM, diff as DF, parse_tx as PT  # noqa: E402
from pradar import poison as PZ, rpc as RPC, rpc_validate as RV, web_secrets as SEC  # noqa: E402

FX = DM.FIXTURES
P = FX["wallets"]["poisoned"]
REAL = FX["paste"]["solanaReal"]
SPOOF = FX["paste"]["solanaSpoof"]
OTHER = FX["paste"]["solanaOther"]
EVM = FX["paste"]["evmReal"]
WALLET = P["wallet"]
USDC = A.USDC_MINT
B58A = B58.ALPHABET
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"
SOLKEY = B58.encode_base58(bytes((i * 7 + 3) % 256 for i in range(64)))
SIGS = FX["signatures"]["poisoned"]


def rnd_b58(rng, n):
    return "".join(rng.choice(B58A) for _ in range(n))


def rnd_addr(rng):
    return B58.encode_base58(bytes(rng.randrange(256) for _ in range(32))).rjust(32, "1")


def build_cases():
    rng = random.Random(20261225)  # noqa: S311  # nosec B311 - deterministic fixtures only
    c = {}
    b58 = ["", "1", "11", "111", "0", "O", "I", "l", "abc0", REAL, SPOOF, SOLKEY, SIGS[0], "z" * 44, "1" * 50,
           "3yQ", "\u00e9", "abc def"]
    for n in range(0, 70):
        b58.append(rnd_b58(rng, n))
    for _ in range(80):
        b58.append(B58.encode_base58(bytes(rng.randrange(256) for _ in range(rng.randrange(0, 66)))))
    for _ in range(30):
        b58.append("1" * rng.randrange(1, 5) + rnd_b58(rng, rng.randrange(0, 40)))
    c["b58"] = b58
    enc = [[], [0], [0, 0], [0, 1], [255] * 32, list(range(64)), [0, 0, 255, 0]]
    for _ in range(120):
        enc.append([rng.randrange(256) for _ in range(rng.randrange(0, 66))])
    c["enc"] = enc

    addr = ["", " ", REAL, SPOOF, OTHER, EVM, EVM.lower(), EVM.upper().replace("0X", "0x"), "0x" + "a" * 39,
            "0x" + "a" * 41, "0X" + "a" * 40, "  " + REAL + "\n", "\u00a0" + REAL + "\u00a0",
            REAL[:10] + "\u200b" + REAL[10:], REAL[:5] + "\ufeff" + REAL[5:], "\uff10x" + "a" * 40,
            FX["xprvPubkey"], FX["yprvPubkey"], WALLET, USDC, "1" * 32, "1" * 31, "1" * 33, "z" * 44,
            "0" + REAL[1:], PHRASE, SOLKEY, "abc", "\ud83d\ude00" + REAL]
    for _ in range(150):
        k = rng.randrange(6)
        if k == 0:
            addr.append(rnd_addr(rng))
        elif k == 1:
            addr.append(rnd_b58(rng, rng.choice((31, 32, 33, 43, 44, 45))))
        elif k == 2:
            addr.append("0x" + "".join(rng.choice("0123456789abcdefABCDEF") for _ in range(rng.choice((39, 40, 41)))))
        elif k == 3:
            a = rnd_addr(rng)
            addr.append(rng.choice([" ", "\t", "\u200c", "\u202e", "\u00ad", ""]) + a
                        + rng.choice(["", " ", "\u2060"]))
        elif k == 4:
            addr.append(B58.encode_base58(bytes(rng.randrange(256) for _ in range(rng.choice((31, 32, 33))))))
        else:
            addr.append("".join(rng.choice(B58A + "0OIl ") for _ in range(rng.randrange(0, 46))))
    c["addr"] = addr

    look = [[REAL, SPOOF], [REAL, REAL], [REAL, OTHER], [SPOOF, REAL], [EVM, FX["paste"]["evmSpoof"]],
            [EVM, EVM.lower()], [EVM, FX["paste"]["evmOther"]], [REAL, EVM], ["", ""], ["abc", "abd"],
            [P["binanceDeposit"], P["spoofs"][2]], [P["friendDeposit"], P["spoofs"][1]]]
    pool = [REAL, SPOOF, OTHER, EVM] + [rnd_addr(rng) for _ in range(40)]
    for _ in range(400):
        a = rng.choice(pool)
        k = rng.randrange(4)
        if k == 0:
            b = rng.choice(pool)
        elif k == 1:
            pos = rng.randrange(0, len(a))
            b = a[:pos] + rng.choice(B58A + "0123456789abcdef") + a[pos + 1:]
        elif k == 2:
            lo, hi = sorted((rng.randrange(0, len(a)), rng.randrange(0, len(a))))
            b = a[:lo] + "".join(rng.choice(B58A) for _ in range(hi - lo)) + a[hi:]
        else:
            b = a[:rng.randrange(0, len(a) + 1)]
        look.append([a, b])
    c["look"] = look

    dust = []
    for asset in ("SOL", "USDC", "SPL"):
        for amt in (0, -1, 0.000001, 0.000999, 0.001, 0.0011, 0.009, 0.01, 0.0101, 1, 1e-12):
            dust.append([asset, amt])
    c["dust"] = dust
    c["short"] = [[REAL, None], [REAL, 6], [REAL, 4], ["abc", 4], ["abcdefghi", 4], ["abcdefgh", 4], ["", 4],
                  [EVM, 6], [REAL, 0], [REAL, 20]]

    guard = ["", " ", REAL, EVM, FX["xprvPubkey"], FX["yprvPubkey"], PHRASE, PHRASE.upper(),
             PHRASE.replace(" ", "-"), PHRASE.replace(" ", "/"), PHRASE.split(" ") and "\u200d".join(PHRASE.split(" ")),
             "\u200b".join(PHRASE.split(" ")), "seed phrase: " + PHRASE, "My recovery phrase = " + PHRASE,
             " ".join(["abandon"] * 23 + ["art"]), " ".join(["abandon"] * 11), " ".join(["abandon"] * 24),
             " ".join(["abandon"] * 25), "".join(PHRASE.split(" ")), PHRASE.replace(" ", ", "),
             "[" + ",".join(str(i % 256) for i in range(64)) + "]", "[" + ",".join(["7"] * 32) + "]",
             "[" + ",".join(["7"] * 63) + "]", "[" + ",".join(["256"] * 64) + "]",
             "keypair = [" + ",".join(["1"] * 64) + "]", "[1, 2, 3,", "[]", "[\"1\",2]",
             SOLKEY, SIGS[0], "0x" + "4c" * 32, "4c" * 32, "4c" * 64, "0x" + "4c" * 64, "0x" + "4c" * 20,
             "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ",
             "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi",
             "hello world", "private key: abc", "  " + PHRASE + "  ", "abandon\u00a0ability able about above absent "
             "absorb abstract absurd abuse access accident", "The quick brown fox jumps over the lazy dog again and "
             "again and again", "zoo " * 12, "act " * 12, "act " * 11 + "zoo", "act " * 13]
    words = list(SEC.BIP39_SET)
    for _ in range(200):
        k = rng.randrange(7)
        if k == 0:
            n = rng.choice((11, 12, 13, 15, 18, 21, 24, 25))
            guard.append(rng.choice([" ", "-", "/", ",", "\u200b", "  "]).join(rng.choice(words) for _ in range(n)))
        elif k == 1:
            guard.append(B58.encode_base58(bytes(rng.randrange(256) for _ in range(rng.choice((32, 33, 63, 64, 65))))))
        elif k == 2:
            guard.append(rng.choice(["", "0x"]) + "".join(rng.choice("0123456789abcdefABCDEF")
                                                          for _ in range(rng.choice((40, 64, 66, 128)))))
        elif k == 3:
            guard.append("[" + ",".join(str(rng.randrange(0, 300)) for _ in range(rng.choice((32, 64, 60)))) + "]")
        elif k == 4:
            guard.append(rng.choice(["seed: ", "private key = ", "mnemonic - ", ""]) + rnd_addr(rng))
        elif k == 5:
            guard.append("".join(rng.choice(words) for _ in range(rng.randrange(10, 20))))
        else:
            guard.append(rng.choice(addr))
    c["guard"] = guard

    diff = [[REAL, REAL], [REAL, SPOOF], [REAL, OTHER], [EVM, EVM.lower()], [EVM, FX["paste"]["evmSpoof"]],
            [EVM, FX["paste"]["evmOther"]], [REAL, EVM], [EVM, REAL], ["", REAL], [REAL, ""], ["abc", "def"],
            [PHRASE, REAL], [REAL, PHRASE], [SOLKEY, REAL], [REAL, SOLKEY], ["  " + REAL, REAL + "\u200b"],
            [REAL, REAL[:20] + "\u200c" + REAL[20:]], [FX["xprvPubkey"], FX["yprvPubkey"]]]
    for a, b in look[:200]:
        diff.append([a, b])
    for _ in range(60):
        diff.append([rng.choice(guard), rng.choice(addr)])
    c["diff"] = diff

    def tx(cp, amount, asset="SOL", dust=None, direction="in"):
        t = {"signature": "%s-%s-%s" % (cp, amount, asset), "counterparty": cp, "direction": direction,
             "asset": asset, "amount": amount, "rawAmount": str(amount)}
        if dust is not None:
            t["dust"] = dust
        else:
            t["dust"] = A.is_dust_amount(asset, amount)
        return t

    poison = []
    for d in DM.DEMO_WALLETS:
        poison.append([d["wallet"], d["transfers"], {"source": "demo", "demoId": d["id"], "demoLabel": d["title"]}])
    poison.append([WALLET, [tx(REAL, 2.5), tx(SPOOF, 0.000001), tx(OTHER, 0.000001)], {"source": "live"}])
    poison.append([WALLET, [], {"source": "live"}])
    poison.append([WALLET, [tx(OTHER, 0.000001), tx(OTHER, 0), tx(REAL, 1.2)], {"source": "live"}])
    poison.append([WALLET, [tx(REAL, 0.5, dust=False), tx(SPOOF, 5, dust=True)], {"source": "live"}])
    poison.append([WALLET, [tx(REAL, 0.0005, dust=False)], {"source": "live"}])
    poison.append([WALLET, [tx("", 0), tx(REAL, 1)], {"source": "live"}])
    cps = [REAL, SPOOF, OTHER, P["binanceDeposit"], P["spoofs"][1], P["spoofs"][2], P["friendDeposit"]]
    for _ in range(250):
        n = rng.randrange(0, 14)
        transfers = []
        for _j in range(n):
            asset = rng.choice(("SOL", "USDC", "SPL"))
            amount = rng.choice((0, 0.000001, 0.0005, 0.001, 0.005, 0.01, 0.02, 0.5, 1.25, 42))
            transfers.append(tx(rng.choice(cps + [""]), amount, asset, rng.choice((None, None, True, False)),
                                rng.choice(("in", "out", "other"))))
        poison.append([WALLET, transfers, rng.choice([{"source": "live"}, {"source": "demo", "demoId": "dust"}])])
    c["poison"] = poison

    def sys_tx(src, dst, lamports, keys=None, **meta):
        m = {"err": None}
        m.update(meta)
        return {"slot": 1, "blockTime": 1700000000,
                "transaction": {"message": {"accountKeys": keys if keys is not None else [src, dst],
                                            "instructions": [{"program": "system", "parsed": {
                                                "type": "transfer", "info": {"source": src, "destination": dst,
                                                                             "lamports": lamports}}}]}},
                "meta": m}

    parse = [
        [WALLET, "sig1", sys_tx(REAL, WALLET, 1000)],
        [WALLET, "sig2", sys_tx(WALLET, REAL, 2_500_000_000)],
        [WALLET, "sig3", sys_tx(REAL, OTHER, 5000)],
        [WALLET, "sig4", sys_tx(WALLET, WALLET, 5000)],
        [WALLET, "sig5", None],
        [WALLET, "sig6", sys_tx(REAL, WALLET, 1000, err={"InstructionError": [0, "x"]})],
        [WALLET, "sig7", {"transaction": {"message": {"accountKeys": [{"pubkey": WALLET}, {"pubkey": REAL}],
                                                     "instructions": []}},
                          "meta": {"err": None, "preBalances": [10, 5_000_000_000],
                                   "postBalances": [2_000_000_010, 3_000_000_000]}}],
        [WALLET, "sig8", {"transaction": {"message": {"accountKeys": [WALLET, REAL], "instructions": []}},
                          "meta": {"preBalances": [5_000_000_000, 0], "postBalances": [4_000_000_000, 0]}}],
        [WALLET, "sig9", {"transaction": {"message": {"accountKeys": [WALLET, REAL], "instructions": []}},
                          "meta": {"preBalances": [5, 0], "postBalances": [5, 0]}}],
        [WALLET, "sig10", {}],
    ]
    token_accounts = ["TokAcct1111111111111111111111111111111111111", "TokAcct2222222222222222222222222222222222222"]

    def tok_tx(kind, info, program="spl-token", program_id=None, owners=True, mint=USDC, inner=False):
        ix = {"program": program, "parsed": {"type": kind, "info": info}}
        if program_id:
            ix["programId"] = program_id
            ix.pop("program")
        keys = [WALLET, REAL] + token_accounts
        meta = {"err": None}
        if owners:
            meta["preTokenBalances"] = [{"accountIndex": 2, "mint": mint, "owner": WALLET},
                                        {"accountIndex": 3, "mint": mint, "owner": REAL}]
        if inner:
            meta["innerInstructions"] = [{"index": 0, "instructions": [ix]}]
            msg_ix = []
        else:
            msg_ix = [ix]
        return {"slot": 7, "blockTime": None, "transaction": {"message": {"accountKeys": keys,
                                                                        "instructions": msg_ix}}, "meta": meta}

    parse += [
        [WALLET, "t1", tok_tx("transfer", {"source": token_accounts[1], "destination": token_accounts[0],
                                           "amount": "1500000"})],
        [WALLET, "t2", tok_tx("transferChecked", {"source": token_accounts[0], "destination": token_accounts[1],
                                                  "mint": USDC, "tokenAmount": {"amount": "5", "decimals": 6,
                                                                                "uiAmount": 0.000005}})],
        [WALLET, "t3", tok_tx("transferChecked", {"source": token_accounts[0], "destination": token_accounts[1],
                                                  "mint": OTHER, "tokenAmount": {"amount": "250000000",
                                                                                 "decimals": 8, "uiAmount": None}})],
        [WALLET, "t4", tok_tx("transfer", {"source": token_accounts[1], "destination": token_accounts[0],
                                           "amount": "3"}, owners=False)],
        [WALLET, "t5", tok_tx("transfer", {"source": token_accounts[1], "destination": token_accounts[0],
                                           "amount": 42, "authority": REAL}, owners=False)],
        [WALLET, "t6", tok_tx("mintTo", {"source": token_accounts[1], "destination": token_accounts[0]})],
        [WALLET, "t7", tok_tx("transfer", {"source": token_accounts[1], "destination": token_accounts[0],
                                           "amount": "7000000"}, program=None, program_id=PT.TOKEN_2022_PROGRAM)],
        [WALLET, "t8", tok_tx("transfer", {"source": token_accounts[1], "destination": token_accounts[0],
                                           "amount": "7000000"}, inner=True)],
        [WALLET, "t9", tok_tx("transfer", {"source": token_accounts[1], "destination": token_accounts[0],
                                           "amount": "abc"})],
        [WALLET, "t10", sys_tx(REAL, WALLET, "1500")],
        [WALLET, "t11", sys_tx(REAL, WALLET, "abc")],
    ]
    for _ in range(200):
        src, dst = rng.choice([WALLET, REAL, OTHER]), rng.choice([WALLET, REAL, OTHER])
        k = rng.randrange(4)
        if k == 0:
            parse.append([WALLET, "r", sys_tx(src, dst, rng.choice([0, 1, 999, 1000, 10 ** 6, 10 ** 9, 3 * 10 ** 9]))])
        elif k == 1:
            info = {"source": rng.choice(token_accounts + [src]), "destination": rng.choice(token_accounts + [dst])}
            if rng.random() < 0.5:
                info["tokenAmount"] = {"amount": rng.choice(["0", "1", "10000", "123456789", "77"]),
                                       "decimals": rng.choice([0, 2, 6, 8, 9]),
                                       "uiAmount": rng.choice([None, 0, 0.001, 1.5])}
            else:
                info["amount"] = rng.choice(["0", "5", "20000", 99])
            if rng.random() < 0.3:
                info["mint"] = rng.choice([USDC, OTHER])
            parse.append([WALLET, "r", tok_tx(rng.choice(["transfer", "transferChecked"]), info,
                                              owners=rng.random() < 0.7, mint=rng.choice([USDC, OTHER]),
                                              inner=rng.random() < 0.3)])
        elif k == 2:
            parse.append([WALLET, "r", {"slot": rng.randrange(100), "blockTime": rng.choice([None, 5]),
                                        "transaction": {"message": {"accountKeys": [WALLET, REAL, OTHER],
                                                                    "instructions": []}},
                                        "meta": {"err": None, "preBalances": [rng.randrange(10 ** 10), 1, 1],
                                                 "postBalances": [rng.randrange(10 ** 10), 1, 1]}}])
        else:
            parse.append([rng.choice([WALLET, REAL]), "r", sys_tx(src, dst, rng.randrange(10 ** 9),
                                                                 keys=[{"pubkey": WALLET}, REAL])])
    c["parse"] = parse

    rv = [
        {"jsonrpc": "2.0", "id": 1, "method": "getSignaturesForAddress", "params": [REAL, {"limit": 40}]},
        {"jsonrpc": "2.0", "id": 1, "method": "sendTransaction", "params": ["nope"]},
        {"method": "getSignaturesForAddress", "params": [REAL]},
        {"method": "getSignaturesForAddress", "params": [REAL, {"limit": 0}]},
        {"method": "getSignaturesForAddress", "params": [REAL, {"limit": 41}]},
        {"method": "getSignaturesForAddress", "params": [REAL, {"limit": 2.5}]},
        {"method": "getSignaturesForAddress", "params": [REAL, {"limit": "4"}]},
        {"method": "getSignaturesForAddress", "params": [REAL, None]},
        {"method": "getSignaturesForAddress", "params": [REAL, []]},
        {"method": "getSignaturesForAddress", "params": [EVM]},
        {"method": "getSignaturesForAddress", "params": []},
        {"jsonrpc": "1.0", "method": "getSignaturesForAddress", "params": [REAL]},
        {"method": "getTransaction", "params": [SIGS[0], {"encoding": "jsonParsed",
                                                          "maxSupportedTransactionVersion": 1}]},
        {"method": "getTransaction", "params": [SIGS[0], {"encoding": "base64"}]},
        {"method": "getTransaction", "params": [SIGS[0], {"maxSupportedTransactionVersion": 2}]},
        {"method": "getTransaction", "params": [SIGS[0], {"maxSupportedTransactionVersion": 0}]},
        {"method": "getTransaction", "params": [REAL]},
        {"method": "getTransaction", "params": [SOLKEY]},
        {"method": "getTransaction", "params": []},
        [],
        [{"method": "getTransaction", "params": [SIGS[0]]}] * 3,
        [{"method": "getTransaction", "params": [SIGS[0]]}] * 21,
        [{"method": "getTransaction", "params": [SIGS[0]]}, {"method": "getBalance", "params": [REAL]}],
        None, "x", 5, [None], {},
    ]
    c["rv"] = rv
    rl = []
    for i in range(45):
        rl.append(["a", 40, 60000, 1000 + i])
    rl += [["a", 40, 60000, 61001], ["b", 2, 1000, 0], ["b", 2, 1000, 1], ["b", 2, 1000, 2], ["b", 2, 1000, 999],
           ["b", 2, 1000, 1000], ["c", 1, 500, 0], ["c", 1, 500, 10]]
    c["rl"] = rl

    txs = {SIGS[i]: sys_tx(REAL, WALLET, 1000 * (i + 1)) for i in range(3)}
    sig_rows = [{"signature": s, "slot": 1} for s in SIGS[:3]]
    live = [
        {"wallet": REAL, "steps": [{"body": {"jsonrpc": "2.0", "result": sig_rows}},
                                   {"body": [{"result": txs[s]} for s in SIGS[:3]]}]},
        {"wallet": REAL, "steps": [{"body": {"result": []}}]},
        {"wallet": "  " + REAL + " ", "steps": [{"body": {"result": sig_rows}},
                                                {"body": [{"result": txs[SIGS[0]]}, {"error": {"message": "x"}},
                                                          {"result": None}]}]},
        {"wallet": PHRASE, "steps": [{"body": {"result": []}}]},
        {"wallet": SOLKEY, "steps": [{"body": {"result": []}}]},
        {"wallet": "not an address", "steps": [{"body": {"result": []}}]},
        {"wallet": EVM, "steps": [{"body": {"result": []}}]},
        {"wallet": REAL, "steps": [{"status": 500}]},
        {"wallet": REAL, "steps": [{"status": 429}], "retries": 2},
        {"wallet": REAL, "steps": [{"error": "network"}], "retries": 2},
        {"wallet": REAL, "steps": [{"badJson": True}]},
        {"wallet": REAL, "steps": [{"body": {"error": {"message": "rate limited"}}}]},
        {"wallet": REAL, "steps": [{"body": {"result": "nope"}}]},
        {"wallet": REAL, "steps": [{"body": None}]},
        {"wallet": REAL, "steps": [{"body": {"result": sig_rows}}, {"status": 503}], "retries": 1},
        {"wallet": REAL, "steps": [{"body": {"result": [{"signature": s} for s in SIGS[:10]] + [{"nosig": 1}]}},
                                   {"body": {"result": sys_tx(REAL, WALLET, 7)}}]},
        {"wallet": REAL, "mode": "transfers", "steps": [{"body": {"result": sig_rows}},
                                                        {"body": [{"result": txs[s]} for s in SIGS[:3]]}]},
        {"wallet": REAL, "steps": [{"error": "network"}, {"body": {"result": []}}], "retries": 3},
    ]
    c["live"] = live
    return c


def _try(fn):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        return {"thrown": type(e).__name__}


def _clean(x):
    if isinstance(x, float) and not math.isfinite(x):
        return "num:" + ("NaN" if x != x else ("Infinity" if x > 0 else "-Infinity"))
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    return x


class _Mock:
    def __init__(self, steps, calls):
        self.steps = steps
        self.calls = calls
        self.i = 0

    def __call__(self, url, body, timeout_ms):
        self.calls.append([url, json.loads(json.dumps(body))])
        step = self.steps[min(self.i, len(self.steps) - 1)] if self.steps else {}
        self.i += 1
        if step.get("error") == "network":
            raise ConnectionError("fetch failed")
        if step.get("badJson"):
            return 200, None, "bad-json"
        status = step.get("status", 200)
        if "body" in step:
            return status, step["body"], False
        return status, None, not (200 <= status < 300)


def python_outputs(c):
    out = {}
    out["b58"] = [_try(lambda s=s: [(lambda d: None if d is None else list(d))(B58.decode_base58(s)),
                                   B58.is_base58(s)]) for s in c["b58"]]
    out["enc"] = [_try(lambda a=a: B58.encode_base58(bytes(a))) for a in c["enc"]]
    out["addr"] = [_try(lambda s=s: [A.strip_invisible(s), A.normalize_address_input(s), A.is_evm_address(s),
                                    A.is_solana_address(s), A.is_public_address(s), A.canonicalize_address(s),
                                    A.detect_chain(s)]) for s in c["addr"]]
    out["look"] = [_try(lambda a=a, b=b: [A.lookalike_match(a, b), A.is_lookalike_address(a, b),
                                         A.common_prefix_length(a, b), A.common_suffix_length(a, b),
                                         A.common_suffix_length(a, b, 2)]) for a, b in c["look"]]
    out["dust"] = [A.is_dust_amount(asset, amt) for asset, amt in c["dust"]]
    out["short"] = [A.shorten_address(a) if size is None else A.shorten_address(a, size) for a, size in c["short"]]
    out["guard"] = [_try(lambda s=s: [SEC.inspect_secret_input(s), SEC.is_secret_input(s)]) for s in c["guard"]]
    out["diff"] = [_try(lambda a=a, b=b: DF.compare_addresses(a, b)) for a, b in c["diff"]]
    out["supported"] = [_try(lambda s=s: DF.is_supported_paste_address(s)) for s in c["addr"]]
    out["poison"] = [_try(lambda w=w, t=t, e=e: [PZ.analyze_transfers(w, t, e), PZ.find_spoof_pairs(t),
                                                PZ.find_dust_floods(t)]) for w, t, e in c["poison"]]
    out["parse"] = [_try(lambda w=w, s=s, t=t: PT.parse_transaction_transfers(w, s, t)) for w, s, t in c["parse"]]
    out["demos"] = [[DM.get_demo_wallet(i), DM.scan_demo_wallet(i)] for i in ("poisoned", "dust", "clean")]
    out["demoList"] = DM.DEMO_WALLETS
    out["fixtures"] = [DM.PASTE_FIXTURES, DM.GUARD_FIXTURES]
    out["rv"] = [_try(lambda b=b: RV.validate_rpc_body(b)) for b in c["rv"]]
    RV.reset_rate_limit_for_tests()
    out["rl"] = [RV.rate_limit(k, lim, w, now) for k, lim, w, now in c["rl"]]
    out["live"] = []
    for case in c["live"]:
        calls = []
        opts = {"fetchImpl": _Mock(case["steps"], calls), "retries": case.get("retries", 1),
                "timeoutMs": case.get("timeoutMs", 2000), "telegram": False, "sleep": lambda s: None}
        try:
            r = RPC.fetch_recent_transfers(case["wallet"], opts) if case.get("mode") == "transfers" \
                else RPC.scan_wallet_live(case["wallet"], opts)
        except RPC.RpcError as e:
            r = {"thrown": "RpcError", "message": str(e), "code": e.code}
        except Exception as e:  # noqa: BLE001
            r = {"thrown": type(e).__name__, "message": str(e), "code": None}
        out["live"].append({"result": r, "calls": calls})
    return _drop_undef(_norm_bad_json(json.loads(json.dumps(_clean(out)))))


def _drop_undef(x):
    """The reference runner serialises JS undefined properties as "undef"; JSON.stringify itself drops them.
    Drop those keys on both sides so only real values are compared."""
    if isinstance(x, list):
        return [_drop_undef(v) for v in x]
    if isinstance(x, dict):
        return {k: _drop_undef(v) for k, v in x.items() if v != "undef"}
    return x


def _undef_like_js(x):
    """JSON.stringify drops undefined properties, but the reference runner maps undefined to "undef" before
    serialising. Mirror the JS object shapes: reports always carry demoId/demoLabel, parsed transfers always carry
    slot and mint (undefined for SOL transfers)."""
    if isinstance(x, list):
        return [_undef_like_js(v) for v in x]
    if isinstance(x, dict):
        y = {k: _undef_like_js(v) for k, v in x.items()}
        if "verdict" in y and "spoofPairs" in y and "scannedCount" in y:
            y.setdefault("demoId", "undef")
            y.setdefault("demoLabel", "undef")
        if "counterparty" in y and "rawAmount" in y and "direction" in y:
            y.setdefault("slot", "undef")
            y.setdefault("mint", "undef")
        return y
    return x


def _norm_bad_json(x):
    """A non-JSON RPC body makes fetch's response.json() throw a SyntaxError whose text differs between JS engines
    ("Unexpected token ..."). Both sides wrap it as an RpcError with code "network"; compare that class, not the
    engine-specific wording."""
    if isinstance(x, dict):
        if x.get("thrown") == "RpcError" and x.get("code") == "network" and ("is not valid JSON" in str(x.get("message")) or x.get("message") == "bad-json"):
            x = dict(x, message="<json parse error>")
        return {k: _norm_bad_json(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_norm_bad_json(v) for v in x]
    return x


def leaves(a, b, path, diffs):
    if isinstance(a, dict) and isinstance(b, dict):
        keys = set(a) | set(b)
        n = 0
        for k in sorted(keys):
            if k not in a or k not in b:
                diffs.append((path + "." + k, a.get(k, "<missing>"), b.get(k, "<missing>")))
                n += 1
            else:
                n += leaves(a[k], b[k], path + "." + k, diffs)
        return n
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            diffs.append((path + ".length", len(a), len(b)))
            return 1
        return sum(leaves(x, y, path + "[%d]" % i, diffs) for i, (x, y) in enumerate(zip(a, b, strict=True)))
    if a != b or type(a) is not type(b) and not (isinstance(a, (int, float)) and isinstance(b, (int, float))):
        diffs.append((path, a, b))
    return 1


SRC = {"supported": "addr"}


def main():
    cases = build_cases()
    cpath = os.path.join(HERE, ".parity_cases.json")
    with open(cpath, "w", encoding="utf-8") as f:
        json.dump(cases, f)
    ref_dir = os.path.join(ROOT, "reference")
    proc = subprocess.run(  # noqa: S603,S607  # nosec B603 B607 - fixed local node command
        [(os.path.join(ref_dir, "node_modules", ".bin", "vite-node")),
         os.path.join(HERE, "parity_ref.mjs"), cpath],
        capture_output=True, text=True, cwd=ref_dir, timeout=600, check=False)
    if proc.returncode != 0:
        print("reference runner failed:", proc.stderr[-2000:])
        return 2
    ref = _drop_undef(_norm_bad_json(json.loads(proc.stdout)))
    py = python_outputs(cases)
    groups = 0
    total = 0
    diffs = []
    for key in sorted(ref):
        r_list, p_list = ref[key], py[key]
        if len(r_list) != len(p_list):
            diffs.append((key + ".length", len(p_list), len(r_list)))
        for i, (p, r) in enumerate(zip(p_list, r_list, strict=True)):
            groups += 1
            d = []
            total += leaves(p, r, "%s[%d]" % (key, i), d)
            for item in d:
                src = cases.get(SRC.get(key, key))
                diffs.append(item + (json.dumps(src[i], ensure_ascii=True)[:200]
                                     if isinstance(src, list) and i < len(src) else "",))
    os.remove(cpath)
    by_key = {}
    for d in diffs:
        k = d[0].split("[")[0]
        by_key[k] = by_key.get(k, 0) + 1
    print("PARITY: %d case groups, %d leaf values, %d mismatches" % (groups, total, len(diffs)))
    if diffs:
        print("mismatch groups:", by_key)
        for d in diffs[:40]:
            print("  ", d[0], "| py=", json.dumps(d[1], ensure_ascii=True)[:300], "| ts=",
                  json.dumps(d[2], ensure_ascii=True)[:300], "| in=", d[3] if len(d) > 3 else "")
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())
