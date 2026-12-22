#!/usr/bin/env python3
"""Draft builders for scheduled Costco Cat ($CCAT) group posts. NEVER posts; tg.py content <kind> @file does.

  feeds.py recap [--slot am|pm] [--news FILE] [--no-news] [--verify-links]
      BTC/ETH/SOL price + 24h (CoinGecko, Coinbase fallback), top trending Solana memes (GeckoTerminal),
      and 2-3 headlines. Without --news the draft keeps a {NEWS} placeholder (tg.py refuses to post it).
      FILE = JSON [{"title","source","url"}] or lines "Title | Source | https://url".
  feeds.py whale [--hours 6] [--min-usd 10000]
      single trades >= min on the top trending Solana meme pools (GeckoTerminal trades). Never lists $CCAT sells.
  feeds.py launchwatch
      tokens under 24h old with real volume/liquidity that pass every red-flag check (redflags.analyse).
Each writes <kind>/YYYY-MM-DD[-slot].txt (+ .json) and prints the path and draft. Exit 0 with "NO_POST" if nothing qualifies.
"""
import json, os, re, sys, time, argparse
from datetime import datetime, timezone
import requests
import redflags as RF

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = RF.CFG
FC = CFG.get("features", {})
CA = CFG["contract_address"]
MAJORS = {s.upper() for s in CFG.get("redflag_exclude_majors", [])}
EXCL_MINTS = set(CFG.get("redflag_exclude_mints", [])) | {CA}
DEX_HOSTS = re.compile(r"(?i)(pump\.fun|dexscreener|jup\.ag|raydium|birdeye|photon|gmgn|bullx|moonshot|letsbonk|bonk\.fun|believe\.app|axiom\.trade)")
get = RF.get    # patched in tests

def ts_parse(s):
    try: return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception: return None

def ago(t):
    m = max(1, int((time.time() - t) / 60))
    return f"{m} min ago" if m < 60 else f"{m // 60}h ago"

def outpath(kind, suffix=""):
    d = os.path.join(HERE, kind); os.makedirs(d, exist_ok=True)
    return os.path.join(d, time.strftime("%Y-%m-%d") + suffix)

def gt_trending(pages=(1,)):
    pools, inc = [], {}
    for pg in pages:
        d = get(f"https://api.geckoterminal.com/api/v2/networks/solana/trending_pools?page={pg}&include=base_token,quote_token") or {}
        pools += d.get("data") or []
        for x in d.get("included") or []: inc[x["id"]] = x.get("attributes") or {}
        if len(pages) > 1: time.sleep(2.1)
    return pools, inc

def _tok(p, inc, side):
    tid = (((p.get("relationships") or {}).get(side + "_token") or {}).get("data") or {}).get("id", "")
    a = inc.get(tid) or {}
    return tid.replace("solana_", ""), (a.get("symbol") or "").strip()

def meme_side(p, inc):
    """Return (mint, symbol, side) of the meme token in a pool, or None if both sides are majors."""
    bm, bs = _tok(p, inc, "base"); qm, qs = _tok(p, inc, "quote")
    if bm and bs.upper().lstrip("$") not in MAJORS and bm not in EXCL_MINTS - {CA}: return bm, bs, "base"
    if qm and qs.upper().lstrip("$") not in MAJORS and qm not in EXCL_MINTS - {CA}: return qm, qs, "quote"
    return None

def sym(s): return RF.safe_label(s, None)[1]

# ---------------- recap ----------------
def prices():
    d = get("https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum,solana&vs_currencies=usd&include_24hr_change=true")
    out, src = {}, "CoinGecko"
    if d:
        for k, s in (("bitcoin", "BTC"), ("ethereum", "ETH"), ("solana", "SOL")):
            if (d.get(k) or {}).get("usd"): out[s] = (d[k]["usd"], d[k].get("usd_24h_change"))
    if len(out) < 3:
        src = "Coinbase"
        for s in ("BTC", "ETH", "SOL"):
            if s in out: continue
            x = get(f"https://api.exchange.coinbase.com/products/{s}-USD/stats")
            if x and RF.f(x.get("last")) and RF.f(x.get("open")):
                out[s] = (RF.f(x["last"]), 100 * (RF.f(x["last"]) - RF.f(x["open"])) / RF.f(x["open"]))
    return out, src

def trending_memes(n=5):
    pools, inc = gt_trending()
    out, seen = [], set()
    for p in pools:
        ms = meme_side(p, inc)
        if not ms or ms[0] in seen or ms[0] == CA: continue
        ch = RF.f(((p.get("attributes") or {}).get("price_change_percentage") or {}).get("h24"))
        if ms[2] == "quote" and ch is not None: ch = None          # pool % is for the base token; don't guess
        seen.add(ms[0]); s = sym(ms[1])
        if s.startswith("("): continue
        out.append({"mint": ms[0], "symbol": s, "chg24": ch})
        if len(out) >= n: break
    return out

def load_news(path, verify=False):
    raw = open(path).read().strip()
    items = []
    try:
        for x in json.loads(raw): items.append((x["title"].strip(), (x.get("source") or "").strip(), x["url"].strip()))
    except Exception:
        for line in raw.splitlines():
            parts = [p.strip() for p in line.split("|")]
            if len(parts) >= 3: items.append((parts[0], parts[1], parts[2]))
    items = [i for i in items if i[0] and re.match(r"^https://\S+$", i[2]) and not DEX_HOSTS.search(i[2])][:3]
    if verify:
        ok = []
        for t, s, u in items:
            try:
                r = requests.get(u, timeout=15, allow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})
                if r.status_code < 400: ok.append((t, s, u))
                else: print(f"news link dropped ({r.status_code}): {u}", file=sys.stderr)
            except Exception as e:
                print(f"news link dropped ({type(e).__name__}): {u}", file=sys.stderr)
        items = ok
    return items

def build_recap(px, src, memes, news, slot):
    head = ("☀️ Morning market recap" if slot == "am" else "🌙 Evening market recap") + " · " + time.strftime("%a %b %-d")
    lines = [head, ""]
    for s in ("BTC", "ETH", "SOL"):
        if s in px:
            p, c = px[s]
            lines.append(f"{s} ${p:,.2f} ({c:+.1f}% 24h)" if p < 1000 else f"{s} ${p:,.0f} ({c:+.1f}% 24h)")
    lines.append(f"Prices: {src}")
    if memes:
        lines += ["", "🔥 Trending Solana memes (GeckoTerminal):",
                  ", ".join(f"${m['symbol']}" + (f" {m['chg24']:+.0f}%" if m["chg24"] is not None else "") for m in memes),
                  "Trending = most traded, not a pick. Run /check before you touch anything."]
    if news is None:
        lines += ["", "📰 Headlines", "{NEWS}"]
    elif news:
        lines += ["", "📰 Headlines"] + [f"• {t}" + (f" ({s})" if s else "") + f"\n  {u}" for t, s, u in news]
    lines += ["", "What's everyone watching? 👇", "NFA, DYOR. Not affiliated with Costco Wholesale."]
    return "\n".join(lines)

def cmd_recap(a):
    slot = a.slot or ("am" if time.localtime().tm_hour < 15 else "pm")
    px, src = prices(); memes = trending_memes()
    news = None if not (a.news or a.no_news) else ([] if a.no_news else load_news(a.news, a.verify_links))
    if a.news and not news: print("warning: no usable news items; section dropped", file=sys.stderr)
    txt = build_recap(px, src, memes, news, slot)
    base = outpath("recap", "-" + slot)
    json.dump({"generated_at": time.time(), "prices": px, "price_source": src, "memes": memes, "news": news}, open(base + ".json", "w"), indent=1)
    open(base + ".txt", "w").write(txt + "\n")
    return base + ".txt", txt

# ---------------- whale ----------------
def whale_trades(hours, min_usd, n_pools):
    pools, inc = gt_trending()
    out, seen = [], set()
    cutoff = time.time() - hours * 3600
    checked = 0
    for p in pools:
        ms = meme_side(p, inc)
        if not ms: continue
        addr = (p.get("attributes") or {}).get("address")
        if not addr: continue
        checked += 1
        if checked > n_pools: break
        time.sleep(2.1)                                   # GeckoTerminal free tier ~30 calls/min
        d = get(f"https://api.geckoterminal.com/api/v2/networks/solana/pools/{addr}/trades?trade_volume_in_usd_greater_than={int(min_usd)}") or {}
        for tr in d.get("data") or []:
            at = tr.get("attributes") or {}
            t = ts_parse(at.get("block_timestamp") or "")
            usd = RF.f(at.get("volume_in_usd"), 0)
            if not t or t < cutoff or usd < min_usd or at.get("is_anomalous"): continue
            kind = at.get("kind")
            if ms[2] == "quote": kind = {"buy": "sell", "sell": "buy"}.get(kind)
            if kind not in ("buy", "sell"): continue
            if ms[0] == CA and kind == "sell": continue      # never post $CCAT sells
            h = at.get("tx_hash")
            if h in seen: continue
            seen.add(h)
            out.append({"mint": ms[0], "symbol": sym(ms[1]), "kind": kind, "usd": usd, "ts": t, "wallet": at.get("tx_from_address"), "tx": h})
    return out, checked

def build_whale(trades, hours, min_usd, post_max):
    if not trades: return None
    trades = sorted(trades, key=lambda x: -x["usd"])[:post_max]
    lines = [f"🐋 Whale Watch · last {hours}h", f"Single trades of ${min_usd / 1000:,.0f}K+ on trending Solana memes (GeckoTerminal data).", ""]
    for x in trades:
        w = x["wallet"] or ""
        lines.append(f"{'🟢' if x['kind'] == 'buy' else '🔴'} ${x['symbol']} {x['kind']} ${RF.fmt_usd(x['usd'])} · {ago(x['ts'])} · wallet {w[:4]}…{w[-4:]}")
        lines.append(f"   solscan.io/tx/{x['tx']}")
    wallets = {}
    for x in trades: wallets.setdefault(x["wallet"], []).append(x)
    rep = [(w, v) for w, v in wallets.items() if w and len(v) >= 2]
    for w, v in rep[:2]:
        lines.append(f"🔁 Wallet {w[:4]}…{w[-4:]} made {len(v)} of these trades ({', '.join(sorted({'$' + y['symbol'] for y in v}))})")
    lines += ["", "Big trades can be bots, market makers or arbitrage, and one wallet can split trades. Info only, not advice. NFA, DYOR. /check <CA> before anything."]
    return "\n".join(lines)

def cmd_whale(a):
    hours = a.hours or FC.get("whale_lookback_hours", 6); mn = a.min_usd or FC.get("whale_min_usd", 10000)
    trades, checked = whale_trades(hours, mn, int(FC.get("whale_pools", 10)))
    txt = build_whale(trades, hours, mn, int(FC.get("whale_post_max", 6)))
    base = outpath("whale", time.strftime("-%H%M"))
    json.dump({"generated_at": time.time(), "pools_checked": checked, "trades": trades}, open(base + ".json", "w"), indent=1)
    open(base + ".txt", "w").write((txt or "NO_POST") + "\n")
    return base + ".txt", txt or "NO_POST"

# ---------------- launch watch ----------------
def launch_candidates():
    mints = []
    for pg in (1, 2, 3):
        d = get(f"https://api.geckoterminal.com/api/v2/networks/solana/new_pools?page={pg}&include=base_token,quote_token") or {}
        inc = {x["id"]: x.get("attributes") or {} for x in d.get("included") or []}
        for p in d.get("data") or []:
            ms = meme_side(p, inc)
            if ms: mints.append(ms[0])
        time.sleep(2.1)
    pools, inc = gt_trending((1, 2))
    for p in pools:
        ms = meme_side(p, inc)
        if ms: mints.append(ms[0])
    for url in ("https://api.dexscreener.com/token-profiles/latest/v1", "https://api.dexscreener.com/token-boosts/latest/v1",
                "https://api.dexscreener.com/token-boosts/top/v1"):
        for x in get(url) or []:
            if isinstance(x, dict) and x.get("chainId") == "solana": mints.append(x.get("tokenAddress"))
    return [m for m in dict.fromkeys(mints) if m and RF.SOL_MINT.match(m) and m not in EXCL_MINTS]

def launch_scan():
    L = {"min_age_hours": 2, "max_age_hours": 24, "min_liquidity_usd": 25000, "min_volume_h24_usd": 100000, "max_rugcheck": 12, "post_max": 3}
    L.update(FC.get("launchwatch") or {})
    mints = launch_candidates()
    mk = RF.dex_market(mints)
    pool = []
    for m, d in mk.items():
        if not d.get("created"): continue
        age = (time.time() - d["created"] / 1000) / 3600
        if not (L["min_age_hours"] <= age <= L["max_age_hours"]): continue
        if d["liq"] < L["min_liquidity_usd"] or d["vol24"] < L["min_volume_h24_usd"]: continue
        if (d.get("symbol") or "").upper() in MAJORS: continue
        pool.append((d["vol24"], m))
    pool.sort(reverse=True)
    passed, checked = [], []
    for _, m in pool[:L["max_rugcheck"]]:
        t = RF.analyse(m, mk[m], RF.rugcheck(m)); checked.append(t)
        if RF.passed_ok(t): passed.append((t, mk[m]))
        if len(passed) >= L["post_max"]: break
    return passed, checked, len(mints), len(pool)

def build_launch(passed):
    if not passed: return None
    lines = ["🆕 Launch Watch · " + time.strftime("%b %-d"),
             "Fresh Solana tokens (under 24h) with real volume that passed our checks today. Not a recommendation. NFA, DYOR.", ""]
    for t, mk in passed:
        label, _ = RF.safe_label(t.get("symbol"), t.get("name"))
        m = t["mint"]
        lines += [f"{label} · {RF.fmt_age(t.get('age_hours'))}", f"CA: {m}",
                  f"MC ${RF.fmt_usd(mk.get('mcap') or mk.get('fdv'))} · Liq ${RF.fmt_usd(mk.get('liq'))} · 24h vol ${RF.fmt_usd(mk.get('vol24'))}",
                  f"🔎 solscan.io/token/{m}\napp.bubblemaps.io/sol/token/{m}\nrugcheck.xyz/tokens/{m}", ""]
    lines += ["\"Passed\" means none of our on-chain red flags tripped at scan time. New tokens change fast and can still go to zero.",
              "Logged in /watchlog with today's price, wins and losses."]
    return "\n".join(lines)

def cmd_launch(a):
    passed, checked, n_cand, n_pool = launch_scan()
    txt = build_launch(passed)
    base = outpath("launchwatch")
    json.dump({"generated_at": time.time(), "candidates": n_cand, "eligible": n_pool, "checked": len(checked),
               "posted": [{"mint": t["mint"], "symbol": t.get("symbol"), "price": mk.get("price")} for t, mk in passed],
               "checked_detail": [{"mint": t["mint"], "symbol": t.get("symbol"), "flags": [f["key"] for f in t["flags"]], "notes": t["notes"][:4]} for t in checked]},
              open(base + ".json", "w"), indent=1)
    open(base + ".txt", "w").write((txt or "NO_POST") + "\n")
    return base + ".txt", txt or "NO_POST"

def main(argv):
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd")
    r = sp.add_parser("recap"); r.add_argument("--slot", choices=["am", "pm"]); r.add_argument("--news"); r.add_argument("--no-news", action="store_true"); r.add_argument("--verify-links", action="store_true")
    w = sp.add_parser("whale"); w.add_argument("--hours", type=float); w.add_argument("--min-usd", type=float)
    sp.add_parser("launchwatch")
    a = ap.parse_args(argv)
    if not a.cmd: print(__doc__); return 2
    path, txt = {"recap": cmd_recap, "whale": cmd_whale, "launchwatch": cmd_launch}[a.cmd](a)
    print(path); print(txt)
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
