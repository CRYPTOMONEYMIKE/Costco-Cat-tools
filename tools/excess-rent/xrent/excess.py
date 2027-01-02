"""Excess-rent math for Excess Rent Finder.

Solana cut the rent-exempt minimum (SIMD-0437; step 3 live on mainnet since Dec 9 2026). Token accounts created
before the cut still hold the old, larger deposit. Anything above the CURRENT minimum for the account's actual
byte length is excess, and the account owner can withdraw it with the token program's WithdrawExcessLamports
instruction without closing the account or touching the token balance.

excess = max(0, lamports - minimum_rent(byte_length))

Accounts are split into:
- held: still hold tokens. The excess can be withdrawn without closing (Rent Reclaim does not count these).
- empty: zero token balance. The excess can be withdrawn, OR the account can be closed to get ALL of its lamports
  back. Those two amounts overlap, so they are never added together.
- wrapped SOL (native) accounts: their lamports include the wrapped SOL itself, so they are listed separately and
  never counted as excess.
"""
import math

from .constants import LAMPORTS_PER_SOL, SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM

DEFAULT_SPACE = {SPL_TOKEN_PROGRAM: 165, TOKEN_2022_PROGRAM: 170}


def _int(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float) and math.isfinite(v):
        return int(v)
    if isinstance(v, str):
        s = v.strip()
        if s and s.isascii() and s.isdigit():
            return int(s)
    return None


def raw_amount(amount):
    n = _int(amount)
    return n if n is not None and n > 0 else 0


def program_kind(program_id):
    return "token-2022" if program_id == TOKEN_2022_PROGRAM else "spl-token"


def _b64_len(data):
    import base64
    import binascii
    try:
        return len(base64.b64decode(data, validate=True))
    except (binascii.Error, ValueError, TypeError):
        return None


def account_space(entry, program_id):
    """Byte length of the account data: top-level or account-level 'space', else decoded base64 data length,
    else the standard size for the program."""
    acct = entry.get("account") if isinstance(entry.get("account"), dict) else {}
    for v in (entry.get("space"), acct.get("space")):
        n = _int(v)
        if n is not None and n >= 0:
            return n
    data = acct.get("data")
    if isinstance(data, list) and data and isinstance(data[0], str):
        n = _b64_len(data[0])
        if n is not None:
            return n
    return DEFAULT_SPACE.get(program_id, 165)


def parse_accounts(value, program_id):
    """Turn a getTokenAccountsByOwner jsonParsed 'value' list into plain account dicts."""
    out = []
    if not isinstance(value, list):
        return out
    for entry in value:
        if not isinstance(entry, dict):
            continue
        acct = entry.get("account") if isinstance(entry.get("account"), dict) else {}
        data = acct.get("data") if isinstance(acct.get("data"), dict) else {}
        parsed = data.get("parsed") if isinstance(data.get("parsed"), dict) else {}
        info = parsed.get("info") if isinstance(parsed.get("info"), dict) else None
        pubkey = entry.get("pubkey")
        if not isinstance(pubkey, str) or not pubkey or info is None:
            continue
        lamports = _int(acct.get("lamports"))
        ta = info.get("tokenAmount") if isinstance(info.get("tokenAmount"), dict) else {}
        out.append({
            "pubkey": pubkey,
            "programId": program_id,
            "program": program_kind(program_id),
            "mint": info.get("mint") if isinstance(info.get("mint"), str) else "",
            "amount": raw_amount(ta.get("amount")),
            "uiAmount": ta.get("uiAmount"),
            "state": info.get("state") if isinstance(info.get("state"), str) else "initialized",
            "lamports": lamports,
            "space": account_space(entry, program_id),
            "isNative": bool(info.get("isNative")),
            "owner": info.get("owner"),
        })
    return out


def excess_lamports(lamports, minimum):
    if lamports is None or minimum is None:
        return 0
    return max(0, int(lamports) - int(minimum))


def build_excess_report(accounts, min_rent_by_space, sol_usd):
    """accounts: parsed dicts. min_rent_by_space: {byte_length: minimum lamports}. sol_usd: float."""
    held, empty, wrapped, unknown = [], [], [], []
    for a in accounts:
        row = dict(a)
        minimum = min_rent_by_space.get(a["space"])
        if a["lamports"] is None or not isinstance(minimum, int):
            unknown.append(row)
            continue
        row["minRent"] = minimum
        row["excess"] = excess_lamports(a["lamports"], minimum)
        if a["isNative"]:
            wrapped.append(row)
        elif a["amount"] == 0:
            empty.append(row)
        else:
            held.append(row)

    held_excess = [r for r in held if r["excess"] > 0]
    empty_excess = [r for r in empty if r["excess"] > 0]
    held_excess_lamports = sum(r["excess"] for r in held_excess)
    empty_excess_lamports = sum(r["excess"] for r in empty_excess)
    total_excess = held_excess_lamports + empty_excess_lamports
    empty_full_lamports = sum(r["lamports"] for r in empty)
    price = sol_usd if isinstance(sol_usd, (int, float)) and not isinstance(sol_usd, bool) \
        and math.isfinite(sol_usd) and sol_usd > 0 else 0

    def usd(lamports):
        return lamports / LAMPORTS_PER_SOL * price

    top = sorted(held_excess + empty_excess, key=lambda r: (-r["excess"], r["pubkey"]))
    sizes = sorted({r["space"] for r in held + empty})
    return {
        "accountCount": len(accounts),
        "checkedCount": len(held) + len(empty),
        "held": held,
        "empty": empty,
        "wrapped": wrapped,
        "unknown": unknown,
        "heldExcess": held_excess,
        "emptyExcess": empty_excess,
        "heldCount": len(held),
        "emptyCount": len(empty),
        "heldExcessCount": len(held_excess),
        "emptyExcessCount": len(empty_excess),
        "heldExcessLamports": held_excess_lamports,
        "emptyExcessLamports": empty_excess_lamports,
        "totalExcessLamports": total_excess,
        "totalExcessSol": total_excess / LAMPORTS_PER_SOL,
        "totalExcessUsd": usd(total_excess),
        "heldExcessUsd": usd(held_excess_lamports),
        "emptyExcessUsd": usd(empty_excess_lamports),
        "emptyFullLamports": empty_full_lamports,
        "emptyFullUsd": usd(empty_full_lamports),
        "splCount": len([r for r in held + empty if r["program"] == "spl-token"]),
        "token2022Count": len([r for r in held + empty if r["program"] == "token-2022"]),
        "frozenCount": len([r for r in held + empty if r["state"] == "frozen"]),
        "sizes": sizes,
        "top": top,
        "solUsd": price,
    }


def format_sol(lamports, digits=6):
    return "%.*f" % (digits, lamports / LAMPORTS_PER_SOL)
