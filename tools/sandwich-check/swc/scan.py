"""Wallet / transaction / pool scans (port of approved sandwich-check web v2 src/lib/scan.ts).

Keeps the v2 fixes: pool/token scans price losses with SOL/USD (never the token price), the token-mint filter is not
gated on the token symbol, wallet histories with no swaps get the distinct no_swaps status, and partial coverage with
hits keeps the sandwiched headline.
"""
from concurrent.futures import ThreadPoolExecutor

from . import rpc as R
from .constants import MAX_SWAP_BLOCKS, SIGNATURE_FETCH_LIMIT, UNCHECKED_MESSAGE
from .detector import (check_victim_against_block, coverage_headline, coverage_summary, find_sandwiches_in_block,
                       overall_wallet_status)
from .parse_block import extract_swap_legs, parse_rpc_block, parse_rpc_transaction
from .secret_guard import inspect_secret_input, STOP_TEXT, validate_public_input


class InputError(Exception):
    pass


def _guard(value, kind):
    if inspect_secret_input(value):
        raise InputError(STOP_TEXT)
    v = validate_public_input(value, kind)
    if not v["ok"]:
        raise InputError(v["message"])
    return v["value"]


def _report(mode, status, title, summary, checks, hits, context, scanned, source="live"):
    return {"mode": mode, "status": status, "title": title, "summary": summary, "checks": checks, "hits": hits,
            "context": context, "scannedBlocks": scanned, "source": source}


def unchecked_report(mode, message):
    return _report(mode, "unchecked", "Couldn't check", message, [], [], None, 0)


def _tx_to_parsed(raw):
    tx = dict(raw.get("transaction") or {})
    parsed = parse_rpc_transaction({"meta": raw.get("meta"), "transaction": tx},
                                   raw.get("transactionIndex") if raw.get("transactionIndex") is not None else 0)
    return raw.get("slot"), parsed


def load_block_check(slot, signature, sol_usd, transport=None):
    try:
        block = R.get_block(slot, transport)
        parsed = parse_rpc_block(slot, block)
        return check_victim_against_block(parsed, slot, signature, not parsed, sol_usd)
    except R.RpcError:
        return check_victim_against_block(None, slot, signature, True, sol_usd)


def _map_pool(items, worker, concurrency=2):
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=max(1, min(concurrency, len(items)))) as ex:
        return list(ex.map(worker, items))


def scan_wallet(address, transport=None, gecko=None):
    address = _guard(address, "address")
    try:
        signatures = R.get_signatures_for_address(address, SIGNATURE_FETCH_LIMIT, transport)
        if not isinstance(signatures, list):
            raise R.RpcError("rpc", "unreadable signatures")
    except R.RpcError:
        return unchecked_report("wallet", UNCHECKED_MESSAGE)

    candidates = [s for s in signatures if isinstance(s, dict) and s.get("err") is None][:40]
    failures = [0]

    def inspect(item):
        try:
            tx = R.get_transaction(item.get("signature"), transport)
            if not tx:
                failures[0] += 1
                return None
            _, parsed = _tx_to_parsed(tx)
            if not parsed:
                return None
            legs = extract_swap_legs(parsed, address)
            if not legs:
                return None
            return {"signature": item.get("signature"), "slot": item.get("slot")}
        except R.RpcError:
            failures[0] += 1
            return None

    inspected = _map_pool(candidates, inspect, 2)
    signature_fetch_failures = failures[0]

    unique = []
    seen_slots = set()
    for swap in inspected:
        if not swap:
            continue
        if swap["slot"] not in seen_slots and len(seen_slots) >= MAX_SWAP_BLOCKS:
            continue
        seen_slots.add(swap["slot"])
        unique.append(swap)
        if len(unique) >= MAX_SWAP_BLOCKS:
            break

    sol_usd = R.fetch_sol_usd(gecko)
    checks = []
    block_cache = {}
    for swap in unique:
        if swap["slot"] not in block_cache:
            try:
                block = R.get_block(swap["slot"], transport)
                block_cache[swap["slot"]] = parse_rpc_block(swap["slot"], block)
            except R.RpcError:
                block_cache[swap["slot"]] = None
        checks.append(check_victim_against_block(block_cache.get(swap["slot"]), swap["slot"], swap["signature"],
                                                 not block_cache.get(swap["slot"]), sol_usd))

    ctx = {"name": None, "symbol": None, "priceUsd": sol_usd, "poolAddress": None, "poolName": None}
    if not unique:
        failed_hard = signature_fetch_failures > 0
        status = "unchecked" if failed_hard else "no_swaps"
        return _report("wallet", status, coverage_headline(status, 0),
                       UNCHECKED_MESSAGE if failed_hard else coverage_summary("no_swaps", 0, 0), [], [], ctx, 0)

    if signature_fetch_failures > 0:
        checks.append({"status": "unchecked",
                       "message": "Some recent transactions could not be fetched. " + UNCHECKED_MESSAGE,
                       "slot": None, "victimSignature": "", "victimIndex": None, "hit": None})

    status = overall_wallet_status(checks)
    hits = [c["hit"] for c in checks if c["hit"]]
    return _report("wallet", status, coverage_headline(status, len(hits)),
                   coverage_summary(status, len(hits), len(checks)), checks, hits, ctx, len(seen_slots))


def scan_transaction(signature, transport=None, gecko=None):
    signature = _guard(signature, "signature")
    try:
        tx = R.get_transaction(signature, transport)
    except R.RpcError:
        return unchecked_report("transaction", UNCHECKED_MESSAGE)
    if not tx:
        return unchecked_report("transaction", UNCHECKED_MESSAGE)
    sol_usd = R.fetch_sol_usd(gecko)
    check = load_block_check(tx.get("slot"), signature, sol_usd, transport)
    return _report("transaction", check["status"], coverage_headline(check["status"], 1 if check["hit"] else 0),
                   check["message"], [check], [check["hit"]] if check["hit"] else [],
                   {"name": None, "symbol": None, "priceUsd": sol_usd, "poolAddress": None, "poolName": None},
                   0 if check["status"] == "unchecked" else 1)


def load_pool_scan_inputs(address, gecko=None):
    with ThreadPoolExecutor(max_workers=2) as ex:
        f_res = ex.submit(R.resolve_pool_or_token, address, gecko)
        f_sol = ex.submit(R.fetch_sol_usd, gecko)
        return {"resolved": f_res.result(), "solUsd": f_sol.result()}


def pool_scan_token_filter(pasted, scan_address):
    return pasted if scan_address != pasted else None


def scan_pool(address, transport=None, gecko=None):
    address = _guard(address, "address")
    inputs = load_pool_scan_inputs(address, gecko)
    resolved, sol_usd = inputs["resolved"], inputs["solUsd"]
    try:
        signatures = R.get_signatures_for_address(resolved["scanAddress"], 40, transport)
        if not isinstance(signatures, list):
            raise R.RpcError("rpc", "unreadable signatures")
    except R.RpcError:
        rep = unchecked_report("pool", UNCHECKED_MESSAGE)
        rep["context"] = resolved["context"]
        return rep

    slots = []
    for item in signatures:
        if not isinstance(item, dict):
            continue
        if item.get("slot") not in slots:
            slots.append(item.get("slot"))
        if len(slots) >= 12:
            break

    hits, checks = [], []
    failed = 0
    for slot in slots:
        try:
            block = R.get_block(slot, transport)
            parsed = parse_rpc_block(slot, block)
            if not parsed or not parsed["complete"]:
                failed += 1
                checks.append({"status": "unchecked", "message": UNCHECKED_MESSAGE, "slot": slot,
                               "victimSignature": "", "victimIndex": None, "hit": None})
                continue
            token_mint = pool_scan_token_filter(address, resolved["scanAddress"])
            block_hits = find_sandwiches_in_block(parsed, token_mint, sol_usd)
            hits.extend(block_hits)
            checks.append({
                "status": "sandwiched" if block_hits else "clean",
                "message": ("Found %d sandwich pattern(s) in slot %s." % (len(block_hits), slot)) if block_hits
                else ("No sandwich pattern matched in slot %s." % slot),
                "slot": slot,
                "victimSignature": block_hits[0]["victimSignature"] if block_hits else "",
                "victimIndex": block_hits[0]["victimIndex"] if block_hits else None,
                "hit": block_hits[0] if block_hits else None,
            })
        except R.RpcError:
            failed += 1
            checks.append({"status": "unchecked", "message": UNCHECKED_MESSAGE, "slot": slot,
                           "victimSignature": "", "victimIndex": None, "hit": None})

    if not slots:
        return _report("pool", "unchecked", "Couldn't check this pool", UNCHECKED_MESSAGE, checks, hits,
                       resolved["context"], 0)

    if hits:
        status = "partial" if failed > 0 else "sandwiched"
    elif failed > 0:
        status = "unchecked" if failed == len(slots) else "partial"
    else:
        status = "clean"
    if hits:
        summary = coverage_summary(status, len(hits), len(slots))
    elif failed > 0:
        summary = "Some blocks could not be checked, so this is not a clean bill of health."
    else:
        summary = "No same-block sandwich pattern matched in the recent blocks that were checked."
    return _report("pool", status, coverage_headline(status, len(hits)), summary, checks, hits, resolved["context"],
                   len(slots) - failed)
