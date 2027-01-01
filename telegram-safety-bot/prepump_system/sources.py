"""Free public data sources already used elsewhere in /workspace/telegram: GeckoTerminal v2, DexScreener, RugCheck v1, Solana public RPC.
All GET (or read-only JSON-RPC). Parsers are pure functions so tests can run on saved fixtures."""
from common import *

GT = "https://api.geckoterminal.com/api/v2/networks/solana"
GT_H = {"Accept": "application/json;version=20230302"}
DX = "https://api.dexscreener.com"
RC = "https://api.rugcheck.xyz/v1/tokens"
RPCS = ["https://api.mainnet-beta.solana.com", "https://solana-rpc.publicnode.com"]
SOL = "So11111111111111111111111111111111111111112"

# ---------------- GeckoTerminal ----------------
def gt_norm_pool(x):
    a = x.get("attributes") or {}; rel = x.get("relationships") or {}
    def tid(k):
        try: return rel[k]["data"]["id"].split("_", 1)[1]
        except Exception: return None
    tx = a.get("transactions") or {}; vol = a.get("volume_usd") or {}; pc = a.get("price_change_percentage") or {}
    def t(w, k): return (tx.get(w) or {}).get(k)
    created = parse_iso(a.get("pool_created_at"))
    return {"pool": a.get("address"), "mint": tid("base_token"), "quote": tid("quote_token"),
            "dex": ((rel.get("dex") or {}).get("data") or {}).get("id"), "name": a.get("name"), "created_ts": created,
            "price": fnum(a.get("base_token_price_usd")), "fdv": fnum(a.get("fdv_usd")), "liq": fnum(a.get("reserve_in_usd")),
            "vol_m5": fnum(vol.get("m5")), "vol_h1": fnum(vol.get("h1")), "vol_h6": fnum(vol.get("h6")), "vol_h24": fnum(vol.get("h24")),
            "buys_m5": t("m5", "buys"), "sells_m5": t("m5", "sells"), "buys_h1": t("h1", "buys"), "sells_h1": t("h1", "sells"),
            "buyers_h1": t("h1", "buyers"), "sellers_h1": t("h1", "sellers"),
            "pc_m5": fnum(pc.get("m5")), "pc_h1": fnum(pc.get("h1")), "pc_h6": fnum(pc.get("h6")), "pc_h24": fnum(pc.get("h24"))}

def gt_new_pools(page=1):
    d = http_json(f"{GT}/new_pools", "gt", GT_H, params={"page": page})
    if not d or "data" not in d: return None
    return [gt_norm_pool(x) for x in d["data"]]

def gt_pools_multi(addrs):
    """<=30 pool addresses per call. Returns {pool: normalized}."""
    out = {}
    d = http_json(f"{GT}/pools/multi/{','.join(addrs)}", "gt", GT_H)
    if not d or "data" not in d: return None
    for x in d["data"]:
        n = gt_norm_pool(x)
        if n["pool"]: out[n["pool"]] = n
    return out

def gt_norm_trades(d):
    out = []
    for x in (d or {}).get("data", []):
        a = x.get("attributes") or {}
        kind = a.get("kind")
        price = fnum(a.get("price_to_in_usd")) if kind == "buy" else fnum(a.get("price_from_in_usd"))
        out.append({"ts": parse_iso(a.get("block_timestamp")), "wallet": a.get("tx_from_address"), "kind": kind,
                    "usd": fnum(a.get("volume_in_usd"), 0.0), "tx": a.get("tx_hash"), "price": price})
    return out
def gt_trades(pool):
    d = http_json(f"{GT}/pools/{pool}/trades", "gt", GT_H)
    if not d or "data" not in d: return None
    return gt_norm_trades(d)

def gt_norm_ohlcv(d):
    lst = (((d or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
    return sorted([[int(c[0])] + [float(v) for v in c[1:6]] for c in lst])   # [ts,o,h,l,c,v] ascending
def gt_ohlcv(pool, aggregate=15, limit=100, before=None):
    p = {"aggregate": aggregate, "limit": limit}
    if before: p["before_timestamp"] = int(before)
    d = http_json(f"{GT}/pools/{pool}/ohlcv/minute", "gt", GT_H, params=p)
    if not d or "data" not in d: return None
    return gt_norm_ohlcv(d)

# ---------------- DexScreener ----------------
def dx_norm_pair(p):
    liq = (p.get("liquidity") or {}).get("usd"); v = p.get("volume") or {}; tx = p.get("txns") or {}; pc = p.get("priceChange") or {}
    return {"pair": p.get("pairAddress"), "dex": p.get("dexId"), "mint": (p.get("baseToken") or {}).get("address"),
            "symbol": (p.get("baseToken") or {}).get("symbol"), "quote": (p.get("quoteToken") or {}).get("address"),
            "price": fnum(p.get("priceUsd")), "liq": fnum(liq), "fdv": fnum(p.get("fdv")),
            "vol_m5": fnum(v.get("m5")), "vol_h1": fnum(v.get("h1")), "vol_h6": fnum(v.get("h6")), "vol_h24": fnum(v.get("h24")),
            "buys_m5": (tx.get("m5") or {}).get("buys"), "sells_m5": (tx.get("m5") or {}).get("sells"),
            "buys_h1": (tx.get("h1") or {}).get("buys"), "sells_h1": (tx.get("h1") or {}).get("sells"),
            "pc_m5": fnum(pc.get("m5")), "pc_h1": fnum(pc.get("h1")), "pc_h6": fnum(pc.get("h6")), "pc_h24": fnum(pc.get("h24")),
            "created_ts": (fnum(p.get("pairCreatedAt")) or 0) / 1000 or None}
def dx_best_by_mint(pairs, mints):
    """Best (highest-liquidity) Solana pair per requested base mint."""
    best = {}; want = set(mints)
    for p in pairs or []:
        if p.get("chainId") != "solana": continue
        n = dx_norm_pair(p)
        if n["mint"] not in want or not n["pair"]: continue
        if n["mint"] not in best or (n["liq"] or 0) > (best[n["mint"]]["liq"] or 0): best[n["mint"]] = n
    return best
def dx_tokens(mints):
    """<=30 mints per call -> {mint: best pair}. None on failure."""
    d = http_json(f"{DX}/tokens/v1/solana/{','.join(mints)}", "dx")
    if not isinstance(d, list): return None if d is None or (isinstance(d, dict) and d.get("_http")) else {}
    return dx_best_by_mint(d, mints)

# ---------------- RugCheck ----------------
def _insiders(d):
    """v1.2 (Nov 9 23:30 PT): RugCheck insider-network facts, captured for the forward-only rugfilter variant `rf1_insider` (never used by prepump-v1 flags)."""
    try:
        nets = d.get("insiderNetworks") or []; sup = fnum(((d.get("token") or {}).get("supply")))
        held = sum(fnum(n.get("currentHolding"), 0) for n in nets if isinstance(n, dict))
        return {"insiders_n": d.get("graphInsidersDetected") if isinstance(d.get("graphInsidersDetected"), (int, float)) else None,
                "insider_pct": round(held / sup * 100, 4) if sup else None}
    except Exception: return {"insiders_n": None, "insider_pct": None}

def rc_norm(d):
    if not isinstance(d, dict) or "mint" not in d: return None
    pool_accts = set()
    for m in d.get("markets") or []:
        for k in ("pubkey", "liquidityA", "liquidityB"):
            if m.get(k): pool_accts.add(m[k])
    th = d.get("topHolders") or []
    def is_pool(h): return h.get("address") in pool_accts or h.get("owner") in pool_accts
    nonpool = [h for h in th if not is_pool(h)]
    lp = None
    try:
        lps = [m.get("lp") or {} for m in d.get("markets") or []]
        withv = [x for x in lps if x.get("lpLockedPct") is not None]
        def _liq(x): return (fnum(x.get("quoteUSD")) or 0) + (fnum(x.get("baseUSD")) or 0)
        if withv and any(_liq(x) > 0 for x in withv):
            lp = fnum(max(withv, key=_liq).get("lpLockedPct"))   # full code audit: biggest pool decides
        else:
            vals = [fnum(x.get("lpLockedPct")) for x in withv]
            lp = min(vals) if vals else None
    except Exception: pass
    risks = [r.get("name") for r in d.get("risks") or []]
    return {"mint": d["mint"], "holders": d.get("totalHolders"),
            "top1_pct": fnum(th[0]["pct"]) if th else None, "top10_pct": round(sum(fnum(h.get("pct"), 0) for h in th[:10]), 4) if th else None,
            "top10_ex_pool": round(sum(fnum(h.get("pct"), 0) for h in nonpool[:10]), 4) if th else None,
            "lp_locked_pct": lp, "mint_auth": d.get("mintAuthority"), "freeze_auth": d.get("freezeAuthority"),
            "creator": d.get("creator"), "creator_bal": fnum(d.get("creatorBalance")), "rugged": 1 if d.get("rugged") else 0,
            "n_risks": len(risks), "risks": risks,
            "toph": [{"owner": h.get("owner") or h.get("address"), "acct": h.get("address"), "pct": fnum(h.get("pct")),
                      "amt": fnum(h.get("uiAmount")), "pool": 1 if is_pool(h) else 0} for h in th[:20]],
            "supply": ((d.get("token") or {}).get("supply")), "decimals": ((d.get("token") or {}).get("decimals")),
            **_insiders(d)}
def rugcheck(mint):
    d = http_json(f"{RC}/{mint}/report", "rc", tries=2)
    if d is None: return None
    if d.get("_http"): return {"_http": d["_http"]}
    return rc_norm(d)

# ---------------- Solana RPC (read only): Helius when keyed + within credit budget, else public RPC ----------------
_rpc_i = [0]
CREDIT_COST = {"getProgramAccounts": 10}      # everything else we call is a standard 1-credit method (we never call DAS / Enhanced Tx)
def _ym(): return datetime.datetime.now(TZ).strftime("%Y%m"), datetime.datetime.now(TZ).strftime("%Y%m%d")
def helius_credits():
    ym, ymd = _ym()
    return {"month": int(meta_get(f"helius_credits_{ym}", 0)), "day": int(meta_get(f"helius_credits_{ymd}", 0)), "key_present": bool(key("HELIUS_API_KEY"))}
def _helius_ok(prio):
    cfg = load_config()["helius"]
    if not (cfg["enabled"] and key("HELIUS_API_KEY")): return False
    c = helius_credits()
    if c["month"] >= cfg["monthly_stop"] or c["day"] >= cfg["daily_hard"]: return False
    if prio == "low" and c["day"] >= cfg["daily_soft"]: return False
    return True
def _helius_count(method):
    ym, ymd = _ym(); n = CREDIT_COST.get(method, 1)
    for k in (f"helius_credits_{ym}", f"helius_credits_{ymd}"): meta_set(k, int(meta_get(k, 0)) + n)
def _shyft_backup(method, params):
    try:
        import backup_sources
        return backup_sources.shyft_rpc(method, params)
    except Exception: return None
def rpc(method, params, tries=3, prio="high"):
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    helius_failed = False
    if _helius_ok(prio):
        url = "https://mainnet.helius-rpc.com/?api-key=" + key("HELIUS_API_KEY")
        d = http_json(url, "hel", method="POST", body=body, tries=2, timeout=30)
        _helius_count(method)                     # count every attempt conservatively (1 credit each)
        if d and "result" in d: return d["result"]
        helius_failed = True
    if helius_failed: r = _shyft_backup(method, params)       # v13: Helius answered badly/was down -> Shyft RPC next (free tier, key from env/.env), then the public RPCs
    else: r = None
    if r is not None: return r
    for t in range(tries):
        url = RPCS[_rpc_i[0] % len(RPCS)]
        d = http_json(url, "rpc", method="POST", body=body, tries=1, timeout=30)
        if d and "result" in d: return d["result"]
        _rpc_i[0] += 1
    return _shyft_backup(method, params) if not helius_failed else None     # v13: public RPCs failed too -> Shyft as last resort (unless it was just tried)
def rpc_sigs(addr, limit=10, until=None, prio="high"):
    prm = {"limit": limit}
    if until: prm["until"] = until
    return rpc("getSignaturesForAddress", [addr, prm], prio=prio)
def rpc_tx(sig, prio="high"): return rpc("getTransaction", [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}], prio=prio)
def rpc_largest_accounts(mint, prio="high"):
    r = rpc("getTokenLargestAccounts", [mint], prio=prio)
    return (r or {}).get("value") if isinstance(r, dict) else None

# ---------------- Birdeye (sparingly: flagged / manual-watchlist coins only; CU counter, 429 backoff) ----------------
def birdeye_usage():
    ym, ymd = _ym()
    return {"month_cu": int(meta_get(f"birdeye_cu_{ym}", 0)), "day_cu": int(meta_get(f"birdeye_cu_{ymd}", 0)), "key_present": bool(key("BIRDEYE_API_KEY"))}
def birdeye_overview(mint):
    """token_overview -> {holders, liquidity, price, ...} or None (no key / over budget / error). ~30 CU per call."""
    cfg = load_config()["birdeye"]; u = birdeye_usage()
    if not (cfg["enabled"] and key("BIRDEYE_API_KEY")): return None
    if u["month_cu"] + cfg["cu_token_overview"] > cfg["monthly_cu_cap"] or u["day_cu"] + cfg["cu_token_overview"] > cfg["daily_cu_cap"]: return None
    d = http_json("https://public-api.birdeye.so/defi/token_overview", "be", {"X-API-KEY": key("BIRDEYE_API_KEY"), "x-chain": "solana", "accept": "application/json"},
                  params={"address": mint}, tries=2)
    ym, ymd = _ym()
    for k in (f"birdeye_cu_{ym}", f"birdeye_cu_{ymd}"): meta_set(k, int(meta_get(k, 0)) + cfg["cu_token_overview"])   # count every attempt
    x = (d or {}).get("data") if isinstance(d, dict) else None
    if not x: return None
    return {"holders": x.get("holder"), "liquidity": fnum(x.get("liquidity")), "price": fnum(x.get("price")), "mc": fnum(x.get("marketCap") or x.get("mc")),
            "unique_wallet_24h": x.get("uniqueWallet24h"), "trade_24h": x.get("trade24h"), "source": "birdeye token_overview"}
