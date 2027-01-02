"""Solana token account / mint parsing and findings (port of wallet-radar web lib/solanaParse.ts).

Telegram hardening (documented in README):
- third-party token metadata (symbol / name) is cleaned before it is shown (no @mentions, links, control or
  bidi characters, length capped)
- a permanent delegate / mint close authority that IS the wallet itself is reported as info, not danger/caution
- a foreign close authority on an account is still danger; the wallet's own close authority is normal
"""
import re
import unicodedata

SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105  # nosec B105 - public program id, not a secret
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105  # nosec B105 - public program id, not a secret
WRAPPED_SOL = "So11111111111111111111111111111111111111112"


def clean_label(value, limit=24):
    """Make third-party text safe to show in Telegram: printable, no @, no links, short."""
    if not isinstance(value, str):
        return None
    out = []
    for ch in unicodedata.normalize("NFKC", value):
        cat = unicodedata.category(ch)
        if cat[0] == "C" or cat in ("Zl", "Zp"):
            continue
        out.append(ch)
    s = "".join(out)
    s = s.replace("@", "").replace("/", "").replace(":", "")
    s = re.sub(r"(?i)https?", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return None
    return s[:limit]


def _as_record(value):
    return value if isinstance(value, dict) else None


def _as_string(value):
    return value if isinstance(value, str) and len(value) > 0 else None


def _js_string(value):
    """String(value) for the scalar types JSON can hold."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def parse_token_accounts(rpc_result, owner):
    root = _as_record(rpc_result)
    value = root.get("value") if root and isinstance(root.get("value"), list) else []
    accounts = []
    for entry in value:
        item = _as_record(entry)
        pubkey = _as_string(item.get("pubkey")) if item else None
        account = _as_record(item.get("account")) if item else None
        data = _as_record(account.get("data")) if account else None
        parsed = _as_record(data.get("parsed")) if data else None
        info = _as_record(parsed.get("info")) if parsed else None
        if not pubkey or not info:
            continue
        token_amount = _as_record(info.get("tokenAmount")) or {}
        delegated = _as_record(info.get("delegatedAmount"))
        ui = _as_string(token_amount.get("uiAmountString"))
        if ui is None:
            u = token_amount.get("uiAmount")
            ui = _js_string(u) if u is not None else "0"
        accounts.append({
            "pubkey": pubkey,
            "mint": _as_string(info.get("mint")) or "unknown-mint",
            "owner": _as_string(info.get("owner")) or owner,
            "program": _as_string(data.get("program")) or "spl-token",
            "amountRaw": _as_string(token_amount.get("amount")) or "0",
            "uiAmount": ui,
            "decimals": token_amount.get("decimals") if isinstance(token_amount.get("decimals"), (int, float))
            and not isinstance(token_amount.get("decimals"), bool) else 0,
            "delegate": _as_string(info.get("delegate")),
            "delegatedAmount": (_as_string(delegated.get("uiAmountString")) or _as_string(delegated.get("amount")))
            if delegated else None,
            "closeAuthority": _as_string(info.get("closeAuthority")),
        })
    return accounts


def parse_mint_account(mint, rpc_value):
    value = _as_record(rpc_value)
    data = _as_record(value.get("data")) if value else None
    parsed = _as_record(data.get("parsed")) if data else None
    info = _as_record(parsed.get("info")) if parsed else None
    if not info:
        return None
    permanent_delegate = None
    mint_close_authority = None
    symbol = None
    name = None
    extensions = info.get("extensions") if isinstance(info.get("extensions"), list) else []
    for extension in extensions:
        ext = _as_record(extension)
        state = _as_record(ext.get("state")) if ext else None
        if not ext:
            continue
        if ext.get("extension") == "permanentDelegate":
            permanent_delegate = _as_string(state.get("delegate")) if state else None
        if ext.get("extension") == "mintCloseAuthority":
            mint_close_authority = _as_string(state.get("closeAuthority")) if state else None
        if ext.get("extension") == "tokenMetadata":
            symbol = (_as_string(state.get("symbol")) if state else None) or None
            name = (_as_string(state.get("name")) if state else None) or None
    return {"mint": mint, "permanentDelegate": permanent_delegate, "mintCloseAuthority": mint_close_authority,
            "symbol": symbol, "name": name}


def shorten_mint(mint):
    if len(mint) <= 10:
        return mint
    return mint[:4] + "\u2026" + mint[-4:]


def findings_from_solana_accounts(owner, accounts, mints):
    findings = []
    notes = []
    empty_reclaimable = 0
    seen_permanent = set()
    seen_mint_close = set()

    for account in accounts:
        mint_info = mints.get(account["mint"]) or {}
        token_label = clean_label(mint_info.get("symbol")) or shorten_mint(account["mint"])

        if account.get("delegate"):
            findings.append({
                "id": "sol-delegate-" + account["pubkey"],
                "severity": "danger",
                "title": "Someone else can move tokens from this account",
                "plainEnglish": "A delegate is allowed to spend %s of your %s tokens without asking you again. If you do "
                                "not recognize that delegate, revoke it in your wallet." % (
                                    account.get("delegatedAmount") or "some", token_label),
                "receipts": [
                    {"label": "Token account", "value": account["pubkey"]},
                    {"label": "Mint", "value": account["mint"]},
                    {"label": "Delegate", "value": account["delegate"]},
                    {"label": "Delegated amount", "value": account.get("delegatedAmount") or "unknown"},
                    {"label": "Program", "value": account["program"]},
                ],
            })

        if account.get("closeAuthority") and account["closeAuthority"] != owner:
            findings.append({
                "id": "sol-close-" + account["pubkey"],
                "severity": "danger",
                "title": "Someone else can close this token account",
                "plainEnglish": "A close authority other than you is set on a %s account. That address may be able to "
                                "close the account and take leftover rent. This is a common trap." % token_label,
                "receipts": [
                    {"label": "Token account", "value": account["pubkey"]},
                    {"label": "Mint", "value": account["mint"]},
                    {"label": "Close authority", "value": account["closeAuthority"]},
                    {"label": "Owner", "value": owner},
                ],
            })

        mint = mints.get(account["mint"])
        if mint and mint.get("permanentDelegate") and account["mint"] not in seen_permanent:
            seen_permanent.add(account["mint"])
            label = clean_label(mint.get("symbol")) or token_label
            own = mint["permanentDelegate"] == owner
            findings.append({
                "id": "sol-perm-" + account["mint"],
                "severity": "info" if own else "danger",
                "title": "This Token-2022 mint has a permanent delegate" + (" (your own wallet)" if own else ""),
                "plainEnglish": (
                    "The %s token has a permanent delegate, and that delegate is this wallet itself, so nobody else "
                    "gets that power from it." % label) if own else (
                    "The %s token has a permanent delegate. That address can move or burn these tokens from any "
                    "holder, including you. Some regulated coins do this on purpose. A random new token with this "
                    "setting is a trap." % label),
                "receipts": [
                    {"label": "Mint", "value": account["mint"]},
                    {"label": "Permanent delegate", "value": mint["permanentDelegate"]},
                    {"label": "Token name", "value": clean_label(mint.get("name"), 40) or "unknown"},
                    {"label": "Symbol", "value": clean_label(mint.get("symbol")) or "unknown"},
                ],
            })

        if mint and mint.get("mintCloseAuthority") and account["mint"] not in seen_mint_close:
            seen_mint_close.add(account["mint"])
            label = clean_label(mint.get("symbol")) or token_label
            own = mint["mintCloseAuthority"] == owner
            findings.append({
                "id": "sol-mint-close-" + account["mint"],
                "severity": "info" if own else "caution",
                "title": "This Token-2022 mint can be closed by an authority" + (" (your own wallet)" if own else ""),
                "plainEnglish": ("The %s mint has a close authority, and it is this wallet itself." % label) if own else (
                    "The %s mint has a close authority. After supply is gone, that authority can close the mint. "
                    "Treat unknown tokens with this setting carefully." % label),
                "receipts": [
                    {"label": "Mint", "value": account["mint"]},
                    {"label": "Mint close authority", "value": mint["mintCloseAuthority"]},
                ],
            })

        is_empty = account["amountRaw"] == "0"
        is_native = account["mint"] == WRAPPED_SOL
        if is_empty and not is_native and not account.get("delegate"):
            empty_reclaimable += 1

    if empty_reclaimable > 0:
        notes.append("%d empty token account%s can usually be closed in your wallet to reclaim a little SOL rent. "
                     "This is housekeeping, not a drain by itself." % (
                         empty_reclaimable, "" if empty_reclaimable == 1 else "s"))

    if len(accounts) == 0:
        notes.append("No SPL or Token-2022 token accounts were found for this public address.")

    return {"findings": findings, "emptyReclaimableCount": empty_reclaimable, "notes": notes}
