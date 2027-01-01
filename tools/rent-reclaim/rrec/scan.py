"""Wallet scan + Telegram input handling for Rent Reclaim."""
import re
import unicodedata

from . import net
from .constants import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM
from .demos import DEMO_ALIASES
from .price import fetch_mint_prices, fetch_sol_usd
from .rent import build_rent_report, parse_rpc_token_accounts
from .secret_guard import SECRET_STOP_MESSAGE, detect, is_solana_pubkey

_SOL_ACCOUNT_RE = re.compile(
    r"(?i)(?:https?://)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com|solana\.fm|solanabeach\.io)"
    r"/account/([1-9A-HJ-NP-Za-km-z]{32,44})")
_DOMAIN_RE = re.compile(r"(?i)^(?:https?://|www\.)|^[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:[/:?#]|$)|^[a-z][a-z0-9+.-]*:")
_STRIP = "<>()[]{}\"'`,.;"

INVALID_MESSAGE = ("That is not a public Solana wallet address. Send /rentreclaim followed by a public wallet "
                   "address or a Solscan account link. Do not paste a seed phrase or private key.")


def extract_wallet(text):
    s = text.strip()
    m = _SOL_ACCOUNT_RE.search(s)
    if m:
        return m.group(1)
    return s.strip(_STRIP)


def looks_like_url(text):
    s = text.strip()
    if _SOL_ACCOUNT_RE.search(s):
        return False
    return bool(_DOMAIN_RE.search(s))


def parse_input(rest):
    """Classify the text after the command.

    Returns dict kind: empty | secret | demo | demo_list | demo_unknown | url | wallet | invalid.
    Secrets are checked on the FULL text before anything is removed."""
    raw = unicodedata.normalize("NFKC", str(rest or "")).replace("\u00a0", " ")
    text = raw.strip()
    if not text:
        return {"kind": "empty"}
    if detect(text):
        return {"kind": "secret", "message": SECRET_STOP_MESSAGE}
    low = text.lower()
    if low in ("demo", "demos"):
        return {"kind": "demo_list"}
    if low.startswith("demo"):
        word = low[4:].strip(" :-")
        if word in DEMO_ALIASES:
            return {"kind": "demo", "demo": DEMO_ALIASES[word]}
        return {"kind": "demo_unknown", "word": word[:30]}
    m = re.match(r"(?i)^(?:url|check|link)\s+(.+)$", text, re.S)
    if m:
        target = m.group(1).strip()
        if detect(target):
            return {"kind": "secret", "message": SECRET_STOP_MESSAGE}
        return {"kind": "url", "url": target[:500]}
    if looks_like_url(text) and len(text.split()) == 1:
        return {"kind": "url", "url": text[:500]}
    wallet = extract_wallet(text)
    if detect(wallet):
        return {"kind": "secret", "message": SECRET_STOP_MESSAGE}
    if is_solana_pubkey(wallet) and (len(text.split()) == 1 or _SOL_ACCOUNT_RE.search(text)):
        return {"kind": "wallet", "wallet": wallet}
    return {"kind": "invalid", "message": INVALID_MESSAGE}


def scan_wallet_accounts(owner, transport=None):
    """Port of web scanWalletAccounts (endpoint fallback lives in net.try_endpoints)."""
    if not is_solana_pubkey(owner):
        raise net.RpcError("Enter a public Solana wallet address.")
    balance = net.try_endpoints("getBalance", [owner], transport)
    balance_lamports = balance.get("value") if isinstance(balance, dict) and balance.get("value") is not None else 0
    spl = net.try_endpoints("getTokenAccountsByOwner", net.token_account_params(owner, SPL_TOKEN_PROGRAM), transport)
    token2022 = {"value": []}
    token2022_error = None
    try:
        token2022 = net.try_endpoints("getTokenAccountsByOwner",
                                      net.token_account_params(owner, TOKEN_2022_PROGRAM), transport)
    except Exception as e:
        token2022_error = str(e) or "Token-2022 scan failed"
    return {"balanceLamports": balance_lamports, "spl": spl, "token2022": token2022,
            "token2022Error": token2022_error}


def _value(result):
    return result.get("value") if isinstance(result, dict) else None


def live_scan(owner, rpc_transport=None, price_transport=None):
    """Full live scan, following the web app flow (RentApp.scanLive)."""
    price_transport = price_transport or net.http_get_json
    scan = scan_wallet_accounts(owner, rpc_transport)
    price = fetch_sol_usd(price_transport)
    price = {k: price[k] for k in ("usd", "source", "pair")}
    accounts = (parse_rpc_token_accounts(_value(scan["spl"]), SPL_TOKEN_PROGRAM)
                + parse_rpc_token_accounts(_value(scan["token2022"]), TOKEN_2022_PROGRAM))
    priced = [a["mint"] for a in accounts if a["amount"] != "0"]
    mint_prices = fetch_mint_prices(priced, price_transport)
    report = build_rent_report(accounts, price["usd"], mint_prices)
    return {"report": report, "price": price, "balanceLamports": scan["balanceLamports"],
            "token2022Error": scan["token2022Error"], "accounts": accounts, "mintPrices": mint_prices}


def split_close_authority(report, owner):
    """Telegram addition: empty accounts whose close authority is set to a DIFFERENT wallet cannot be closed by
    the owner, so move them out of the closeable list (exclude close-authority restrictions)."""
    keep, restricted = [], []
    for acct in report["emptyCloseable"]:
        ca = acct.get("closeAuthority")
        acct_owner = acct.get("owner") or owner
        if isinstance(ca, str) and ca and ca != acct_owner:
            restricted.append(acct)
        else:
            keep.append(acct)
    if not restricted:
        return report, []
    out = dict(report)
    out["emptyCloseable"] = keep
    out["splEmptyCloseable"] = len([a for a in keep if a["program"] == "spl-token"])
    out["token2022EmptyCloseable"] = len([a for a in keep if a["program"] == "token-2022"])
    lamports = sum(a["lamportsExact"] for a in keep)
    sol_usd = (report["recoverableUsd"] / report["recoverableSol"]) if report["recoverableSol"] else 0
    out["recoverableLamports"] = lamports
    out["recoverableSol"] = lamports / 1_000_000_000
    out["recoverableUsd"] = out["recoverableSol"] * sol_usd
    return out, restricted
