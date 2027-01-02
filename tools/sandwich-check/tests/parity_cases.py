"""Build parity cases (and mocked RPC routes) shared by the Python port and the approved v2 TypeScript."""
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from swc.base58 import encode_base58  # noqa: E402
from swc.constants import WSOL_MINT  # noqa: E402


def key(seed):
    return encode_base58(hashlib.sha256(("k" + str(seed)).encode()).digest())


def sig(seed):
    return encode_base58(hashlib.sha512(("s" + str(seed)).encode()).digest())


def raw_swap(signature, trader, direction, token_amount, quote_sol, token=None, vault_token=None, vault_quote=None,
             pool=None, v0=False, failed=False, quote_mint=WSOL_MINT):
    """A json-encoded RPC transaction for a simple swap by `trader` against pool vaults."""
    token = token or key("tok")
    vault_token = vault_token or key("vt")
    vault_quote = vault_quote or key("vq")
    pool = pool or key("pool")
    ata_t, ata_q = key(trader + "ataT"), key(trader + "ataQ")
    keys = [trader, ata_t, ata_q, vault_token, vault_quote, pool]
    ts = 1 if direction == "buy" else -1
    qs = -1 if direction == "buy" else 1
    tok_raw = int(round(token_amount * 1e6))
    q_raw = int(round(quote_sol * 1e9))

    def tb(idx, mint, owner, raw, ui, dec):
        return {"accountIndex": idx, "mint": mint, "owner": owner,
                "uiTokenAmount": {"amount": str(raw), "decimals": dec, "uiAmount": ui}}
    pre_tok = [tb(1, token, trader, 10**12, 1e6, 6), tb(3, token, pool, 10**12, 1e6, 6),
               tb(4, quote_mint, pool, 10**12, 1000, 9)]
    post_tok = [tb(1, token, trader, 10**12 + ts * tok_raw, 1e6 + ts * token_amount, 6),
                tb(3, token, pool, 10**12 - ts * tok_raw, 1e6 - ts * token_amount, 6),
                tb(4, quote_mint, pool, 10**12 - qs * q_raw, 1000 - qs * quote_sol, 9)]
    pre_bal = [5_000_000_000, 2_000_000, 2_000_000, 2_000_000, 10**12, 1_000_000]
    post_bal = list(pre_bal)
    post_bal[0] = pre_bal[0] + qs * q_raw - 5000
    meta = {"err": {"InstructionError": [0, "x"]} if failed else None, "fee": 5000, "preBalances": pre_bal,
            "postBalances": post_bal, "preTokenBalances": pre_tok, "postTokenBalances": post_tok}
    if v0:
        meta["loadedAddresses"] = {"writable": [vault_token, vault_quote], "readonly": [pool]}
        tx = {"signatures": [signature], "message": {"accountKeys": [trader, ata_t, ata_q]}}
    else:
        tx = {"signatures": [signature], "message": {"accountKeys": [{"pubkey": k, "signer": i == 0, "writable": True}
                                                                      for i, k in enumerate(keys)]}}
    return {"meta": meta, "transaction": tx}


def raw_transfer(signature, trader):
    other = key("other")
    return {"meta": {"err": None, "fee": 5000, "preBalances": [10**9, 0], "postBalances": [10**9 - 10**8 - 5000, 10**8],
                     "preTokenBalances": [], "postTokenBalances": []},
            "transaction": {"signatures": [signature], "message": {"accountKeys": [trader, other]}}}


def rpc_ok(result):
    return {"status": 200, "body": {"jsonrpc": "2.0", "id": 1, "result": result}}


def gecko_sol(price="150.25"):
    return {"status": 200, "body": {"data": {"attributes": {"price_usd": price}}}}


def block_of(raws):
    return {"blockhash": "x", "transactions": raws}


def build_scans():
    scans = []
    tok, vt, vq, pool = key("tok"), key("vt"), key("vq"), key("pool")
    victim, attacker, other = key("victim"), key("attacker"), key("other2")
    gecko = {"https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + WSOL_MINT: [gecko_sol()]}

    def sandwich_block(seed, v0=False):
        f, v, b = sig("f%s" % seed), sig("v%s" % seed), sig("b%s" % seed)
        raws = [raw_transfer(sig("t%s_%d" % (seed, i)), other) for i in range(3)]
        raws.append(raw_swap(f, attacker, "buy", 1000, 1.0, tok, vt, vq, pool, v0=v0))
        raws.append(raw_transfer(sig("t%s_x" % seed), other))
        raws.append(raw_swap(v, victim, "buy", 400, 0.45, tok, vt, vq, pool, v0=v0))
        raws.append(raw_swap(b, attacker, "sell", 1000, 1.103, tok, vt, vq, pool, v0=v0))
        return raws, f, v, b

    def clean_block(seed):
        v = sig("cv%s" % seed)
        raws = [raw_swap(v, victim, "buy", 250, 0.2, tok, vt, vq, pool),
                raw_swap(sig("co%s" % seed), other, "sell", 80, 0.07, tok, vt, vq, pool)]
        return raws, v

    for v0 in (True, False):
        raws, f, v, b = sandwich_block("tx%d" % v0, v0=v0)
        routes = dict(gecko)
        routes["getTransaction"] = [rpc_ok({"slot": 100, "meta": raws[4]["meta"], "transaction": raws[4]["transaction"]})]
        routes["getBlock"] = [rpc_ok(block_of(raws))]
        scans.append({"mode": "transaction", "value": v, "routes": routes})
    raws, v = clean_block("txc")
    routes = dict(gecko)
    routes["getTransaction"] = [rpc_ok({"slot": 101, "meta": raws[0]["meta"], "transaction": raws[0]["transaction"]})]
    routes["getBlock"] = [rpc_ok(block_of(raws))]
    scans.append({"mode": "transaction", "value": v, "routes": routes})
    routes = dict(gecko)
    routes["getTransaction"] = [rpc_ok(None)]
    scans.append({"mode": "transaction", "value": sig("missing"), "routes": routes})
    routes = dict(gecko)
    routes["getTransaction"] = [{"status": 503, "body": {}}]
    scans.append({"mode": "transaction", "value": sig("down"), "routes": routes})
    raws, f, v, b = sandwich_block("txnb")
    routes = dict(gecko)
    routes["getTransaction"] = [rpc_ok({"slot": 102, "meta": raws[4]["meta"], "transaction": raws[4]["transaction"]})]
    routes["getBlock"] = [{"status": 429, "body": {}}]
    scans.append({"mode": "transaction", "value": v, "routes": routes})
    raws, f, v, b = sandwich_block("txver", v0=True)
    routes = dict(gecko)
    routes["getTransaction"] = [{"status": 200, "body": {"jsonrpc": "2.0", "id": 1, "error": {
        "code": -32015, "message": "Transaction version (1) is not supported"}}},
        rpc_ok({"slot": 103, "meta": raws[4]["meta"], "transaction": raws[4]["transaction"]})]
    routes["getBlock"] = [rpc_ok(block_of(raws))]
    scans.append({"mode": "transaction", "value": v, "routes": routes})
    t = sig("transfer")
    tr = raw_transfer(t, victim)
    routes = dict(gecko)
    routes["getTransaction"] = [rpc_ok({"slot": 104, "meta": tr["meta"], "transaction": tr["transaction"]})]
    routes["getBlock"] = [rpc_ok(block_of([tr]))]
    scans.append({"mode": "transaction", "value": t, "routes": routes})

    def wallet_routes(blocks_by_slot, sig_slots, tx_by_sig, fail_sigs=()):
        routes = dict(gecko)
        routes["getSignaturesForAddress"] = [rpc_ok([{"signature": s, "slot": sl, "err": None} for s, sl in sig_slots])]
        routes["__tx"] = tx_by_sig
        routes["__blocks"] = blocks_by_slot
        routes["__fail"] = list(fail_sigs)
        return routes

    raws1, f, v1, b = sandwich_block("w1", v0=True)
    raws2, v2 = clean_block("w2")
    tx_by_sig = {v1: {"slot": 200, "meta": raws1[5]["meta"], "transaction": raws1[5]["transaction"]},
                 v2: {"slot": 201, "meta": raws2[0]["meta"], "transaction": raws2[0]["transaction"]}}
    scans.append({"mode": "wallet", "value": victim, "routes": wallet_routes(
        {"200": block_of(raws1), "201": block_of(raws2)}, [(v1, 200), (v2, 201)], tx_by_sig)})
    scans.append({"mode": "wallet", "value": victim, "routes": wallet_routes(
        {"200": block_of(raws1)}, [(v1, 200), (v2, 201)], tx_by_sig)})
    t = sig("wtransfer")
    tr = raw_transfer(t, victim)
    scans.append({"mode": "wallet", "value": victim, "routes": wallet_routes(
        {}, [(t, 300)], {t: {"slot": 300, "meta": tr["meta"], "transaction": tr["transaction"]}})})
    scans.append({"mode": "wallet", "value": victim, "routes": wallet_routes({}, [(t, 300)], {}, [t])})
    scans.append({"mode": "wallet", "value": victim, "routes": wallet_routes(
        {"201": block_of(raws2)}, [(v2, 201), (t, 300)], tx_by_sig, [t])})
    routes = dict(gecko)
    routes["getSignaturesForAddress"] = [{"status": 500, "body": {}}]
    scans.append({"mode": "wallet", "value": victim, "routes": routes})
    scans.append({"mode": "wallet", "value": victim, "routes": wallet_routes({}, [], {})})

    pool_addr = key("pooladdr")
    base = "https://api.geckoterminal.com/api/v2/networks/solana"
    routes = dict(gecko)
    routes[base + "/pools/" + pool_addr] = [{"status": 200, "body": {"data": {"attributes": {
        "name": "TOK / SOL", "address": pool_addr, "base_token_price_usd": "0.0004"}}}}]  # nosec B105 - public price fixture
    routes["getSignaturesForAddress"] = [rpc_ok([{"signature": sig("p1"), "slot": 200}, {"signature": sig("p2"), "slot": 201},
                                                {"signature": sig("p3"), "slot": 201}])]
    routes["__blocks"] = {"200": block_of(raws1), "201": block_of(raws2)}
    scans.append({"mode": "pool", "value": pool_addr, "routes": routes})
    mint = tok
    routes = dict(gecko)
    routes[base + "/pools/" + mint] = [{"status": 404, "body": {}}]
    routes[base + "/tokens/" + mint] = [{"status": 200, "body": {"data": {"attributes": {
        "name": "Tok", "symbol": None, "price_usd": "0.0004"}}}}]
    routes[base + "/tokens/%s/pools?page=1" % mint] = [{"status": 200, "body": {"data": [{"attributes": {
        "name": "TOK / SOL", "address": pool_addr}}]}}]
    routes["getSignaturesForAddress"] = [rpc_ok([{"signature": sig("p1"), "slot": 200}, {"signature": sig("p4"), "slot": 202}])]
    routes["__blocks"] = {"200": block_of(raws1)}
    scans.append({"mode": "pool", "value": mint, "routes": routes})
    routes = dict(gecko)
    routes["getSignaturesForAddress"] = [rpc_ok([])]
    scans.append({"mode": "pool", "value": pool_addr, "routes": routes})
    return scans
