"""Build parity inputs (deterministic) and compare the Python port with the web TypeScript reference."""
import base64
import json
import os
import random
import subprocess  # nosec B404 - runs the local Node reference generator for parity
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from sdec import analyze as A  # noqa: E402
from sdec import balances as B  # noqa: E402
from sdec import inputs as I  # noqa: E402
from sdec import scenarios as S  # noqa: E402
from sdec.base58 import encode_base58  # noqa: E402
from sdec.decode_tx import DecodeError, decode_transaction_bytes  # noqa: E402
from sdec.encode_tx import (encode_legacy_transaction, encode_v0_transaction, encode_v1_transaction,  # noqa: E402
                            fake_pubkey)
from sdec.secret_guard import inspect_secret_input  # noqa: E402

PROGRAMS = [S.SYSTEM_PROGRAM, S.TOKEN_PROGRAM, "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
            "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL", S.COMPUTE_BUDGET_PROGRAM, S.MEMO_PROGRAM,
            S.JUPITER_V6_PROGRAM, "Stake11111111111111111111111111111111111111",
            "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8", "UnknownProgram11111111111111111111111111111"]


def rand_data(rng, program):
    choice = rng.random()
    if program == S.SYSTEM_PROGRAM:
        ix = rng.choice([0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 20])
        d = ix.to_bytes(4, "little")
        if ix in (2, 5, 11):
            d += rng.choice([0, 1, 5000, 2_500_000_000, 2 ** 64 - 1]).to_bytes(8, "little")
        elif ix in (1, 7):
            d += bytes(rng.randrange(256) for _ in range(32))
        elif ix == 0:
            d += (1000).to_bytes(8, "little") + (165).to_bytes(8, "little") + bytes(rng.randrange(256) for _ in range(32))
        if choice < 0.08:
            d = d[:rng.randrange(0, len(d))]
        return d
    if program in (S.TOKEN_PROGRAM, "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"):
        ix = rng.randrange(0, 24)
        d = bytes([ix])
        if ix in (3, 4, 8):
            d += rng.choice([0, 7, 25_000_000, 2 ** 64 - 1]).to_bytes(8, "little")
        elif ix in (12, 13, 15):
            d += rng.choice([0, 7, 25_000_000, 2 ** 64 - 1]).to_bytes(8, "little") + bytes([rng.choice([0, 5, 6, 9])])
        elif ix == 6:
            d += bytes([rng.randrange(0, 5), rng.choice([0, 1])]) + bytes(rng.randrange(256) for _ in range(32))
            if choice < 0.1:
                d = d[:3]
        if choice < 0.05:
            d = b""
        return d
    if program == S.COMPUTE_BUDGET_PROGRAM:
        ix = rng.choice([0, 1, 2, 3])
        if ix == 2:
            return bytes([2]) + rng.randrange(0, 1_400_000).to_bytes(4, "little")
        if ix == 3:
            return bytes([3]) + rng.choice([0, 5000, 999_999, 1_000_000, 5_000_000]).to_bytes(8, "little")
        return bytes([ix])
    if program == S.MEMO_PROGRAM:
        return rng.choice(["Claim 5,000 $BONK", "hello", "airdrop reward", "gm @here https://x.example", ""]).encode()
    return bytes(rng.randrange(256) for _ in range(rng.randrange(0, 20)))


def rand_ixs(rng, n_accounts=8):
    keys = [fake_pubkey(100 + i) for i in range(n_accounts)]
    ixs = []
    for _ in range(rng.randrange(1, 6)):
        program = rng.choice(PROGRAMS)
        accts = []
        for _ in range(rng.randrange(0, 5)):
            accts.append({"pubkey": rng.choice(keys), "signer": rng.random() < 0.3, "writable": rng.random() < 0.6})
        ixs.append({"programId": program, "accounts": accts, "data": rand_data(rng, program)})
    return keys, ixs


def build_inputs(seed=478):
    rng = random.Random(seed)  # noqa: S311  # nosec B311 - deterministic fixtures
    txs = [s["build"]() for s in S.SCENARIOS]
    encodes = []
    for i in range(120):
        keys, ixs = rand_ixs(rng)
        payer = keys[0]
        bh = fake_pubkey(900 + i)
        kind = ["legacy", "v0", "v1"][i % 3]
        hexixs = [dict(ix, data=ix["data"].hex()) for ix in ixs]
        if kind == "legacy":
            txs.append(encode_legacy_transaction(payer, bh, ixs))
            encodes.append({"kind": "legacy", "feePayer": payer, "blockhash": bh, "instructions": hexixs})
        elif kind == "v0":
            table = fake_pubkey(500 + i)
            loaded_w = [fake_pubkey(700 + i)]
            loaded_r = [fake_pubkey(800 + i)] if i % 2 else []
            ixs2 = ixs + [{"programId": S.SYSTEM_PROGRAM, "accounts": [
                {"pubkey": payer, "signer": True, "writable": True}, {"pubkey": loaded_w[0], "writable": True}] +
                ([{"pubkey": loaded_r[0]}] if loaded_r else []), "data": (2).to_bytes(4, "little") + (42).to_bytes(8, "little")}]
            lookups = [{"accountKey": table, "writableIndexes": [3], "readonlyIndexes": [7] if loaded_r else []}]
            txs.append(encode_v0_transaction(payer, bh, ixs2, lookups, loaded_w, loaded_r))
            encodes.append({"kind": "v0", "feePayer": payer, "blockhash": bh,
                            "instructions": [dict(ix, data=ix["data"].hex()) for ix in ixs2], "lookups": lookups,
                            "loadedWritable": loaded_w, "loadedReadonly": loaded_r})
        else:
            cfg = {}
            if i % 2:
                cfg["priorityFeeLamports"] = rng.choice([5000, 10_000_000, 20_000_000])
            if i % 4 != 1:
                cfg["computeUnitLimit"] = 20000
            if i % 5 == 0:
                cfg["heapSize"] = 65536
            cfg_js = dict(cfg)
            txs.append(encode_v1_transaction(payer, bh, ixs, cfg))
            encodes.append({"kind": "v1", "feePayer": payer, "blockhash": bh, "instructions": hexixs, "config": cfg_js})
    decode = [t.hex() for t in txs]
    # malformed / truncated / mutated bytes
    for t in txs[:60]:
        for cut in (1, 3, 5, len(t) // 2, len(t) - 1):
            if cut > 0:
                decode.append(t[:cut].hex())
        decode.append((t + b"\x00").hex())
        m = bytearray(t)
        m[rng.randrange(len(m))] ^= rng.randrange(1, 256)
        decode.append(bytes(m).hex())
    decode += ["", "00", "0102", "81", "8100"]

    classify = []
    for t in txs:
        classify.append(base64.b64encode(t).decode())
        classify.append(encode_base58(t))
        classify.append("  " + base64.b64encode(t).decode() + "\n")
    classify += ["", "not a tx", "abc", "1" * 40,
                 "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"]
    sig = encode_base58(bytes([9] + [0] * 62 + [7]))
    classify.append(sig)

    secret = ["", "hello", sig,
              "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about",
              "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon "
              "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon art",
              json.dumps(list(range(64))), json.dumps([1] * 32), json.dumps([1] * 10), "[1,2,300]",
              "[" + ",".join(["7"] * 64) + "]"]
    secret += [base64.b64encode(t).decode() for t in txs[:10]]
    secret += [encode_base58(t) for t in txs[:10]]

    rpc = []
    for i in range(40):
        keys, ixs = rand_ixs(rng, 6)
        msg_ixs = []
        for ix in ixs:
            msg_ixs.append({"programId": ix["programId"], "accounts": [a["pubkey"] for a in ix["accounts"]],
                            "data": encode_base58(ix["data"])})
        inner = []
        if i % 2:
            inner = [{"index": 0, "instructions": [
                {"programId": S.TOKEN_PROGRAM, "accounts": [keys[1], keys[2]],
                 "data": encode_base58(bytes([4]) + (2 ** 64 - 1).to_bytes(8, "little"))},
                {"programIdIndex": 1, "accounts": [0, 2], "data": encode_base58(bytes([6, 2, 1]) + bytes(32))}]}]
        version = ["legacy", 0, 1][i % 3]
        rpc.append({"signature": "sig%d" % i, "result": {
            "slot": 100 + i, "version": version,
            "transaction": {"signatures": ["sig%d" % i], "message": {
                "accountKeys": [{"pubkey": k, "signer": j == 0, "writable": j < 2} for j, k in enumerate(keys[:3])]
                + keys[3:],
                "recentBlockhash": fake_pubkey(77), "instructions": msg_ixs,
                "addressTableLookups": [{"accountKey": fake_pubkey(55), "writableIndexes": [1], "readonlyIndexes": []}]
                if version == 0 else [],
                "transactionConfig": {"priorityFee": 12_000_000 if i % 6 == 2 else 100, "computeUnitLimit": 30000}
                if version == 1 else None}},
            "meta": {"err": None if i % 3 else {"InstructionError": [0, "Custom"]}, "fee": 5000,
                     "preBalances": [10_000_000_000 - j for j in range(len(keys) + 1)],
                     "postBalances": [9_000_000_000 + j * 3 for j in range(len(keys) + 1)],
                     "preTokenBalances": [{"accountIndex": 1, "mint": S.USDC_MINT, "owner": keys[0],
                                           "uiTokenAmount": {"amount": "5000000", "decimals": 6}}],
                     "postTokenBalances": [{"accountIndex": 1, "mint": S.USDC_MINT, "owner": keys[0],
                                            "uiTokenAmount": {"amount": "1000000", "decimals": 6}},
                                           {"accountIndex": 2, "mint": S.USDC_MINT, "owner": keys[2],
                                            "uiTokenAmount": {"amount": "4000000", "decimals": 6}}],
                     "innerInstructions": inner,
                     "loadedAddresses": {"writable": [fake_pubkey(66)], "readonly": []} if version == 0 else
                     {"writable": [], "readonly": []}}}})

    balances = []
    for _ in range(20):
        n = rng.randrange(1, 6)
        balances.append({"keys": [fake_pubkey(300 + j) for j in range(n)],
                         "pre": [rng.randrange(0, 10 ** 10) for _ in range(n)],
                         "post": [rng.randrange(0, 10 ** 10) for _ in range(n)],
                         "preTok": [{"accountIndex": rng.randrange(n), "mint": rng.choice([S.USDC_MINT, fake_pubkey(5)]),
                                     "owner": "o", "uiTokenAmount": {"amount": str(rng.randrange(0, 10 ** 7)),
                                                                     "decimals": 6}}],
                         "postTok": [{"accountIndex": rng.randrange(n), "mint": rng.choice([S.USDC_MINT, fake_pubkey(5)]),
                                      "uiTokenAmount": {"amount": str(rng.randrange(0, 10 ** 7)), "decimals": 6}}]})
    return {"decode": decode, "classify": classify, "secret": secret, "analyze": [t.hex() for t in txs], "rpc": rpc,
            "balances": balances, "encode": encodes, "fake": list(range(0, 1000, 7)), "_txs": [t.hex() for t in txs]}


def _norm(x):
    return json.loads(json.dumps(x, default=str))


def py_decode(hexstr):
    data = bytes.fromhex(hexstr)
    try:
        d = decode_transaction_bytes(data)
    except (DecodeError, IndexError, ValueError) as e:
        return {"ok": False, "error": str(e)}
    return _norm({"ok": True, "version": d["version"], "header": d["header"], "staticAccountKeys": d["staticAccountKeys"],
                  "accounts": d["accounts"], "recentBlockhash": d["recentBlockhash"],
                  "instructions": [{"programIdIndex": ix["programIdIndex"], "accountIndexes": ix["accountIndexes"],
                                    "data": ix["data"].hex()} for ix in d["instructions"]],
                  "addressTableLookups": d["addressTableLookups"], "v1Config": d["v1Config"], "feePayer": d["feePayer"],
                  "signatures": [s.hex() for s in d["signatures"]]})


def summarize(a):
    return _norm({"verdict": a["verdict"], "verdictTitle": a["verdictTitle"], "kidSummary": a["kidSummary"],
                  "technicalSummary": a["technicalSummary"], "flags": a["flags"], "versionLabel": a["versionLabel"],
                  "feePayer": a["feePayer"],
                  "instructions": [{"index": ix["index"], "inner": ix["inner"],
                                    "parentIndex": ix["parentIndex"] if ix.get("parentIndex") is not None else None,
                                    "programId": ix["programId"], "programName": ix["programName"],
                                    "accounts": ix["accounts"], "kind": ix["kind"], "title": ix["title"],
                                    "explanation": ix["explanation"], "risk": ix["risk"], "fields": ix["fields"],
                                    "dataBase58": ix["dataBase58"]} for ix in a["instructions"]],
                  "solChanges": a.get("solChanges"), "tokenChanges": a.get("tokenChanges")})


def py_classify(s):
    c = I.classify_user_input(s)
    t = c["type"]
    if t in ("scenario", "demo-list"):
        t = "error"  # Telegram-only additions; the web app has no demo words
    return {"type": t, "encoding": c.get("encoding"), "signature": c.get("signature"),
            "bytes": c["bytes"].hex() if c.get("bytes") is not None else None}


def _big(x):
    """Reference bigints arrive as decimal strings; compare them as ints."""
    if isinstance(x, dict):
        return {k: (int(v) if k in BIG_KEYS and isinstance(v, str) and v.lstrip("-").isdigit() else _big(v))
                for k, v in x.items()}
    if isinstance(x, list):
        return [_big(v) for v in x]
    return x


BIG_KEYS = {"priorityFeeLamports", "preLamports", "postLamports", "deltaLamports", "preAmount", "postAmount",
            "deltaAmount", "feeLamports"}


def compare(inputs, ref):
    mismatches = []
    checks = 0
    hardening_raised = []

    def chk(group, i, a, b):
        nonlocal checks
        checks += 1
        if a != b:
            mismatches.append((group, i, a, b))

    for i, h in enumerate(inputs["decode"]):
        chk("decode", i, py_decode(h), _big(ref["decode"][i]))
    for i, s in enumerate(inputs["classify"]):
        chk("classify", i, py_classify(s), ref["classify"][i])
    for i, s in enumerate(inputs["secret"]):
        chk("secret", i, inspect_secret_input(s), ref["secret"][i])
    for i, h in enumerate(inputs["analyze"]):
        try:
            got = summarize(A.analyze_raw_bytes(bytes.fromhex(h)))
        except Exception as e:
            got = {"error": str(e)}
        exp = _big(ref["analyze"][i])
        if got.get("flags") is not None and exp.get("flags") is not None:
            # hardening flags only ever add; compare the web flags as a subset in order
            got = dict(got)
            web_ids = [f["id"] for f in exp["flags"]]
            extra = [f for f in got["flags"] if f["id"] not in web_ids]
            if extra:
                got["flags"] = [f for f in got["flags"] if f["id"] in web_ids]
                rank = {"standard": 0, "caution": 1, "stop": 2}
                if got["verdict"] != exp["verdict"] and rank[got["verdict"]] > rank[exp["verdict"]]:
                    # Documented hardening only raises the verdict; compare against the raised expectation.
                    hardening_raised.append(i)
                    exp = dict(exp, verdict=got["verdict"], verdictTitle=got["verdictTitle"],
                               kidSummary=got["kidSummary"], technicalSummary=got["technicalSummary"])
                elif got["verdict"] != exp["verdict"]:
                    got["_hardening_lowered_verdict"] = True
        chk("analyze", i, got, exp)
    for i, r in enumerate(inputs["rpc"]):
        try:
            got = summarize(A.analyze_rpc_transaction(r["signature"], r["result"]))
        except Exception as e:
            got = {"error": str(e)}
        exp = _big(ref["rpc"][i])
        if got.get("flags") is not None and exp.get("flags") is not None:
            got = dict(got)
            web_ids = [f["id"] for f in exp["flags"]]
            got["flags"] = [f for f in got["flags"] if f["id"] in web_ids]
        chk("rpc", i, got, exp)
    for i, b in enumerate(inputs["balances"]):
        got = _norm({"sol": B.compute_sol_changes(b["keys"], b["pre"], b["post"]),
                     "tok": B.compute_token_changes(b["keys"], b["preTok"], b["postTok"])})
        for c in got["tok"]:
            c.setdefault("symbol", None)
            if c["symbol"] is None:
                c.pop("symbol")
        chk("balances", i, got, _big(ref["balances"][i]))
    for i, s in enumerate(S.SCENARIOS):
        loaded = S.load_scenario(s["id"])
        chk("scenario", i, {"id": s["id"], "base64": loaded["base64"], "analysis": summarize(loaded["analysis"])},
            _big(ref["scenarios"][i]))
    for i, e in enumerate(inputs["encode"]):
        ixs = [dict(ix, data=bytes.fromhex(ix["data"])) for ix in e["instructions"]]
        if e["kind"] == "legacy":
            b = encode_legacy_transaction(e["feePayer"], e["blockhash"], ixs)
        elif e["kind"] == "v0":
            b = encode_v0_transaction(e["feePayer"], e["blockhash"], ixs, e["lookups"], e["loadedWritable"],
                                      e["loadedReadonly"])
        else:
            b = encode_v1_transaction(e["feePayer"], e["blockhash"], ixs, e["config"])
        chk("encode", i, b.hex(), ref["encode"][i])
    for i, n in enumerate(inputs["fake"]):
        chk("fake", i, fake_pubkey(n), ref["fake"][i])
    compare.hardening_raised = list(hardening_raised)
    return checks, mismatches


def run_parity(tmpdir):
    inputs = build_inputs()
    inp = os.path.join(tmpdir, "sd_parity_in.json")
    outp = os.path.join(tmpdir, "sd_parity_out.json")
    with open(inp, "w") as f:
        json.dump({k: v for k, v in inputs.items() if k != "_txs"}, f)
    subprocess.run(["node", "--import", os.path.join(ROOT, "reference", "hooks", "register.mjs"),  # nosec - fixed local command (node + local reference generator) # noqa: S603,S607
                    os.path.join(HERE, "parity_ref.mjs"), inp, outp], check=True, cwd=os.path.join(ROOT, "reference"),
                   capture_output=True, timeout=300)
    with open(outp) as f:
        ref = json.load(f)
    return compare(inputs, ref)


if __name__ == "__main__":
    import tempfile
    with tempfile.TemporaryDirectory(prefix="sd_parity_") as td:
        checks, mm = run_parity(td)
    print("parity checks", checks, "mismatches", len(mm))
    for m in mm[:15]:
        print(json.dumps(m, default=str)[:1500])
