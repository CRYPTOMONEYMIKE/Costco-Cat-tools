"""Holder Breadth Check scanner (read-only).

Given a Solana token mint, a pool address, a $TICKER, or a DexScreener / Solscan / pump.fun link, answers
"does the holder count mean a real crowd, or is it dust / a few big wallets?"

Data (free, public only):
1. Holder count: GeckoTerminal token info holders.count, Jupiter lite holderCount, RugCheck totalHolders.
   GeckoTerminal and Jupiter usually agree; RugCheck often counts more token accounts. The range is shown.
2. Distribution: GeckoTerminal holders.distribution_percentage (top_10, 11_20, 21_40, rest).
3. Top holders: RugCheck topHolders (20). Pools, AMM vaults, lockers and burn addresses are labelled with
   RugCheck knownAccounts / markets / lockers plus well-known burn and exchange wallets, and left out of the
   "real holder" ranking. Exchange wallets are labelled and kept (they hold coins for many users).
4. Dust: USD value of each top holder (DexScreener price, else Jupiter, else RugCheck). Under ~$5 = dust.
   For the wider base: the "rest" share (everyone outside the top 40) spread over the remaining holders.
5. Side note only: Jupiter organicScore / organicScoreLabel. Coin age from Jupiter / DexScreener / RugCheck.

Solana RPC (mainnet-beta, Pocket, PublicNode) is used only to tell a mint from a pool / wallet. Helius and
Birdeye are not needed. Information only.
"""
import re
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from . import net
from .addresses import is_solana_address
from .ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM

SYSTEM = "11111111111111111111111111111111"
TOKEN_PROGRAMS = {SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM}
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
CACHE_TTL_S = 120

DUST_USD = 5.0
NEW_COIN_S = 24 * 3600          # coins younger than this are never called padded
DISAGREE_RATIO = 1.5           # highest / lowest holder count at or above this = sources disagree
MANY_HOLDERS = 500
FEW_HOLDERS = 100
SPREAD_TOP10 = 35.0            # top 10 real holders under this % = spread out
HEAVY_TOP10 = 50.0             # top 10 real holders at or above this % = top-heavy
NEARLY_ALL_TOP10 = 80.0        # top 10 real holders at or above this % = nearly everything
NEARLY_ALL_TOP1 = 50.0
PADDED_TOP10 = 70.0
PADDED_REST = 10.0             # "rest" (outside top 40) share at or below this % with many holders
PADDED_AVG_REST_USD = 5.0
DUST_TOP_SHARE = 0.5           # half or more of the listed top holders worth under $5

WELL_KNOWN = {
    "11111111111111111111111111111111": {"name": "Burn / System Program", "type": "BURN"},
    "1nc1nerator11111111111111111111111111111111": {"name": "Incinerator Burn", "type": "BURN"},
    "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM": {"name": "Binance", "type": "EXCHANGE"},
    "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9": {"name": "Binance", "type": "EXCHANGE"},
    "H8sMJSCQxfKiFTCfDR3DUMLPwcRbM61LGFJ8N4dK3WjS": {"name": "Coinbase", "type": "EXCHANGE"},
    "2AQdpHJ2JpcEgPiATUXjQxA8QmafFegfQwSLWSprPicm": {"name": "Coinbase", "type": "EXCHANGE"},
}
EXCLUDE_TYPES = {"AMM", "LOCKER", "LOCK", "BURN", "VAULT"}
_INFRA_NAME = re.compile(r"(pool|locker|amm|burn|vault|raydium|orca|meteora)")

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
    return "%s…%s" % (value[:4], value[-4:])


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


def account_info(addr, rpc_transport=None, encoding="jsonParsed"):
    res = _rpc_each("getAccountInfo", [addr, {"encoding": encoding}], rpc_transport, lambda r: True)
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
    if base in QUOTES and quote and is_solana_address(quote) and quote not in QUOTES:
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



# ---------------------------------------------------------------- labels

def clean_text(s, limit=60):
    """Sanitize hostile text: drop control / invisible chars, neutralise @ and links, truncate."""
    s = str(s or "")
    s = "".join(ch for ch in s if ch.isprintable() and ch not in "\u200b\u200c\u200d\u2060\ufeff")
    s = s.replace("@", "(at)").replace("http://", "hxxp://").replace("https://", "hxxps://")
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > limit:
        s = s[:limit - 1] + "\u2026"
    return s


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
        if addr in (mk.get("liquidityA"), mk.get("liquidityB")) or (owner and owner == mk.get("pubkey")):
            mt = clean_text(mk.get("marketType") or "", 24)
            return {"name": (mt + " pool") if mt else "Liquidity pool", "type": "AMM"}
    for a in (owner, addr):
        if a in WELL_KNOWN:
            return dict(WELL_KNOWN[a])
    return None


def is_excluded(label):
    """Pools, AMM vaults, lockers and burns are not real holders."""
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


# ---------------------------------------------------------------- parsing sources

def _iso_ts(s):
    if not s or not isinstance(s, str):
        return None
    try:
        txt = s.strip().replace("Z", "+00:00")
        # trim nanoseconds to microseconds
        m = re.match(r"^(.*\.\d{6})\d*(\+00:00|[+-]\d\d:\d\d)?$", txt)
        if m:
            txt = m.group(1) + (m.group(2) or "")
        dt = datetime.fromisoformat(txt)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except (ValueError, OverflowError):
        return None


def _int(v):
    x = _f(v)
    if x is None or x < 0:
        return None
    return int(round(x))


def parse_sources(mint, src):
    """Pull holder counts, distribution, top holders, price, age and names out of the four sources."""
    out = {"counts": {}, "dist": None, "dist_updated": None, "top": [], "price": None, "price_src": None,
           "mcap": None, "supply": None, "created": [], "name": None, "symbol": None, "organic": None,
           "organic_label": None, "sources": {}}
    g = src.get("gecko")
    ga = ((g or {}).get("data") or {}).get("attributes") if isinstance(g, dict) else None
    out["sources"]["geckoterminal"] = isinstance(ga, dict)
    if isinstance(ga, dict):
        h = ga.get("holders") if isinstance(ga.get("holders"), dict) else {}
        c = _int(h.get("count"))
        if c:
            out["counts"]["GeckoTerminal"] = c
        dp = h.get("distribution_percentage")
        if isinstance(dp, dict):
            d = {k: _f(dp.get(k)) for k in ("top_10", "11_20", "21_40", "rest")}
            if any(v is not None for v in d.values()):
                out["dist"] = d
                out["dist_updated"] = h.get("last_updated")
        out["name"] = out["name"] or ga.get("name")
        out["symbol"] = out["symbol"] or ga.get("symbol")
    j = src.get("jupiter")
    jt = None
    if isinstance(j, list):
        jt = next((t for t in j if isinstance(t, dict) and t.get("id") == mint), None)
    out["sources"]["jupiter"] = isinstance(j, list)
    if jt:
        c = _int(jt.get("holderCount"))
        if c:
            out["counts"]["Jupiter"] = c
        out["organic"] = _f(jt.get("organicScore"))
        out["organic_label"] = clean_text(jt.get("organicScoreLabel") or "", 12) or None
        out["mcap"] = _f(jt.get("mcap"))
        if _f(jt.get("usdPrice")):
            out["price"], out["price_src"] = _f(jt.get("usdPrice")), "Jupiter"
        for key in ("createdAt",):
            ts = _iso_ts(jt.get(key))
            if ts:
                out["created"].append(ts)
        fp = jt.get("firstPool")
        if isinstance(fp, dict):
            ts = _iso_ts(fp.get("createdAt"))
            if ts:
                out["created"].append(ts)
        out["name"] = out["name"] or jt.get("name")
        out["symbol"] = out["symbol"] or jt.get("symbol")
    rc = src.get("rugcheck") if isinstance(src.get("rugcheck"), dict) else None
    out["sources"]["rugcheck"] = rc is not None
    if rc:
        c = _int(rc.get("totalHolders"))
        if c:
            out["counts"]["RugCheck"] = c
        if _f(rc.get("price")):
            out.setdefault("rc_price", _f(rc.get("price")))
        ts = _iso_ts(rc.get("detectedAt"))
        if ts:
            out["created"].append(ts)
        tok = rc.get("token") if isinstance(rc.get("token"), dict) else {}
        sup, dec = _f(tok.get("supply")), _int(tok.get("decimals"))
        if sup is not None and dec is not None:
            out["supply"] = sup / (10 ** dec)
        tm = rc.get("tokenMeta") if isinstance(rc.get("tokenMeta"), dict) else {}
        out["name"] = out["name"] or tm.get("name")
        out["symbol"] = out["symbol"] or tm.get("symbol")
        for h in (rc.get("topHolders") or [])[:20]:
            if not isinstance(h, dict):
                continue
            lab = label_holder(h, rc)
            out["top"].append({"address": h.get("address"), "owner": h.get("owner"), "pct": _f(h.get("pct")) or 0.0,
                               "ui_amount": _f(h.get("uiAmount")), "label": lab,
                               "excluded": is_excluded(lab), "exchange": is_exchange(lab),
                               "insider": bool(h.get("insider"))})
    dx = src.get("dex")
    pairs = dx.get("pairs") if isinstance(dx, dict) else None
    out["sources"]["dexscreener"] = isinstance(dx, dict)
    if isinstance(pairs, list):
        mine = [p for p in pairs if isinstance(p, dict) and (p.get("baseToken") or {}).get("address") == mint]
        if mine:
            best = max(mine, key=lambda p: _f((p.get("liquidity") or {}).get("usd")) or 0.0)
            px = _f(best.get("priceUsd"))
            if px:
                out["price"], out["price_src"] = px, "DexScreener"
            bt = best.get("baseToken") or {}
            out["name"] = out["name"] or bt.get("name")
            out["symbol"] = out["symbol"] or bt.get("symbol")
            for p in mine:
                ms = _f(p.get("pairCreatedAt"))
                if ms:
                    out["created"].append(ms / 1000.0)
            if out["mcap"] is None:
                out["mcap"] = _f(best.get("marketCap")) or _f(best.get("fdv"))
    if out["price"] is None and out.get("rc_price"):
        out["price"], out["price_src"] = out["rc_price"], "RugCheck"
    return out


# ---------------------------------------------------------------- analysis

def holder_summary(counts):
    """Headline holder count and whether the sources disagree.

    GeckoTerminal and Jupiter count holders the same way and normally agree closely. RugCheck totalHolders counts
    token accounts and is usually 2-4x higher, so RugCheck only joins the disagreement test when GeckoTerminal and
    Jupiter are not both available, and then only at a 4x gap."""
    vals = {k: v for k, v in (counts or {}).items() if isinstance(v, int) and v > 0}
    if not vals:
        return {"low": None, "high": None, "headline": None, "disagree": False, "ratio": None, "core_disagree": False}
    lo, hi = min(vals.values()), max(vals.values())
    core = sorted(v for k, v in vals.items() if k in ("GeckoTerminal", "Jupiter"))
    if core:
        headline = core[len(core) // 2] if len(core) % 2 else int(round((core[0] + core[1]) / 2.0))
    else:
        headline = vals.get("RugCheck")
    if len(core) == 2:
        ratio = core[1] / core[0]
        disagree = ratio >= DISAGREE_RATIO
    elif len(vals) >= 2:
        ratio = hi / lo
        disagree = ratio >= 4.0
    else:
        ratio, disagree = None, False
    return {"low": lo, "high": hi, "headline": headline, "ratio": ratio, "disagree": bool(disagree),
            "core_disagree": bool(len(core) == 2 and disagree)}


def analyse(rep):
    """Compute real-holder ranking, dust, tail estimate. Mutates rep."""
    top = rep.get("top") or []
    price = rep.get("price")
    real = [h for h in top if not h.get("excluded")]
    excl = [h for h in top if h.get("excluded")]
    for h in top:
        amt = h.get("ui_amount")
        h["usd"] = amt * price if (amt is not None and price) else None
    rep["real_holders"] = real
    rep["excluded_holders"] = excl
    rep["excluded_pct"] = sum(h["pct"] for h in excl)
    rep["top10_real_pct"] = sum(h["pct"] for h in real[:10]) if real else None
    rep["top1_real_pct"] = real[0]["pct"] if real else None
    rep["real_listed"] = len(real)
    valued = [h for h in real if h.get("usd") is not None]
    rep["valued_listed"] = len(valued)
    rep["dust_listed"] = sum(1 for h in valued if h["usd"] < DUST_USD)
    rep["exchanges"] = [{"name": (h.get("label") or {}).get("name"), "pct": h["pct"], "owner": h.get("owner")}
                        for h in real if h.get("exchange")]
    hs = holder_summary(rep.get("counts"))
    rep["holder_summary"] = hs
    n = hs.get("headline")
    dist = rep.get("dist") or {}
    rest = dist.get("rest")
    rep["avg_rest_usd"] = None
    rep["rest_holders"] = None
    mcap = rep.get("mcap")
    if mcap is None and price and rep.get("supply"):
        mcap = price * rep["supply"]
        rep["mcap"] = mcap
    if n and rest is not None and n > 40:
        outside = n - 40
        rep["rest_holders"] = outside
        if mcap:
            rep["avg_rest_usd"] = (rest / 100.0) * mcap / outside
    created = [t for t in rep.get("created") or [] if t and t > 1_000_000_000]
    rep["age_s"] = (time.time() - min(created)) if created else None
    return rep


def decide(rep):
    """Set rep['verdict'] and rep['reasons']."""
    analyse(rep)
    hs = rep["holder_summary"]
    n = hs.get("headline")
    top = rep.get("top") or []
    dist = rep.get("dist") or {}
    reasons = []
    if not top and not dist and n is None:
        rep["verdict"] = "could_not_check"
        rep["reasons"] = ["no holder data from any source"]
        return rep
    real = rep.get("real_holders") or []
    t10 = rep.get("top10_real_pct")
    t1 = rep.get("top1_real_pct")
    basis = "top holders list"
    if t10 is None or len(real) < 3:
        # fall back to GeckoTerminal distribution (includes pools, so it can look more concentrated)
        if dist.get("top_10") is not None:
            t10 = dist.get("top_10")
            t1 = None
            basis = "GeckoTerminal distribution"
    rep["conc_top10"] = t10
    rep["conc_basis"] = basis
    rest = dist.get("rest")
    age = rep.get("age_s")
    new = age is not None and age < NEW_COIN_S
    rep["brand_new"] = new
    dust_share = (rep["dust_listed"] / rep["valued_listed"]) if rep.get("valued_listed") else None
    rep["dust_share"] = dust_share

    padded = False
    curve_held = (rep.get("excluded_pct") or 0.0) >= 50.0
    rep["curve_held"] = curve_held
    if not new:
        if n and n >= MANY_HOLDERS and rest is not None and rest <= PADDED_REST and t10 is not None \
                and t10 >= PADDED_TOP10:
            padded = True
            reasons.append("many holders but the top wallets hold nearly everything and everyone outside the "
                           "top 40 shares only %.1f%%" % rest)
        avg = rep.get("avg_rest_usd")
        if n and n >= MANY_HOLDERS and avg is not None and avg < PADDED_AVG_REST_USD and rest is not None \
                and rest <= 25.0 and not curve_held:
            padded = True
            reasons.append("the holders outside the top 40 hold about $%.2f each on average" % avg)
        if dust_share is not None and dust_share >= DUST_TOP_SHARE and rep.get("valued_listed", 0) >= 6 \
                and n and n >= FEW_HOLDERS and not curve_held:
            padded = True
            reasons.append("%d of the %d biggest real holders are worth under $%d" % (
                rep["dust_listed"], rep["valued_listed"], int(DUST_USD)))
    nearly_all = (t10 is not None and t10 >= NEARLY_ALL_TOP10) or (t1 is not None and t1 >= NEARLY_ALL_TOP1)
    if padded:
        verdict = "padded"
    elif nearly_all and not new and n and n >= MANY_HOLDERS:
        verdict = "padded"
        reasons.append("the top wallets hold nearly everything")
    elif nearly_all or (t10 is not None and t10 >= HEAVY_TOP10):
        verdict = "top_heavy"
        reasons.append("a few wallets hold most of the supply")
    elif t10 is not None and t10 < SPREAD_TOP10 and n and n >= MANY_HOLDERS:
        verdict = "real_crowd"
        reasons.append("lots of holders and the supply is spread out")
    elif t10 is not None and n is not None and n < FEW_HOLDERS:
        verdict = "few_holders"
        reasons.append("only a small number of holders so far")
    elif t10 is None and n is None:
        verdict = "could_not_check"
        reasons.append("holder data incomplete")
    else:
        verdict = "mixed"
        reasons.append("some concentration, but not extreme")
    if new and verdict in ("top_heavy", "few_holders", "mixed"):
        reasons.append("brand-new coin: new coins usually start with few holders and high concentration")
    rep["verdict"] = verdict
    rep["reasons"] = reasons
    return rep


# ---------------------------------------------------------------- scan

def scan_token(addr, hint=None, rpc_transport=None, get_transport=None, use_cache=True, ticker=None):
    t0 = time.time()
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
            return rep

    data = info.get("data")
    minfo = (data.get("parsed") or {}).get("info") or {} if isinstance(data, dict) else {}
    program = "token2022" if info.get("owner") == TOKEN_2022_PROGRAM else "spl"
    src = fetch_sources(mint, get_transport)
    p = parse_sources(mint, src)
    supply = p.get("supply")
    dec = _int(minfo.get("decimals"))
    raw_sup = _f(minfo.get("supply"))
    if raw_sup is not None and dec is not None:
        supply = raw_sup / (10 ** dec)
    rep = {"mint": mint, "input": addr, "pasted_pair": pasted, "ticker": ticker, "program": program,
           "name": clean_text(p.get("name") or "", 40) or None, "symbol": clean_text(p.get("symbol") or "", 16) or None,
           "counts": p["counts"], "dist": p["dist"], "dist_updated": p["dist_updated"], "top": p["top"],
           "price": p["price"], "price_src": p["price_src"], "mcap": p["mcap"], "supply": supply,
           "created": p["created"], "organic": p["organic"], "organic_label": p["organic_label"],
           "sources": p["sources"], "cached": False}
    decide(rep)
    rep["elapsed_s"] = time.time() - t0
    if use_cache and get_transport is None and rpc_transport is None and rep.get("verdict") != "could_not_check":
        with _cache_lock:
            _cache[mint] = (time.time(), dict(rep))
            if len(_cache) > 300:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:150]:
                    _cache.pop(k, None)
    return rep
