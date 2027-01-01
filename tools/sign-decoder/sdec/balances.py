"""Balance-diff math (port of web lib/balances.ts)."""
from .programs import KNOWN_MINTS


def compute_sol_changes(account_keys, pre_balances, post_balances):
    changes = []
    count = max(len(account_keys), len(pre_balances), len(post_balances))
    for i in range(count):
        pre = int(pre_balances[i]) if i < len(pre_balances) and pre_balances[i] is not None else 0
        post = int(post_balances[i]) if i < len(post_balances) and post_balances[i] is not None else 0
        delta = post - pre
        if delta == 0:
            continue
        changes.append({"account": account_keys[i] if i < len(account_keys) else "account-%d" % i,
                        "preLamports": pre, "postLamports": post, "deltaLamports": delta})
    return changes


def _token_key(entry):
    return "%s:%s" % (entry.get("accountIndex"), entry.get("mint"))


def _amount(entry):
    if not entry:
        return 0
    try:
        return int(((entry.get("uiTokenAmount") or {}).get("amount")) or "0")
    except (TypeError, ValueError):
        return 0


def compute_token_changes(account_keys, pre, post):
    pre_map = {_token_key(e): e for e in (pre or []) if isinstance(e, dict)}
    post_map = {_token_key(e): e for e in (post or []) if isinstance(e, dict)}
    keys = list(dict.fromkeys(list(pre_map.keys()) + list(post_map.keys())))
    changes = []
    for key in keys:
        before = pre_map.get(key)
        after = post_map.get(key)
        sample = after or before
        if not sample:
            continue
        pre_amount = _amount(before)
        post_amount = _amount(after)
        delta = post_amount - pre_amount
        if delta == 0:
            continue
        known = KNOWN_MINTS.get(sample.get("mint"))
        idx = sample.get("accountIndex")
        owner = sample.get("owner") or (after or {}).get("owner") or (before or {}).get("owner") or ""
        change = {"account": account_keys[idx] if isinstance(idx, int) and idx < len(account_keys) else "account-%s" % idx,
                  "mint": sample.get("mint"), "owner": owner,
                  "decimals": (sample.get("uiTokenAmount") or {}).get("decimals", 0),
                  "preAmount": pre_amount, "postAmount": post_amount, "deltaAmount": delta}
        if known:
            change["symbol"] = known["symbol"]
        changes.append(change)
    # JS localeCompare on base58 strings: compare by UTF-16 code units (same as code points for base58).
    changes.sort(key=lambda c: c["account"])
    return changes
