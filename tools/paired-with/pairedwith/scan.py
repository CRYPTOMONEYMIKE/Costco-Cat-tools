"""Paired-With Check scanner (read-only).

Given a Solana token mint, a pool address, a $TICKER, or a DexScreener / Solscan / pump.fun link, answers
"what is this coin paired with, and is that paired token safe?"

Most Solana coins trade against SOL or USDC, but some main pools are paired with another token (live example:
ZECT's main pool is ZECT / ZEC). Selling then pays out that other token first, and the pool's value depends on it.

Data (free, public only):
1. Pools where this mint is the base token: DexScreener token pairs (fallback GeckoTerminal token pools, then
   RugCheck markets). Main pool = largest liquidity among them (bonding curves are paired with SOL).
2. For a non-standard quote token: Jupiter token search (verified / stocks / lst / stable tags, liquidity, holders,
   organic score), RugCheck report (rugged, risks), DexScreener liquidity of the quote token's own pools.
3. Sell payout: Jupiter swap/v1/quote from this mint to SOL; the route shows what selling pays first.
4. Side pools paired with other tokens are listed only when they hold over 10% of this coin's liquidity.

Helius and Birdeye are not needed. Information only.
"""
import re
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from . import net
from .addresses import is_solana_address
from .ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM

SYSTEM = "11111111111111111111111111111111"
TOKEN_PROGRAMS = (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM)
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
STABLES = {USDC, USDT}
PUMP_CURVE_PROGRAM = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
DEX_PROGRAMS = {
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", PUMP_CURVE_PROGRAM,
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8", "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK", "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo", "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG", "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc", "dPro1D5wiqnGMH8vMDG23jh35btTHoWdyqXjqkqxe8n",
}
CURVE_DEXES = {"pumpfun", "pump-fun", "pump_fun", "meteoradbc", "meteora-dbc", "launchlab", "raydium-launchlab",
               "meteora_dbc", "boop-fun", "moonshot"}
CURVE_MARKET_TYPES = {"pump_fun", "meteora_dbc", "launchlab", "raydium_launchlab"}
CACHE_TTL_S = 90

MAX_SIDE_POOLS = 6

KNOWN_QUOTES = {WSOL: "SOL", USDC: "USDC", USDT: "USDT"}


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


_cache = {}
_cache_lock = threading.Lock()


def _f(v):
    try:
        if v is None or isinstance(v, bool):
            return None
        x = float(v)
        return x if x == x and x not in (float("inf"), float("-inf")) else None
    except (TypeError, ValueError):
        return None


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

MAINNET = net.MAINNET_RPC


def _rpc_order(prefer_mainnet):
    eps = net.rpc_endpoints()
    if prefer_mainnet:
        return eps
    # account reads: Pocket first, then publicnode, then mainnet-beta (Batch 4 rule)
    pub = [u for u in eps if u != MAINNET and "helius" not in u]
    rest = [u for u in eps if u not in pub]
    return pub + rest


def rpc_call(method, params, rpc_transport=None, prefer_mainnet=False, accept=None):
    if rpc_transport is not None:
        return rpc_transport(method, params)
    last = None
    fallback = None
    for url in _rpc_order(prefer_mainnet):
        try:
            res = net.rpc_request(url, method, params, retries=1)
        except net.RpcError as e:
            last = e
            continue
        if accept is None or accept(res):
            return res
        if fallback is None:
            fallback = res
    if fallback is not None:
        return fallback
    raise last if last else net.RpcError("All RPC endpoints failed")


def account_info(addr, rpc_transport=None, encoding="jsonParsed"):
    res = rpc_call("getAccountInfo", [addr, {"encoding": encoding}], rpc_transport)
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


def _parsed_token_account(v):
    """(mint, ui amount, owner) from a jsonParsed token account, or None."""
    if not isinstance(v, dict):
        return None
    data = v.get("data")
    if not isinstance(data, dict):
        return None
    parsed = data.get("parsed") or {}
    if parsed.get("type") != "account":
        return None
    info = parsed.get("info") or {}
    amt = _f((info.get("tokenAmount") or {}).get("uiAmountString"))
    if amt is None:
        amt = _f((info.get("tokenAmount") or {}).get("uiAmount")) or 0.0
    return info.get("mint"), amt, info.get("owner")


def pool_owned_vaults(pool, rpc_transport=None):
    """Token accounts owned by the pool address (SPL Token + Token-2022). Returns list or None if RPC failed."""
    out = []
    ok = False
    for prog in TOKEN_PROGRAMS:
        try:
            res = rpc_call("getTokenAccountsByOwner", [pool, {"programId": prog}, {"encoding": "jsonParsed"}],
                           rpc_transport, prefer_mainnet=True)
        except net.RpcError:
            continue
        ok = True
        for a in (res or {}).get("value") or []:
            p = _parsed_token_account((a or {}).get("account"))
            if p and p[0]:
                out.append({"address": a.get("pubkey"), "mint": p[0], "amount": p[1], "owner": p[2]})
    return out if ok else None


def read_vault_accounts(addrs, rpc_transport=None):
    addrs = [a for a in addrs if a and is_solana_address(a)]
    if not addrs:
        return []
    try:
        res = rpc_call("getMultipleAccounts", [addrs, {"encoding": "jsonParsed"}], rpc_transport)
    except net.RpcError:
        return None
    vals = (res or {}).get("value") or []
    out = []
    for addr, v in zip(addrs, vals, strict=False):
        p = _parsed_token_account(v)
        if p and p[0]:
            out.append({"address": addr, "mint": p[0], "amount": p[1], "owner": p[2]})
    return out


# ---------------------------------------------------------------- HTTP sources

def _get(url, transport, tries=2):
    for i in range(tries):
        try:
            return net.http_get_json(url, transport)
        except Exception:  # noqa: BLE001 - a missing optional source is handled by the caller
            if transport is not None or i == tries - 1:
                return None
            time.sleep(0.5 * (i + 1))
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
    if base in STABLES | {WSOL} and quote and is_solana_address(quote) and quote not in STABLES | {WSOL}:
        return quote
    if base and is_solana_address(base):
        return base
    if quote and is_solana_address(quote):
        return quote
    return None


def resolve_ticker(ticker, get_transport=None):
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
        "dex": "https://api.dexscreener.com/latest/dex/tokens/" + mint,
        "gecko": "https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + mint + "/pools?page=1",
        "sol": "https://lite-api.jup.ag/price/v3?ids=" + WSOL,
    }
    out = {}
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = {k: ex.submit(_get, u, get_transport) for k, u in urls.items()}
        for k, f in futs.items():
            try:
                out[k] = f.result()
            except Exception:  # noqa: BLE001
                out[k] = None
    return out


def jup_prices(mints, get_transport=None):
    mints = [m for m in dict.fromkeys(mints) if m and is_solana_address(m)]
    if not mints:
        return {}
    j = _get("https://lite-api.jup.ag/price/v3?ids=" + ",".join(mints[:20]), get_transport)
    out = {}
    if isinstance(j, dict):
        for m in mints:
            v = j.get(m)
            if isinstance(v, dict) and _f(v.get("usdPrice")):
                out[m] = _f(v.get("usdPrice"))
    return out


# ---------------------------------------------------------------- pool list

def _dex_name(dex_id, labels):
    d = str(dex_id or "").lower()
    labs = [str(x).upper() for x in (labels or [])]
    names = {"pumpswap": "PumpSwap", "pumpfun": "pump.fun bonding curve", "pump-fun": "pump.fun bonding curve",
             "raydium": "Raydium", "meteora": "Meteora", "orca": "Orca", "meteoradbc": "Meteora bonding curve",
             "launchlab": "LaunchLab bonding curve"}
    name = names.get(d, clean_text(dex_id or "unknown", 20) or "unknown")
    if labs:
        name += " " + "/".join(clean_text(x, 10) for x in labs[:2])
    return name


def is_concentrated(dex_id, labels):
    labs = {str(x).upper() for x in (labels or [])}
    d = str(dex_id or "").lower()
    if any(k in lab for lab in labs for k in ("CLMM", "DLMM", "WHIRLPOOL")) or "WP" in labs:
        return True
    return any(k in d for k in ("dlmm", "clmm", "whirlpool"))


def is_curve(dex_id, market_type=None):
    return str(dex_id or "").lower() in CURVE_DEXES or str(market_type or "").lower() in CURVE_MARKET_TYPES


def collect_pools(mint, src):
    """Normalised pool list. Each: address, dex, labels, liq_usd, base, quote, quote_symbol, price_usd, source."""
    pools = []
    seen = set()
    dex = src.get("dex")
    pairs = (dex or {}).get("pairs") if isinstance(dex, dict) else None
    for p in pairs or []:
        if not isinstance(p, dict) or p.get("chainId") not in (None, "solana"):
            continue
        addr = p.get("pairAddress")
        base = (p.get("baseToken") or {}).get("address")
        quote = (p.get("quoteToken") or {}).get("address")
        if not addr or mint not in (base, quote) or addr in seen:
            continue
        seen.add(addr)
        coin_is_base = base == mint
        other = quote if coin_is_base else base
        other_sym = ((p.get("quoteToken") if coin_is_base else p.get("baseToken")) or {}).get("symbol")
        px = _f(p.get("priceUsd")) if coin_is_base else None
        pools.append({"address": addr, "dex": p.get("dexId"), "labels": p.get("labels") or [],
                      "liq_usd": _f((p.get("liquidity") or {}).get("usd")), "base": base, "quote": other,
                      "quote_symbol": other_sym, "coin_is_base": coin_is_base, "price_usd": px,
                      "mcap": _f(p.get("marketCap")) or _f(p.get("fdv")),
                      "name": ((p.get("baseToken") if coin_is_base else p.get("quoteToken")) or {}).get("name"),
                      "symbol": ((p.get("baseToken") if coin_is_base else p.get("quoteToken")) or {}).get("symbol"),
                      "source": "DexScreener"})
    if not pools:
        g = src.get("gecko")
        for p in (g or {}).get("data") or [] if isinstance(g, dict) else []:
            if not isinstance(p, dict):
                continue
            a = p.get("attributes") or {}
            rel = p.get("relationships") or {}
            addr = a.get("address")
            base = str(((rel.get("base_token") or {}).get("data") or {}).get("id") or "").split("_", 1)[-1]
            quote = str(((rel.get("quote_token") or {}).get("data") or {}).get("id") or "").split("_", 1)[-1]
            if not addr or mint not in (base, quote) or addr in seen:
                continue
            seen.add(addr)
            coin_is_base = base == mint
            other = quote if coin_is_base else base
            pools.append({"address": addr, "dex": ((rel.get("dex") or {}).get("data") or {}).get("id"), "labels": [],
                          "liq_usd": _f(a.get("reserve_in_usd")), "base": base, "quote": other,
                          "quote_symbol": None, "coin_is_base": coin_is_base,
                          "price_usd": _f(a.get("base_token_price_usd")) if coin_is_base else None,
                          "mcap": _f(a.get("market_cap_usd")) or _f(a.get("fdv_usd")), "name": None,
                          "symbol": None, "source": "GeckoTerminal"})
    rc = src.get("rugcheck")
    # RugCheck markets are only a last resort when neither DexScreener nor GeckoTerminal lists a pool: RugCheck's
    # lp USD figures are not comparable with DexScreener liquidity and can pick the wrong "main" pool (seen on BONK).
    if isinstance(rc, dict) and not pools:
        for mk in rc.get("markets") or []:
            if not isinstance(mk, dict):
                continue
            addr = mk.get("pubkey")
            if not addr or addr in seen or mint not in (mk.get("mintA"), mk.get("mintB")):
                continue
            seen.add(addr)
            lp = mk.get("lp") or {}
            liq = None
            if _f(lp.get("quoteUSD")) is not None or _f(lp.get("baseUSD")) is not None:
                liq = (_f(lp.get("quoteUSD")) or 0.0) + (_f(lp.get("baseUSD")) or 0.0)
            other = mk.get("mintB") if mk.get("mintA") == mint else mk.get("mintA")
            pools.append({"address": addr, "dex": mk.get("marketType"), "labels": [], "liq_usd": liq,
                          "base": mk.get("mintA"), "quote": other, "quote_symbol": KNOWN_QUOTES.get(other),
                          "coin_is_base": mk.get("mintA") == mint, "price_usd": None, "mcap": None, "name": None,
                          "symbol": None, "source": "RugCheck", "market_type": mk.get("marketType")})
    return pools


def pick_main(pools, pasted_pool=None):
    if pasted_pool:
        for p in pools:
            if p["address"] == pasted_pool:
                return p
    amm = [p for p in pools if not is_curve(p.get("dex"), p.get("market_type"))]
    base_side = [p for p in amm if p.get("coin_is_base")]
    cands = base_side or amm
    if not cands:
        cands = pools
    if not cands:
        return None
    return max(cands, key=lambda p: p.get("liq_usd") or 0.0)



# ---------------------------------------------------------------- quote tokens

SIDE_SHARE = 0.10          # side pools paired with other tokens are listed only above 10% of liquidity
LARGE_LIQ_USD = 1_000_000.0
LARGE_MCAP_USD = 20_000_000.0
BIG_HOLDERS = 50_000
MAX_QUOTE_CHECKS = 4
STOCK_TAGS = {"stocks", "xstocks", "equities", "backpack"}
STABLE_TAGS = {"stable", "stablecoin"}
LST_TAGS = {"lst", "original-lst"}
# Wrapped majors / large bridged assets whose mint authority belongs to the bridge. Never "risky" for that alone.
KNOWN_MAJORS = {
    "A7bdiYdS5GjqGFtxf17ppRHtDKPkkRqbKtR27dxvQXaS": "ZEC",
    "3NZ9JMVBmGAqocybic2c7LQCJScmgsAZ6vQqTDzcqmJh": "WBTC",
    "cbbtcf3aa214zXHbiAZQwf4122FBYbraNdFqgw4iMij": "cbBTC",
    "7vfCXTUXx5WJV5JADk17DUJ4ksgau7utNKj4b963voxs": "ETH",
    "J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn": "JitoSOL",
    "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So": "mSOL",
    "USD1ttGY1N17NEEHLmELoaybftRBUSErhqYiQzvEmuB": "USD1",
}


def sym_of(s, fallback=None):
    s = clean_text(str(s or "").strip(), 16)
    return s or fallback


def quote_info(qmint, get_transport=None):
    """Look up the paired token itself: Jupiter search, RugCheck report, DexScreener pools."""
    urls = {
        "jupiter": "https://lite-api.jup.ag/tokens/v2/search?query=" + qmint,
        "rugcheck": "https://api.rugcheck.xyz/v1/tokens/" + qmint + "/report",
        "dex": "https://api.dexscreener.com/latest/dex/tokens/" + qmint,
    }
    got = {}
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {k: ex.submit(_get, u, get_transport) for k, u in urls.items()}
        for k, f in futs.items():
            try:
                got[k] = f.result()
            except Exception:  # noqa: BLE001
                got[k] = None
    info = {"mint": qmint, "answered": False}
    j = got.get("jupiter")
    jt = {}
    if isinstance(j, list):
        jt = next((t for t in j if isinstance(t, dict) and t.get("id") == qmint), None) or {}
        info["answered"] = True
    tags = {str(x).lower() for x in (jt.get("tags") or [])}
    info["symbol"] = sym_of(jt.get("symbol"))
    info["name"] = clean_text(jt.get("name") or "", 40) or None
    info["verified"] = bool(jt.get("isVerified")) or "verified" in tags or "strict" in tags
    info["tags"] = sorted(tags)
    info["jup_liq"] = _f(jt.get("liquidity"))
    info["holders"] = jt.get("holderCount") if isinstance(jt.get("holderCount"), int) else None
    info["organic"] = _f(jt.get("organicScore"))
    info["mcap"] = _f(jt.get("mcap"))
    info["price"] = _f(jt.get("usdPrice"))
    info["stock"] = bool(tags & STOCK_TAGS)
    info["stable_tag"] = bool(tags & STABLE_TAGS)
    info["lst"] = bool(tags & LST_TAGS)
    rc = got.get("rugcheck")
    if isinstance(rc, dict) and rc:
        info["answered"] = True
        info["rugged"] = bool(rc.get("rugged"))
        info["risks"] = [clean_text(r.get("name") or "", 50) for r in (rc.get("risks") or []) if isinstance(r, dict)]
        info["rc_liq"] = _f(rc.get("totalMarketLiquidity"))
        ver = rc.get("verification") if isinstance(rc.get("verification"), dict) else {}
        if ver.get("jup_verified"):
            info["verified"] = True
        meta = rc.get("tokenMeta") if isinstance(rc.get("tokenMeta"), dict) else {}
        info["symbol"] = info["symbol"] or sym_of(meta.get("symbol"))
        info["name"] = info["name"] or (clean_text(meta.get("name") or "", 40) or None)
    else:
        info["rugged"] = None
        info["risks"] = []
    d = got.get("dex")
    ds_liq = None
    if isinstance(d, dict):
        info["answered"] = True
        vals = []
        for p in d.get("pairs") or []:
            if not isinstance(p, dict):
                continue
            base = (p.get("baseToken") or {}).get("address")
            quote = (p.get("quoteToken") or {}).get("address")
            if qmint not in (base, quote):
                continue
            v = _f((p.get("liquidity") or {}).get("usd"))
            if v is not None:
                vals.append(v)
            if not info["symbol"]:
                info["symbol"] = sym_of(((p.get("baseToken") if base == qmint else p.get("quoteToken")) or {})
                                        .get("symbol"))
        ds_liq = sum(vals) if vals else None
    info["ds_liq"] = ds_liq
    liqs = [x for x in (info.get("jup_liq"), ds_liq, info.get("rc_liq")) if x is not None]
    info["liquidity"] = max(liqs) if liqs else None
    info["known_major"] = qmint in KNOWN_MAJORS
    if not info["symbol"] and info["known_major"]:
        info["symbol"] = KNOWN_MAJORS[qmint]
    return info


def classify_quote(qmint, info):
    """normal | major | risky | unknown for the token a pool is paired with."""
    if qmint in KNOWN_QUOTES:
        return "normal"
    if not info or not info.get("answered"):
        return "major" if qmint in KNOWN_MAJORS else "unknown"
    if info.get("rugged"):
        return "risky"
    liq = info.get("liquidity")
    mcap = info.get("mcap")
    holders = info.get("holders")
    large = ((liq is not None and liq >= LARGE_LIQ_USD) or (mcap is not None and mcap >= LARGE_MCAP_USD)
             or (holders is not None and holders >= BIG_HOLDERS))
    if info.get("known_major"):
        return "major"
    if info.get("verified") and large:
        return "major"
    if info.get("stable_tag") and info.get("verified") and liq is not None and liq >= 250_000:
        return "major"
    return "risky"


def stable_note(info):
    """For a stablecoin other than USDC / USDT: price vs $1, as a note only."""
    if not info:
        return None
    sym = (info.get("symbol") or "").upper()
    looks_stable = info.get("stable_tag") or ("USD" in sym and sym not in ("USDC", "USDT"))
    if not looks_stable:
        return None
    p = info.get("price")
    if p is None:
        return "price unknown"
    return p


def quote_symbol_lookup(mint_q, get_transport=None):
    j = _get("https://lite-api.jup.ag/tokens/v2/search?query=" + mint_q, get_transport)
    if isinstance(j, list):
        for t in j:
            if isinstance(t, dict) and t.get("id") == mint_q and t.get("symbol"):
                return clean_text(str(t.get("symbol")).strip(), 12)
    return None


# ---------------------------------------------------------------- sell route

def jup_route(mint, decimals, price, get_transport=None):
    """Jupiter quote selling about $20 of the coin (at least 1 token) into SOL. Returns dict or None."""
    if not isinstance(decimals, int) or decimals < 0 or decimals > 18:
        decimals = 6
    tokens = 1.0
    if price and price > 0:
        tokens = max(1.0, 20.0 / price)
    raw = int(tokens * (10 ** decimals))
    raw = max(1, min(raw, 10 ** 18))
    url = ("https://lite-api.jup.ag/swap/v1/quote?inputMint=%s&outputMint=%s&amount=%d&slippageBps=100"
           % (mint, WSOL, raw))
    q = _get(url, get_transport)
    if not isinstance(q, dict) or not isinstance(q.get("routePlan"), list) or not q.get("routePlan"):
        return None
    hops = []
    cur = mint
    steps = [s for s in q["routePlan"] if isinstance(s, dict) and isinstance(s.get("swapInfo"), dict)]
    # Follow the chain from this mint; split routes are followed along the largest branch.
    used = set()
    for _ in range(len(steps)):
        cands = [(i, s) for i, s in enumerate(steps) if i not in used and s["swapInfo"].get("inputMint") == cur]
        if not cands:
            break
        i, s = max(cands, key=lambda x: _f(x[1].get("percent")) or 0.0)
        used.add(i)
        si = s["swapInfo"]
        hops.append({"label": clean_text(si.get("label") or "?", 24), "in": si.get("inputMint"),
                     "out": si.get("outputMint")})
        cur = si.get("outputMint")
        if cur == WSOL:
            break
    if not hops:
        return None
    return {"hops": hops, "first_out": hops[0]["out"], "ends_sol": hops[-1]["out"] == WSOL,
            "price_impact": _f(q.get("priceImpactPct"))}


def mint_decimals(info):
    try:
        data = (info or {}).get("data")
        if isinstance(data, dict):
            d = ((data.get("parsed") or {}).get("info") or {}).get("decimals")
            return d if isinstance(d, int) else None
    except Exception:  # noqa: BLE001
        return None
    return None


# ---------------------------------------------------------------- report

def _pool_liq(p):
    return p.get("liq_usd") or 0.0


def build_report(mint, addr, pasted, ticker, rpc_transport=None, get_transport=None, decimals=None):
    src = fetch_sources(mint, get_transport)
    rc = src.get("rugcheck") if isinstance(src.get("rugcheck"), dict) else {}
    jlist = src.get("jupiter") if isinstance(src.get("jupiter"), list) else []
    jt = next((t for t in jlist if isinstance(t, dict) and t.get("id") == mint), None) or {}
    pools = collect_pools(mint, src)
    if pasted and not any(p["address"] == pasted for p in pools):
        po = lookup_pair(pasted, get_transport)
        if po:
            base = (po.get("baseToken") or {}).get("address")
            quote = (po.get("quoteToken") or {}).get("address")
            pools.append({"address": pasted, "dex": po.get("dexId"), "labels": po.get("labels") or [],
                          "liq_usd": _f((po.get("liquidity") or {}).get("usd")), "base": base,
                          "quote": quote if base == mint else base, "quote_symbol": None,
                          "coin_is_base": base == mint, "price_usd": _f(po.get("priceUsd")), "mcap": None,
                          "name": None, "symbol": None, "source": "DexScreener"})
    own = [p for p in pools if p.get("coin_is_base")]
    quote_side = [p for p in pools if not p.get("coin_is_base")]
    pasted_quote_side = bool(pasted) and any(p["address"] == pasted and not p.get("coin_is_base") for p in pools)

    name = symbol = None
    for p in own or pools:
        name = name or p.get("name")
        symbol = symbol or p.get("symbol")
    meta = rc.get("tokenMeta") if isinstance(rc.get("tokenMeta"), dict) else {}
    name = name or jt.get("name") or meta.get("name")
    symbol = symbol or jt.get("symbol") or meta.get("symbol")
    price = None
    for p in sorted(own, key=_pool_liq, reverse=True):
        if p.get("price_usd"):
            price = p["price_usd"]
            break
    price = price or _f(jt.get("usdPrice")) or _f(rc.get("price"))

    rep = {
        "mint": mint, "input": addr, "pasted_pair": pasted, "pasted_quote_side": pasted_quote_side,
        "ticker": ticker, "name": clean_text(name or "", 40) or None, "symbol": sym_of(symbol),
        "price": price, "pool_count": len(own), "quote_side_pools": len(quote_side),
        "sources": {"dexscreener": isinstance(src.get("dex"), dict), "rugcheck": bool(rc),
                    "jupiter": bool(jlist), "geckoterminal": isinstance(src.get("gecko"), dict)},
        "cached": False,
    }
    if not own:
        rep["verdict"] = "could_not_check"
        rep["reason"] = "quote_side_only" if quote_side else "no_pools"
        rep["main"] = None
        return rep

    amm = [p for p in own if not is_curve(p.get("dex"), p.get("market_type"))]
    curves = [p for p in own if is_curve(p.get("dex"), p.get("market_type"))]
    total = sum(_pool_liq(p) for p in own)
    if amm:
        main = max(amm, key=_pool_liq)
        curve_only = False
    else:
        main = max(curves, key=_pool_liq)
        curve_only = True
    # A pool with no liquidity number at all: if every pool is 0, the largest is arbitrary; keep it but note it.
    # Bonding curves are usually paired with SOL, but some launchpad curves are paired with another token
    # (live: HARD's pump.fun curve is paired with MSTRx). Use the listed quote when there is one.
    qmint = (main.get("quote") or WSOL) if curve_only else main.get("quote")
    main_info = {
        "address": main["address"], "dex": _dex_name(main.get("dex"), main.get("labels")),
        "quote_mint": qmint, "quote_symbol": "SOL" if curve_only else sym_of(main.get("quote_symbol")),
        "liq_usd": main.get("liq_usd"), "curve": curve_only, "source": main.get("source"),
    }
    main_info["share"] = (_pool_liq(main) / total) if total > 0 else None

    # Side pools paired with something other than the main pool's quote.
    sides = {}
    for p in amm:
        if p is main:
            continue
        q = p.get("quote")
        if not q or q == qmint:
            continue
        e = sides.setdefault(q, {"quote_mint": q, "quote_symbol": sym_of(p.get("quote_symbol")), "liq_usd": 0.0,
                                 "pools": 0, "normal": q in KNOWN_QUOTES})
        e["liq_usd"] += _pool_liq(p)
        e["pools"] += 1
    side_list = sorted(sides.values(), key=lambda e: e["liq_usd"], reverse=True)
    for e in side_list:
        e["share"] = (e["liq_usd"] / total) if total > 0 else None
    meaningful = [e for e in side_list if e["share"] is not None and e["share"] > SIDE_SHARE]
    normal_share = sum(_pool_liq(p) for p in own if ((p.get("quote") or WSOL)
                                                    if is_curve(p.get("dex"), p.get("market_type"))
                                                    else p.get("quote")) in KNOWN_QUOTES)
    rep["normal_share"] = (normal_share / total) if total > 0 else None
    rep["total_liq"] = total if total > 0 else None

    # Quote token checks for the main quote and meaningful odd side quotes.
    to_check = []
    if qmint and qmint not in KNOWN_QUOTES:
        to_check.append(qmint)
    for e in meaningful:
        if not e["normal"] and e["quote_mint"] not in to_check:
            to_check.append(e["quote_mint"])
    infos = {}
    if to_check:
        with ThreadPoolExecutor(max_workers=MAX_QUOTE_CHECKS) as ex:
            futs = {q: ex.submit(quote_info, q, get_transport) for q in to_check[:MAX_QUOTE_CHECKS]}
            for q, f in futs.items():
                try:
                    infos[q] = f.result()
                except Exception:  # noqa: BLE001
                    infos[q] = None
    if qmint in KNOWN_QUOTES:
        main_info["kind"] = "normal"
        main_info["quote_info"] = None
    else:
        qi = infos.get(qmint)
        main_info["quote_info"] = qi
        main_info["kind"] = classify_quote(qmint, qi)
        if qi and qi.get("symbol"):
            main_info["quote_symbol"] = qi["symbol"]
        main_info["quote_symbol"] = sym_of(main_info.get("quote_symbol")) or short_addr_fallback(qmint)
    for e in side_list:
        qi = infos.get(e["quote_mint"])
        e["quote_info"] = qi
        e["kind"] = "normal" if e["normal"] else classify_quote(e["quote_mint"], qi)
        if qi and qi.get("symbol"):
            e["quote_symbol"] = qi["symbol"]
        e["quote_symbol"] = sym_of(e["quote_symbol"]) or KNOWN_QUOTES.get(e["quote_mint"]) \
            or short_addr_fallback(e["quote_mint"])
    rep["main"] = main_info
    rep["sides"] = side_list
    rep["meaningful_sides"] = meaningful

    route = jup_route(mint, decimals, price, get_transport)
    if route:
        fo = route["first_out"]
        route["first_symbol"] = KNOWN_QUOTES.get(fo)
        if not route["first_symbol"]:
            qi = infos.get(fo) or (quote_info(fo, get_transport) if fo else None)
            route["first_symbol"] = (qi or {}).get("symbol")
        if not route["first_symbol"]:
            route["first_symbol"] = short_addr_fallback(fo) if fo else None
        route["first_symbol"] = sym_of(route["first_symbol"])
        mids = []
        looked = 0
        for h in route["hops"][:-1]:
            o = h["out"]
            sym = KNOWN_QUOTES.get(o) or KNOWN_MAJORS.get(o) or (infos.get(o) or {}).get("symbol")
            if not sym and o and looked < 3:
                looked += 1
                sym = quote_symbol_lookup(o, get_transport)
            mids.append(sym or short_addr_fallback(o))
        route["mid_symbols"] = [sym_of(x) for x in mids]
    rep["route"] = route

    kind = main_info["kind"]
    odd_sides = [e for e in meaningful if not e["normal"]]
    if kind == "normal":
        rep["verdict"] = "mixed" if odd_sides else "normal"
    elif kind == "major":
        rep["verdict"] = "major"
    elif kind == "risky":
        rep["verdict"] = "risky"
    else:
        rep["verdict"] = "unknown_quote"
    return rep


def scan_token(addr, hint=None, rpc_transport=None, get_transport=None, use_cache=True, ticker=None):
    t0 = time.time()
    if ticker:
        addr = resolve_ticker(ticker, get_transport)
    kind, info = account_kind(addr, rpc_transport)
    mint, pasted = addr, None

    def as_pool():
        nonlocal mint, pasted
        pair_obj = lookup_pair(addr, get_transport)
        if pair_obj:
            coin = coin_from_pair(pair_obj)
            if coin:
                mint = coin
                pasted = pair_obj.get("pairAddress") or addr
                return
        raise NotToken("pool_unresolved")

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
    decimals = mint_decimals(info) if mint == addr else None
    if mint in STABLES:
        raise NotToken("quote")
    if mint != addr or kind != "mint":
        kind, info = account_kind(mint, rpc_transport)
        if kind == "rpc_failed":
            raise net.RpcError("RPC failed")
        if kind != "mint":
            raise NotToken("missing" if kind == "missing" else kind)
        decimals = mint_decimals(info)

    live = use_cache and get_transport is None and rpc_transport is None
    if live:
        with _cache_lock:
            hit = _cache.get((mint, pasted))
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            rep = dict(hit[1])
            rep["cached"] = True
            return rep

    rep = build_report(mint, addr, pasted, ticker, rpc_transport, get_transport, decimals)
    rep["elapsed_s"] = time.time() - t0
    if live and rep.get("verdict") != "could_not_check":
        with _cache_lock:
            _cache[(mint, pasted)] = (time.time(), dict(rep))
            if len(_cache) > 300:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:150]:
                    _cache.pop(k, None)
    return rep
