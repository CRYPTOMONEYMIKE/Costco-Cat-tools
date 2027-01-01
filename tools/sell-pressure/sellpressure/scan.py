"""Sell Pressure Check scanner (read-only).

Given a Solana token mint (or a pool address / link), answers "who is selling right now, and are the big
wallets dumping?" from the most recent trades of the coin's main pool (GeckoTerminal pool trades, up to 300):

- buy vs sell USD and trade counts over the last 15 minutes, the last hour, and the whole trade window;
- the biggest sells (wallet shown truncated);
- who sold: the dev/creator (RugCheck creator, Jupiter dev, GeckoTerminal developer_address), current top
  holders (RugCheck topHolders, pools excluded), and wallets that sold several times in a row (ladder selling);
- bots / market makers / arbitrage wallets (many trades on both sides) are labelled and never counted as
  "holders dumping";
- trades split across pools by one transaction are grouped by tx hash;
- Jupiter stats1h buy vs sell volume as a cross-check.

Sources (free, public): Solana RPC (is this a mint?), DexScreener (pools), GeckoTerminal (pool trades, token
info), Jupiter lite (dev, stats), RugCheck (creator, top holders, known pool accounts). Helius and Birdeye are
not used. Information only: never a buy or sell signal.
"""
import datetime
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import net
from .addresses import is_solana_address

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
CURVE_DEXES = ("pumpfun", "meteoradbc", "launchlab")

# Thresholds
MIN_TXS = 6                   # fewer grouped trades than this = too few trades
RECENT_S = 3600               # "right now" = the last hour ...
SHORT_S = 900                 # ... and the last 15 minutes
MIN_RECENT_TXS = 10           # if the last hour has fewer trades, judge the whole fetched window
QUIET_S = 6 * 3600            # newest trade older than 6 hours = quiet coin
TOP_N = 20                    # RugCheck top holders considered (pools excluded)
BOT_MIN_SIDE = 3              # bot: at least 3 buys AND 3 sells ...
BOT_MIN_TRADES = 6            # ... and at least 6 trades in total
BOT_BALANCE = 0.2             # ... with the smaller side at least 20% of the bigger side (USD)
SLICER_SELLS = 8              # bot: 8+ sells and no buys in the fetched trades (arbitrage / router bots sell
                              #      inventory bought on another pool; seen Dec 26 2026 on ZEC)
BURST_SELLS = 5               # bot: 5+ sells within BURST_S seconds (a sliced order, not a holder laddering out)
BURST_S = 60
DEV_MIN_USD = 50.0            # dev sells below $50 are ignored
DEV_SHARE = 0.05              # dev sells >= 5% of the window's sell volume = dev dumping
DEV_LIQ_SHARE = 0.02          # ... or dev sells >= 2% of main pool liquidity
TOP_MIN_USD = 250.0
TOP_SHARE = 0.20              # top holders sold >= 20% of sell volume (and >= $250) = big holders dumping
LADDER_RUN = 4                # 4+ sells in a row by one wallet ...
LADDER_SHARE = 0.15           # ... worth >= 15% of sell volume ...
LADDER_MIN_USD = 300.0        # ... and >= $300 = ladder dumping
ONE_SHARE = 0.40              # one non-bot wallet >= 40% of sell volume ...
ONE_MIN_USD = 1000.0          # ... and >= $1,000, with 2+ sells or one very large sell
SELL_RATIO = 1.30             # sells >= 1.3x buys = selling picking up
SHORT_RATIO = 1.60            # last 15 minutes: sells >= 1.6x buys = selling picking up
BIG_SELL_SHARE = 0.15         # one non-bot sell >= 15% of sell volume (and >= $400) = a few large sells
BIG_SELL_MIN_USD = 400.0
CACHE_TTL_S = 90

_cache = {}
_cache_lock = threading.Lock()


class NotToken(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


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
        s2 = s.replace("Z", "+00:00")
        if "." in s2:
            head, rest = s2.split(".", 1)
            frac = ""
            i = 0
            while i < len(rest) and rest[i].isdigit():
                frac += rest[i]
                i += 1
            s2 = head + "." + (frac[:6] or "0") + rest[i:]
        d = datetime.datetime.fromisoformat(s2)
        if d.tzinfo is None:
            d = d.replace(tzinfo=datetime.timezone.utc)
        return d.timestamp()
    except ValueError:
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
    if owner == "11111111111111111111111111111111":
        return "wallet", owner
    return "program", owner


def resolve_pair(addr, get_transport=None):
    d = _get("https://api.dexscreener.com/latest/dex/pairs/solana/" + addr, get_transport)
    pairs = (d or {}).get("pairs") or ([d["pair"]] if isinstance(d, dict) and d.get("pair") else [])
    for p in pairs:
        base = (p.get("baseToken") or {}).get("address")
        quote = (p.get("quoteToken") or {}).get("address")
        if base in QUOTES and quote and is_solana_address(quote) and quote not in QUOTES:
            return quote, p.get("pairAddress")
        if base and is_solana_address(base):
            return base, p.get("pairAddress")
    return None, None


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
    """Dev wallets, top-holder wallets (pools excluded) and pool/program accounts."""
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
        if isinstance(mk, dict) and mk.get("pubkey"):
            pools.add(mk["pubkey"])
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
    for h in rug.get("topHolders") or []:
        if not isinstance(h, dict):
            continue
        o = h.get("owner")
        if not o or o in pools or h.get("address") in pools or o in devs:
            continue
        pct = _f(h.get("pct"))
        if o not in tops:
            tops[o] = pct
        if len(tops) >= TOP_N:
            break
    symbol = (gecko.get("symbol") or jup.get("symbol") or ((rug.get("tokenMeta") or {}).get("symbol"))
              or ((pairs[0].get("baseToken") or {}).get("symbol") if pairs else None) or "?")
    j1 = jup.get("stats1h") if isinstance(jup.get("stats1h"), dict) else {}
    return {
        "devs": devs, "tops": tops, "pools": pools, "symbol": str(symbol)[:16].replace("@", ""),
        "jup_1h": {"buy": _f(j1.get("buyVolume")), "sell": _f(j1.get("sellVolume")),
                   "buys": j1.get("numBuys"), "sells": j1.get("numSells")} if j1 else None,
        "holders": jup.get("holderCount") or rug.get("totalHolders"),
        "sources": {"geckoterminal": bool(gecko), "dexscreener": bool(pairs), "jupiter": bool(jup),
                    "rugcheck": bool(rug)},
    }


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
        if usd is None or ts is None or not w:
            continue
        if x.get("from_token_address") == mint:
            side = "sell"
        elif x.get("to_token_address") == mint:
            side = "buy"
        else:
            side = x.get("kind") if x.get("kind") in ("buy", "sell") else None
        if side is None:
            continue
        out.append({"tx": x.get("tx_hash") or r.get("id"), "w": w, "usd": max(0.0, usd), "ts": ts, "side": side,
                    "anom": bool(x.get("is_anomalous"))})
    out.sort(key=lambda t: t["ts"], reverse=True)
    return out


def group_by_tx(trades):
    """One transaction routed through several pools shows up as several trades: merge them by tx hash."""
    groups = {}
    for t in trades:
        g = groups.get(t["tx"])
        if g is None:
            groups[t["tx"]] = {"tx": t["tx"], "w": t["w"], "ts": t["ts"], "buy": 0.0, "sell": 0.0, "legs": 0}
            g = groups[t["tx"]]
        g[t["side"]] += t["usd"]
        g["legs"] += 1
        g["ts"] = max(g["ts"], t["ts"])
    out = []
    for g in groups.values():
        if g["buy"] > 0 and g["sell"] > 0:
            # Same tx both bought and sold the coin (rare): keep the net side.
            side = "buy" if g["buy"] >= g["sell"] else "sell"
            usd = abs(g["buy"] - g["sell"])
        else:
            side = "buy" if g["buy"] > 0 else "sell"
            usd = g["buy"] + g["sell"]
        out.append({"tx": g["tx"], "w": g["w"], "ts": g["ts"], "side": side, "usd": usd, "legs": g["legs"]})
    out.sort(key=lambda t: t["ts"], reverse=True)
    return out


def wallet_stats(txs):
    W = {}
    for t in txs:
        w = W.setdefault(t["w"], {"buy": 0.0, "sell": 0.0, "nb": 0, "ns": 0})
        if t["side"] == "buy":
            w["buy"] += t["usd"]
            w["nb"] += 1
        else:
            w["sell"] += t["usd"]
            w["ns"] += 1
    return W


def find_bots(W, txs=None):
    """Bots / market makers / arbitrage wallets. W = wallet stats. txs (optional) lets burst slicing count."""
    bots = set()
    for k, w in W.items():
        if (w["nb"] >= BOT_MIN_SIDE and w["ns"] >= BOT_MIN_SIDE and w["nb"] + w["ns"] >= BOT_MIN_TRADES
                and min(w["buy"], w["sell"]) >= BOT_BALANCE * max(w["buy"], w["sell"], 1e-9)):
            bots.add(k)
        elif w["nb"] == 0 and w["ns"] >= SLICER_SELLS:
            bots.add(k)
    if txs:
        sells = {}
        for t in txs:
            if t["side"] == "sell":
                sells.setdefault(t["w"], []).append(t["ts"])
        for k, L in sells.items():
            L = sorted(L)
            for i in range(len(L) - BURST_SELLS + 1):
                if L[i + BURST_SELLS - 1] - L[i] <= BURST_S:
                    bots.add(k)
                    break
    return bots


def ladder_runs(txs):
    """Longest run of sells in a row (no buy in between) for each wallet, oldest to newest."""
    seq = {}
    for t in sorted(txs, key=lambda t: t["ts"]):
        seq.setdefault(t["w"], []).append(t)
    out = {}
    for k, L in seq.items():
        run, amt, best, best_amt = 0, 0.0, 0, 0.0
        for t in L:
            if t["side"] == "sell":
                run += 1
                amt += t["usd"]
                if run > best or (run == best and amt > best_amt):
                    best, best_amt = run, amt
            else:
                run, amt = 0, 0.0
        out[k] = (best, best_amt)
    return out


def _sums(txs):
    b = [t for t in txs if t["side"] == "buy"]
    s = [t for t in txs if t["side"] == "sell"]
    return {"n": len(txs), "buys": len(b), "sells": len(s), "buy_usd": sum(t["usd"] for t in b),
            "sell_usd": sum(t["usd"] for t in s)}


def analyze(trades, lab, liquidity, now):
    """Turn normalized trades into the report facts and a verdict."""
    txs_all = group_by_tx(trades)
    rep = {"raw_trades": len(trades), "grouped_txs": len(txs_all),
           "merged_legs": sum(1 for t in txs_all if t["legs"] > 1)}
    if not txs_all:
        rep.update({"verdict": "too_few", "reasons": ["no_trades"]})
        return rep
    newest = txs_all[0]["ts"]
    oldest = txs_all[-1]["ts"]
    rep.update({"newest_ts": newest, "oldest_ts": oldest, "quiet": now - newest > QUIET_S,
                "window_span_s": max(0, newest - oldest)})
    ref = min(now, newest) if rep["quiet"] else now
    short = [t for t in txs_all if ref - t["ts"] <= SHORT_S]
    hour = [t for t in txs_all if ref - t["ts"] <= RECENT_S]
    if len(hour) >= MIN_RECENT_TXS:
        win, win_name = hour, "1h"
    else:
        win, win_name = txs_all, "window"
    rep.update({"w15": _sums(short), "w1h": _sums(hour), "wall": _sums(txs_all), "win_name": win_name,
                "win": _sums(win), "win_span_s": max(0, win[0]["ts"] - win[-1]["ts"]) if win else 0})
    W = wallet_stats(win)
    # Bot behaviour is judged over ALL fetched trades, not only the judged window: a market maker that bought
    # earlier and only sells in the last hour is still a bot (seen Dec 26 2026 on jellyjelly).
    bots = (find_bots(wallet_stats(txs_all), txs_all) | find_bots(W, win)) - lab["devs"]
    rep["bots"] = len(bots)
    sell_usd = rep["win"]["sell_usd"]
    buy_usd = rep["win"]["buy_usd"]
    bot_sell = sum(W[k]["sell"] for k in bots if k in W)
    rep["bot_sell_share"] = (bot_sell / sell_usd) if sell_usd > 0 else 0.0

    def role(w):
        if w in lab["devs"]:
            return "dev"
        if w in bots:
            return "bot"
        if w in lab["pools"]:
            return "pool"
        if w in lab["tops"]:
            return "top holder"
        return "wallet"

    sells = sorted([t for t in win if t["side"] == "sell"], key=lambda t: t["usd"], reverse=True)
    rep["largest_sells"] = [{"w": t["w"], "usd": t["usd"], "ts": t["ts"], "role": role(t["w"])} for t in sells[:5]]

    dev_sell = sum(t["usd"] for t in sells if t["w"] in lab["devs"])
    dev_buy = sum(t["usd"] for t in win if t["side"] == "buy" and t["w"] in lab["devs"])
    dev_ns = sum(1 for t in sells if t["w"] in lab["devs"])
    top_sellers = {}
    for t in sells:
        if t["w"] in lab["tops"] and t["w"] not in bots and t["w"] not in lab["pools"]:
            top_sellers[t["w"]] = top_sellers.get(t["w"], 0.0) + t["usd"]
    top_sell = sum(top_sellers.values())
    runs = ladder_runs(win)
    ladders = []
    for k, (run, amt) in runs.items():
        if k in bots or k in lab["pools"] or run < LADDER_RUN:
            continue
        if amt >= LADDER_MIN_USD and sell_usd > 0 and amt >= LADDER_SHARE * sell_usd:
            ladders.append({"w": k, "run": run, "usd": amt, "role": role(k)})
    ladders.sort(key=lambda x: x["usd"], reverse=True)
    one = []
    by_seller = {}
    for t in sells:
        if t["w"] in bots or t["w"] in lab["pools"]:
            continue
        e = by_seller.setdefault(t["w"], {"usd": 0.0, "n": 0, "max": 0.0})
        e["usd"] += t["usd"]
        e["n"] += 1
        e["max"] = max(e["max"], t["usd"])
    for k, e in by_seller.items():
        if sell_usd > 0 and e["usd"] >= ONE_SHARE * sell_usd and e["usd"] >= ONE_MIN_USD and \
                (e["n"] >= 2 or e["max"] >= ONE_MIN_USD) and sell_usd >= 0.8 * buy_usd:
            # One large sell while buyers are clearly in charge is profit taking, not a dump.
            one.append({"w": k, "usd": e["usd"], "n": e["n"], "role": role(k)})
    one.sort(key=lambda x: x["usd"], reverse=True)
    rep.update({
        "dev_sell_usd": dev_sell, "dev_buy_usd": dev_buy, "dev_sells": dev_ns,
        "dev_known": bool(lab["devs"]),
        "top_sell_usd": top_sell, "top_sellers": len(top_sellers),
        "top_seller_list": sorted(({"w": k, "usd": v, "pct": lab["tops"].get(k)} for k, v in top_sellers.items()),
                                  key=lambda x: x["usd"], reverse=True)[:3],
        "ladders": ladders[:3], "one_wallet": one[:3],
    })
    reasons = []
    dev_big = dev_sell >= DEV_MIN_USD and (
        (sell_usd > 0 and dev_sell >= DEV_SHARE * sell_usd)
        or (liquidity and dev_sell >= DEV_LIQ_SHARE * liquidity)
        or dev_sell >= 500.0)
    if dev_big and dev_sell >= 0.5 * dev_buy:
        reasons.append("dev")
    big_top = max(list(top_sellers.values()) or [0.0])
    # Many small holders each selling a little is normal churn (seen Dec 26 2026: 14 top holders selling ~$60
    # each on a 1-minute-old coin). Require the selling to be concentrated or large.
    if top_sell >= TOP_MIN_USD and sell_usd > 0 and top_sell >= TOP_SHARE * sell_usd and big_top >= 250.0 and \
            (len(top_sellers) <= 3 or big_top >= 0.10 * sell_usd):
        reasons.append("top_holders")
    if ladders:
        reasons.append("ladder")
    if one:
        reasons.append("one_wallet")
    if len(win) < MIN_TXS:
        if "dev" in reasons:
            rep.update({"verdict": "dumping", "reasons": reasons})
        else:
            rep.update({"verdict": "too_few", "reasons": ["few_trades"]})
        return rep
    if reasons:
        rep.update({"verdict": "dumping", "reasons": reasons})
        return rep
    if sell_usd > 0 and sell_usd >= SELL_RATIO * buy_usd:
        reasons.append("sells_bigger")
    s15, b15 = rep["w15"]["sell_usd"], rep["w15"]["buy_usd"]
    if win_name == "1h" and rep["w15"]["n"] >= MIN_TXS and s15 >= 200.0 and s15 >= SHORT_RATIO * b15:
        reasons.append("short_sells_bigger")
    big_floor = max(BIG_SELL_MIN_USD, 0.005 * liquidity) if liquidity else BIG_SELL_MIN_USD
    big = [t for t in sells if t["w"] not in bots and t["usd"] >= big_floor
           and sell_usd > 0 and t["usd"] >= BIG_SELL_SHARE * sell_usd]
    if big and sell_usd >= 0.9 * buy_usd:
        reasons.append("large_sells")
    rep.update({"verdict": "selling" if reasons else "buyers", "reasons": reasons})
    return rep


def scan_token(addr, hint=None, rpc_transport=None, get_transport=None, now=None, use_cache=True):
    t0 = time.time()
    now = now or t0
    kind, _owner = account_kind(addr, rpc_transport)
    mint = addr
    if kind in ("pool",) or (kind == "program" and hint == "dexpair"):
        base, _pair = resolve_pair(addr, get_transport)
        if not base:
            raise NotToken("pool_unresolved")
        mint = base
    elif kind == "token_account":
        raise NotToken("token_account")
    elif kind == "wallet":
        raise NotToken("wallet")
    elif kind == "missing":
        raise NotToken("missing")
    elif kind == "program":
        raise NotToken("program")
    if use_cache and get_transport is None:
        with _cache_lock:
            hit = _cache.get(mint)
        if hit and time.time() - hit[0] < CACHE_TTL_S:
            rep = dict(hit[1])
            rep["cached"] = True
            return rep
    src = fetch_sources(mint, get_transport)
    if not any(src.get(k) for k in ("gecko", "dex", "jup", "rug")):
        raise RuntimeError("all data sources failed")
    pairs = _pairs_for(src.get("dex") if isinstance(src.get("dex"), dict) else {}, mint)
    if kind != "mint" and not pairs and not isinstance(src.get("jup"), list):
        base, _pair = resolve_pair(addr, get_transport)
        if base and base != mint:
            mint = base
            src = fetch_sources(mint, get_transport)
            pairs = _pairs_for(src.get("dex") if isinstance(src.get("dex"), dict) else {}, mint)
    cands = pool_candidates(pairs, mint)
    if not cands:
        gp = _get("https://api.geckoterminal.com/api/v2/networks/solana/tokens/" + mint + "/pools", get_transport, tries=2)
        for p in (gp or {}).get("data") or [] if isinstance(gp, dict) else []:
            a = (p.get("attributes") or {}).get("address")
            if a and is_solana_address(a):
                bt = (((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id") or ""
                cands.append({"pairAddress": a, "dexId": None, "liquidity": {"usd": _f((p.get("attributes") or {}).get("reserve_in_usd"))},
                              "baseToken": {"address": mint if bt.endswith(mint) else None}})
        cands = cands[:3]
    lab = labels_from(mint, src, pairs)
    rows, pool = None, None
    for p in cands:
        rows = fetch_trades(p["pairAddress"], get_transport)
        if rows:
            pool = p
            break
        if rows is None and pool is None:
            pool = p
    trades = normalize_trades(rows or [], mint)
    liq = _liq(pool) if pool else None
    rep = analyze(trades, lab, liq, now)
    if rows is None and cands:
        rep.update({"verdict": "unknown", "reasons": ["trades_unavailable"]})
    if not cands:
        rep.update({"verdict": "unknown", "reasons": ["no_pool"]})
    rep.update({
        "mint": mint, "input": addr, "symbol": lab["symbol"], "pool": (pool or {}).get("pairAddress"),
        "pool_dex": (pool or {}).get("dexId"), "on_curve": (pool or {}).get("dexId") in CURVE_DEXES,
        "liquidity_usd": liq, "jup_1h": lab["jup_1h"], "holders": lab["holders"], "sources": lab["sources"],
        "trades_ok": rows is not None, "now": now, "elapsed_s": time.time() - t0, "cached": False,
        "pools_seen": len(pairs),
    })
    if use_cache and get_transport is None and rep.get("verdict") != "unknown":
        with _cache_lock:
            _cache[mint] = (time.time(), dict(rep))
            if len(_cache) > 500:
                for k in sorted(_cache, key=lambda k: _cache[k][0])[:250]:
                    _cache.pop(k, None)
    return rep
