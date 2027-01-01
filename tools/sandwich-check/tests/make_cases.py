"""Generate the parity case file (deterministic)."""
import itertools
import json
import random
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import parity_cases as PC  # noqa: E402
from swc import fixtures as FX  # noqa: E402
from swc.base58 import encode_base58  # noqa: E402
from swc.constants import USDC_MINT  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

rng = random.Random(20261225)  # noqa: S311  # nosec B311 - deterministic fixtures


def raw_block_from_parsed(block):
    """Turn a parsed fixture block back into RPC-shaped transactions is not needed; parsed fixtures go to detector."""
    return block


def mutate(block):
    b = copy_block(block)
    return b


def copy_block(block):
    return json.loads(json.dumps(block))


def random_blocks():
    """Randomised variants of the fixture blocks: amounts, directions, indices, pools, failures, extra legs."""
    out = []
    makers = [FX.make_sandwich_block, FX.make_clean_block, FX.make_arb_noise_block, FX.make_out_of_order_block,
              FX.make_sell_sandwich_block, FX.make_incomplete_block]
    for _ in range(240):
        b = copy_block(rng.choice(makers)())
        for tx in b["transactions"]:
            if not tx["tokenDeltas"]:
                continue
            scale = rng.choice([1, 1, 0.5, 1.1, 0.9, 2, 0.3, 1.25])
            for d in tx["tokenDeltas"]:
                d["deltaUi"] *= scale if rng.random() < 0.8 else 1
            for k in list(tx["solDeltaLamports"]):
                tx["solDeltaLamports"][k] = int(round(tx["solDeltaLamports"][k] * (scale if rng.random() < 0.7 else 1)))
            if rng.random() < 0.05:
                tx["success"] = False
            if rng.random() < 0.08:
                for d in tx["tokenDeltas"]:
                    if d["account"].startswith("Vault"):
                        d["account"] = d["account"] + rng.choice(["", "X", "Y"])
            if rng.random() < 0.05:
                tx["signers"] = tx["signers"] + [FX.DEMO_OTHER]
        if rng.random() < 0.1:
            b["complete"] = False
        if rng.random() < 0.1 and len(b["transactions"]) > 3:
            # move the back-run before the victim
            txs = b["transactions"]
            idx = [j for j, t in enumerate(txs) if t["signature"] == FX.SIG_BACK]
            if idx:
                t = txs.pop(idx[0])
                txs.insert(0, t)
                for j, t in enumerate(txs):
                    t["index"] = j
        out.append(b)
    return out


def keypair_b58(seed_byte):
    k = Ed25519PrivateKey.from_private_bytes(bytes([seed_byte]) * 32)
    pub = k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return encode_base58(bytes([seed_byte]) * 32 + pub), encode_base58(pub)


def build():
    cases = {}
    detect = []
    for fx in ["sandwich", "clean", "arb", "ooo", "sell", "incomplete"]:
        for s in [FX.SIG_VICTIM, FX.SIG_CLEAN, FX.SIG_FRONT, FX.SIG_BACK, "nope"]:
            for price in [150, None, 0]:
                detect.append({"fixture": fx, "sig": s, "solUsd": price})
    for b in random_blocks():
        sigs = [t["signature"] for t in b["transactions"] if t["tokenDeltas"]] or [FX.SIG_VICTIM]
        for s in sigs[:4]:
            detect.append({"block": b, "sig": s, "solUsd": rng.choice([150.25, None, 99])})
    cases["detect"] = detect
    cases["victim"] = [
        {"block": None, "slot": 1, "sig": FX.SIG_VICTIM, "fetchFailed": True},
        {"fixture": "sandwich", "slot": 1, "sig": FX.SIG_VICTIM, "fetchFailed": False, "solUsd": 150},
        {"fixture": "incomplete", "slot": 77, "sig": FX.SIG_VICTIM},
        {"block": None, "slot": 5, "sig": FX.SIG_VICTIM, "fetchFailed": False},
    ]
    bh = []
    for fx in ["sandwich", "clean", "arb", "ooo", "sell", "incomplete"]:
        for mint in [None, FX.DEMO_TOKEN, "OtherMint"]:
            bh.append({"fixture": fx, "mint": mint, "solUsd": 150})
    for b in random_blocks()[:80]:
        bh.append({"block": b, "mint": rng.choice([None, FX.DEMO_TOKEN]), "solUsd": 120})
    cases["blockHits"] = bh

    legs = []
    parse_tx = []
    for v0 in (False, True):
        for d in ("buy", "sell"):
            raw = PC.raw_swap(PC.sig("l%s%s" % (v0, d)), PC.key("trader"), d, 123.456, 0.7, v0=v0)
            parse_tx.append({"raw": raw, "index": 9})
    parse_tx.append({"raw": PC.raw_transfer(PC.sig("tr"), PC.key("trader")), "index": 0})
    parse_tx.append({"raw": PC.raw_swap(PC.sig("fail"), PC.key("trader"), "buy", 1, 1, failed=True), "index": 1})
    parse_tx.append({"raw": {"meta": None, "transaction": {"signatures": []}}, "index": 1})
    r = PC.raw_swap(PC.sig("usdc"), PC.key("trader"), "buy", 50, 25, quote_mint=USDC_MINT)
    parse_tx.append({"raw": r, "index": 2})
    # uiAmount null -> raw/10**decimals
    r = PC.raw_swap(PC.sig("noui"), PC.key("trader"), "sell", 50, 0.2)
    for tb in r["meta"]["postTokenBalances"]:
        tb["uiTokenAmount"]["uiAmount"] = None
    parse_tx.append({"raw": r, "index": 3})
    # string account keys vs objects, loaded readonly only
    r = PC.raw_swap(PC.sig("v0b"), PC.key("trader"), "buy", 5, 0.2, v0=True)
    r["transaction"]["accountKeys"] = r["transaction"]["message"].pop("accountKeys")
    parse_tx.append({"raw": r, "index": 4})
    cases["parseTx"] = parse_tx
    from swc.parse_block import parse_rpc_transaction
    for c in parse_tx:
        p = parse_rpc_transaction(c["raw"], c["index"])
        if p:
            legs.append({"tx": p})
            legs.append({"tx": p, "trader": p["feePayer"]})
    for fx in [FX.make_sandwich_block(), FX.make_sell_sandwich_block(), FX.make_arb_noise_block()]:
        for tx in fx["transactions"]:
            if tx["tokenDeltas"]:
                legs.append({"tx": tx})
                legs.append({"tx": tx, "trader": FX.DEMO_VICTIM})
    cases["legs"] = legs
    cases["parseBlock"] = [
        {"slot": 1, "block": None},
        {"slot": 2, "block": {"transactions": []}},
        {"slot": 3, "block": PC.block_of([PC.raw_swap(PC.sig("pb"), PC.key("t"), "buy", 1, 1),
                                         {"meta": None, "transaction": {"signatures": []}}])},
        {"slot": 4, "block": PC.block_of([PC.raw_swap(PC.sig("pb2"), PC.key("t"), "sell", 1, 1, v0=True)])},
        {"slot": 5, "block": {}},
    ]
    sts = ["sandwiched", "clean", "unchecked", "not_a_swap"]
    cases["overall"] = [[]] + [[a] for a in sts] + [list(c) for c in itertools.product(sts, repeat=2)] + \
        [list(c) for c in itertools.product(sts, repeat=3)]
    statuses = ["sandwiched", "clean", "unchecked", "partial", "not_a_swap", "no_swaps"]
    cases["headline"] = [[s, n] for s in statuses for n in (0, 1, 2, 5)]
    cases["summary"] = [[s, n, t] for s in statuses for n in (0, 1, 3) for t in (0, 1, 4, 25)]
    cases["estimate"] = [[0.103, 150], [0, 150], [-1, 150], [0.5, None], [0.5, 0], [0.5, -3], [2, 1234.5678]]
    cases["sol"] = [0, 1, 0.103, 0.000000123, 1.23456, 12.5, 0.001, 0.000999999, 0.0009999995, 2.00001, 0.1,
                    123.456789, 0.0000000005, 5]
    cases["usd"] = [0, 0.0004, 0.000001, 0.009999, 0.01, 15.45, 1234.5, 1234567.891, -0.005, -12.3, 0.0000005,
                    99.999, 0.0012345]
    cases["hero"] = [
        [], [{"estimatedLossSol": 0, "estimatedLossUsd": 12.34}],
        [{"estimatedLossSol": 0.1, "estimatedLossUsd": 15}, {"estimatedLossSol": 0.05, "estimatedLossUsd": 7.5}],
        [{"estimatedLossSol": 0.103, "estimatedLossUsd": None}],
        [{"estimatedLossSol": 0, "estimatedLossUsd": None}],
        [{"estimatedLossSol": 0.0000004, "estimatedLossUsd": 0.00006}],
        [{"estimatedLossSol": 1.5, "estimatedLossUsd": 200}, {"estimatedLossSol": 0, "estimatedLossUsd": 3.25},
         {"estimatedLossSol": 0.25, "estimatedLossUsd": None}],
    ]
    cases["row"] = [
        {"status": "unchecked", "message": "Some recent transactions could not be fetched.", "slot": None,
         "victimSignature": "", "victimIndex": None, "hit": None},
        {"status": "clean", "message": "No same-block sandwich matched this swap.", "slot": 42,
         "victimSignature": FX.SIG_CLEAN, "victimIndex": 1, "hit": None},
        {"status": "unchecked", "message": "ignored", "slot": 7, "victimSignature": "", "victimIndex": None,
         "hit": None},
        {"status": "unchecked", "message": "ignored", "slot": 7, "victimSignature": "short", "victimIndex": None,
         "hit": None},
        {"status": "sandwiched", "message": "hit", "slot": 284991337, "victimSignature": FX.SIG_VICTIM,
         "victimIndex": 495, "hit": None},
    ]
    seed12 = " ".join(["abandon"] * 11 + ["about"])  # fixture words, not a real wallet
    kp, addr = keypair_b58(7)
    secrets = [seed12, seed12 + " " + seed12, " ".join((seed12 + " zoo zoo zoo").split()[:15]),
               " ".join((seed12 + " zoo zoo zoo zoo zoo zoo").split()[:18]),
               " ".join((seed12 + " zoo zoo zoo zoo zoo zoo zoo zoo zoo").split()[:21]),
               json.dumps(list(range(64))), json.dumps(list(range(32))), " ".join(str(i) for i in range(64)),
               ",".join(str(i) for i in range(32)), kp, addr, PC.sig("random-sig"), "", "   ",
               "hello world", "00" * 32, "ff" * 64, "0x" + "11" * 32, "[1,2,3]", "[" + ",".join(["300"] * 64) + "]",
               "abandon abandon abandon", "The quick brown fox jumps over the lazy dog and runs far away now yes ok"]
    cases["secret"] = secrets
    cases["validate"] = [[addr, "address"], ["not-an-address", "address"], ["abc", "address"], ["0OIl", "address"],
                         [PC.sig("v"), "signature"], [addr, "signature"], [kp, "signature"], ["", "address"],
                         [seed12, "address"], ["  " + addr + "  ", "address"]]
    cases["b58"] = [addr, kp, "1", "111", "0OIl", "", "abc", PC.sig("b"), "zzzzzz"]
    cases["poolFilter"] = [[FX.DEMO_TOKEN, "PoolResolved111111111111111111111111111111"], [FX.DEMO_POOL, FX.DEMO_POOL]]
    cases["scans"] = PC.build_scans()
    return cases


if __name__ == "__main__":
    print(json.dumps(build()))
