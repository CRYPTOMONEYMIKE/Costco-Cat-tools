"""Pool Cash Check scanner (read-only).

Given a Solana token mint, a pool address, a $TICKER, or a DexScreener / Solscan / pump.fun link, answers
"how much real cash (SOL, USDC or the other quote token) is actually sitting in this coin's pool?"

A chart's "Liquidity $89,000" counts both sides of the pool: the coin itself plus the money. The money a seller
can actually get out is the quote side (SOL / USDC / other quote token) in the pool vaults.

Data (free, public only):
1. Pools: DexScreener token pairs (main pool = largest liquidity.usd where this mint is the base token, the same
   rule as /paircheck). If DexScreener has no pairs yet, GeckoTerminal token pools. RugCheck markets as a last
   resort (and for bonding-curve coins).
2. Vaults: token accounts owned by the pool (PumpSwap, Raydium CLMM, Meteora DLMM / DAMM, Orca) via
   getTokenAccountsByOwner for SPL Token and Token-2022, mainnet-beta first. Raydium AMM v4 / CPMM vaults are owned
   by a pool authority, so fall back to RugCheck markets[].liquidityA / liquidityB read with getMultipleAccounts.
3. Prices: Jupiter price/v3 for SOL and other quote tokens, USDC / USDT = $1, coin price from DexScreener /
   Jupiter / RugCheck.
4. Displayed liquidity: DexScreener main pool, DexScreener all pools, RugCheck totalMarketLiquidity, Jupiter
   liquidity, compared with the on-chain vault value. Vault balances win over any site.
5. Bonding curve: pump.fun curve accounts (owner 6EF8...) hold the SOL; the lamports above rent are the real SOL.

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

NONE_USD = 1000.0        # quote side under $1,000 = almost no cash
THIN_USD = 10000.0       # quote side under $10,000 = thin cash
LOW_SHARE = 0.30         # constant-product pool whose cash share is under 30% = most "liquidity" is the coin
SITE_OFF_RATIO = 5.0     # a displayed number 5x away from the vault value = that site is off
MAX_SIDE_POOLS = 4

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


# ---------------------------------------------------------------- vaults

def rc_market(rc, pool):
    if not isinstance(rc, dict):
        return None
    for mk in rc.get("markets") or []:
        if isinstance(mk, dict) and mk.get("pubkey") == pool:
            return mk
    return None


def read_pool_vaults(pool, mint, rc, rpc_transport=None):
    """Return (vaults, how). vaults: list of {address, mint, amount}. how: pool-owned | rugcheck | None."""
    owned = pool_owned_vaults(pool, rpc_transport)
    if owned and any(v["mint"] == mint for v in owned) and any(v["mint"] != mint for v in owned):
        return owned, "pool-owned"
    mk = rc_market(rc, pool)
    if mk:
        rv = read_vault_accounts([mk.get("liquidityA"), mk.get("liquidityB")], rpc_transport)
        if rv and any(v["mint"] == mint for v in rv):
            return rv, "rugcheck"
    if owned:
        return owned, "pool-owned"
    return None, None


def split_vaults(vaults, mint, prefer_quote=None):
    coin = 0.0
    others = {}
    for v in vaults or []:
        if v["mint"] == mint:
            coin += v["amount"] or 0.0
        else:
            others[v["mint"]] = others.get(v["mint"], 0.0) + (v["amount"] or 0.0)
    return coin, others


def curve_sol(pool, rpc_transport=None):
    """Real SOL held by a pump.fun bonding-curve account (lamports above its rent), or None."""
    try:
        v = account_info(pool, rpc_transport, encoding="base64")
    except net.RpcError:
        return None
    if not v or v.get("owner") != PUMP_CURVE_PROGRAM:
        return None
    lamports = v.get("lamports")
    data = v.get("data")
    size = 0
    try:
        import base64
        if isinstance(data, list) and data:
            size = len(base64.b64decode(data[0]))
    except Exception:  # noqa: BLE001
        size = 0
    if not isinstance(lamports, int):
        return None
    rent = (128 + size) * 6960
    return max(0.0, (lamports - rent) / 1e9)


# ---------------------------------------------------------------- report

def _price_of(mint_q, prices, sol_price):
    if mint_q in STABLES:
        return 1.0
    if mint_q == WSOL:
        return sol_price
    return prices.get(mint_q)


def quote_symbol_lookup(mint_q, get_transport=None):
    j = _get("https://lite-api.jup.ag/tokens/v2/search?query=" + mint_q, get_transport)
    if isinstance(j, list):
        for t in j:
            if isinstance(t, dict) and t.get("id") == mint_q and t.get("symbol"):
                return clean_text(t.get("symbol"), 12)
    return None


def analyse_pool(pool, mint, rc, rpc_transport, prices, sol_price, coin_price):
    """Read one pool's vaults and compute coin side / quote side. Mutates nothing."""
    out = {"address": pool["address"], "dex": _dex_name(pool.get("dex"), pool.get("labels")),
           "concentrated": is_concentrated(pool.get("dex"), pool.get("labels")),
           "curve": is_curve(pool.get("dex"), pool.get("market_type")), "read": False}
    if out["curve"]:
        sol = curve_sol(pool["address"], rpc_transport)
        out["curve_sol"] = sol
        if sol is not None and sol_price:
            out.update({"read": True, "quote_mint": WSOL, "quote_symbol": "SOL", "quote_amount": sol,
                        "quote_usd": sol * sol_price, "coin_amount": None, "coin_usd": None, "how": "curve"})
        return out
    vaults, how = read_pool_vaults(pool["address"], mint, rc, rpc_transport)
    if vaults is None:
        return out
    coin_amt, others = split_vaults(vaults, mint)
    qmint = None
    if prefer_ok(pool.get("quote"), others):
        qmint = pool.get("quote")
    elif others:
        def val(m):
            p = _price_of(m, prices, sol_price)
            return others[m] * p if p else 0.0
        qmint = max(others, key=lambda m: (val(m), others[m]))
    elif pool.get("quote"):
        qmint = pool.get("quote")
    out["how"] = how
    out["read"] = True
    out["coin_amount"] = coin_amt
    out["coin_usd"] = coin_amt * coin_price if coin_price else None
    out["quote_mint"] = qmint
    out["quote_amount"] = others.get(qmint, 0.0) if qmint else 0.0
    qp = _price_of(qmint, prices, sol_price) if qmint else None
    out["quote_price"] = qp
    out["quote_usd"] = out["quote_amount"] * qp if qp is not None else None
    out["quote_symbol"] = KNOWN_QUOTES.get(qmint) or clean_text(pool.get("quote_symbol") or "", 12) or None
    out["other_quotes"] = [m for m in others if m != qmint]
    out["vault_count"] = len(vaults)
    return out


def prefer_ok(q, others):
    return bool(q) and q in others


def decide(rep):
    """Set verdict and flags on the report."""
    main = rep.get("main") or {}
    rep["site_off"] = []
    if main.get("curve"):
        rep["verdict"] = "curve"
        return rep
    if not main.get("read") or main.get("quote_usd") is None:
        rep["verdict"] = "could_not_check"
        return rep
    q = main["quote_usd"]
    coin_usd = main.get("coin_usd")
    total = (coin_usd or 0.0) + q if coin_usd is not None else None
    rep["vault_total_usd"] = total
    rep["cash_share"] = (q / total) if total else None
    # Compare displayed liquidity with the vault value of the main pool (and all pools where the site sums pools).
    if total and total > 0:
        all_total = rep.get("all_vault_total_usd") or total
        # Site totals (all pools) are only comparable when every pool's vaults were read.
        complete = rep.get("all_pools_read", False)
        for name, val, ref in (("DexScreener (main pool)", rep.get("ds_main_liq"), total),
                               ("DexScreener (all pools)", rep.get("ds_all_liq") if complete else None, all_total),
                               ("RugCheck", rep.get("rc_liq"), all_total),
                               ("Jupiter", rep.get("jup_liq"), all_total)):
            if val is None:
                continue
            # A site total far BELOW the main pool's vaults alone is off even if some side pools were not read.
            if not complete and name != "DexScreener (main pool)" and val > 0 and val > total / SITE_OFF_RATIO:
                continue
            if val <= 0:
                if ref >= 5000:
                    rep["site_off"].append((name, val, ref, "low"))
                continue
            ratio = val / ref if ref else None
            if ratio is None:
                continue
            if ratio >= SITE_OFF_RATIO or ratio <= 1.0 / SITE_OFF_RATIO:
                rep["site_off"].append((name, val, ref, "high" if ratio > 1 else "low"))
    mcap = rep.get("mcap")
    rep["cash_vs_mcap"] = (q / mcap) if mcap else None
    share = rep.get("cash_share")
    if q < NONE_USD:
        rep["verdict"] = "no_cash"
    elif q < THIN_USD or (share is not None and share < LOW_SHARE and not main.get("concentrated")):
        rep["verdict"] = "thin"
    elif rep["site_off"]:
        rep["verdict"] = "thin"
        rep["thin_reason"] = "site"
    else:
        rep["verdict"] = "real_cash"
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
    if mint in STABLES:
        raise NotToken("quote")
    if mint != addr or kind != "mint":
        kind, info = account_kind(mint, rpc_transport)
        if kind == "rpc_failed":
            raise net.RpcError("RPC failed")
        if kind != "mint":
            raise NotToken("missing" if kind == "missing" else kind)

    live = use_cache and get_transport is None and rpc_transport is None
    if live:
        with _cache_lock:
            hit = _cache.get((mint, pasted))
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            rep = dict(hit[1])
            rep["cached"] = True
            return rep

    rep = build_report(mint, addr, pasted, ticker, rpc_transport, get_transport)
    rep["elapsed_s"] = time.time() - t0
    if live and rep.get("verdict") != "could_not_check":
        with _cache_lock:
            _cache[(mint, pasted)] = (time.time(), dict(rep))
            if len(_cache) > 300:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:150]:
                    _cache.pop(k, None)
    return rep


def build_report(mint, addr, pasted, ticker, rpc_transport=None, get_transport=None):
    src = fetch_sources(mint, get_transport)
    rc = src.get("rugcheck") if isinstance(src.get("rugcheck"), dict) else {}
    jlist = src.get("jupiter") if isinstance(src.get("jupiter"), list) else []
    jt = next((t for t in jlist if isinstance(t, dict) and t.get("id") == mint), None) or {}
    pools = collect_pools(mint, src)
    # A pasted pool address that DexScreener's pair lookup resolved but that is not in the token list.
    if pasted and not any(p["address"] == pasted for p in pools):
        po = lookup_pair(pasted, get_transport)
        if po:
            base = (po.get("baseToken") or {}).get("address")
            pools.append({"address": pasted, "dex": po.get("dexId"), "labels": po.get("labels") or [],
                          "liq_usd": _f((po.get("liquidity") or {}).get("usd")), "base": base,
                          "quote": (po.get("quoteToken") or {}).get("address") if base == mint
                          else base, "quote_symbol": None, "coin_is_base": base == mint,
                          "price_usd": _f(po.get("priceUsd")), "mcap": None, "name": None, "symbol": None,
                          "source": "DexScreener"})
    main_pool = pick_main(pools, pasted)
    sol_price = None
    sp = src.get("sol")
    if isinstance(sp, dict) and isinstance(sp.get(WSOL), dict):
        sol_price = _f(sp[WSOL].get("usdPrice"))
    coin_price = None
    price_src = None
    for p in pools:
        if p.get("price_usd"):
            coin_price, price_src = p["price_usd"], p["source"]
            if main_pool and p is main_pool:
                break
    if main_pool and main_pool.get("price_usd"):
        coin_price, price_src = main_pool["price_usd"], main_pool["source"]
    if coin_price is None and _f(jt.get("usdPrice")):
        coin_price, price_src = _f(jt.get("usdPrice")), "Jupiter"
    if coin_price is None and _f(rc.get("price")):
        coin_price, price_src = _f(rc.get("price")), "RugCheck"
    if sol_price is None and coin_price is None:
        pass

    name = symbol = None
    for p in pools:
        name = name or p.get("name")
        symbol = symbol or p.get("symbol")
    meta = rc.get("tokenMeta") if isinstance(rc.get("tokenMeta"), dict) else {}
    name = name or jt.get("name") or meta.get("name")
    symbol = symbol or jt.get("symbol") or meta.get("symbol")

    # Prices for quote tokens other than SOL / stables.
    q_mints = {p.get("quote") for p in pools if p.get("quote") and p.get("quote") not in STABLES | {WSOL}}
    prices = jup_prices(sorted(q_mints), get_transport) if q_mints else {}

    main = None
    fallback_note = None
    if main_pool:
        order = [main_pool]
        if not pasted:
            rest = [p for p in pools if p is not main_pool and not is_curve(p.get("dex"), p.get("market_type"))]
            order += sorted(rest, key=lambda p: p.get("liq_usd") or 0.0, reverse=True)[:3]
        for i, cand in enumerate(order):
            main = analyse_pool(cand, mint, rc, rpc_transport, prices, sol_price, coin_price)
            main["liq_usd"] = cand.get("liq_usd")
            main["source"] = cand.get("source")
            if main.get("curve") or (main.get("read") and main.get("quote_usd") is not None):
                if i > 0:
                    fallback_note = main_pool["address"]
                main_pool = cand
                break
        if not main.get("quote_symbol") and main.get("quote_mint") and main["quote_mint"] not in KNOWN_QUOTES:
            main["quote_symbol"] = quote_symbol_lookup(main["quote_mint"], get_transport)

    # Side pools: cash across all AMM pools.
    side = []
    amm_pools = [p for p in pools if not is_curve(p.get("dex"), p.get("market_type"))]
    if main_pool and not is_curve(main_pool.get("dex"), main_pool.get("market_type")):
        rest_pools = [p for p in amm_pools if p["address"] != main_pool["address"]]
        others = sorted(rest_pools, key=lambda p: p.get("liq_usd") or 0.0, reverse=True)[:MAX_SIDE_POOLS]
        all_read = len(others) == len(rest_pools)
        for p in others:
            side.append(analyse_pool(p, mint, rc, rpc_transport, prices, sol_price, coin_price))
    all_quote = None
    all_total = None
    if main and main.get("quote_usd") is not None and not main.get("curve"):
        all_quote = main["quote_usd"] + sum(s["quote_usd"] for s in side if s.get("quote_usd") is not None)
        if main.get("coin_usd") is not None:
            all_total = main["coin_usd"] + main["quote_usd"] + sum(
                (s.get("coin_usd") or 0.0) + (s.get("quote_usd") or 0.0) for s in side if s.get("read"))
        if any(not s.get("read") or s.get("quote_usd") is None for s in side):
            all_read = False
    else:
        all_read = False

    ds_pairs = [p for p in pools if p["source"] == "DexScreener"]
    ds_all = sum(p["liq_usd"] for p in ds_pairs if p.get("liq_usd") is not None) if ds_pairs else None
    rep = {
        "mint": mint, "input": addr, "pasted_pair": pasted, "ticker": ticker,
        "name": clean_text(name or "", 40) or None, "symbol": clean_text(symbol or "", 16) or None,
        "price": coin_price, "price_src": price_src, "sol_price": sol_price,
        "mcap": _f(jt.get("mcap")) or (main_pool or {}).get("mcap"),
        "main": main, "side": side, "pool_count": len(amm_pools),
        "all_quote_usd": all_quote, "all_vault_total_usd": all_total, "all_pools_read": all_read,
        "ds_main_liq": (main_pool or {}).get("liq_usd") if (main_pool or {}).get("source") == "DexScreener" else None,
        "ds_all_liq": ds_all,
        "rc_liq": _f(rc.get("totalMarketLiquidity")) if rc else None,
        "jup_liq": _f(jt.get("liquidity")),
        "sources": {"dexscreener": isinstance(src.get("dex"), dict), "rugcheck": bool(rc),
                    "jupiter": bool(jlist), "geckoterminal": isinstance(src.get("gecko"), dict)},
        "cached": False, "fallback_from": fallback_note,
    }
    if main is None:
        rep["verdict"] = "could_not_check"
        rep["site_off"] = []
        return rep
    return decide(rep)
