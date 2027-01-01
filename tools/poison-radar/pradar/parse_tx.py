"""Port of lib/parseTx.ts (Poison Radar web app): jsonParsed transaction -> wallet transfers."""
import math

from .addresses import USDC_MINT, is_dust_amount
from .jsutil import JS_S, js_trim

SYSTEM_PROGRAM = "11111111111111111111111111111111"
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105  # nosec B105 - public program id, not a password
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105  # nosec B105 - public program id, not a password
_UNDEF = object()


def _get(obj, key):
    """JS optional chaining property read: missing -> undefined."""
    if isinstance(obj, dict) and key in obj:
        return obj[key]
    return _UNDEF


def _nullish(v):
    return v is None or v is _UNDEF


def _or(v, default):
    """JS v ?? default"""
    return default if _nullish(v) else v


def js_string(v):
    """String(v) for JSON values."""
    if v is _UNDEF:
        return "undefined"
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, (int, float)):
        return js_number_to_string(v)
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        return ",".join("" if _nullish(x) else js_string(x) for x in v)
    return "[object Object]"


def js_number_to_string(x):
    if isinstance(x, int):
        if abs(x) < 1e21:
            return str(x)
        x = float(x)
    if x != x:
        return "NaN"
    if x in (float("inf"), float("-inf")):
        return "Infinity" if x > 0 else "-Infinity"
    if x == 0:
        return "0"
    r = repr(x)
    neg = r.startswith("-")
    if neg:
        r = r[1:]
    if "e" in r:
        mant, exp = r.split("e")
        exp = int(exp)
    else:
        mant, exp = r, 0
    if "." in mant:
        ip, fp = mant.split(".")
    else:
        ip, fp = mant, ""
    digits = (ip + fp).lstrip("0")
    # n such that value = 0.digits * 10^n
    n = len(ip) - (len(ip + fp) - len(digits)) + exp
    digits = digits.rstrip("0") or "0"
    k = len(digits)
    if k <= n <= 21:
        s = digits + "0" * (n - k)
    elif 0 < n <= 21:
        s = digits[:n] + "." + digits[n:]
    elif -6 < n <= 0:
        s = "0." + "0" * (-n) + digits
    else:
        e = n - 1
        m = digits[0] + ("." + digits[1:] if k > 1 else "")
        s = m + "e" + ("+" if e >= 0 else "-") + str(abs(e))
    return ("-" if neg else "") + s


def js_number(v):
    """Number(v) for JSON values (only strings are passed here)."""
    if isinstance(v, str):
        s = js_trim(v)
        if s == "":
            return 0.0
        if s in ("Infinity", "+Infinity"):
            return float("inf")
        if s == "-Infinity":
            return float("-inf")
        low = s.lower()
        try:
            if low.startswith(("0x", "+0x", "-0x")) or low.startswith(("0o", "0b")):
                sign = -1 if s[0] == "-" else 1
                body = s[1:] if s[0] in "+-" else s
                return float(sign * int(body[2:], {"x": 16, "o": 8, "b": 2}[body[1].lower()]))
            if "_" in s:
                return float("nan")
            return float(s)
        except ValueError:
            return float("nan")
    return float("nan")


def _account_key_list(tx):
    keys = _or(_get(_get(_get(tx, "transaction"), "message"), "accountKeys"), [])
    if not isinstance(keys, list):
        keys = []
    out = []
    for key in keys:
        if isinstance(key, str):
            out.append(key)
        else:
            out.append(_or(_get(key, "pubkey"), ""))
    loaded = _get(_get(tx, "meta"), "loadedAddresses")
    if isinstance(loaded, dict):
        for group in ("writable", "readonly"):
            extra = _get(loaded, group)
            if isinstance(extra, list):
                for key in extra:
                    if isinstance(key, str):
                        out.append(key)
    return out


def _extract_decimals(balance):
    uta = _get(balance, "uiTokenAmount")
    dec = _get(uta, "decimals")
    if isinstance(dec, int) and not isinstance(dec, bool) and dec >= 0:
        return dec
    if isinstance(dec, float) and dec.is_integer() and dec >= 0:
        return int(dec)
    return None


def _token_balance_maps(tx):
    keys = _account_key_list(tx)
    owners = {}
    mint_decimals = {}
    meta = _get(tx, "meta")
    balances = list(_or(_get(meta, "preTokenBalances"), [])) + list(_or(_get(meta, "postTokenBalances"), []))
    for b in balances:
        mint = _get(b, "mint")
        dec = _extract_decimals(b)
        if isinstance(mint, str) and mint and dec is not None and mint not in mint_decimals:
            mint_decimals[mint] = dec
        idx = _get(b, "accountIndex")
        account = keys[idx] if isinstance(idx, int) and not isinstance(idx, bool) and 0 <= idx < len(keys) else (
            keys[int(idx)] if isinstance(idx, float) and idx.is_integer() and 0 <= int(idx) < len(keys) else None)
        if not account:
            continue
        owner = _get(b, "owner")
        entry = owners.get(account)
        if entry is None:
            entry = {"owner": _UNDEF, "mint": _UNDEF, "decimals": None}
            owners[account] = entry
        if isinstance(owner, str) and owner:
            entry["owner"] = owner
        if isinstance(mint, str) and mint:
            entry["mint"] = mint
        if dec is not None:
            entry["decimals"] = dec
    return owners, mint_decimals


def _token_owner_map(tx):
    owners, _ = _token_balance_maps(tx)
    return owners


def _all_instructions(tx):
    outer = list(_or(_get(_get(_get(tx, "transaction"), "message"), "instructions"), []))
    inner = []
    for group in _or(_get(_get(tx, "meta"), "innerInstructions"), []):
        inner.extend(_or(_get(group, "instructions"), []))
    return outer + inner


def _as_number(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    if isinstance(value, str) and js_trim(value):
        return js_number(value)
    return 0


def _asset_for_mint(mint):
    if not mint or mint is _UNDEF:
        return "SPL"
    if mint == USDC_MINT:
        return "USDC"
    return "SPL"


def _push(out, wallet, signature, tx, frm, to, asset, amount, raw_amount, mint=_UNDEF, has_mint=False,
          dust_override=None, dust_unknown=False):
    if not frm or not to:
        return
    counterparty = ""
    direction = "other"
    if frm == wallet and to != wallet:
        counterparty = to
        direction = "out"
    elif to == wallet and frm != wallet:
        counterparty = frm
        direction = "in"
    elif frm == wallet and to == wallet:
        return
    else:
        return
    item = {
        "signature": signature,
        "slot": _get(tx, "slot"),
        "blockTime": _or(_get(tx, "blockTime"), None),
        "counterparty": counterparty,
        "direction": direction,
        "asset": asset,
    }
    if has_mint:
        item["mint"] = mint
    item["amount"] = amount
    item["rawAmount"] = raw_amount
    item["dust"] = bool(dust_override) if dust_override is not None else is_dust_amount(asset, amount)
    if dust_unknown:
        item["dustUnknown"] = True
    out.append({k: v for k, v in item.items() if v is not _UNDEF})


def _pow10(d):
    try:
        return 10 ** d
    except (OverflowError, TypeError):
        return float("inf")


def parse_transaction_transfers(wallet, signature, tx):
    if not tx or _get(tx, "meta") is None or _truthy(_get(_get(tx, "meta"), "err")):
        return []
    owners, mint_decimals = _token_balance_maps(tx)
    transfers = []

    for ix in _all_instructions(tx):
        parsed = _get(ix, "parsed")
        ptype = _get(parsed, "type")
        info = _get(parsed, "info")
        if not _truthy(ptype) or not _truthy(info):
            continue
        program = _or(_get(ix, "program"), "")
        program_id = _get(ix, "programId")

        if (program == "system" or program_id == SYSTEM_PROGRAM) and ptype in ("transfer", "transferWithSeed"):
            lamports = _as_number(_get(info, "lamports"))
            _push(transfers, wallet, signature, tx, js_string(_or(_get(info, "source"), "")),
                  js_string(_or(_get(info, "destination"), "")), "SOL", lamports / 1_000_000_000, js_string(lamports))
            continue

        if program == "spl-token" or program_id in (TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
            if ptype not in ("transfer", "transferChecked"):
                continue
            source_account = js_string(_or(_get(info, "source"), ""))
            dest_account = js_string(_or(_get(info, "destination"), ""))
            so = owners.get(source_account)
            do = owners.get(dest_account)
            source_owner = _or(so["owner"] if so else _UNDEF, js_string(_or(_get(info, "authority"), "")))
            dest_info_owner = _get(info, "destinationOwner")
            dest_owner = _or(do["owner"] if do else _UNDEF,
                             dest_info_owner if isinstance(dest_info_owner, str) and dest_info_owner else dest_account)
            mint = js_string(_or(_get(info, "mint"), "")) or (so["mint"] if so and so["mint"] is not _UNDEF else _UNDEF) \
                or (do["mint"] if do and do["mint"] is not _UNDEF else _UNDEF)
            token_amount = _get(info, "tokenAmount")
            amount = 0
            raw_amount = "0"
            dust_override = None
            dust_unknown = False
            if _truthy(token_amount):
                raw_amount = js_string(_or(_get(token_amount, "amount"), "0"))
                ui = _get(token_amount, "uiAmount")
                if isinstance(ui, (int, float)) and not isinstance(ui, bool):
                    amount = ui
                else:
                    dec = _or(_get(token_amount, "decimals"), 0)
                    amount = js_number(raw_amount) / _pow10(dec)
            else:
                raw_amount = js_string(_or(_get(info, "amount"), "0"))
                decimals = None
                if so and so.get("decimals") is not None:
                    decimals = so["decimals"]
                elif do and do.get("decimals") is not None:
                    decimals = do["decimals"]
                elif isinstance(mint, str) and mint in mint_decimals:
                    decimals = mint_decimals[mint]
                elif mint == USDC_MINT:
                    decimals = 6
                if decimals is not None:
                    amount = js_number(raw_amount) / _pow10(decimals)
                else:
                    # Unknown decimals on plain SPL transfer: do not falsely mark as clean.
                    amount = js_number(raw_amount)
                    dust_override = True
                    dust_unknown = True
            asset = _asset_for_mint(mint)
            _push(transfers, wallet, signature, tx, source_owner, dest_owner, asset, amount, raw_amount, mint,
                  has_mint=True, dust_override=dust_override, dust_unknown=dust_unknown)

    if len(transfers) == 0:
        keys = _account_key_list(tx)
        try:
            index = keys.index(wallet)
        except ValueError:
            index = -1
        meta = _get(tx, "meta")
        pre = _get(meta, "preBalances")
        post = _get(meta, "postBalances")
        if index >= 0 and _truthy(pre) and _truthy(post) and isinstance(pre, list) and index < len(pre) \
                and pre[index] is not None:
            delta = (post[index] - pre[index]) / 1_000_000_000
            if delta != 0:
                counterparty = ""
                best_mag = 0
                programs = (SYSTEM_PROGRAM, TOKEN_PROGRAM, TOKEN_2022_PROGRAM)
                if isinstance(post, list):
                    for i, key in enumerate(keys):
                        if i == index or not key or key == wallet or key in programs:
                            continue
                        if i < len(pre) and i < len(post) and pre[i] is not None and post[i] is not None:
                            other_delta = post[i] - pre[i]
                            if (delta > 0 and other_delta < 0) or (delta < 0 and other_delta > 0):
                                mag = abs(other_delta)
                                if mag > best_mag:
                                    best_mag = mag
                                    counterparty = key
                if not counterparty:
                    for i, key in enumerate(keys):
                        if i != index and key and key != wallet:
                            counterparty = key
                            break
                if counterparty:
                    transfers.append({
                        "signature": signature,
                        "counterparty": counterparty,
                        "direction": "in" if delta > 0 else "out",
                        "asset": "SOL",
                        "amount": abs(delta),
                        "rawAmount": js_string(abs(post[index] - pre[index])),
                        "dust": is_dust_amount("SOL", abs(delta)),
                    })
                    if _get(tx, "slot") is not _UNDEF:
                        transfers[-1]["slot"] = _get(tx, "slot")
                    transfers[-1]["blockTime"] = _or(_get(tx, "blockTime"), None)
                    # keep JS key order: signature, slot, blockTime, counterparty...
                    t = transfers[-1]
                    transfers[-1] = {k: t[k] for k in ("signature", "slot", "blockTime", "counterparty", "direction",
                                                      "asset", "amount", "rawAmount", "dust") if k in t}
    return transfers


def _truthy(v):
    if v is _UNDEF or v is None or v is False:
        return False
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return not (v == 0 or v != v)
    if isinstance(v, str):
        return v != ""
    return True


_ = (math, JS_S)
