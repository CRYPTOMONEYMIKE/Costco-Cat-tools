"""Handed-Out Supply Check scanner (read-only).

Given a Solana token mint, a pool address, a $TICKER, or a DexScreener / Solscan / pump.fun link, answers
"did today's big holders BUY their coins, or were the coins sent to them (handed out), especially by the creator
or a wallet the creator funded?" "The dev holds 0%" can look safe while the team parked supply in side wallets.

Steps:
1. Creator set: Jupiter dev, GeckoTerminal developer_address, RugCheck creator. A RugCheck creator owned by the
   pump fee program (pfeeUx...) is the creator fee-sharing account, not the dev: it is kept as a linked sender only.
   Other creator candidates that are program-owned accounts are treated the same way.
2. Top holders: RugCheck topHolders (20). Pools, AMM vaults, lockers, burns and bonding curves are dropped via
   RugCheck knownAccounts / markets / lockers. Holders whose owner is itself a token account or a program account
   (fee vaults, routers) are dropped too. Exchange wallets are labelled and never counted as side bags.
   Keep up to 15 real wallets.
3. For each holder token account: getSignaturesForAddress back to the FIRST transaction (up to 3 pages of 1,000).
   mainnet-beta is used first because Pocket / PublicNode can return only recent history. Not reached = "history
   too long".
4. getTransaction (jsonParsed, maxSupportedTransactionVersion 1) on the oldest transactions until the coin first
   arrived for that holder. BOUGHT if a swap program is in the transaction or the holder paid SOL / USDC / USDT.
   Otherwise RECEIVED (sent, not bought); the sender is the owner whose balance of this mint went down.
5. Sender link: sender in the creator set -> from the creator; sender is a fee-sharing account -> from the creator
   fee account; sender's first SOL funder in the creator set, or the sender itself got this coin from the creator
   -> from a linked wallet.
6. Creator token-account history for this mint (bounded) is scanned for outgoing transfers; receivers that are
   current top holders are flagged even if they first got the coin some other way.
7. Current share: each flagged holder's pct from RugCheck, summed.

Sources (free, public): Solana RPC (mainnet-beta, Pocket, PublicNode), RugCheck, Jupiter lite, GeckoTerminal,
DexScreener. Helius and Birdeye are not needed. Information only: never a buy or sell signal.
"""
import re
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from . import net
from .addresses import is_solana_address
from .ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM, associated_token_address

LAMPORTS = 1_000_000_000
SYSTEM = "11111111111111111111111111111111"
TOKEN_PROGRAMS = {SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM}
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
PAY_MINTS = {WSOL, USDC, USDT}
QUOTES = {WSOL, USDC, USDT}
PUMP_FEE_PROGRAM_PREFIX = "pfeeUx"
MAINNET_RPC = "https://api.mainnet-beta.solana.com"

DEX_PROGRAMS = {
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8", "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK", "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo", "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG", "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc",
}

SWAP_PROGRAMS = {
    "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4": "Jupiter",
    "JUP4Fb2cqiRUcaTHdrPC8h2gNsA2ETXiPDD33WcGuJB": "Jupiter",
    "JUP3c2Uh3WA4Ng34tw6kPd2G4C5BB21Xo36Je1s32Ph": "Jupiter",
    "DCA265Vj8a9CEuX1eb1LWRnDT7uK6q1xMipnNyatn23M": "Jupiter DCA",
    "jupoNjAxXgZ4rjzxzPMP4oxduvQsQtZzyknqvzYNrNu": "Jupiter limit order",
    "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P": "pump.fun",
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA": "PumpSwap",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8": "Raydium AMM",
    "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C": "Raydium CPMM",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK": "Raydium CLMM",
    "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj": "Raydium LaunchLab",
    "routeUGWgWzqBWFcrCfv8tritsqukccJPu3q5GPP3xS": "Raydium router",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo": "Meteora DLMM",
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB": "Meteora DAMM",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG": "Meteora DAMM v2",
    "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN": "Meteora DBC",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc": "Orca Whirlpool",
    "9W959DqEETiGZocYWCQPaJ6sBmUzgfxXfqGeTEdp3aQP": "Orca",
    "PhoeNiXZ8ByJGLkxNfZRnkUfjvmuYqLR89jjFHGqdXY": "Phoenix",
    "opnb2LAfJYbRMAHHvqjCwQxanZn7ReEHp1k81EohpZb": "OpenBook",
    "srmqPvymJeFKQ4zGQed1GFppgkRHL9kaELCbyksJtPX": "OpenBook",
    "2wT8Yq49kHgDzXuPxZSaeLaH1qbmGXtEyPy64bL7aD3c": "Lifinity",
    "FLUXubRmkEi2q6K3Y9kBPg9248ggaZVsoSFhtJHSrm1X": "FluxBeam",
    "SSwpkEEcbUqx4vtoEByFjSkhKdCT862DNVb52nZg1UZ": "Saber",
    "MoonCVVNZFSYkqNXP6bxHLPL6QQJiMagDL3qcqUQTrG": "Moonshot",
    "boop8hVGQGqehUK2iVEMEnMrL5RbjywRzHKBmBE7ry4": "Boop",
    "HEAVENoP2qxoeuF8Dj2oT1GHEnu49U5mJYkdeC8BAX2o": "Heaven",
    "HuTkmnrv4zPnArMqpbMbFhfwzTR7xfWQZHH1aQKzDKFZ": "OKX DEX",
    "6m2CDdhRgxpH4WjvdzxAYbGxwdGUz5MziiL5jek2kBma": "OKX DEX",
}

WELL_KNOWN = {
    "11111111111111111111111111111111": {"name": "Burn / System Program", "type": "BURN"},
    "1nc1nerator11111111111111111111111111111111": {"name": "Incinerator Burn", "type": "BURN"},
    "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM": {"name": "Binance", "type": "EXCHANGE"},
    "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9": {"name": "Binance", "type": "EXCHANGE"},
    "H8sMJSCQxfKiFTCfDR3DUMLPwcRbM61LGFJ8N4dK3WjS": {"name": "Coinbase", "type": "EXCHANGE"},
    "2AQdpHJ2JpcEgPiATUXjQxA8QmafFegfQwSLWSprPicm": {"name": "Coinbase", "type": "EXCHANGE"},
}
EXCLUDE_TYPES = {"AMM", "LOCKER", "LOCK", "BURN", "VAULT"}
_INFRA_NAME = re.compile(r"(pool|locker|amm|burn|vault|raydium|orca|meteora|bonding)")

SIG_PAGE = 1000
MAX_PAGES = 2
MAX_HOLDERS = 15
ARRIVAL_TX_CAP = 3
ARRIVAL_TX_MAX = 6
LATER_TX_CAP = 25          # newer holder transactions read when looking for a later hand-out from the creator
CREATOR_TX_CAP = 16        # creator token-account transactions read (oldest half + newest rest)
LINK_CAP = 8               # senders traced back to their first SOL funder
TIME_BUDGET_S = 40
WORKERS = 8
RENT_LAMPORTS = 2_100_000
SOL_PAY_MIN = 3_000_000
STABLE_PAY_MIN = 0.01
DEV_RED_PCT = 5.0          # creator-linked big holders at or above this % of supply = red
CACHE_TTL_S = 120

_cache = {}
_cache_lock = threading.Lock()


class NotToken(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


class TickerProblem(Exception):
    def __init__(self, kind, ticker, options=None):
        super().__init__(kind)
        self.kind = kind
        self.ticker = ticker
        self.options = options or []


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def _f(v):
    try:
        if v is None or isinstance(v, bool):
            return None
        x = float(v)
        return x if x == x and x not in (float("inf"), float("-inf")) else None
    except (TypeError, ValueError):
        return None


def _raw(bal):
    ui = bal.get("uiTokenAmount") if isinstance(bal, dict) else None
    try:
        return int(ui.get("amount")) if isinstance(ui, dict) else 0
    except (TypeError, ValueError):
        return 0


def short_addr_fallback(value):
    value = str(value or "")
    if len(value) < 12:
        return value or "unknown"
    return "%s\u2026%s" % (value[:4], value[-4:])


def clean_text(s, limit=60):
    """Sanitize hostile text: drop control / invisible chars, neutralise @ and links, truncate."""
    s = str(s or "")
    s = "".join(ch for ch in s if ch.isprintable() and ch not in "\u200b\u200c\u200d\u2060\ufeff")
    s = s.replace("@", "(at)").replace("http://", "hxxp://").replace("https://", "hxxps://")
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > limit:
        s = s[:limit - 1] + "\u2026"
    return s


# ---------------------------------------------------------------- RPC helpers

def _endpoints(prefer_mainnet=True):
    eps = list(net.rpc_endpoints())
    if prefer_mainnet and MAINNET_RPC in eps:
        eps.remove(MAINNET_RPC)
        eps.insert(0, MAINNET_RPC)
    return eps


def _rpc_each(method, params, rpc_transport, accept, prefer_mainnet=True):
    """Try endpoints in order; move on when an endpoint errors or answers with an unusable result."""
    if rpc_transport is not None:
        return rpc_transport(method, params)
    last = None
    fallback = None
    for url in _endpoints(prefer_mainnet):
        try:
            res = net.rpc_request(url, method, params, retries=1)
        except net.RpcError as e:
            last = e
            continue
        if accept(res):
            return res
        if fallback is None:
            fallback = res
    if fallback is not None:
        return fallback
    raise last if last else net.RpcError("All RPC endpoints failed")


def account_info(addr, rpc_transport=None):
    res = _rpc_each("getAccountInfo", [addr, {"encoding": "jsonParsed"}], rpc_transport, lambda r: True)
    v = res.get("value") if isinstance(res, dict) else None
    return v if isinstance(v, dict) else None


def account_kind(addr, rpc_transport=None):
    """Return (kind, info). kind: mint | token_account | pool | wallet | program | missing | rpc_failed."""
    try:
        v = account_info(addr, rpc_transport)
    except net.RpcError:
        return "rpc_failed", None
    if not v:
        return "missing", None
    owner = v.get("owner")
    data = v.get("data")
    if isinstance(data, dict):
        t = (data.get("parsed") or {}).get("type")
        if t == "mint":
            return "mint", v
        if t == "account":
            return "token_account", v
    if owner in DEX_PROGRAMS:
        return "pool", v
    if v.get("executable"):
        return "program", v
    if owner == SYSTEM:
        return "wallet", v
    return "program", v


def multiple_accounts(addrs, rpc_transport=None):
    """Return {addr: account value or None}. Empty dict on failure."""
    out = {}
    addrs = [a for a in addrs if a]
    for i in range(0, len(addrs), 100):
        chunk = addrs[i:i + 100]
        try:
            res = _rpc_each("getMultipleAccounts", [chunk, {"encoding": "jsonParsed"}], rpc_transport,
                            lambda r: isinstance(r, dict) and isinstance(r.get("value"), list))
        except net.RpcError:
            continue
        vals = res.get("value") if isinstance(res, dict) else None
        if isinstance(vals, list) and len(vals) == len(chunk):
            for a, v in zip(chunk, vals, strict=True):
                out[a] = v if isinstance(v, dict) else None
    return out


def owner_token_accounts(owner, mint, rpc_transport=None):
    """Token accounts of owner for mint: list of (pubkey, ui amount). None if the lookup failed."""
    try:
        res = _rpc_each("getTokenAccountsByOwner", [owner, {"mint": mint}, {"encoding": "jsonParsed"}],
                        rpc_transport, lambda r: isinstance(r, dict) and isinstance(r.get("value"), list))
    except net.RpcError:
        return None
    vals = res.get("value") if isinstance(res, dict) else None
    if not isinstance(vals, list):
        return None
    out = []
    for v in vals:
        try:
            info = v["account"]["data"]["parsed"]["info"]
            out.append((v.get("pubkey"), float(info["tokenAmount"]["uiAmountString"])))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _sig_page(addr, before, rpc_transport, url=None):
    opts = {"limit": SIG_PAGE}
    if before:
        opts["before"] = before
    if rpc_transport is not None or url is None:
        page = _rpc_each("getSignaturesForAddress", [addr, opts], rpc_transport, lambda r: isinstance(r, list))
    else:
        page = net.rpc_request(url, "getSignaturesForAddress", [addr, opts], retries=1)
    return [r for r in page if isinstance(r, dict) and r.get("signature")] if isinstance(page, list) else []


def signatures(addr, rpc_transport=None, max_pages=MAX_PAGES):
    """Newest-first signatures back to the first one, up to max_pages pages. Returns (rows, reached_first).

    History reads go to mainnet-beta first. Pocket / PublicNode have returned only recent history while still
    answering "normally" (probe Dec 26 2026: Pocket returned 0 of 641 signatures for a BONK holder account), so a
    fallback endpoint's "reached the first transaction" answer is only trusted when mainnet-beta is down, and an
    empty answer from a fallback is treated as a failure."""
    if rpc_transport is not None:
        rows, before = [], None
        for _ in range(max_pages):
            page = _sig_page(addr, before, rpc_transport)
            rows.extend(page)
            if len(page) < SIG_PAGE:
                return rows, True
            before = page[-1]["signature"]
        return rows, False
    last = None
    for url in _endpoints(True):
        rows, before, reached = [], None, False
        try:
            for _ in range(max_pages):
                page = _sig_page(addr, before, None, url)
                rows.extend(page)
                if len(page) < SIG_PAGE:
                    reached = True
                    break
                before = page[-1]["signature"]
        except net.RpcError as e:
            last = e
            continue
        if url != MAINNET_RPC and not rows:
            continue
        return rows, reached
    raise last if last else net.RpcError("All RPC endpoints failed")


def get_tx(sig, rpc_transport=None):
    return _rpc_each("getTransaction", [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1,
                                              "commitment": "confirmed"}], rpc_transport,
                     lambda r: isinstance(r, dict))


# ---------------------------------------------------------------- HTTP sources

def _get(url, transport, tries=3):
    for i in range(tries):
        try:
            return net.http_get_json(url, transport)
        except Exception:  # noqa: BLE001 - a missing optional source is handled by the caller
            if transport is not None or i == tries - 1:
                return None
            time.sleep(0.6 * (i + 1))
    return None


def lookup_pair(addr, get_transport=None):
    d = _get("https://api.dexscreener.com/latest/dex/pairs/solana/" + addr, get_transport)
    if not isinstance(d, dict):
        return None
    pairs = d.get("pairs") or ([d["pair"]] if d.get("pair") else [])
    for p in pairs:
        if isinstance(p, dict) and p.get("pairAddress") == addr:
            return p
    for p in pairs:
        if isinstance(p, dict):
            return p
    return None


def coin_from_pair(p):
    base = (p.get("baseToken") or {}).get("address")
    quote = (p.get("quoteToken") or {}).get("address")
    if base in QUOTES and quote and is_solana_address(quote) and quote not in QUOTES:
        return quote
    if base and is_solana_address(base):
        return base
    if quote and is_solana_address(quote):
        return quote
    return None


def resolve_ticker(ticker, get_transport=None):
    """Jupiter lite token search. Returns the mint only if the ticker points at one clear coin."""
    j = _get("https://lite-api.jup.ag/tokens/v2/search?query=" + urllib.parse.quote(ticker), get_transport)
    if not isinstance(j, list):
        raise TickerProblem("lookup_failed", ticker)
    same = [t for t in j if isinstance(t, dict) and str(t.get("symbol") or "").lstrip("$").lower() == ticker.lower()
            and is_solana_address(str(t.get("id") or ""))]
    if not same:
        raise TickerProblem("not_found", ticker)
    same.sort(key=lambda t: _f(t.get("liquidity")) or 0.0, reverse=True)
    top = _f(same[0].get("liquidity")) or 0.0
    verified = [t for t in same if t.get("isVerified") or "verified" in (t.get("tags") or [])]
    if len(same) == 1:
        return same[0]["id"]
    if len(verified) == 1 and verified[0] is same[0]:
        return verified[0]["id"]
    second = _f(same[1].get("liquidity")) or 0.0
    if top >= 10000 and top >= 20 * max(second, 1.0):
        return same[0]["id"]
    raise TickerProblem("ambiguous", ticker, [(t["id"], str(t.get("symbol") or ""), _f(t.get("liquidity")))
                                              for t in same[:4]])


def fetch_sources(mint, get_transport=None):
    urls = {
        "rugcheck": "https://api.rugcheck.xyz/v1/tokens/" + mint + "/report",
        "jupiter": "https://lite-api.jup.ag/tokens/v2/search?query=" + mint,
        "gecko": "https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + mint + "/info",
        "dex": "https://api.dexscreener.com/latest/dex/tokens/" + mint,
    }
    out = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {k: ex.submit(_get, u, get_transport) for k, u in urls.items()}
        for k, f in futs.items():
            try:
                out[k] = f.result()
            except Exception:  # noqa: BLE001
                out[k] = None
    return out


def creator_candidates(mint, src):
    """Return list of (source, address) creator candidates."""
    out = []
    j = src.get("jupiter")
    if isinstance(j, list):
        for t in j:
            if isinstance(t, dict) and t.get("id") == mint and t.get("dev") and is_solana_address(str(t["dev"])):
                out.append(("Jupiter", t["dev"]))
                break
    g = src.get("gecko")
    da = (((g or {}).get("data") or {}).get("attributes") or {}).get("developer_address") if isinstance(g, dict) \
        else None
    if da and is_solana_address(str(da)):
        out.append(("GeckoTerminal", da))
    rc = src.get("rugcheck")
    if isinstance(rc, dict) and rc.get("creator") and is_solana_address(str(rc["creator"])):
        out.append(("RugCheck", rc["creator"]))
    return out


# ---------------------------------------------------------------- labels

def _label_known(known, addr):
    if isinstance(known, dict) and addr and isinstance(known.get(addr), dict):
        hit = known[addr]
        return {"name": clean_text(hit.get("name") or "known account", 40), "type": str(hit.get("type") or "").upper()}
    return None


def label_holder(holder, rc):
    """Label a RugCheck top holder: knownAccounts, lockers, markets, then well-known burns / exchanges."""
    rc = rc if isinstance(rc, dict) else {}
    addr, owner = holder.get("address"), holder.get("owner")
    known = rc.get("knownAccounts")
    lab = _label_known(known, addr) or _label_known(known, owner)
    if lab:
        return lab
    lockers = rc.get("lockers")
    locker_owners = rc.get("lockerOwners")
    lo = list(locker_owners.keys()) if isinstance(locker_owners, dict) else (
        [x for x in locker_owners if isinstance(x, str)] if isinstance(locker_owners, list) else [])
    if (isinstance(lockers, dict) and (addr in lockers or (owner and owner in lockers))) or \
            (owner and owner in lo) or (addr in lo):
        return {"name": "Token locker", "type": "LOCKER"}
    for mk in rc.get("markets") or []:
        if not isinstance(mk, dict):
            continue
        if addr in (mk.get("liquidityA"), mk.get("liquidityB"), mk.get("pubkey")) or \
                (owner and owner == mk.get("pubkey")):
            mt = clean_text(mk.get("marketType") or "", 24)
            return {"name": (mt + " pool") if mt else "Liquidity pool", "type": "AMM"}
    for a in (owner, addr):
        if a in WELL_KNOWN:
            return dict(WELL_KNOWN[a])
    return None


def is_excluded(label):
    """Pools, AMM vaults, lockers and burns are not real holders. CREATOR and exchange labels are kept."""
    if not label:
        return False
    t = str(label.get("type") or "").upper()
    if t in EXCLUDE_TYPES:
        return True
    if t in ("EXCHANGE", "CEX", "CREATOR"):
        return False
    return _INFRA_NAME.search(str(label.get("name") or "").lower()) is not None


def is_exchange(label):
    return bool(label) and str(label.get("type") or "").upper() in ("EXCHANGE", "CEX")


def owner_is_wallet(owner, owner_acct, token_account):
    """A real holder wallet: its owner account is missing (empty system wallet) or owned by the System Program.
    A token account whose owner is itself a token account / program account is a vault, not a person
    (live Dec 26 2026: a 20% holder on 2is7Hz... was a self-owned Token-2022 account paying out routed fees)."""
    if owner and owner == token_account:
        return False
    if owner_acct is None:
        return True
    if not isinstance(owner_acct, dict):
        return True
    if owner_acct.get("executable"):
        return False
    return owner_acct.get("owner") == SYSTEM


PROGRAM_OWNER_LABELS = {
    "magna": "Magna vesting / lock account, not a wallet",
    "mERK": "Merkle distributor account, not a wallet",
    "tbg": "token vesting account, not a wallet",
}


def program_owner_label(owner_acct):
    prog = str(owner_acct.get("owner") or "") if isinstance(owner_acct, dict) else ""
    for pre, lab in PROGRAM_OWNER_LABELS.items():
        if prog.startswith(pre):
            return lab
    if prog in TOKEN_PROGRAMS:
        return "token account owned by another token account (vault / fee account), not a wallet"
    return "program-owned account (vault / locker / fee account), not a wallet"


# ---------------------------------------------------------------- transaction parsing (pure)

def _keys(msg, meta):
    out = []
    for item in msg.get("accountKeys") if isinstance(msg.get("accountKeys"), list) else []:
        if isinstance(item, str):
            out.append({"pubkey": item, "signer": None})
        elif isinstance(item, dict):
            out.append({"pubkey": str(item.get("pubkey") or ""), "signer": item.get("signer")})
    loaded = meta.get("loadedAddresses")
    if isinstance(loaded, dict):
        for k in list(loaded.get("writable") or []) + list(loaded.get("readonly") or []):
            out.append({"pubkey": str(k), "signer": False})
    return out


def _instructions(tx, meta):
    msg = tx.get("message") or {}
    out = list(msg.get("instructions") or []) if isinstance(msg.get("instructions"), list) else []
    for inner in meta.get("innerInstructions") or [] if isinstance(meta.get("innerInstructions"), list) else []:
        if isinstance(inner, dict) and isinstance(inner.get("instructions"), list):
            out.extend(inner["instructions"])
    return [i for i in out if isinstance(i, dict)]


def parse_tx(sig, raw, wallet, mint, sig_row=None):
    """Summarise one transaction from one wallet's point of view for one mint. None if unreadable."""
    if not isinstance(raw, dict):
        return None
    meta, tx = raw.get("meta"), raw.get("transaction")
    msg = tx.get("message") if isinstance(tx, dict) else None
    if not isinstance(meta, dict) or not isinstance(msg, dict):
        return None
    keys = _keys(msg, meta)
    pubs = [k["pubkey"] for k in keys]
    fee = _int(meta.get("fee"))
    fee_payer = pubs[0] if pubs else ""
    signers = {k["pubkey"] for k in keys if k.get("signer")}
    sol_delta = 0
    if wallet in pubs:
        i = pubs.index(wallet)
        pre, post = meta.get("preBalances") or [], meta.get("postBalances") or []
        if i < len(pre) and i < len(post):
            sol_delta = _int(post[i]) - _int(pre[i])
    sol_flow = sol_delta + (fee if fee_payer == wallet else 0)

    acct_owner = {}
    pre_by, post_by = {}, {}
    for side, store in (("preTokenBalances", pre_by), ("postTokenBalances", post_by)):
        for b in meta.get(side) or [] if isinstance(meta.get(side), list) else []:
            if not isinstance(b, dict) or not isinstance(b.get("accountIndex"), int):
                continue
            i = b["accountIndex"]
            if 0 <= i < len(pubs):
                acct_owner[pubs[i]] = b.get("owner")
            key = (pubs[i] if 0 <= i < len(pubs) else str(i), b.get("mint"), b.get("owner"))
            store[key] = store.get(key, 0) + _raw(b)
    deltas = {key: post_by.get(key, 0) - pre_by.get(key, 0) for key in set(pre_by) | set(post_by)}

    def owner_sum(who, mints):
        return sum(d for (acc, m, o), d in deltas.items() if o == who and m in mints)

    mint_delta = owner_sum(wallet, {mint})
    wsol_delta = owner_sum(wallet, {WSOL}) if mint != WSOL else 0.0
    stable_delta = owner_sum(wallet, {USDC, USDT} - {mint})
    other_out = sorted({m for (acc, m, o), d in deltas.items()
                        if o == wallet and m and m != mint and m not in PAY_MINTS and d < 0})

    programs, minted, created_cost, senders, credited = set(), False, 0, {}, False
    receivers = {}
    for ins_ in _instructions(tx, meta):
        pid = ins_.get("programId")
        if isinstance(pid, str):
            programs.add(pid)
        parsed = ins_.get("parsed")
        if not isinstance(parsed, dict):
            continue
        info = parsed.get("info") if isinstance(parsed.get("info"), dict) else {}
        typ = str(parsed.get("type") or "")
        prog = ins_.get("program")
        if prog in ("spl-token", "spl-token-2022"):
            if typ in ("transfer", "transferChecked", "transferCheckedWithFee"):
                dst, src = info.get("destination"), info.get("source")
                m = info.get("mint") or mint
                if m == mint or info.get("mint") is None:
                    if acct_owner.get(dst) == wallet:
                        credited = True
                        src_owner = info.get("multisigSource") or acct_owner.get(src) or info.get("authority") or src
                        if src_owner and src_owner != wallet:
                            senders[src_owner] = senders.get(src_owner, 0) + 1
                    if acct_owner.get(src) == wallet:
                        dst_owner = acct_owner.get(dst) or dst
                        if dst_owner and dst_owner != wallet:
                            receivers[dst_owner] = receivers.get(dst_owner, 0) + 1
            elif typ in ("mintTo", "mintToChecked") and acct_owner.get(info.get("account")) == wallet:
                minted = True
                credited = True
        elif prog == "system" and typ in ("createAccount", "createAccountWithSeed"):
            if info.get("source") == wallet:
                created_cost += _int(info.get("lamports"))
    if not senders and mint_delta > 0:
        for (_acc, m, o), d in deltas.items():
            if m == mint and o and o != wallet and d < 0:
                senders[o] = senders.get(o, 0) + 1
    if not receivers and mint_delta < 0:
        for (_acc, m, o), d in deltas.items():
            if m == mint and o and o != wallet and d > 0:
                receivers[o] = receivers.get(o, 0) + 1
    swap = sorted({SWAP_PROGRAMS[p] for p in programs if p in SWAP_PROGRAMS})
    bt = raw.get("blockTime")
    if not isinstance(bt, (int, float)) and sig_row:
        bt = sig_row.get("blockTime")
    return {
        "signature": sig,
        "time": int(bt) if isinstance(bt, (int, float)) else None,
        "failed": meta.get("err") is not None,
        "fee_payer": fee_payer,
        "wallet_signed": wallet in signers,
        "sol_flow": sol_flow,
        "created_cost": created_cost,
        "mint_delta": mint_delta,
        "credited": credited or minted,
        "wsol_delta": wsol_delta,
        "stable_delta": stable_delta,
        "other_out": other_out,
        "swap_programs": swap,
        "minted": minted,
        "senders": sorted(senders, key=lambda s: -senders[s]),
        "receivers": sorted(receivers, key=lambda s: -receivers[s]),
    }


def classify_arrival(p):
    """Return (how, why). how: bought | received | minted."""
    paid_sol = p["sol_flow"] + p["created_cost"] < -SOL_PAY_MIN
    paid_wsol = p["wsol_delta"] < -1e-9
    paid_stable = p["stable_delta"] < -STABLE_PAY_MIN
    if p["swap_programs"]:
        return "bought", "swap in the transaction (%s)" % ", ".join(p["swap_programs"][:2])
    if paid_sol or paid_wsol or paid_stable:
        what = "SOL" if paid_sol else ("wrapped SOL" if paid_wsol else "USDC/USDT")
        return "bought", "the wallet paid %s in the same transaction" % what
    if p["other_out"] and p["wallet_signed"]:
        return "bought", "the wallet gave another token in the same transaction"
    if p["minted"]:
        return "minted", "the coins were minted straight into the wallet"
    return "received", "the coin arrived and the wallet paid nothing"


def sol_funder(sender, rpc_transport=None):
    """First SOL funder of a sender: who sent SOL to it in its oldest transaction. None if unknown."""
    try:
        rows, reached = signatures(sender, rpc_transport, max_pages=1)
    except net.RpcError:
        return None
    ok = [r for r in rows if not r.get("err")]
    if not ok or not reached:
        return None
    try:
        raw = get_tx(ok[-1]["signature"], rpc_transport)
    except net.RpcError:
        return None
    if not isinstance(raw, dict) or not isinstance(raw.get("meta"), dict):
        return None
    meta, tx = raw["meta"], raw.get("transaction") or {}
    keys = _keys(tx.get("message") or {}, meta)
    pubs = [k["pubkey"] for k in keys]
    for ins_ in _instructions(tx, meta):
        parsed = ins_.get("parsed")
        if ins_.get("program") == "system" and isinstance(parsed, dict):
            info = parsed.get("info") if isinstance(parsed.get("info"), dict) else {}
            dst = info.get("destination") or info.get("newAccount")
            if dst == sender and info.get("source") and info.get("source") != sender:
                return info.get("source")
    if pubs and pubs[0] != sender:
        return pubs[0]
    return None


# ---------------------------------------------------------------- per-holder history

def holder_history(holder, mint, rpc_transport, deadline):
    """How this holder first got the coin. holder needs token_account and owner."""
    wallet = holder["owner"]
    try:
        rows, reached = signatures(holder["token_account"], rpc_transport)
    except net.RpcError:
        return {"status": "unreadable"}
    ok = [r for r in rows if not r.get("err")]
    if not ok:
        return {"status": "no_history"}
    if not reached:
        return {"status": "too_long", "sigs": len(rows)}
    ok.sort(key=lambda r: (r.get("slot") or 0))
    arrival, seen, unreadable = None, 0, 0
    limit = ARRIVAL_TX_CAP
    i = 0
    while i < min(limit, len(ok)):
        r = ok[i]
        i += 1
        if time.time() > deadline:
            return {"status": "timeout", "sigs": len(ok)}
        try:
            p = parse_tx(r["signature"], get_tx(r["signature"], rpc_transport), wallet, mint, r)
        except net.RpcError:
            p = None
        if p is None:
            unreadable += 1
            continue
        seen += 1
        if (p["mint_delta"] > 0 or p["credited"]) and not p["failed"]:
            arrival = p
            break
        if i == limit and limit < ARRIVAL_TX_MAX:
            limit = min(ARRIVAL_TX_MAX, limit + 5)
    if arrival is None:
        if unreadable and not seen:
            return {"status": "unreadable", "sigs": len(ok)}
        return {"status": "unclear", "sigs": len(ok)}
    how, why = classify_arrival(arrival)
    sender = None
    if how in ("received", "minted"):
        cands = [s for s in arrival["senders"] if s != wallet]
        sender = cands[0] if cands else (arrival["fee_payer"] if arrival["fee_payer"] not in (wallet, "") else None)
    return {"status": "ok", "how": how, "why": why, "sender": sender, "sigs": len(ok),
            "time": arrival.get("time"), "rows_after": [r for r in ok if r["signature"] != arrival["signature"]]}


# ---------------------------------------------------------------- creator outgoing transfers

def creator_outgoing(creators, fee_accounts, mint, rpc_transport, deadline):
    """Scan creator (and fee account) token accounts for outgoing transfers of this mint.
    Returns dict receivers: owner -> sender, complete, txs_read, balances: creator -> ui amount."""
    out = {"receivers": {}, "complete": True, "txs_read": 0, "balances": {}, "accounts": 0}
    sources = [(c, False) for c in creators] + [(f, True) for f in fee_accounts if f not in creators]
    for who, _is_fee in sources:
        accts = []
        for prog in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM):
            a = associated_token_address(who, mint, prog)
            if a:
                accts.append(a)
        owned = owner_token_accounts(who, mint, rpc_transport)
        if owned is not None and who in creators:
            out["balances"][who] = sum(amt for _pk, amt in owned)
        for pk, _amt in owned or []:
            if pk and pk not in accts:
                accts.append(pk)
        rows = {}
        for a in accts:
            if time.time() > deadline:
                out["complete"] = False
                break
            try:
                rs, reached = signatures(a, rpc_transport, max_pages=1)
            except net.RpcError:
                out["complete"] = False
                continue
            if not reached:
                out["complete"] = False
            for r in rs:
                if not r.get("err"):
                    rows[r["signature"]] = r
        out["accounts"] += len(accts)
        ordered = sorted(rows.values(), key=lambda r: (r.get("slot") or 0))
        if len(ordered) > CREATOR_TX_CAP:
            half = CREATOR_TX_CAP // 2
            ordered = ordered[:half] + ordered[-(CREATOR_TX_CAP - half):]
            out["complete"] = False
        def _one(r):
            if time.time() > deadline:
                return None
            try:
                return get_tx(r["signature"], rpc_transport)
            except net.RpcError:
                return None
        with ThreadPoolExecutor(max_workers=1 if rpc_transport is not None else WORKERS) as ex:
            raws = list(ex.map(_one, ordered))
        for r, raw in zip(ordered, raws, strict=True):
            p = parse_tx(r["signature"], raw, who, mint, r) if raw is not None else None
            if p is None:
                out["complete"] = False
                continue
            out["txs_read"] += 1
            if p["failed"] or p["mint_delta"] >= 0 or p["swap_programs"]:
                continue
            for rcv in p["receivers"]:
                out["receivers"].setdefault(rcv, who)
    return out


# ---------------------------------------------------------------- creators

def split_creators(cands, accts):
    """Split creator candidates into human creator wallets and fee / program accounts.
    accts: address -> account value or None (None = no account = plain wallet)."""
    creators, fees, sources = [], [], {}
    for src_name, a in cands:
        sources.setdefault(a, []).append(src_name)
    for a in sources:
        v = accts.get(a)
        prog = v.get("owner") if isinstance(v, dict) else None
        fee = isinstance(prog, str) and prog.startswith(PUMP_FEE_PROGRAM_PREFIX)
        program_owned = isinstance(v, dict) and prog not in (SYSTEM, None) and prog not in TOKEN_PROGRAMS
        data = v.get("data") if isinstance(v, dict) else None
        is_tokenish = isinstance(data, dict) and (data.get("parsed") or {}).get("type") in ("account", "mint")
        if fee or program_owned or is_tokenish or (isinstance(v, dict) and v.get("executable")):
            fees.append(a)
        else:
            creators.append(a)
    return creators, fees, sources


# ---------------------------------------------------------------- analysis

def decide(rep):
    """Set verdict and summary numbers on the report (pure)."""
    holders = rep.get("holders") or []
    checked = [h for h in holders if h.get("status") == "ok" and not h.get("is_creator")]
    dev_linked = [h for h in checked if h.get("link") in ("creator", "fee", "linked") and not h.get("exchange")]
    others = [h for h in checked if h.get("link") == "other" and not h.get("exchange")]
    exch_handed = [h for h in checked if h.get("link") in ("creator", "fee", "linked", "other") and h.get("exchange")]
    bought = [h for h in checked if h.get("how") == "bought" and not h.get("link")]
    unchecked = [h for h in holders if h.get("status") != "ok" and not h.get("is_creator")]
    dev_pct = sum(h.get("pct") or 0.0 for h in dev_linked)
    other_pct = sum(h.get("pct") or 0.0 for h in others)
    rep.update({
        "n_listed": len([h for h in holders if not h.get("is_creator")]),
        "n_checked": len(checked), "n_bought": len(bought), "n_unchecked": len(unchecked),
        "dev_linked": dev_linked, "other_handed": others, "exchange_handed": exch_handed,
        "dev_linked_pct": dev_pct, "other_handed_pct": other_pct,
        "n_too_long": len([h for h in unchecked if h.get("status") == "too_long"]),
    })
    if not holders or (not checked and not dev_linked):
        rep["verdict"] = "could_not_check" if holders or not rep.get("top_available") else "could_not_check"
        if holders and not checked:
            rep["verdict"] = "could_not_check"
        return rep
    if dev_linked and dev_pct >= DEV_RED_PCT:
        rep["verdict"] = "dev_side_bags"
    elif dev_linked or others:
        rep["verdict"] = "some_handed"
    elif not rep.get("creators") and not rep.get("fee_accounts"):
        rep["verdict"] = "creator_unknown"
    elif len(checked) * 2 < len([h for h in holders if not h.get("is_creator")]):
        rep["verdict"] = "could_not_check"
    else:
        rep["verdict"] = "all_bought"
    return rep


def scan_token(addr, hint=None, rpc_transport=None, get_transport=None, use_cache=True, ticker=None):
    t0 = time.time()
    deadline = t0 + TIME_BUDGET_S
    if ticker:
        addr = resolve_ticker(ticker, get_transport)
    kind, info = account_kind(addr, rpc_transport)
    mint, pasted = addr, None

    def as_pool():
        nonlocal mint, pasted
        pair_obj = lookup_pair(addr, get_transport)
        if not pair_obj:
            raise NotToken("pool_unresolved")
        coin = coin_from_pair(pair_obj)
        if not coin:
            raise NotToken("pool_unresolved")
        mint = coin
        pasted = pair_obj.get("pairAddress") or addr

    if kind in ("pool", "program"):
        try:
            as_pool()
        except NotToken:
            if kind == "program":
                raise NotToken("program") from None
            raise
    elif kind == "token_account":
        raise NotToken("token_account")
    elif kind == "wallet":
        raise NotToken("wallet")
    elif kind == "missing":
        try:
            as_pool()
        except NotToken:
            raise NotToken("missing") from None
    elif kind == "rpc_failed":
        raise net.RpcError("RPC failed")
    if mint in QUOTES and mint != WSOL:
        raise NotToken("quote")
    if mint != addr or kind != "mint":
        kind, info = account_kind(mint, rpc_transport)
        if kind == "rpc_failed":
            raise net.RpcError("RPC failed")
        if kind != "mint":
            raise NotToken("missing" if kind == "missing" else kind)

    if use_cache and get_transport is None and rpc_transport is None:
        with _cache_lock:
            hit = _cache.get(mint)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            rep = dict(hit[1])
            rep["cached"] = True
            # The cached report belongs to the coin; the "you pasted a pool address" note belongs to this request.
            rep["pasted_pair"] = pasted
            rep["ticker"] = ticker
            return rep

    src = fetch_sources(mint, get_transport)
    rc = src.get("rugcheck") if isinstance(src.get("rugcheck"), dict) else {}
    j = src.get("jupiter")
    jt = next((t for t in j if isinstance(t, dict) and t.get("id") == mint), {}) if isinstance(j, list) else {}
    tm = rc.get("tokenMeta") if isinstance(rc.get("tokenMeta"), dict) else {}
    name = clean_text(jt.get("name") or tm.get("name") or "", 40) or None
    symbol = clean_text(jt.get("symbol") or tm.get("symbol") or "", 16) or None

    cands = creator_candidates(mint, src)
    accts = multiple_accounts(sorted({a for _s, a in cands}), rpc_transport) if cands else {}
    creators, fees, csources = split_creators(cands, accts)
    creator_set = set(creators)
    fee_set = set(fees)

    # top holders
    raw_top = [h for h in (rc.get("topHolders") or [])[:20] if isinstance(h, dict) and h.get("address")]
    holders, skipped = [], []
    for h in raw_top:
        lab = label_holder(h, rc)
        owner = h.get("owner") or h.get("address")
        row = {"token_account": h["address"], "owner": owner, "pct": _f(h.get("pct")) or 0.0, "label": lab,
               "exchange": is_exchange(lab), "insider": bool(h.get("insider"))}
        if is_excluded(lab):
            row["skip"] = (lab or {}).get("name") or "pool / locker"
            skipped.append(row)
            continue
        holders.append(row)
    own_accts = multiple_accounts(sorted({h["owner"] for h in holders}), rpc_transport) if holders else {}
    kept = []
    for h in holders:
        if h["owner"] in own_accts and not owner_is_wallet(h["owner"], own_accts.get(h["owner"]), h["token_account"]):
            h["skip"] = program_owner_label(own_accts.get(h["owner"]))
            skipped.append(h)
            continue
        kept.append(h)
    holders = kept
    creator_rows = [h for h in holders if h["owner"] in creator_set]
    for h in creator_rows:
        h["is_creator"] = True
    real = [h for h in holders if not h.get("is_creator")]
    n_real = len(real)
    real = real[:MAX_HOLDERS]
    holders = creator_rows + real

    workers = 1 if rpc_transport is not None else WORKERS

    def work(h):
        if h.get("is_creator"):
            return h, {"status": "creator"}
        return h, holder_history(h, mint, rpc_transport, deadline)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for h, res in pool.map(work, holders):
            h["status"] = res["status"]
            h["sigs"] = res.get("sigs")
            if res["status"] == "ok":
                h["how"] = res["how"]
                h["why"] = res["why"]
                h["sender"] = res["sender"]
                h["time"] = res.get("time")
                h["_after"] = res.get("rows_after") or []

    # creator outgoing transfers (bounded)
    out = creator_outgoing(creators, fees, mint, rpc_transport, deadline) if (creators or fees) else \
        {"receivers": {}, "complete": True, "txs_read": 0, "balances": {}, "accounts": 0}
    creator_side = creator_set | fee_set

    # supply for creator share
    data = info.get("data") if isinstance(info, dict) else None
    minfo = (data.get("parsed") or {}).get("info") or {} if isinstance(data, dict) else {}
    dec = minfo.get("decimals")
    supply = None
    raw_sup = _f(minfo.get("supply"))
    if raw_sup is not None and isinstance(dec, int):
        supply = raw_sup / (10 ** dec)

    # sender links
    link_budget = LINK_CAP
    funder_cache = {}
    for h in holders:
        h["link"] = None
        if h.get("is_creator") or h.get("status") != "ok":
            continue
        sender = h.get("sender")
        received = h.get("how") in ("received", "minted")
        # creator sent coins later (after the first arrival), from the creator's own history
        later_sender = out["receivers"].get(h["owner"]) or out["receivers"].get(h["token_account"])
        if later_sender:
            h["later_sender"] = later_sender
        if received and sender:
            if sender in creator_set:
                h["link"] = "creator"
            elif sender in fee_set:
                h["link"] = "fee"
            else:
                if sender in out["receivers"] and out["receivers"][sender] in creator_side:
                    h["link"] = "linked"
                    h["link_via"] = "sender got this coin from the creator"
                elif link_budget > 0 and creator_side and time.time() < deadline:
                    link_budget -= 1
                    if sender not in funder_cache:
                        funder_cache[sender] = sol_funder(sender, rpc_transport)
                    f = funder_cache[sender]
                    h["sender_funder"] = f
                    if f and f in creator_set:
                        h["link"] = "linked"
                        h["link_via"] = "sender's first SOL came from the creator"
                    elif f and f in fee_set:
                        h["link"] = "linked"
                        h["link_via"] = "sender's first SOL came from the creator fee account"
        if later_sender and h["link"] not in ("creator", "fee", "linked"):
            h["link"] = "fee" if later_sender in fee_set else "creator"
            h["link_via"] = "the creator sent coins to this wallet later"
        if received and not h["link"]:
            h["link"] = "other"
        h.pop("_after", None)

    creator_pct = sum(h["pct"] for h in creator_rows)
    if not creator_rows and supply:
        creator_pct = sum(out["balances"].get(c, 0.0) for c in creators) / supply * 100.0

    rep = {"mint": mint, "input": addr, "pasted_pair": pasted, "ticker": ticker, "name": name, "symbol": symbol,
           "creators": creators, "fee_accounts": fees, "creator_sources": csources,
           "creator_pct": creator_pct, "holders": holders, "skipped": skipped, "n_real": n_real,
           "top_available": bool(raw_top), "creator_scan": {k: out[k] for k in ("complete", "txs_read", "accounts")},
           "creator_receivers": len(out["receivers"]),
           "sources": {"rugcheck": bool(rc), "jupiter": isinstance(j, list), "geckoterminal": isinstance(src.get("gecko"), dict),
                       "dexscreener": isinstance(src.get("dex"), dict)},
           "supply": supply, "cached": False}
    decide(rep)
    rep["elapsed_s"] = time.time() - t0
    if use_cache and get_transport is None and rpc_transport is None and rep.get("verdict") != "could_not_check":
        with _cache_lock:
            _cache[mint] = (time.time(), dict(rep))
            if len(_cache) > 300:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:150]:
                    _cache.pop(k, None)
    return rep
