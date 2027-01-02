"""Input handling and live read-only wallet scan for Excess Rent Finder."""
import re
import unicodedata

from . import net
from .addresses import is_solana_address
from .constants import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM
from .demos import DEMO_ALIASES
from .excess import build_excess_report, parse_accounts
from .price import fetch_sol_usd
from .secret_guard import is_secret

SECRET_STOP_MESSAGE = "STOP. That looks like a seed phrase or private key."  # noqa: S105  # nosec B105 - warning text

_SOL_ACCOUNT_RE = re.compile(
    r"(?i)(?:https?://)?(?:www\.)?(?:solscan\.io|explorer\.solana\.com|solana\.fm|solanabeach\.io)"
    r"/account/([1-9A-HJ-NP-Za-km-z]{32,44})")
_DOMAIN_RE = re.compile(r"(?i)^(?:https?://|www\.)|^[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:[/:?#]|$)|^[a-z][a-z0-9+.-]*:")
_STRIP = "<>()[]{}\"'`,.;"

INVALID_MESSAGE = ("That is not a public Solana wallet address. Send /excessrent followed by a public wallet "
                   "address or a Solscan account link. Do not paste a seed phrase or private key.")

MAX_SPACES = 400  # distinct byte lengths we will ask the rent minimum for (a normal wallet has a handful)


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
    if is_secret(text):
        return {"kind": "secret", "message": SECRET_STOP_MESSAGE}
    low = text.lower()
    if low in ("demo", "demos"):
        return {"kind": "demo_list"}
    if low.startswith("demo"):
        word = low[4:].strip(" :-")
        if not word:
            return {"kind": "demo_list"}
        if word in DEMO_ALIASES:
            return {"kind": "demo", "demo": DEMO_ALIASES[word]}
        return {"kind": "demo_unknown", "word": word[:30]}
    if low in ("help", "?"):
        return {"kind": "empty"}
    m = re.match(r"(?i)^(?:url|check|link)\s+(.+)$", text, re.S)
    if m:
        target = m.group(1).strip()
        if is_secret(target):
            return {"kind": "secret", "message": SECRET_STOP_MESSAGE}
        return {"kind": "url", "url": target[:500]}
    if looks_like_url(text) and len(text.split()) == 1:
        return {"kind": "url", "url": text[:500]}
    wallet = extract_wallet(text)
    if is_secret(wallet):
        return {"kind": "secret", "message": SECRET_STOP_MESSAGE}
    if is_solana_address(wallet) and (len(text.split()) == 1 or _SOL_ACCOUNT_RE.search(text)):
        return {"kind": "wallet", "wallet": wallet}
    return {"kind": "invalid", "message": INVALID_MESSAGE}


def _value(result):
    return result.get("value") if isinstance(result, dict) else None


class RentLookupError(net.RpcError):
    pass


def min_rent_for_spaces(spaces, transport=None, cache=None):
    """Current rent-exempt minimum for each distinct byte length (cached per length)."""
    cache = {} if cache is None else cache
    out = {}
    for size in sorted(set(spaces))[:MAX_SPACES]:
        if size not in cache:
            res = net.try_endpoints("getMinimumBalanceForRentExemption", [int(size)], transport)
            if isinstance(res, bool) or not isinstance(res, int) or res < 0:
                raise RentLookupError("rent minimum lookup returned an unexpected answer")
            cache[size] = res
        out[size] = cache[size]
    return out


def live_scan(owner, rpc_transport=None, price_transport=None, rent_cache=None):
    """Read-only scan: token accounts of both programs, current rent minimum per byte length, SOL price."""
    if not is_solana_address(owner):
        raise net.RpcError("Enter a public Solana wallet address.")
    spl = net.try_endpoints("getTokenAccountsByOwner", net.token_account_params(owner, SPL_TOKEN_PROGRAM),
                            rpc_transport)
    token2022_error = None
    token2022 = {"value": []}
    try:
        token2022 = net.try_endpoints("getTokenAccountsByOwner",
                                      net.token_account_params(owner, TOKEN_2022_PROGRAM), rpc_transport)
    except Exception as e:  # noqa: BLE001 - partial result is still useful
        token2022_error = str(e) or "Token-2022 scan failed"
    accounts = parse_accounts(_value(spl), SPL_TOKEN_PROGRAM) + parse_accounts(_value(token2022), TOKEN_2022_PROGRAM)
    sizes = [a["space"] for a in accounts if not a["isNative"]]
    mins = min_rent_for_spaces(sizes, rpc_transport, rent_cache)
    price = fetch_sol_usd(price_transport or net.http_get_json)
    price = {k: price[k] for k in ("usd", "source", "pair")}
    report = build_excess_report(accounts, mins, price["usd"])
    return {"report": report, "price": price, "mins": mins, "token2022Error": token2022_error,
            "accounts": accounts}
