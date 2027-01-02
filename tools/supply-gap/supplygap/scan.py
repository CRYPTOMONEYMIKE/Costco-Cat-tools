"""Supply Gap Check scanner (read-only). Dec 31 2026.

Given a Solana token mint, a pool address, a $TICKER, or a DexScreener / Solscan / pump.fun / Birdeye link,
answers "how much of this coin's supply is not circulating yet?"

Steps:
1. Resolve the mint (Jupiter search for a $TICKER; a pool address is mapped to its coin with DexScreener).
2. Jupiter lite-api search: circSupply, totalSupply, mcap, fdv, launchpad.
3. Cross-check total supply on-chain (public Solana RPC getAccountInfo jsonParsed on the mint).
4. Fallback when Jupiter has no circulating supply: DexScreener marketCap / fdv ratio x on-chain total supply
   (labelled as an estimate).
5. Not circulating = total - circulating; percent of total. FDV / market cap ratio.

Sources (free, public, no Helius): Solana public RPC (Pocket, PublicNode, mainnet-beta), Jupiter lite, DexScreener.
Descriptive only, NFA. Missing data is "could not check", never "safe".
"""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import net
from .addresses import is_solana_address

SYSTEM = "11111111111111111111111111111111"
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
QUOTES = {WSOL, USDC, USDT}
DEX_PROGRAMS = {
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8", "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK", "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo", "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG", "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc",
}
SOME_PCT = 5.0     # 5% to 30% not circulating = SOME
MOST_PCT = 30.0    # over 30% not circulating = MOST
SUPPLY_DIFF_PCT = 1.0   # on-chain vs Jupiter total supply difference worth showing
CACHE_TTL_S = 120

LAUNCHPADS = {
    "pump.fun": "pump.fun", "pumpfun": "pump.fun", "pump": "pump.fun",
    "met-dbc": "Meteora Dynamic Bonding Curve", "meteora": "Meteora", "meteora_dbc": "Meteora Dynamic Bonding Curve",
    "letsbonk.fun": "LetsBonk.fun", "letsbonk": "LetsBonk.fun", "bonk": "LetsBonk.fun",
    "raydium-launchlab": "Raydium LaunchLab", "launchlab": "Raydium LaunchLab", "raydium_launchlab": "Raydium LaunchLab",
    "bags": "Bags", "bags.fm": "Bags", "moonshot": "Moonshot", "believe": "Believe", "boop": "boop",
    "jup-studio": "Jupiter Studio", "ember": "Ember",
}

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
    """Sanitize hostile metadata text: drop control / invisible chars, neutralise @ and links, truncate."""
    import re
    s = str(s or "")
    s = "".join(ch for ch in s if ch.isprintable() and ch not in "\u200b\u200c\u200d\u2060\ufeff")
    s = s.replace("@", "(at)")
    # Dec 31 2026 fix check (Claude M4): Telegram auto-links bare domains, t.me/ paths and any-case schemes, so break
    # every scheme, dot, slash and colon in metadata (one-dot leader / division slash / ratio look the same).
    s = re.sub(r"(?i)\b([a-z][a-z0-9+.-]{0,20}):/+", lambda m: m.group(1).lower().replace("t", "x", 2) + "[:]//", s)
    s = s.replace(".", "\u2024").replace("/", "\u2215").replace(":", "\u2236").replace("\\", "\u29f5")
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > limit:
        s = s[:limit - 1] + "\u2026"
    return s


def launchpad_name(v):
    if isinstance(v, str) and v.lower() not in ("unknown", "none", ""):
        return LAUNCHPADS.get(v.lower(), clean_text(v, 30))
    return None


# ---------------------------------------------------------------- network helpers

def _rpc_each(method, params, rpc_transport, accept):
    if rpc_transport is not None:
        return rpc_transport(method, params)
    last = None
    fallback = None
    for url in net.rpc_endpoints():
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
    # fix check L1: a null account from one endpoint is not final; try the others first
    res = _rpc_each("getAccountInfo", [addr, {"encoding": "jsonParsed"}], rpc_transport,
                    lambda r: isinstance(r, dict) and r.get("value") is not None)
    v = res.get("value") if isinstance(res, dict) else None
    return v if isinstance(v, dict) else None


def kind_of(v):
    """mint | token_account | pool | wallet | program | missing."""
    if not v:
        return "missing"
    owner = v.get("owner")
    data = v.get("data")
    if isinstance(data, dict):
        t = (data.get("parsed") or {}).get("type")
        if t == "mint":
            return "mint"
        if t == "account":
            return "token_account"
    if owner in DEX_PROGRAMS:
        return "pool"
    if v.get("executable"):
        return "program"
    if owner == SYSTEM:
        return "wallet"
    return "program"


def mint_supply(info):
    """(ui supply, decimals, token program) from a jsonParsed mint account, or (None, None, None)."""
    try:
        data = info.get("data")
        parsed = data.get("parsed") if isinstance(data, dict) else None
        mi = parsed.get("info") if isinstance(parsed, dict) else None
        amount = int(str(mi.get("supply")))
        dec = int(mi.get("decimals"))
        if amount < 0 or dec < 0 or dec > 18:
            return None, None, None
        return amount / (10 ** dec), dec, data.get("program")
    except (AttributeError, TypeError, ValueError):
        return None, None, None


def _get(url, transport, tries=3):
    for i in range(tries):
        try:
            return net.http_get_json(url, transport)
        except Exception:  # noqa: BLE001 - a missing optional source is handled by the caller
            if transport is not None or i == tries - 1:
                return None
            time.sleep(0.6 * (i + 1))
    return None


def fetch_sources(mint, get_transport=None):
    urls = {
        "jup": "https://lite-api.jup.ag/tokens/v2/search?query=" + mint,
        "dex": "https://api.dexscreener.com/token-pairs/v1/solana/" + mint,
    }
    with ThreadPoolExecutor(2) as ex:
        futs = {k: ex.submit(_get, u, get_transport) for k, u in urls.items()}
        return {k: f.result() for k, f in futs.items()}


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
    import urllib.parse
    j = _get("https://lite-api.jup.ag/tokens/v2/search?query=" + urllib.parse.quote(ticker), get_transport)
    if not isinstance(j, list):
        raise TickerProblem("lookup_failed", ticker)
    same = [t for t in j if isinstance(t, dict) and str(t.get("symbol") or "").lstrip("$").lower() == ticker.lower()
            and is_solana_address(str(t.get("id") or ""))]
    if not same:
        raise TickerProblem("not_found", ticker)
    same.sort(key=lambda t: _f(t.get("liquidity")) or 0.0, reverse=True)
    verified = [t for t in same if t.get("isVerified") or "verified" in (t.get("tags") or [])]
    if len(same) == 1:
        return same[0]["id"]
    if len(verified) == 1 and verified[0] is same[0]:
        return verified[0]["id"]
    second = _f(same[1].get("liquidity")) or 0.0
    top = _f(same[0].get("liquidity")) or 0.0
    if top >= 10000 and top >= 20 * max(second, 1.0):
        return same[0]["id"]
    raise TickerProblem("ambiguous", ticker, [(t["id"], str(t.get("symbol") or ""), _f(t.get("liquidity")))
                                              for t in same[:4]])


def dex_best(dex, mint):
    """Highest-liquidity DexScreener pair where this mint is the base token."""
    pairs = dex if isinstance(dex, list) else []
    best = None
    for p in pairs:
        if not isinstance(p, dict) or (p.get("baseToken") or {}).get("address") != mint:
            continue
        liq = _f((p.get("liquidity") or {}).get("usd")) or 0.0
        if best is None or liq > best[0]:
            best = (liq, p)
    return best[1] if best else None


def tier_for(pct):
    if pct is None:
        return "unknown"
    if pct < SOME_PCT:
        return "all"
    if pct <= MOST_PCT:
        return "some"
    return "most"


def analyze(mint, src, chain_supply, chain_program=None):
    jlist = src.get("jup") if isinstance(src.get("jup"), list) else []
    jup = next((t for t in jlist if isinstance(t, dict) and t.get("id") == mint), None) or {}
    pair = dex_best(src.get("dex"), mint)

    symbol = jup.get("symbol") or ((pair or {}).get("baseToken") or {}).get("symbol")
    name = jup.get("name") or ((pair or {}).get("baseToken") or {}).get("name")
    jup_total = _f(jup.get("totalSupply"))
    circ = _f(jup.get("circSupply"))
    if circ is not None and circ <= 0:
        circ = None   # fix check L2: zero / negative circulating supply is not credible data
    mcap = _f(jup.get("mcap"))
    fdv = _f(jup.get("fdv"))
    notes = []

    total = chain_supply if chain_supply and chain_supply > 0 else None
    total_basis = "on-chain" if total else None
    if total is None and jup_total and jup_total > 0:
        total, total_basis = jup_total, "jupiter"
    supply_mismatch = False
    if chain_supply and jup_total and chain_supply > 0:
        if abs(chain_supply - jup_total) / chain_supply * 100.0 > SUPPLY_DIFF_PCT:
            supply_mismatch = True

    circ_basis = "jupiter" if circ is not None else None
    dex_mcap = _f((pair or {}).get("marketCap"))
    dex_fdv = _f((pair or {}).get("fdv"))
    if circ is None and total and dex_mcap and dex_fdv and dex_fdv > 0:
        ratio = dex_mcap / dex_fdv
        # fix check M2: DexScreener reports marketCap == fdv when it has no separate circulating figure, so a ratio
        # of (about) 1 is missing data, not proof that everything circulates. Use only a clearly lower ratio.
        if ratio >= 0.98:
            notes.append("dex_mcap_equals_fdv")
        elif 0 < ratio < 0.98:
            circ = total * min(ratio, 1.0)
            circ_basis = "dexscreener"
            notes.append("circ_from_dexscreener")
    if mcap is None and dex_mcap:
        mcap = dex_mcap
    if fdv is None and dex_fdv:
        fdv = dex_fdv

    if supply_mismatch and circ_basis == "jupiter" and jup_total and jup_total > 0:
        # fix check M5: on-chain and Jupiter totals disagree; Jupiter's circulating figure belongs to Jupiter's own
        # total, so work the gap out from ONE consistent source and label it.
        total, total_basis = jup_total, "jupiter_mismatch"
    pct = None
    not_circ = None
    if total and circ is not None and circ >= 0:
        if circ > total:
            if (circ - total) / total * 100.0 <= SUPPLY_DIFF_PCT:
                circ = total
            else:
                notes.append("circ_above_total")
        if "circ_above_total" not in notes:
            not_circ = max(0.0, total - circ)
            pct = not_circ / total * 100.0
    fdv_ratio = None
    if mcap and fdv and mcap > 0:
        fdv_ratio = fdv / mcap

    return {
        "symbol": clean_text(symbol, 16) if symbol else None,
        "name": clean_text(name, 40) if name else None,
        "launchpad": launchpad_name(jup.get("launchpad")),
        "total": total, "total_basis": total_basis, "chain_supply": chain_supply, "jup_total": jup_total,
        "supply_mismatch": supply_mismatch, "chain_program": chain_program,
        "circ": circ, "circ_basis": circ_basis, "not_circ": not_circ, "pct": pct,
        "mcap": mcap, "fdv": fdv, "fdv_ratio": fdv_ratio,
        "notes": notes, "sources": {"jupiter": bool(jup), "dexscreener": bool(pair), "rpc": chain_supply is not None},
        # fix check M5: while the two total supplies disagree, never show a confident green verdict
        "verdict": ("unknown" if supply_mismatch and tier_for(pct) == "all" else tier_for(pct)),
    }


def _jup_exact(src, mint):
    jlist = src.get("jup") if isinstance(src.get("jup"), list) else []
    return any(isinstance(t, dict) and t.get("id") == mint for t in jlist)


def _scan_without_rpc(addr, t0, get_transport=None, ticker=None):
    """fix check M3: every RPC endpoint failed. Accept the address as a coin only when Jupiter returns an exact id
    match (directly, or for the coin of a DexScreener pool), then use Jupiter's total supply, labelled as such."""
    mint, pasted = addr, None
    src = fetch_sources(mint, get_transport)
    if not _jup_exact(src, mint):
        p = lookup_pair(addr, get_transport)
        coin = coin_from_pair(p) if p else None
        if not coin:
            raise RuntimeError("rpc failed and Jupiter has no exact match")
        mint, pasted = coin, p.get("pairAddress") or addr
        src = fetch_sources(mint, get_transport)
        if not _jup_exact(src, mint):
            raise RuntimeError("rpc failed and Jupiter has no exact match")
    if mint in QUOTES and mint != WSOL:
        raise NotToken("quote")
    rep = analyze(mint, src, None, None)
    rep["notes"] = list(rep.get("notes") or []) + ["rpc_failed"]
    rep.update({"mint": mint, "input": addr, "pasted_pair": pasted, "ticker": ticker,
                "elapsed_s": time.time() - t0, "cached": False})
    return rep


def scan_token(addr, hint=None, rpc_transport=None, get_transport=None, use_cache=True, ticker=None):
    t0 = time.time()
    if ticker:
        addr = resolve_ticker(ticker, get_transport)
    try:
        info = account_info(addr, rpc_transport)
    except Exception:  # noqa: BLE001 - fix check M3: RPC down is not "missing"; fall back to Jupiter below
        return _scan_without_rpc(addr, t0, get_transport, ticker)
    kind = kind_of(info)
    mint, pasted = addr, None

    def as_pool():
        nonlocal mint, pasted
        p = lookup_pair(addr, get_transport)
        coin = coin_from_pair(p) if p else None
        if not coin:
            raise NotToken("pool_unresolved")
        mint = coin
        pasted = p.get("pairAddress") or addr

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
    if mint in QUOTES and mint != WSOL:
        raise NotToken("quote")
    if mint != addr or kind != "mint":
        info = account_info(mint, rpc_transport)
        kind = kind_of(info)
        if kind != "mint":
            raise NotToken("missing" if kind == "missing" else kind)

    live = get_transport is None and rpc_transport is None
    if use_cache and live:
        with _cache_lock:
            hit = _cache.get(mint)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            rep = dict(hit[1])
            rep.update({"cached": True, "input": addr, "pasted_pair": pasted, "ticker": ticker})
            return rep

    chain_supply, _dec, prog = mint_supply(info)
    src = fetch_sources(mint, get_transport)
    if not any(src.get(k) for k in ("dex", "jup")) and chain_supply is None:
        raise RuntimeError("all data sources failed")
    rep = analyze(mint, src, chain_supply, prog)
    rep.update({
        "mint": mint, "input": addr, "pasted_pair": pasted, "ticker": ticker,
        "elapsed_s": time.time() - t0, "cached": False,
    })
    if use_cache and live and rep.get("verdict") != "unknown":
        with _cache_lock:
            _cache[mint] = (time.time(), dict(rep))
            if len(_cache) > 500:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:250]:
                    _cache.pop(k, None)
    return rep
