"""stock-check core: "Is this tokenized stock real?"

Ticker  -> Jupiter token search; the verified issuer token (Jupiter verified + xstocks/stocks/rwa/equities tag,
           or on the dated known-issuer list) is separated from unverified tokens using the same ticker,
           including lookalikes (different letter case is fine, but hidden/odd Unicode characters,
           Cyrillic look-alike letters, or trailing spaces are called out).
Mint    -> Jupiter search by mint + on-chain mint account (issuer controls). Verdict: verified issuer token,
           unverified copy using a tokenized-stock ticker/name, not a tokenized stock, or couldn't verify.
Read-only. Issuer controls on a verified issuer token are explained as normal, never as a danger sign.
"""
import re
import unicodedata

from . import issuers as ISS
from . import net as NET
from .guard import inspect_input

STOCK_TAGS = {"xstocks", "stocks", "rwa", "equities", "backed", "ondo"}
SPL_OWNER = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
T22_OWNER = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"

# Common look-alike letters (Cyrillic / Greek) folded to Latin for ticker comparison.
CONFUSABLES = str.maketrans({
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c", "\u0445": "x", "\u0443": "y",
    "\u0456": "i", "\u0458": "j", "\u04bb": "h", "\u0501": "d", "\u0410": "a", "\u0415": "e", "\u041e": "o",
    "\u0420": "p", "\u0421": "c", "\u0425": "x", "\u03bf": "o", "\u03b1": "a", "\u039f": "o", "\u03c7": "x",
    "\u2169": "x", "\uff58": "x", "\u00d7": "x",
})


def _tags(tok):
    return {str(t).lower() for t in (tok.get("tags") or []) if isinstance(t, str)}


def is_verified_stock(tok):
    if tok.get("id") in ISS.BY_MINT:
        return True
    tags = _tags(tok)
    name = str(tok.get("name") or "")
    return tok.get("isVerified") is True and (bool(tags & STOCK_TAGS) or "xstock" in name.lower())


def skeleton(s):
    """Fold a ticker for look-alike comparison: NFKC, drop invisible/format chars and spaces, fold look-alike
    letters, lowercase."""
    s = unicodedata.normalize("NFKC", str(s or ""))
    out = []
    for ch in s:
        cat = unicodedata.category(ch)
        if cat in ("Cf", "Cc", "Mn", "Me") or ch.isspace():
            continue
        out.append(ch)
    return "".join(out).translate(CONFUSABLES).lower()


def has_odd_chars(s):
    s = str(s or "")
    for ch in s:
        if not ch.isascii() or unicodedata.category(ch) in ("Cf", "Cc") or ch.isspace():
            return True
    return False


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f != f else f


def summarize(tok):
    return {
        "mint": tok.get("id"),
        "symbol": str(tok.get("symbol") or ""),
        "name": str(tok.get("name") or ""),
        "verified": tok.get("isVerified") is True,
        "tags": sorted(_tags(tok)),
        "liquidity": _num(tok.get("liquidity")),
        "holders": tok.get("holderCount") if isinstance(tok.get("holderCount"), int) else None,
        "price": _num(tok.get("usdPrice")),
        "odd_symbol": has_odd_chars(tok.get("symbol")),
    }


def _controls(acct):
    if not acct:
        return None
    info = acct.get("info") or {}
    owner = acct.get("owner")
    exts = {}
    for e in info.get("extensions") or []:
        if isinstance(e, dict) and isinstance(e.get("extension"), str):
            exts[e["extension"]] = e.get("state") if isinstance(e.get("state"), dict) else {}
    fee = exts.get("transferFeeConfig")
    fee_bps = None
    if fee is not None:
        newer = fee.get("newerTransferFee") if isinstance(fee.get("newerTransferFee"), dict) else {}
        older = fee.get("olderTransferFee") if isinstance(fee.get("olderTransferFee"), dict) else {}
        chosen = newer or older
        fee_bps = chosen.get("transferFeeBasisPoints")
    paus = exts.get("pausableConfig", exts.get("pausable"))
    hook = exts.get("transferHook")
    meta = exts.get("tokenMetadata") or {}
    pd = exts.get("permanentDelegate")
    prog = "spl-token" if owner == SPL_OWNER else "token-2022" if owner == T22_OWNER else "unknown"
    return {
        "program": prog,
        "mint_authority": info.get("mintAuthority") or None,
        "freeze_authority": info.get("freezeAuthority") or None,
        "permanent_delegate": (pd or {}).get("delegate") if pd is not None else None,
        "has_permanent_delegate_ext": pd is not None,
        "transfer_fee_bps": fee_bps,
        "has_transfer_fee": fee is not None,
        "pausable": paus is not None,
        "paused": bool(paus and paus.get("paused") is True),
        "transfer_hook": hook is not None,
        "transfer_hook_program": (hook or {}).get("programId") if hook is not None else None,
        "default_account_state": (exts.get("defaultAccountState") or {}).get("accountState"),
        "scaled_ui": "scaledUiAmountConfig" in exts or "scaledUiAmount" in exts,
        "confidential": "confidentialTransferMint" in exts,
        "metadata_name": meta.get("name"),
        "metadata_symbol": meta.get("symbol"),
        "decimals": info.get("decimals"),
    }


def _issuer_style(c):
    if not c:
        return False
    return bool(c["mint_authority"] or c["freeze_authority"] or c["permanent_delegate"] or c["pausable"]
                or c["transfer_hook"] or c["has_transfer_fee"])


def _looks_stock_symbol(sym):
    s = skeleton(sym)
    return s in ISS.BY_SYMBOL or bool(re.fullmatch(r"[a-z]{1,6}x", s)) or bool(re.fullmatch(r"[a-z]{1,6}on", s))


def check_ticker(query, fetch_search=None):
    fetch_search = fetch_search or NET.jup_search
    res = {"kind": "ticker", "query": query, "verified": [], "copies": [], "similar": [], "unavailable": False,
           "searched": [query], "note": None}
    try:
        tokens = fetch_search(query)
    except Exception:
        tokens = None
    # "TSLA" -> also look up "TSLAx" (xStocks tickers end in x)
    if not query.lower().endswith(("x", "on")) and re.fullmatch(r"[A-Za-z]{1,6}", query):
        alt = query + "x"
        try:
            more = fetch_search(alt)
            res["searched"].append(alt)
            if tokens is None:
                tokens = more
            else:
                seen = {t.get("id") for t in tokens}
                tokens = tokens + [t for t in more if t.get("id") not in seen]
        except Exception:
            res["note"] = res["note"] or None  # the "<ticker>x" lookup is optional; the main search still counts
    # A bare stock ticker (TSLA) means the tokenized versions: copies are matched against TSLAx, and a verified
    # issuer token with the bare ticker (e.g. Backpack Securities "TSLA") is listed as a real issuer token too.
    bare = len(res["searched"]) > 1
    targets = {skeleton(res["searched"][1])} if bare else {skeleton(query)}
    verified_targets = targets | ({skeleton(query)} if bare else set())
    if tokens is None:
        res["unavailable"] = True
        for k in ISS.KNOWN_ISSUERS:
            if skeleton(k["symbol"]) in verified_targets:
                res["verified"].append({"mint": k["mint"], "symbol": k["symbol"], "name": k["name"], "verified": True,
                                        "tags": ["known-issuer-list"], "liquidity": None, "holders": None,
                                        "price": None, "odd_symbol": False, "from_list": True})
        return res
    seen = set()
    for tok in tokens:
        s = summarize(tok)
        if s["mint"] in seen:
            continue
        seen.add(s["mint"])
        sym_key = skeleton(s["symbol"])
        if is_verified_stock(tok) and sym_key in verified_targets:
            res["verified"].append(s)
        elif sym_key in targets:
            res["copies"].append(s)
        elif is_verified_stock(tok):
            res["similar"].append(s)
    # fallback: known issuer missing from search results
    have = {v["mint"] for v in res["verified"]}
    for k in ISS.KNOWN_ISSUERS:
        if skeleton(k["symbol"]) in verified_targets and k["mint"] not in have:
            res["verified"].append({"mint": k["mint"], "symbol": k["symbol"], "name": k["name"], "verified": True,
                                    "tags": ["known-issuer-list"], "liquidity": None, "holders": None,
                                    "price": None, "odd_symbol": False, "from_list": True})
            res["note"] = "Issuer token added from the saved known-issuer list (Jupiter search did not return it)."
    res["verified"].sort(key=lambda s: -(s["liquidity"] or 0))
    res["copies"].sort(key=lambda s: -(s["liquidity"] or 0))
    return res


def check_mint(mint, fetch_search=None, fetch_mint=None):
    fetch_search = fetch_search or NET.jup_search
    fetch_mint = fetch_mint or NET.mint_account
    res = {"kind": "mint", "mint": mint, "jup_hit": None, "controls": None, "verdict": None, "reason": "",
           "jup_unavailable": False, "rpc_unavailable": False, "missing": False, "not_mint": False,
           "real": [], "listed": ISS.BY_MINT.get(mint)}
    tok = None
    try:
        matches = fetch_search(mint)
        tok = next((t for t in matches if t.get("id") == mint), None)
    except Exception:
        res["jup_unavailable"] = True
    acct = None
    try:
        acct = fetch_mint(mint)
        if acct is None:
            res["missing"] = True
    except ValueError:
        res["not_mint"] = True
    except Exception:
        res["rpc_unavailable"] = True
    res["controls"] = _controls(acct)
    if tok:
        res["jup_hit"] = summarize(tok)
    c = res["controls"] or {}
    symbol = (tok or {}).get("symbol") or c.get("metadata_symbol") or ""
    name = (tok or {}).get("name") or c.get("metadata_name") or ""
    res["symbol"], res["name"] = str(symbol), str(name)

    if res["listed"]:
        res["verdict"] = "verified"
        res["reason"] = "This mint is on the saved list of real %s issuer tokens (%s)." % (
            res["listed"]["issuer"], res["listed"]["symbol"])
    elif tok and is_verified_stock(tok):
        res["verdict"] = "verified"
        res["reason"] = "Jupiter marks this exact mint as a verified tokenized-stock issuer token."
    elif res["not_mint"]:
        res["verdict"] = "not_mint"
        res["reason"] = "That address exists on Solana but is not a token mint (it may be a wallet or another account)."
    elif res["missing"] and not tok:
        res["verdict"] = "not_found"
        res["reason"] = "No token mint was found at that address."
    elif res["jup_unavailable"] and res["rpc_unavailable"]:
        res["verdict"] = "could_not_verify"
        res["reason"] = "Public token data and Solana RPC were both unavailable, so this mint could not be checked."
    else:
        stock_like = (skeleton(symbol) in ISS.BY_SYMBOL or "xstock" in str(name).lower()
                      or _looks_stock_symbol(symbol) or has_odd_chars(symbol) and _looks_stock_symbol(symbol))
        if stock_like and res["jup_unavailable"] and not tok:
            res["verdict"] = "could_not_verify"
            res["reason"] = "On-chain metadata looks like a tokenized-stock ticker, but Jupiter verification data was unavailable."
        elif stock_like:
            res["verdict"] = "copy"
            res["reason"] = "This mint uses a tokenized-stock ticker or name, but it is not a verified issuer token."
        elif res["jup_unavailable"] and not tok:
            res["verdict"] = "could_not_verify"
            res["reason"] = "Jupiter token data was unavailable, so issuer verification could not be completed."
        else:
            res["verdict"] = "not_stock"
            res["reason"] = "This mint is not a verified tokenized-stock issuer token."
    res["issuer_style_controls"] = _issuer_style(res["controls"])
    # For a copy, find the real issuer token with the same (folded) ticker so the member can compare mints.
    if res["verdict"] == "copy" and symbol:
        key = skeleton(symbol)
        known = ISS.BY_SYMBOL.get(key)
        if known:
            res["real"].append({"mint": known["mint"], "symbol": known["symbol"], "name": known["name"]})
        else:
            try:
                q = re.sub(r"[^A-Za-z0-9]", "", skeleton(symbol))[:20]
                for t in (fetch_search(q) if q else []):
                    if is_verified_stock(t) and skeleton(t.get("symbol")) == key and t.get("id") != mint:
                        res["real"].append(summarize(t))
            except Exception:
                res["real_lookup_failed"] = True
    return res


def check(text, fetch_search=None, fetch_mint=None):
    g = inspect_input(text)
    if not g["ok"]:
        return {"kind": "error", "reason": g["reason"], "refused_private": g.get("refused_private", False)}
    if g["kind"] == "mint":
        return check_mint(g["value"], fetch_search, fetch_mint)
    return check_ticker(g["value"], fetch_search)
