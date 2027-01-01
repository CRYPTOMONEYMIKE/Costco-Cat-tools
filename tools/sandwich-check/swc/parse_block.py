"""Parse RPC blocks/transactions into swap legs (port of approved sandwich-check web v2 src/lib/parseBlock.ts).

Keeps the v2 fix: versioned (v0) transactions append meta.loadedAddresses.writable then .readonly to accountKeys in
Solana's exact index order.
"""
import math

from .constants import KNOWN_PROGRAMS, QUOTE_MINTS, USDC_MINT, WSOL_MINT
from .jsnum import js_number, js_sign

DUST_UI = 1e-9


def _account_pubkey(key):
    return key if isinstance(key, str) else (key or {}).get("pubkey")


def _account_is_signer(key, index):
    if isinstance(key, str):
        return index == 0
    return bool((key or {}).get("signer"))


def _ui_amount(balance):
    uta = balance.get("uiTokenAmount") or {}
    ui = uta.get("uiAmount")
    if isinstance(ui, (int, float)) and not isinstance(ui, bool):
        return ui
    raw = js_number(uta.get("amount"))
    decimals = uta.get("decimals") or 0
    if not math.isfinite(raw):
        return 0
    return raw / 10 ** decimals


def _token_key(balance, accounts):
    idx = balance.get("accountIndex")
    if isinstance(idx, int) and 0 <= idx < len(accounts):
        return accounts[idx]
    return "idx:%s" % idx


def parse_rpc_transaction(raw, index):
    tx = raw.get("transaction") or {}
    meta = raw.get("meta")
    account_keys_raw = tx.get("accountKeys")
    if account_keys_raw is None:
        account_keys_raw = (tx.get("message") or {}).get("accountKeys")
    if account_keys_raw is None:
        account_keys_raw = []
    loaded = (meta or {}).get("loadedAddresses") or {}
    loaded_writable = loaded.get("writable") or []
    loaded_readonly = loaded.get("readonly") or []
    account_keys = [_account_pubkey(k) for k in account_keys_raw] + list(loaded_writable) + list(loaded_readonly)
    sigs = tx.get("signatures") or []
    signature = sigs[0] if sigs else None
    if not signature or len(account_keys) == 0:
        return None

    signers = [_account_pubkey(k) for i, k in enumerate(account_keys_raw) if _account_is_signer(k, i)]
    signers = [s for s in signers if s]
    fee_payer = signers[0] if signers else account_keys[0]

    pre_balances = (meta or {}).get("preBalances") or []
    post_balances = (meta or {}).get("postBalances") or []
    sol_delta = {}
    for i in range(len(account_keys)):
        pre = pre_balances[i] if i < len(pre_balances) else 0
        post = post_balances[i] if i < len(post_balances) else 0
        sol_delta[account_keys[i]] = post - pre

    pre_tokens = (meta or {}).get("preTokenBalances") or []
    post_tokens = (meta or {}).get("postTokenBalances") or []
    merged = {}
    for side, balances in (("pre", pre_tokens), ("post", post_tokens)):
        for balance in balances:
            account = _token_key(balance, account_keys)
            owner = balance.get("owner") or ""
            mid = "%s:%s" % (account, balance.get("mint"))
            current = merged.get(mid)
            if current is None:
                current = {"account": account, "owner": owner, "mint": balance.get("mint"), "pre": 0, "post": 0,
                           "decimals": (balance.get("uiTokenAmount") or {}).get("decimals")}
                merged[mid] = current
            current[side] = _ui_amount(balance)
            if owner:
                current["owner"] = owner

    token_deltas = []
    for entry in merged.values():
        delta_ui = entry["post"] - entry["pre"]
        if abs(delta_ui) <= DUST_UI:
            continue
        token_deltas.append({"account": entry["account"], "owner": entry["owner"], "mint": entry["mint"],
                             "deltaUi": delta_ui, "decimals": entry["decimals"]})

    return {
        "signature": signature,
        "index": index,
        "success": (meta or {}).get("err") is None,
        "feePayer": fee_payer,
        "signers": signers if signers else [fee_payer],
        "accountKeys": account_keys,
        "feeLamports": (meta or {}).get("fee") if (meta or {}).get("fee") is not None else 0,
        "solDeltaLamports": sol_delta,
        "tokenDeltas": token_deltas,
    }


def parse_rpc_block(slot, block):
    if not block or not isinstance(block.get("transactions"), list):
        return None
    transactions = []
    for i, raw in enumerate(block["transactions"]):
        parsed = parse_rpc_transaction(raw or {}, i)
        if parsed:
            transactions.append(parsed)
    return {"slot": slot, "transactions": transactions,
            "complete": len(transactions) == len(block["transactions"])}


def owner_delta(tx, owner, mint):
    total = 0
    for d in tx["tokenDeltas"]:
        if d["owner"] == owner and d["mint"] == mint:
            total += d["deltaUi"]
    return total


def native_sol_delta(tx, owner):
    return (tx["solDeltaLamports"].get(owner) or 0) / 1e9


def trader_mints(tx, trader):
    totals = {}
    for d in tx["tokenDeltas"]:
        if d["owner"] != trader:
            continue
        totals[d["mint"]] = totals.get(d["mint"], 0) + d["deltaUi"]
    wsol = totals.get(WSOL_MINT, 0)
    sol = native_sol_delta(tx, trader)
    # Fee payers always lose a fee; ignore tiny SOL dust unless it looks like a swap.
    if abs(sol) > 0.00001 or abs(wsol) > DUST_UI:
        totals[WSOL_MINT] = wsol + sol
    return totals


def vault_accounts_for(tx, trader, mints):
    vaults = []
    for d in tx["tokenDeltas"]:
        if d["mint"] not in mints:
            continue
        if d["owner"] == trader:
            continue
        if not d["account"] or d["account"] in KNOWN_PROGRAMS:
            continue
        if d["account"] not in vaults:
            vaults.append(d["account"])
    return vaults


def pool_hint_from(tx, vaults):
    vault_owners = []
    for d in tx["tokenDeltas"]:
        if d["account"] in vaults and d["owner"] and d["owner"] not in vault_owners:
            vault_owners.append(d["owner"])
    for owner in vault_owners:
        if owner in tx["accountKeys"] and owner not in KNOWN_PROGRAMS:
            return owner
    if vaults:
        return vaults[0]
    for key in tx["accountKeys"]:
        if key not in KNOWN_PROGRAMS:
            return key
    return "unknown-pool"


def is_round_trip_arb(tx, trader, token_mint):
    mint_delta = abs(owner_delta(tx, trader, token_mint))
    vaults = [d for d in tx["tokenDeltas"] if d["mint"] == token_mint and d["owner"] != trader]
    vault_ids = {d["account"] for d in vaults}
    if len(vault_ids) < 2:
        return False
    signs = {js_sign(d["deltaUi"]) for d in vaults}
    return mint_delta < 1e-6 and 1 in signs and -1 in signs


def _stable_desc_abs(pairs):
    return sorted(pairs, key=lambda p: -abs(p[1]))


def extract_swap_legs(tx, preferred_trader=None):
    if not tx["success"]:
        return []
    traders = ([preferred_trader] if preferred_trader else []) + [tx["feePayer"]] + list(tx["signers"])
    unique = []
    for t in traders:
        if t and t not in unique:
            unique.append(t)
    legs = []
    for trader in unique:
        totals = trader_mints(tx, trader)
        changed = [(m, a) for m, a in totals.items() if abs(a) > 1e-8]
        if len(changed) < 2:
            continue
        non_quote = [p for p in changed if p[0] not in QUOTE_MINTS]
        quotes = [p for p in changed if p[0] in QUOTE_MINTS]

        if len(non_quote) >= 1 and len(quotes) >= 1:
            non_quote = _stable_desc_abs(non_quote)
            quotes = _stable_desc_abs(quotes)
            token_mint, quote_mint = non_quote[0][0], quotes[0][0]
            token_amount, quote_amount = abs(non_quote[0][1]), abs(quotes[0][1])
            direction = "buy" if non_quote[0][1] > 0 else "sell"
        elif len(changed) >= 2:
            changed = _stable_desc_abs(changed)
            gained = next((p for p in changed if p[1] > 0), None)
            spent = next((p for p in changed if p[1] < 0), None)
            if not gained or not spent:
                continue
            token_mint, quote_mint = gained[0], spent[0]
            token_amount, quote_amount = abs(gained[1]), abs(spent[1])
            direction = "buy"
        else:
            continue

        mint_set = {token_mint, quote_mint}
        vault_accounts = vault_accounts_for(tx, trader, mint_set)
        usdc = owner_delta(tx, trader, USDC_MINT)
        net_sol = native_sol_delta(tx, trader) + owner_delta(tx, trader, WSOL_MINT)
        quote_only = len(non_quote) == 0 and len(quotes) >= 2 and all(m in QUOTE_MINTS for m, _ in quotes)

        legs.append({
            "signature": tx["signature"],
            "index": tx["index"],
            "trader": trader,
            "signers": tx["signers"],
            "direction": direction,
            "tokenMint": token_mint,
            "quoteMint": quote_mint,
            "tokenAmount": token_amount,
            "quoteAmount": quote_amount,
            "vaultAccounts": vault_accounts,
            "poolHint": pool_hint_from(tx, vault_accounts),
            "netSol": net_sol,
            "netUsdc": usdc,
            "isArbitrage": is_round_trip_arb(tx, trader, token_mint),
            "isQuoteOnlyRoute": quote_only and len(non_quote) == 0,
        })
        if not preferred_trader:
            break
    return legs


def same_pool(a, b):
    vaults_a = set(a["vaultAccounts"])
    if any(v in vaults_a for v in b["vaultAccounts"]):
        return True
    return a["poolHint"] != "unknown-pool" and a["poolHint"] == b["poolHint"]


def linked_attacker(front, back):
    if front["trader"] == back["trader"]:
        return True
    front_ids = {front["trader"], *front["signers"]}
    return any(s in front_ids for s in back["signers"]) or back["trader"] in front_ids
