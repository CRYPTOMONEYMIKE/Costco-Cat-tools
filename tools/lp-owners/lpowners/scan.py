"""LP Owner Check scanner (read-only).

Given a Solana token mint, a pool address, a $TICKER, or a DexScreener / Solscan / pump.fun link, lists the
pools where the coin trades and says who holds each pool's LP tokens: burned, locked (with the locker and any
unlock date), held by the launchpad, or sitting in a normal wallet that could pull the liquidity.

Pool kinds:
- launchpad pools (pump.fun bonding curve, PumpSwap, LaunchLab): LP is burned or held by the launchpad at
  migration. Worded "locked by the launchpad", not "team lock".
- LP-token pools (Raydium AMM v4 / CPMM, Meteora DAMM v1, FluxBeam, Orca legacy): LP tokens exist. Locked share
  comes from RugCheck lpLockedPct (burned LP counts as locked there); the unlocked LP holders are labelled.
- position-based pools (Meteora DLMM / DAMM v2, Orca Whirlpool, Raydium CLMM): there is no single LP token,
  liquidity sits in position NFTs. RugCheck shows lpLockedPct 0 (or odd values) for these, which does NOT mean
  unlocked. They are reported as "position-based: LP lock does not apply the same way" and never counted as
  unlocked.

Sources (free, public): Solana RPC (Pocket first), RugCheck report, DexScreener token pairs / pair lookup,
GeckoTerminal token pools fallback, Jupiter lite token search for tickers. Helius and Birdeye are not used.
Information only.
"""
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from . import net
from .addresses import is_solana_address
from .ed25519 import is_on_curve_address

WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
QUOTES = {WSOL, USDC, USDT}
SYSTEM = "11111111111111111111111111111111"
BURNS = {SYSTEM, "1nc1nerator11111111111111111111111111111111"}

DEX_PROGRAMS = {
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8", "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK", "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo", "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG", "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc",
}
TOKEN_PROGRAMS = {"TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"}

POSITION_TYPES = {"meteoraDlmm", "meteora_damm_v2", "raydium_clmm", "orca", "whirlpool", "orca_whirlpool",
                  "tuna_fusion_amm"}
LAUNCHPAD_TYPES = {"pump_fun", "raydium_launchlab", "meteora_dbc", "launchlab"}
PUMPSWAP_TYPES = {"pump_fun_amm"}
LP_TOKEN_TYPES = {"raydium", "raydium_cpmm", "meteora", "fluxbeam", "orca_token_swap"}
TYPE_NAMES = {
    "pump_fun": "pump.fun bonding curve", "pump_fun_amm": "PumpSwap", "raydium": "Raydium AMM v4",
    "raydium_cpmm": "Raydium CPMM", "raydium_clmm": "Raydium CLMM", "raydium_launchlab": "Raydium LaunchLab", "meteora_dbc": "Meteora bonding curve",
    "meteora": "Meteora DAMM v1", "meteoraDlmm": "Meteora DLMM", "meteora_damm_v2": "Meteora DAMM v2",
    "orca": "Orca Whirlpool", "fluxbeam": "FluxBeam", "manifest": "Manifest", "tuna_fusion_amm": "Tuna Fusion",
}

SAFE_LOCKED = 90.0        # >= 90% of LP burned/locked: this pool's LP can't be pulled
SOME_LOCKED = 50.0        # >= 50%: mostly locked
ONE_WALLET_PCT = 50.0     # one normal wallet holding >= 50% of the pool's LP can pull most of it
GREEN_PULLABLE = 10.0     # under 10% of judged liquidity pullable: green
RED_ONE_WALLET = 50.0     # one wallet can pull >= 50% of judged liquidity: red
MIN_POOL_USD = 200.0      # pools under $200 are dust
SMALL_SHARE = 0.02        # ... or under 2% of the biggest pool
SIDE_NOTE_SHARE = 0.05    # an unlocked pool under 5% of liquidity is a side note
SOON_S = 14 * 86400       # a lock that ends within 14 days is "coming soon"
MAX_LIST = 8
CACHE_TTL_S = 90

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


def _get(url, transport, tries=3):
    for i in range(tries):
        try:
            return net.http_get_json(url, transport)
        except Exception:  # noqa: BLE001 - a missing optional source is handled by the caller
            if transport is not None or i == tries - 1:
                return None
            time.sleep(0.6 * (i + 1))
    return None


def account_kind(addr, rpc_transport=None):
    res = net.try_endpoints("getAccountInfo", [addr, {"encoding": "jsonParsed"}], rpc_transport)
    v = (res or {}).get("value")
    if not v:
        return "missing", None
    owner = v.get("owner")
    data = v.get("data")
    if isinstance(data, dict):
        t = (data.get("parsed") or {}).get("type")
        if t == "mint":
            return "mint", owner
        if t == "account":
            return "token_account", owner
    if owner in DEX_PROGRAMS:
        return "pool", owner
    if owner == SYSTEM:
        return "wallet", owner
    return "program", owner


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
        "dex": "https://api.dexscreener.com/latest/dex/tokens/" + mint,
        "gecko": "https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + mint + "/pools?page=1",
    }
    out = {}
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {k: ex.submit(_get, u, get_transport) for k, u in urls.items()}
        for k, f in futs.items():
            try:
                out[k] = f.result()
            except Exception:  # noqa: BLE001
                out[k] = None
    return out


NON_LP_PROGRAMS = {
    # Prop AMMs / order-book style venues with no LP tokens held by users.
    "ZERor4xhbUycZ6gb9ntrhqscUcZmAbQDjEAtCf4hbZY": "ZeroFi",
    "9H6tua7jkLhdm3w8BvgpTn5LZNU7g4ZynDmCiNN3q6Rp": "HumidiFi",
}
PROGRAM_KIND = {
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK": "position", "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo": "position",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc": "position", "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG": "position",
    "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P": "launchpad",
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA": "pumpswap",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8": "lp", "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C": "lp",
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB": "lp",
}
PROGRAM_TYPE = {
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK": "raydium_clmm", "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo": "meteoraDlmm",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc": "orca", "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG": "meteora_damm_v2",
    "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P": "pump_fun",
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA": "pump_fun_amm",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8": "raydium", "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C": "raydium_cpmm",
    "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB": "meteora",
}


def owner_accounts(owners, rpc_transport=None, field=None):
    """owner address -> {"program": owner program or None if the account does not exist}. Missing on failure."""
    owners = [o for o in dict.fromkeys(owners) if o and is_solana_address(o)]
    info = {}
    for i in range(0, len(owners), 100):
        chunk = owners[i:i + 100]
        try:
            res = net.try_endpoints("getMultipleAccounts", [chunk, {"encoding": "base64",
                                                                    "dataSlice": {"offset": 0, "length": 0}}],
                                    rpc_transport)
        except Exception:  # noqa: BLE001 - holder labels are optional; verdict uses lpLockedPct
            res = None
        vals = (res or {}).get("value") if isinstance(res, dict) else None
        if isinstance(vals, list):
            for o, v in zip(chunk, vals, strict=False):
                info[o] = {"program": None if v is None else v.get("owner")}
    return info


def _dex_pairs(src, mint):
    d = src.get("dex")
    pairs = []
    if isinstance(d, dict):
        for p in d.get("pairs") or []:
            if isinstance(p, dict) and (p.get("chainId") in (None, "solana")):
                pairs.append(p)
    return pairs


def _gecko_pools(src):
    g = src.get("gecko")
    out = {}
    if isinstance(g, dict):
        for p in g.get("data") or []:
            if not isinstance(p, dict):
                continue
            a = p.get("attributes") or {}
            addr = a.get("address")
            if addr:
                base = (((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id") or ""
                out[addr] = {"liq": _f(a.get("reserve_in_usd")), "base": base.split("_", 1)[-1],
                             "dex": (((p.get("relationships") or {}).get("dex") or {}).get("data") or {}).get("id")}
    return out


def pool_kind(market_type, mint_lp, dex_id=None, labels=None):
    mt = market_type or ""
    labels = [str(x).upper() for x in (labels or [])]
    if mt in LAUNCHPAD_TYPES:
        return "launchpad"
    if mt in PUMPSWAP_TYPES:
        return "pumpswap"
    if mt in POSITION_TYPES or any(k in x for x in labels for k in ("DLMM", "DYN2", "CLMM", "WP")):            return "position"
    if mt in LP_TOKEN_TYPES:
        return "lp"
    if not mint_lp or str(mint_lp).startswith("11111111"):
        if mt or dex_id:
            # No LP mint: concentrated / position-based pool (or an unknown pool type). Never "unlocked".
            return "position"
        return "unknown"
    return "lp"


def locker_for(pool, mint_lp, lockers):
    hits = []
    for k, v in (lockers or {}).items():
        if not isinstance(v, dict):
            continue
        if k == mint_lp or (pool and pool in str(v.get("uri") or "")):
            hits.append(v)
    return hits


def label_holder(h, creator, known, owners, locker_keys):
    owner = h.get("owner") or ""
    acct = h.get("address") or ""
    pct = _f(h.get("pct")) or 0.0
    kn = known.get(owner) or known.get(acct) or {}
    kname = str(kn.get("name") or "")
    ktype = str(kn.get("type") or "").upper()
    lab = {"owner": owner, "pct": pct, "creator": False}
    if owner in BURNS or acct in BURNS:
        lab["kind"] = "burn"
    elif owner == creator and creator:
        lab["kind"] = "wallet"
        lab["creator"] = True
    elif ktype == "CREATOR":
        lab["kind"] = "wallet"
        lab["creator"] = True
    elif ktype == "LOCKER" or "lock" in kname.lower() or owner in locker_keys or acct in locker_keys:
        lab["kind"] = "locker"
        lab["name"] = kname or "locker"
    elif ktype == "AMM" or "pool" in kname.lower():
        lab["kind"] = "program"
        lab["name"] = kname or "pool program"
    else:
        info = owners.get(owner)
        prog = info.get("program") if info else "?"
        if prog == SYSTEM:
            lab["kind"] = "wallet"
        elif prog in TOKEN_PROGRAMS:
            lab["kind"] = "program"
            lab["name"] = "token account"
        elif prog not in (None, "?"):
            lab["kind"] = "program"
            lab["name"] = kname or "program account"
        elif prog is None:
            # No account at this address: a wallet that never held SOL, or a program address (PDA).
            lab["kind"] = "wallet" if is_on_curve_address(owner) else "program"
            if lab["kind"] == "program":
                lab["name"] = "program account"
        else:
            lab["kind"] = "wallet" if is_on_curve_address(owner) else "program"
            if lab["kind"] == "program":
                lab["name"] = "program account"
    return lab


def classify_pool(p, now=None):
    """Fill p with status, safe_pct, pullable_pct, one_wallet, top holder info."""
    now = now or time.time()
    kind = p["kind"]
    locked = _f(p.get("lp_locked_pct"))
    locked = max(0.0, min(100.0, locked)) if locked is not None else None
    p["notes"] = []
    if kind == "position":
        p["status"] = "position"
        p["safe_pct"] = None
        return p
    if kind in ("launchpad", "pumpswap"):
        burned = p.get("burned_share")
        if (locked is not None and locked >= SAFE_LOCKED) or (burned is not None and burned >= 0.9):
            p["status"] = "launchpad"
            p["safe_pct"] = 100.0
            return p
        if kind == "launchpad":
            # Bonding curve: the launchpad program holds the liquidity until graduation.
            p["status"] = "launchpad"
            p["safe_pct"] = 100.0
            return p
        # PumpSwap pool whose LP is not burned: judge it like an LP-token pool.
    if locked is None or p.get("no_lp_data"):
        p["status"] = "unknown"
        p["safe_pct"] = None
        return p
    safe = locked
    burned = p.get("burned_share")
    if burned is not None and burned * 100.0 > safe:
        safe = burned * 100.0
        p["notes"].append("burned_supply")
    p["safe_pct"] = safe
    holders = p.get("holders") or []
    wallets = [h for h in holders if h["kind"] == "wallet"]
    programs = [h for h in holders if h["kind"] == "program"]
    top = max(wallets, key=lambda h: h["pct"]) if wallets else None
    p["top_wallet"] = top
    p["program_pct"] = sum(h["pct"] for h in programs)
    p["wallet_pct"] = sum(h["pct"] for h in wallets)
    if safe >= SAFE_LOCKED:
        p["status"] = "locked" if not (burned is not None and burned >= 0.9 and locked < SAFE_LOCKED) else "burned"
    elif top and top["pct"] >= ONE_WALLET_PCT:
        p["status"] = "one_wallet"
    elif not holders and safe < SOME_LOCKED:
        p["status"] = "unlocked_unknown"
    elif p["program_pct"] >= ONE_WALLET_PCT and p["program_pct"] > p["wallet_pct"]:
        p["status"] = "program_held"
    elif safe >= SOME_LOCKED:
        p["status"] = "partly"
    else:
        p["status"] = "unlocked_shared"
    # lock end dates
    soon = None
    for lk in p.get("lockers") or []:
        ud = _f(lk.get("unlockDate")) or 0
        if ud > 0:
            p.setdefault("unlock_dates", []).append(ud)
            if now < ud <= now + SOON_S:
                soon = ud if soon is None else min(soon, ud)
    if soon and p["status"] in ("locked", "burned", "partly"):
        p["unlock_soon"] = soon
    return p


def pullable_share(p):
    """Share of this pool's liquidity that holders could pull (0..1)."""
    st = p.get("status")
    if st in ("position", "unknown"):
        return None
    if st in ("launchpad", "locked", "burned"):
        return 0.0
    safe = p.get("safe_pct") or 0.0
    return max(0.0, min(1.0, 1.0 - safe / 100.0))


def analyze(pools, creator=None, pasted=None, now=None):
    pools = [classify_pool(dict(p), now) for p in pools]
    pools.sort(key=lambda p: p.get("liq") or 0.0, reverse=True)
    top_liq = max([p.get("liq") or 0.0 for p in pools] or [0.0])
    counted = [p for p in pools if (p.get("liq") or 0.0) >= max(MIN_POOL_USD, SMALL_SHARE * top_liq)]
    dust = [p for p in pools if p not in counted]
    total = sum(p.get("liq") or 0.0 for p in counted)
    position = [p for p in counted if p["status"] == "position"]
    unknown = [p for p in counted if p["status"] == "unknown"]
    judged = [p for p in counted if p["status"] not in ("position", "unknown")]
    pos_liq = sum(p.get("liq") or 0.0 for p in position)
    judged_liq = sum(p.get("liq") or 0.0 for p in judged)
    rep = {"pools": pools, "counted": counted, "dust_count": len(dust), "total_liq": total,
           "position_liq": pos_liq, "judged_liq": judged_liq, "creator": creator, "reasons": []}
    if not counted:
        rep["verdict"] = "unknown"
        rep["reasons"].append("no_pool" if not pools else "dust_only")
        return rep
    if judged_liq <= 0 or (pos_liq > 0 and judged_liq < 0.15 * total):
        if pos_liq > 0:
            rep["verdict"] = "position"
            if judged:
                rep["reasons"].append("small_lp_pools")
            return rep
        rep["verdict"] = "unknown"
        rep["reasons"].append("no_lp_data")
        return rep
    pull_usd = 0.0
    one_usd = 0.0
    one_creator = False
    for p in judged:
        share = pullable_share(p) or 0.0
        liq = p.get("liq") or 0.0
        pull_usd += liq * share
        if p["status"] == "one_wallet":
            top = p.get("top_wallet") or {}
            one_usd += liq * min(1.0, (top.get("pct") or 0.0) / 100.0)
            if top.get("creator"):
                one_creator = True
    pull_pct = 100.0 * pull_usd / judged_liq
    one_pct = 100.0 * one_usd / judged_liq
    rep.update({"pullable_pct": pull_pct, "one_wallet_pct": one_pct, "one_wallet_creator": one_creator})
    soon = [p for p in judged if p.get("unlock_soon")]
    side_unlocked = [p for p in judged if (pullable_share(p) or 0) >= 0.5
                     and (p.get("liq") or 0.0) < SIDE_NOTE_SHARE * total]
    rep["side_unlocked"] = side_unlocked
    if one_pct >= RED_ONE_WALLET:
        rep["verdict"] = "one_wallet"
    elif pull_pct < GREEN_PULLABLE:
        rep["verdict"] = "safe"
    else:
        rep["verdict"] = "partly"
    if soon:
        rep["unlock_soon"] = min(p["unlock_soon"] for p in soon)
        if rep["verdict"] == "safe":
            rep["verdict"] = "partly"
            rep["reasons"].append("unlock_soon")
    if pos_liq > 0:
        rep["reasons"].append("has_position")
    if unknown:
        rep["reasons"].append("some_unknown")
    return rep


def build_pools(mint, rc, src):
    markets = {}
    for mk in (rc or {}).get("markets") or []:
        if isinstance(mk, dict) and mk.get("pubkey"):
            markets[mk["pubkey"]] = mk
    known = (rc or {}).get("knownAccounts") or {}
    dex = {}
    for p in _dex_pairs(src, mint):
        a = p.get("pairAddress")
        if a:
            dex[a] = p
    gecko = _gecko_pools(src)
    base_pairs = {a: p for a, p in dex.items() if (p.get("baseToken") or {}).get("address") == mint}
    pools = []
    used_dex = bool(base_pairs)
    # Pool universe: DexScreener pairs where this coin is the base token, GeckoTerminal pools where it is the
    # base token, plus RugCheck markets paired with SOL / USDC / USDT. DexScreener lists at most 30 pairs, so
    # big pools of large coins (e.g. Bonk) can be missing there. RugCheck markets paired with another coin are
    # usually that other coin's pool (this coin is only the quote), so they are left out unless DexScreener or
    # GeckoTerminal lists them as this coin's pool.
    addrs = list(base_pairs)
    for a, g in gecko.items():
        if g.get("base") == mint and a not in addrs:
            addrs.append(a)
    for a, mk in markets.items():
        if a in addrs:
            continue
        other = mk.get("mintB") if mk.get("mintA") == mint else mk.get("mintA")
        if other in QUOTES:
            addrs.append(a)
    if not addrs:
        addrs = [a for a in markets if a not in dex or (dex[a].get("baseToken") or {}).get("address") == mint]
    symbol = None
    for a in addrs:
        mk = markets.get(a) or {}
        d = dex.get(a) or {}
        g = gecko.get(a) or {}
        lp = mk.get("lp") or {}
        liq = _f((d.get("liquidity") or {}).get("usd"))
        if liq is None:
            liq = g.get("liq")
        rc_usd = (_f(lp.get("quoteUSD")) or 0.0) + (_f(lp.get("baseUSD")) or 0.0)
        if liq is None and rc_usd > 0:
            liq = rc_usd
        if d and (d.get("baseToken") or {}).get("address") == mint and not symbol:
            symbol = (d.get("baseToken") or {}).get("symbol")
        mt = mk.get("marketType")
        if not mt and d:
            did = d.get("dexId")
            labels = [str(x).upper() for x in (d.get("labels") or [])]
            if did == "pumpswap":
                mt = "pump_fun_amm"
            elif did == "pumpfun":
                mt = "pump_fun"
            elif "DLMM" in labels:
                mt = "meteoraDlmm"
            elif "DYN2" in labels:
                mt = "meteora_damm_v2"
            elif "CLMM" in labels:
                mt = "raydium_clmm"
            elif "WP" in labels:
                mt = "orca"
        kind = pool_kind(mt, mk.get("mintLP"), d.get("dexId"), d.get("labels"))
        if not mk:
            # Pool missing from the RugCheck report: no LP data. Position-based types are still recognised
            # from DexScreener labels; anything else is unknown, never "unlocked".
            labels = [str(x).upper() for x in (d.get("labels") or [])]
            if d.get("dexId") in ("orca",) or any(k in x for x in labels for k in ("DLMM", "DYN2", "CLMM", "WP")):                    kind = "position"
            elif d.get("dexId") == "meteoradbc":
                kind = "launchpad"
                mt = "meteora_dbc"
            elif kind not in ("launchpad", "pumpswap"):
                kind = "unknown"
        cur = _f(lp.get("currentSupply"))
        res = _f(lp.get("reserveSupply"))
        burned_share = None
        if res and res > 0 and cur is not None and mt in ("pump_fun_amm", "pump_fun", "raydium", "raydium_cpmm"):
            burned_share = max(0.0, min(1.0, 1.0 - cur / res))
        quote_sym = (d.get("quoteToken") or {}).get("symbol")
        pools.append({
            "pair": a, "market_type": mt, "kind": kind, "dex": d.get("dexId") or g.get("dex"),
            "labels": d.get("labels") or [], "type_name": TYPE_NAMES.get(mt or "", mt or d.get("dexId") or "pool"),
            "liq": liq or 0.0, "quote_sym": quote_sym, "gecko_dex": g.get("dex"), "mint_lp": mk.get("mintLP"),
            "lp_locked_pct": _f(lp.get("lpLockedPct")), "lp_locked": _f(lp.get("lpLocked")),
            "lp_unlocked": _f(lp.get("lpUnlocked")), "current_supply": cur, "reserve_supply": res,
            "burned_share": burned_share, "raw_holders": lp.get("holders") or [],
            "in_rugcheck": bool(mk), "known_name": (known.get(a) or {}).get("name"),
        })
    return pools, symbol, used_dex


def scan_token(addr, hint=None, rpc_transport=None, get_transport=None, use_cache=True, ticker=None):
    t0 = time.time()
    if ticker:
        addr = resolve_ticker(ticker, get_transport)
    try:
        kind, _owner = account_kind(addr, rpc_transport)
    except Exception:  # noqa: BLE001 - RPC down: decide from the pool / token data sources instead
        kind = "rpc_failed"
    mint = addr
    pasted = None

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
        try:
            as_pool()
        except Exception:  # noqa: BLE001 - not a resolvable pool; treat the address as a mint
            pasted = None

    cache_key = mint + "|" + (pasted or "")
    if use_cache and get_transport is None and rpc_transport is None:
        with _cache_lock:
            hit = _cache.get(cache_key)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            rep = dict(hit[1])
            rep["cached"] = True
            return rep

    src = fetch_sources(mint, get_transport)
    rc = src.get("rugcheck") if isinstance(src.get("rugcheck"), dict) else None
    if rc is None and not any(isinstance(src.get(k), dict) for k in ("dex", "gecko")):
        raise RuntimeError("all data sources failed")
    pools, symbol, used_dex = build_pools(mint, rc, src)
    creator = (rc or {}).get("creator")
    lockers = (rc or {}).get("lockers") or {}
    known = (rc or {}).get("knownAccounts") or {}
    locker_keys = set(lockers)
    for v in lockers.values():
        if isinstance(v, dict):
            for kk in ("tokenAccount", "owner"):
                if v.get(kk):
                    locker_keys.add(v[kk])
    # Label LP holders (only for LP-token pools that are not clearly locked already).
    need = []
    for p in pools:
        p["lockers"] = locker_for(p["pair"], p.get("mint_lp"), lockers)
        lpct = p.get("lp_locked_pct")
        if p["kind"] in ("lp", "pumpswap") and (lpct is None or lpct < SAFE_LOCKED):
            # Holder labels only matter when some LP is not burned/locked.
            for h in p["raw_holders"][:20]:
                if isinstance(h, dict) and h.get("owner"):
                    need.append(h["owner"])
    # Pools with no type and no RugCheck market: identify the pool program on chain.
    unk = [p for p in pools if p["kind"] == "unknown" and (p.get("liq") or 0) >= MIN_POOL_USD]
    if unk:
        progs = owner_accounts([p["pair"] for p in unk[:20]], rpc_transport, field="program")
        for p in unk:
            prog = (progs.get(p["pair"]) or {}).get("program")
            k = PROGRAM_KIND.get(prog)
            if prog in NON_LP_PROGRAMS:
                k = "position"
                p["type_name"] = NON_LP_PROGRAMS[prog] + " (no LP tokens)"
                p["no_lp_tokens"] = True
            if k:
                p["kind"] = k
                mt = PROGRAM_TYPE.get(prog)
                if mt:
                    p["market_type"] = mt
                    p["type_name"] = TYPE_NAMES.get(mt, mt)
                if k in ("lp", "pumpswap"):
                    # LP-token pool that RugCheck did not report: LP lock data missing.
                    p["kind"] = "lp"
                    p["no_lp_data"] = True
    owners = owner_accounts(need, rpc_transport) if need else {}
    for p in pools:
        p["holders"] = [label_holder(h, creator, known, owners, locker_keys)
                        for h in p["raw_holders"][:20] if isinstance(h, dict)]
    if not symbol:
        symbol = ((rc or {}).get("tokenMeta") or {}).get("symbol")
    rep = analyze(pools, creator)
    rep.update({
        "mint": mint, "input": addr, "pasted_pair": pasted, "symbol": str(symbol or "?")[:16].replace("@", ""),
        "ticker": ticker, "rugcheck_ok": rc is not None,
        "launchpad": ((rc or {}).get("launchpad") or {}).get("name") if isinstance((rc or {}).get("launchpad"), dict)
        else None,
        "sources": {"rugcheck": rc is not None, "dexscreener": isinstance(src.get("dex"), dict),
                    "geckoterminal": isinstance(src.get("gecko"), dict)},
        "used_dex": used_dex,
        "elapsed_s": time.time() - t0, "cached": False,
    })
    if pasted:
        hit = next((p for p in pools if p["pair"] == pasted), None)
        rep["pasted"] = {"pair": pasted, "status": hit.get("status") if hit else None,
                         "type_name": hit.get("type_name") if hit else None}
    if rc is None:
        rep["verdict"] = "unknown"
        rep["reasons"].append("no_rugcheck")
    if use_cache and get_transport is None and rpc_transport is None and rep.get("verdict") != "unknown":
        with _cache_lock:
            _cache[cache_key] = (time.time(), dict(rep))
            if len(_cache) > 500:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:250]:
                    _cache.pop(k, None)
    return rep
