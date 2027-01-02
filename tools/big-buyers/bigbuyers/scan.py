"""Big Buyers Check scanner (read-only).

Given a Solana token mint, a pool address, a $TICKER, or a DexScreener / Solscan / pump.fun / Birdeye link,
answers "did lots of different wallets make the recent buys, or did a few wallets do most of the buying?"

Steps:
1. Resolve the mint (Jupiter search for a $TICKER; a pool address is mapped to its coin with DexScreener).
2. Pick the main pool (pools where the coin is the base token, most liquidity first, then the bonding-curve
   pool) and read its most recent trades (GeckoTerminal, up to 300), with the time span of that window.
3. Group trades split across pools by tx hash. Per buying wallet: buy USD and buy count. Leave out pools and
   program accounts (RugCheck knownAccounts, DexScreener pair addresses) and the coin itself.
4. Top buyer share and top 3 buyer share of buy money; buys per buying wallet.
5. Cross-checks: GeckoTerminal pool transactions h1 / h6 (buys vs buyers, sells vs sellers) and Jupiter
   stats1h (numBuys, numTraders, numOrganicBuyers). If the trade list is missing, the GeckoTerminal
   buys-per-buyer ratio is used on its own.

Sources (free, public): Solana RPC (Pocket, PublicNode, mainnet-beta), DexScreener, GeckoTerminal, Jupiter lite,
RugCheck. Information only: never a buy or sell signal. Concentrated buying is described, not called a scam.
"""
import datetime
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from zoneinfo import ZoneInfo

from . import net
from .addresses import is_solana_address
from .ata import SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM

SYSTEM = "11111111111111111111111111111111"
WSOL = "So11111111111111111111111111111111111111112"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
QUOTES = {WSOL, USDC, USDT}
TOKEN_PROGRAMS = {SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM}
DEX_PROGRAMS = {
    "pAMMBay6oceH9fJKBRHGP5D4bD4sWpmSwMn52FMfXEA", "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P",
    "675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8", "CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C",
    "CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK", "LanMV9sAd7wArD4vJFi2qDdfnVhFxYSUg6eADduJ3uj",
    "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo", "Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB",
    "cpamdpZCGKUy5JxQXB4dcpGPiikHawvSWAd6mEn1sGG", "dbcij3LWUppWqq96dh6gJWwBifmcGfLSB5D4DuSMaqN",
    "whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc",
}
CURVE_DEXES = ("pumpfun", "meteoradbc", "launchlab")
PT = ZoneInfo("America/Los_Angeles")

MIN_BUYS = 6                  # fewer buys than this = too few trades
MIN_BUYERS = 3                # fewer buying wallets than this = too few trades
FEW_TOP3 = 0.50               # top 3 buying wallets made 50% or more of buy money = A FEW WALLETS (survey: 30 of 95)
FEW_BPB = 3.0                 # 3 or more buys per buying wallet = A FEW WALLETS (survey: 12 of 95 pools)
SOME_TOP3 = 0.35              # top 3 share 35% or more = SOME BUYING IS CONCENTRATED (survey median 36%)
SOME_BPB = 2.0                # 2 or more buys per buying wallet = SOME BUYING IS CONCENTRATED
REPEAT_BUYS = 5               # a wallet with 5 or more buys in the window is labelled "buys over and over"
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


def parse_time(v):
    """ISO-8601 string or epoch (s or ms) -> epoch seconds, or None."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        x = float(v)
        return x / 1000.0 if x > 1e11 else x
    s = str(v).strip()
    if s.isdigit():
        return parse_time(int(s))
    try:
        d = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=datetime.timezone.utc)
        return d.timestamp()
    except ValueError:
        return None


def fmt_pt(ts):
    if ts is None:
        return "unknown"
    d = datetime.datetime.fromtimestamp(ts, PT)
    return d.strftime("%b ") + str(d.day) + d.strftime(", %I:%M %p PT").replace(", 0", ", ")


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
    s = s.replace("@", "(at)").replace("http://", "hxxp://").replace("https://", "hxxps://")
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > limit:
        s = s[:limit - 1] + "\u2026"
    return s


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


def accounts(addrs, rpc_transport=None, encoding="jsonParsed"):
    """getMultipleAccounts for up to 100 addresses. Returns a list aligned with addrs (None = missing)."""
    if not addrs:
        return []
    res = _rpc_each("getMultipleAccounts", [list(addrs), {"encoding": encoding}], rpc_transport, lambda r: True)
    vals = res.get("value") if isinstance(res, dict) else None
    if not isinstance(vals, list):
        raise net.RpcError("getMultipleAccounts returned no value")
    return [v if isinstance(v, dict) else None for v in vals] + [None] * (len(addrs) - len(vals))


def account_info(addr, rpc_transport=None):
    return accounts([addr], rpc_transport)[0]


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
        "gecko": "https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + mint + "/info",
        "dex": "https://api.dexscreener.com/latest/dex/tokens/" + mint,
        "jup": "https://lite-api.jup.ag/tokens/v2/search?query=" + mint,
        "rug": "https://api.rugcheck.xyz/v1/tokens/" + mint + "/report",
    }
    with ThreadPoolExecutor(4) as ex:
        futs = {k: ex.submit(_get, u, get_transport) for k, u in urls.items()}
        return {k: f.result() for k, f in futs.items()}


def fetch_trades(pool, get_transport=None):
    d = _get("https://api.geckoterminal.com/api/v2/networks/solana/pools/" + pool + "/trades", get_transport, tries=2)
    rows = (d or {}).get("data") if isinstance(d, dict) else None
    return rows if isinstance(rows, list) else None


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


def _pairs_for(dex, mint):
    out = []
    for p in (dex or {}).get("pairs") or []:
        if not isinstance(p, dict) or p.get("chainId") not in (None, "solana"):
            continue
        b = (p.get("baseToken") or {}).get("address")
        q = (p.get("quoteToken") or {}).get("address")
        if b == mint or q == mint:
            out.append(p)
    return out


def _liq(p):
    return _f((p.get("liquidity") or {}).get("usd")) or 0.0


def pool_candidates(pairs, mint):
    """Pools to read trades from, best first: pools where the coin is the base token, most liquidity first,
    then the bonding-curve pool (curve pools often report no liquidity), then pools where it is the quote."""
    base = [p for p in pairs if (p.get("baseToken") or {}).get("address") == mint]
    quote = [p for p in pairs if p not in base]
    amm = sorted([p for p in base if p.get("dexId") not in CURVE_DEXES], key=_liq, reverse=True)
    curve = [p for p in base if p.get("dexId") in CURVE_DEXES]
    ordered = amm + curve + sorted(quote, key=_liq, reverse=True)
    out = []
    for p in ordered:
        a = p.get("pairAddress")
        if a and is_solana_address(a) and a not in [x.get("pairAddress") for x in out]:
            out.append(p)
    return out[:3]


def labels_from(mint, src, pairs):
    """Dev wallets, top-holder balances (by owner) and pool/program accounts."""
    gecko = ((src.get("gecko") or {}).get("data") or {}).get("attributes") if isinstance(src.get("gecko"), dict) else None
    gecko = gecko if isinstance(gecko, dict) else {}
    jlist = src.get("jup") if isinstance(src.get("jup"), list) else []
    jup = next((t for t in jlist if isinstance(t, dict) and t.get("id") == mint), None) or {}
    rug = src.get("rug") if isinstance(src.get("rug"), dict) else {}
    pools = set()
    known = rug.get("knownAccounts") if isinstance(rug.get("knownAccounts"), dict) else {}
    for k, v in known.items():
        if isinstance(v, dict) and str(v.get("type") or "").upper() != "CREATOR":
            pools.add(k)
    for mk in rug.get("markets") or []:
        if isinstance(mk, dict):
            for key in ("pubkey", "liquidityA", "liquidityB"):
                if mk.get(key):
                    pools.add(mk[key])
    for p in pairs:
        if p.get("pairAddress"):
            pools.add(p["pairAddress"])
    devs = set()
    for d in (rug.get("creator"), jup.get("dev"), gecko.get("developer_address")):
        if d and is_solana_address(str(d)):
            devs.add(d)
    for k, v in known.items():
        if isinstance(v, dict) and str(v.get("type") or "").upper() == "CREATOR":
            devs.add(k)
    tops = {}
    top_accounts = set()
    for h in rug.get("topHolders") or []:
        if not isinstance(h, dict):
            continue
        if h.get("address"):
            top_accounts.add(h["address"])
        o = h.get("owner")
        amt = _f(h.get("uiAmount"))
        if amt is None:
            amt = _f(h.get("amount"))
        if not o or amt is None:
            continue
        tops[o] = tops.get(o, 0.0) + amt
    symbol = (gecko.get("symbol") or jup.get("symbol") or ((rug.get("tokenMeta") or {}).get("symbol"))
              or ((pairs[0].get("baseToken") or {}).get("symbol") if pairs else None) or "?")
    supply = None
    tok = rug.get("token") if isinstance(rug.get("token"), dict) else {}
    raw, dec = _f(tok.get("supply")), tok.get("decimals")
    if raw is not None and isinstance(dec, int):
        supply = raw / (10 ** dec)
    return {
        "devs": devs, "tops": tops, "top_accounts": top_accounts, "pools": pools,
        "symbol": clean_text(symbol, 16) or "?", "supply": supply,
        "holders": jup.get("holderCount") or rug.get("totalHolders"),
        "sources": {"geckoterminal": bool(gecko), "dexscreener": bool(pairs), "jupiter": bool(jup),
                    "rugcheck": bool(rug)},
        "rug_ok": bool(rug),
    }


# ---------------------------------------------------------------- trades

def normalize_trades(rows, mint):
    """GeckoTerminal trade rows -> list of dicts (newest first), side decided by which token left the trader."""
    out = []
    for r in rows or []:
        x = (r or {}).get("attributes") if isinstance(r, dict) else None
        if not isinstance(x, dict):
            continue
        usd = _f(x.get("volume_in_usd"))
        ts = parse_time(x.get("block_timestamp"))
        w = x.get("tx_from_address")
        if usd is None or ts is None or not w or not is_solana_address(str(w)):
            continue
        if x.get("from_token_address") == mint:
            side, amt = "sell", _f(x.get("from_token_amount"))
        elif x.get("to_token_address") == mint:
            side, amt = "buy", _f(x.get("to_token_amount"))
        else:
            side = x.get("kind") if x.get("kind") in ("buy", "sell") else None
            amt = _f(x.get("from_token_amount") if side == "sell" else x.get("to_token_amount"))
        if side is None:
            continue
        out.append({"tx": x.get("tx_hash") or r.get("id"), "w": w, "usd": max(0.0, usd), "ts": ts, "side": side,
                    "amt": max(0.0, amt or 0.0)})
    out.sort(key=lambda t: t["ts"], reverse=True)
    return out


def group_by_tx(trades):
    """One transaction routed through several pools shows up as several trades: merge them by tx hash."""
    groups = {}
    for t in trades:
        g = groups.get(t["tx"])
        if g is None:
            groups[t["tx"]] = {"tx": t["tx"], "w": t["w"], "ts": t["ts"], "buy": 0.0, "sell": 0.0,
                               "buy_amt": 0.0, "sell_amt": 0.0, "legs": 0}
            g = groups[t["tx"]]
        g[t["side"]] += t["usd"]
        g[t["side"] + "_amt"] += t["amt"]
        g["legs"] += 1
        g["ts"] = max(g["ts"], t["ts"])
    out = []
    for g in groups.values():
        if g["buy"] > 0 and g["sell"] > 0:
            side = "buy" if g["buy"] >= g["sell"] else "sell"
            usd = abs(g["buy"] - g["sell"])
            amt = abs(g["buy_amt"] - g["sell_amt"])
        else:
            side = "buy" if g["buy"] > 0 else "sell"
            usd = g["buy"] + g["sell"]
            amt = g["buy_amt"] + g["sell_amt"]
        out.append({"tx": g["tx"], "w": g["w"], "ts": g["ts"], "side": side, "usd": usd, "amt": amt,
                    "legs": g["legs"]})
    out.sort(key=lambda t: t["ts"], reverse=True)
    return out


def wallet_stats(txs):
    W = {}
    for t in txs:
        w = W.setdefault(t["w"], {"buy": 0.0, "sell": 0.0, "nb": 0, "ns": 0, "buy_amt": 0.0, "sell_amt": 0.0,
                                  "last_sell": None})
        if t["side"] == "buy":
            w["buy"] += t["usd"]
            w["buy_amt"] += t["amt"]
            w["nb"] += 1
        else:
            w["sell"] += t["usd"]
            w["sell_amt"] += t["amt"]
            w["ns"] += 1
            w["last_sell"] = max(w["last_sell"] or 0, t["ts"])
    return W


def median(vals):
    vals = sorted(vals)
    if not vals:
        return None
    n = len(vals)
    return vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2.0


def gecko_window(pool_doc, key):
    """GeckoTerminal pool transactions.<key> -> dict(buys, buyers, sells, sellers) or None."""
    try:
        tx = pool_doc["data"]["attributes"]["transactions"][key]
    except (KeyError, TypeError):
        return None
    if not isinstance(tx, dict):
        return None
    buys, buyers = _f(tx.get("buys")), _f(tx.get("buyers"))
    if buys is None:
        return None
    out = {"buys": int(buys), "buyers": int(buyers) if buyers is not None and buyers > 0 else None,
           "sells": int(_f(tx.get("sells")) or 0),
           "sellers": int(_f(tx.get("sellers"))) if _f(tx.get("sellers")) is not None else None}
    out["buys_per_buyer"] = (out["buys"] / out["buyers"]) if out["buyers"] else None
    return out


def jup_stats(src, mint):
    jlist = src.get("jup") if isinstance(src.get("jup"), list) else []
    jup = next((t for t in jlist if isinstance(t, dict) and t.get("id") == mint), None) or {}
    st = jup.get("stats1h") if isinstance(jup.get("stats1h"), dict) else {}
    if not st:
        return None
    return {"buys": _f(st.get("numBuys")), "traders": _f(st.get("numTraders")),
            "organic_buyers": _f(st.get("numOrganicBuyers")), "buy_volume": _f(st.get("buyVolume"))}


def fetch_pool(pool, get_transport=None):
    return _get("https://api.geckoterminal.com/api/v2/networks/solana/pools/" + pool, get_transport, tries=2)


def buyer_rows(txs, lab):
    """Per buying wallet: buy USD, buys, sells, repeat flag. Returns (rows, excluded_count, excluded_buy_usd)."""
    exclude = set(lab["pools"]) | set(lab["top_accounts"]) | {lab.get("mint")}
    W = wallet_stats(txs)
    excluded = [k for k in W if k in exclude]
    excluded_buy = sum(W[k]["buy"] for k in excluded)
    rows = []
    for k, w in W.items():
        if k in exclude or w["nb"] <= 0:
            continue
        rows.append({"w": k, "buy_usd": w["buy"], "buys": w["nb"], "sells": w["ns"], "sell_usd": w["sell"],
                     "avg_buy_usd": w["buy"] / w["nb"] if w["nb"] else 0.0,
                     "repeat": w["nb"] >= REPEAT_BUYS, "dev": k in lab["devs"], "top_holder_now": k in lab["tops"]})
    rows.sort(key=lambda r: (-r["buy_usd"], -r["buys"]))
    return rows, len(excluded), excluded_buy


def tier_from(top3_share, bpb, buyers):
    if (top3_share is not None and top3_share >= FEW_TOP3) or (bpb is not None and bpb >= FEW_BPB):
        return "few"
    if (top3_share is not None and top3_share >= SOME_TOP3) or (bpb is not None and bpb >= SOME_BPB):
        return "some"
    return "many"


def analyze(trades, lab, now, gecko_h1=None, gecko_h6=None, jup=None):
    txs = group_by_tx(trades)
    rep = {"raw_trades": len(trades), "grouped_txs": len(txs), "merged_legs": sum(1 for t in txs if t["legs"] > 1),
           "buyers_list": [], "verdict": "too_few", "reasons": [], "gecko_h1": gecko_h1, "gecko_h6": gecko_h6,
           "jup_1h": jup, "basis": "trades"}
    if txs:
        span_s = max(0, txs[0]["ts"] - txs[-1]["ts"])
        rep.update({"newest_ts": txs[0]["ts"], "oldest_ts": txs[-1]["ts"], "window_span_s": span_s})
    rows, excluded_n, excluded_buy = buyer_rows(txs, lab) if txs else ([], 0, 0.0)
    buys = sum(r["buys"] for r in rows)
    buy_usd = sum(r["buy_usd"] for r in rows)
    sells = sum(1 for t in txs if t["side"] == "sell" and t["w"] not in
                (set(lab["pools"]) | set(lab["top_accounts"]) | {lab.get("mint")}))
    rep.update({"excluded_accounts": excluded_n, "excluded_buy_usd": excluded_buy, "buys": buys, "sells": sells,
                "buying_wallets": len(rows), "buy_volume_usd": buy_usd})
    if rows and buy_usd > 0 and buys >= MIN_BUYS and len(rows) >= MIN_BUYERS:
        top1 = rows[0]["buy_usd"] / buy_usd
        top3 = sum(r["buy_usd"] for r in rows[:3]) / buy_usd
        bpb = buys / len(rows)
        rep.update({"top1_share": top1, "top3_share": top3, "buys_per_buyer": bpb,
                    "repeat_buyers": sum(1 for r in rows if r["repeat"]),
                    "one_buy_buyers": sum(1 for r in rows if r["buys"] == 1),
                    "median_buy_usd": median([t["usd"] for t in txs if t["side"] == "buy"]),
                    "buyers_list": rows[:5]})
        rep["verdict"] = tier_from(top3, bpb, len(rows))
        return rep
    # Trade list missing or too thin: fall back to the GeckoTerminal buys-vs-buyers counts.
    for key, g in (("h1", gecko_h1), ("h6", gecko_h6)):
        if g and g.get("buyers") and g["buys"] >= MIN_BUYS and g["buyers"] >= MIN_BUYERS:
            rep.update({"basis": "gecko_" + key, "top1_share": None, "top3_share": None,
                        "buys_per_buyer": g["buys_per_buyer"], "buys": g["buys"], "buying_wallets": g["buyers"],
                        "sells": g["sells"]})
            rep["verdict"] = tier_from(None, g["buys_per_buyer"], g["buyers"])
            return rep
    if not txs:
        rep["reasons"] = ["no_trades"]
    elif buys < MIN_BUYS:
        rep["reasons"] = ["few_buys"]
    elif len(rows) < MIN_BUYERS:
        rep["reasons"] = ["few_buyers"]
    else:
        rep["reasons"] = ["no_buy_volume"]
    return rep


def scan_token(addr, hint=None, rpc_transport=None, get_transport=None, now=None, use_cache=True, ticker=None):
    t0 = time.time()
    now = now or t0
    if ticker:
        addr = resolve_ticker(ticker, get_transport)
    info = account_info(addr, rpc_transport)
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

    src = fetch_sources(mint, get_transport)
    if not any(src.get(k) for k in ("gecko", "dex", "jup", "rug")):
        raise RuntimeError("all data sources failed")
    pairs = _pairs_for(src.get("dex") if isinstance(src.get("dex"), dict) else {}, mint)
    cands = pool_candidates(pairs, mint)
    if not cands:
        gp = _get("https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + mint + "/pools", get_transport, tries=2)
        for p in (gp or {}).get("data") or [] if isinstance(gp, dict) else []:
            a = (p.get("attributes") or {}).get("address")
            if a and is_solana_address(a):
                bt = (((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id") or ""
                cands.append({"pairAddress": a, "dexId": None,
                              "liquidity": {"usd": _f((p.get("attributes") or {}).get("reserve_in_usd"))},
                              "baseToken": {"address": mint if bt.endswith(mint) else None}})
        cands = cands[:3]
    lab = labels_from(mint, src, pairs)
    lab["mint"] = mint
    rows, pool, any_answer = None, None, False
    for p in cands:
        r = fetch_trades(p["pairAddress"], get_transport)
        if r is not None:
            any_answer = True
        if r:
            rows, pool = r, p
            break
        if pool is None:
            pool = p
    trades = normalize_trades(rows or [], mint)
    pool_doc = fetch_pool(pool["pairAddress"], get_transport) if pool else None
    h1, h6 = gecko_window(pool_doc, "h1"), gecko_window(pool_doc, "h6")
    rep = analyze(trades, lab, now, h1, h6, jup_stats(src, mint))
    if not cands:
        rep.update({"verdict": "unknown", "reasons": ["no_pool"]})
    elif rows is None and not any_answer and not str(rep.get("basis", "")).startswith("gecko"):
        rep.update({"verdict": "unknown", "reasons": ["trades_unavailable"]})
    rep.update({
        "mint": mint, "input": addr, "pasted_pair": pasted, "ticker": ticker, "symbol": lab["symbol"],
        "pool": (pool or {}).get("pairAddress"), "pool_dex": (pool or {}).get("dexId"),
        "on_curve": (pool or {}).get("dexId") in CURVE_DEXES, "liquidity_usd": _liq(pool) if pool else None,
        "holders": lab["holders"], "sources": lab["sources"], "trades_ok": rows is not None,
        "now": now, "elapsed_s": time.time() - t0, "cached": False, "pools_seen": len(pairs),
    })
    if use_cache and live and rep.get("verdict") != "unknown":
        with _cache_lock:
            _cache[mint] = (time.time(), dict(rep))
            if len(_cache) > 500:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:250]:
                    _cache.pop(k, None)
    return rep
