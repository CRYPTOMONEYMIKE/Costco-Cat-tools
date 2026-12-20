#!/usr/bin/env python3
"""Daily Red Flag Alert scanner for the Costco Cat ($CCAT) Telegram group.

Finds ~20 trending / talked-about Solana meme tokens (excluding established memes, majors, stables and $CCAT),
measures on-chain red flags from free public APIs, and writes:
  redflags/YYYY-MM-DD.json   every token checked (flags, numbers, sources) + excluded list
  redflags/YYYY-MM-DD.txt    draft Telegram message with a {XCOORD} placeholder (routine fills or removes it)

Usage: redflags.py [--extra "TICKER:MINT,TICKER2:MINT2,TICKER3"] [--date YYYY-MM-DD] [--quiet]
Never posts anything. Never calls anything a scam: wording is "red flag" / "warning" / "worth checking" only.
Sources: Dexscreener (boosts, profiles, tokens, search), GeckoTerminal (trending pools), RugCheck (report).
"""
import json, os, re, sys, time, math, argparse
from datetime import datetime, timezone
import requests
import liquidity_check as LC

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json")))
R = CFG["redflag"]
OUT_DIR = os.path.join(HERE, "redflags")
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (CostcoCatRedFlag/1.0)", "Accept": "application/json"})
API_LOG = []
BANNED_WORDS = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")
URLISH = re.compile(r"(?i)(https?://|www\.|t\.me|\.(com|io|xyz|fun|net|org|gg|app)\b|@)")
SOL_MINT = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")

def get(url, tries=3, timeout=20, pause=1.2):
    for i in range(tries):
        try:
            r = S.get(url, timeout=timeout)
            if r.status_code == 200:
                API_LOG.append({"url": url.split("?")[0], "ok": True}); return r.json()
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(pause * (2 ** i) * (3 if r.status_code == 429 else 1)); continue
            API_LOG.append({"url": url.split("?")[0], "ok": False, "status": r.status_code}); return None
        except Exception as e:
            err = type(e).__name__
            time.sleep(pause * (2 ** i))
    API_LOG.append({"url": url.split("?")[0], "ok": False, "status": locals().get("err", "retries_exhausted")})
    return None

def f(x, d=None):
    try: return float(x)
    except Exception: return d

# ---------------- discovery ----------------
def discover(extra):
    """Return {mint: {"attention": float, "sources": [...]}}."""
    cands = {}
    def add(mint, src, rank, n, weight):
        if not mint or not SOL_MINT.match(mint): return
        c = cands.setdefault(mint, {"attention": 0.0, "sources": []})
        c["attention"] += weight * (1 - rank / max(n, 1))
        c["sources"].append(f"{src}#{rank + 1}")
    status = {}
    # GeckoTerminal trending pools (solana), pages 1-2
    gt = []
    for page in (1, 2):
        d = get(f"https://api.geckoterminal.com/api/v2/networks/solana/trending_pools?page={page}&include=base_token")
        if d and d.get("data"): gt += d["data"]
        time.sleep(1.5)
    for i, p in enumerate(gt):
        bid = (((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id", "")
        add(bid.replace("solana_", ""), "geckoterminal_trending", i, len(gt), 3.0)
    status["geckoterminal_trending_pools"] = len(gt)
    # Dexscreener boosts top + latest, profiles latest
    for name, url, w in (("dexscreener_boosts_top", "https://api.dexscreener.com/token-boosts/top/v1", 2.0),
                         ("dexscreener_boosts_latest", "https://api.dexscreener.com/token-boosts/latest/v1", 1.0),
                         ("dexscreener_profiles_latest", "https://api.dexscreener.com/token-profiles/latest/v1", 0.7)):
        d = get(url) or []
        sol = [x for x in d if isinstance(x, dict) and x.get("chainId") == "solana"]
        seen = []
        for x in sol:
            if x.get("tokenAddress") not in seen: seen.append(x.get("tokenAddress"))
        for i, m in enumerate(seen): add(m, name, i, len(seen), w)
        status[name] = len(seen)
    # extras: TICKER:MINT or TICKER (resolved via Dexscreener search, top Solana pair by volume)
    for item in [x.strip() for x in (extra or "").split(",") if x.strip()]:
        tick, _, mint = item.partition(":")
        mint = mint.strip()
        if not mint:
            d = get("https://api.dexscreener.com/latest/dex/search?q=" + requests.utils.quote(tick.strip().lstrip("$"))) or {}
            pairs = [p for p in d.get("pairs") or [] if p.get("chainId") == "solana"
                     and (p.get("baseToken") or {}).get("symbol", "").upper() == tick.strip().lstrip("$").upper()]
            pairs.sort(key=lambda p: f((p.get("volume") or {}).get("h24"), 0), reverse=True)
            matches = {p["baseToken"]["address"] for p in pairs}
            if len(matches) > 1:
                raise ValueError("Ambiguous ticker " + tick + "; supply TICKER:MINT")
            mint = next(iter(matches), "")
        if mint:
            add(mint, "extra:" + tick.strip().lstrip("$").upper(), 0, 1, 3.0)
    status["extra"] = len([x for x in (extra or "").split(",") if x.strip()])
    return cands, status

def dex_market(mints):
    """Dexscreener tokens/v1 batch (30 per call). Returns {mint: summary}."""
    out = {}
    for i in range(0, len(mints), 30):
        chunk = mints[i:i + 30]
        d = get("https://api.dexscreener.com/tokens/v1/solana/" + ",".join(chunk)) or []
        for p in d:
            if p.get("chainId") != "solana": continue
            m = (p.get("baseToken") or {}).get("address")
            if m not in chunk: continue
            o = out.setdefault(m, {"pairs": 0, "liq": 0.0, "vol24": 0.0, "fdv": None, "mcap": None, "created": None,
                                   "symbol": p["baseToken"].get("symbol"), "name": p["baseToken"].get("name"),
                                   "txh1": [0, 0], "txm5": [0, 0], "txh24": [0, 0], "top_pair_vol": -1})
            o["pairs"] += 1
            o["liq"] += f((p.get("liquidity") or {}).get("usd"), 0)
            v = f((p.get("volume") or {}).get("h24"), 0); o["vol24"] += v
            for k, key in (("txh1", "h1"), ("txm5", "m5"), ("txh24", "h24")):
                t = (p.get("txns") or {}).get(key) or {}
                o[k][0] += int(t.get("buys") or 0); o[k][1] += int(t.get("sells") or 0)
            if v > o["top_pair_vol"]:
                o["top_pair_vol"] = v; o["fdv"] = f(p.get("fdv")); o["mcap"] = f(p.get("marketCap"))
                o["price"] = f(p.get("priceUsd")); o["chg24"] = f((p.get("priceChange") or {}).get("h24"))
                o["pair"] = p.get("pairAddress")
                q = p.get("quoteToken") or {}
                o["quote_mint"] = q.get("address"); o["quote_symbol"] = q.get("symbol")
            c = p.get("pairCreatedAt")
            if c and (o["created"] is None or c < o["created"]): o["created"] = c
        time.sleep(0.4)
    return out

# ---------------- per-token checks ----------------
def rugcheck(mint):
    d = get(f"https://api.rugcheck.xyz/v1/tokens/{mint}/report", timeout=25)
    time.sleep(1.0)
    return d

def analyse(mint, mk, rc):
    now = time.time()
    t = {"mint": mint, "symbol": mk.get("symbol"), "name": mk.get("name"), "flags": [], "metrics": {}, "notes": [],
         "unknowns": ["Full control, liquidity-removal, sellability and identity coverage not verified"],
         "coverage_verified": False,
         "data": {"dexscreener": bool(mk), "rugcheck": bool(rc)}}
    M = t["metrics"]
    def metric(k, v, src): M[k] = {"value": v, "source": src}
    def flag(key, text, src):
        t["flags"].append({"key": key, "text": text, "weight": R["weights"].get(key, 1), "source": src})
    DS = "dexscreener.com tokens/v1"; RC = f"api.rugcheck.xyz/v1/tokens/{mint}/report"
    # age
    age_h = (now - mk["created"] / 1000) / 3600 if mk.get("created") else None
    metric("age_hours", round(age_h, 1) if age_h is not None else None, DS + " pairCreatedAt (oldest pair)")
    t["age_hours"] = age_h
    mcap = mk.get("mcap") or mk.get("fdv")
    metric("mcap_usd", round(mcap) if mcap else None, DS); metric("fdv_usd", round(mk["fdv"]) if mk.get("fdv") else None, DS)
    # Liquidity sanity check (Nov 10 2026): DexScreener vs RugCheck. Everything below uses the lower, conservative
    # RugCheck-checked figure; no RugCheck number => liquidity_unverified and liquidity is never treated as passing.
    lc = LC.assess(mk.get("liq"), rc, mk.get("quote_mint"), mk.get("pair"), mk.get("quote_symbol"))
    t["liquidity_check"] = lc
    liq_eff = lc["effective_liquidity_usd"]
    metric("liquidity_usd_dexscreener", round(mk.get("liq", 0)), DS + " (sum of Solana pairs; displayed value)")
    metric("liquidity_usd_rugcheck", round(lc["rugcheck_liquidity_usd"]) if lc["rugcheck_liquidity_usd"] is not None else None, RC + " totalMarketLiquidity")
    metric("liquidity_usd", round(liq_eff) if liq_eff is not None else None, "lower of DexScreener and RugCheck" if liq_eff is not None else "unverified")
    metric("liquidity_status", lc["status"], "liquidity_check.py")
    metric("volume_h24_usd", round(mk.get("vol24", 0)), DS)
    if lc["status"] == LC.MISMATCH:
        flag("liquidity_display_mismatch", f"Liquidity mismatch: DexScreener shows ${fmt_usd(mk.get('liq', 0))} but RugCheck reports ${fmt_usd(lc['rugcheck_liquidity_usd'])}; using the lower figure", DS + " vs " + RC)
        t["flags"][-1]["weight"] = 2
        t["notes"].append(lc["note"])
    elif lc["status"] == LC.UNVERIFIED:
        t["liquidity_unverified"] = True
        t["unknowns"].append("liquidity_unverified: " + "; ".join(lc["reasons"]))
        t["notes"].append(lc["note"])
    # liquidity vs mcap (skipped when liquidity is unverified)
    if mcap and liq_eff is not None:
        ratio = 100 * liq_eff / mcap
        metric("liq_to_mcap_pct", round(ratio, 2), DS + " mcap vs checked liquidity")
        if ratio < R["liq_to_mcap_min_pct"]:
            flag("low_liquidity", f"Thin liquidity: ${fmt_usd(liq_eff)} vs ${fmt_usd(mcap)} mcap ({ratio:.1f}%)", DS)
            if ratio >= R["liq_to_mcap_severe_pct"]: t["flags"][-1]["weight"] = 1
    # trade imbalance / bursts
    b1, s1 = mk.get("txh1", [0, 0]); b5, s5 = mk.get("txm5", [0, 0])
    metric("txns_h1", {"buys": b1, "sells": s1}, DS); metric("txns_m5", {"buys": b5, "sells": s5}, DS)
    if b1 + s1 >= R["imbalance_min_txns_h1"] and min(b1, s1) > 0:
        r1 = max(b1, s1) / min(b1, s1)
        if r1 >= R["imbalance_ratio"]:
            side = "buys" if b1 > s1 else "sells"
            flag("trade_imbalance", f"One-sided trading last hour: {b1:,} buys vs {s1:,} sells ({side} {r1:.1f}x)", DS)
    elif b1 + s1 >= R["imbalance_min_txns_h1"] and min(b1, s1) == 0:
        flag("trade_imbalance", f"One-sided trading last hour: {b1:,} buys vs {s1:,} sells", DS)
    avg5 = (b1 + s1) / 12 if (b1 + s1) else 0
    if b5 + s5 >= R["burst_min_txns_m5"] and avg5 and (b5 + s5) >= R["burst_m5_multiple"] * avg5 and min(b5, s5) > 0 \
            and max(b5, s5) / min(b5, s5) >= R["imbalance_ratio"]:
        side = "buy" if b5 > s5 else "sell"
        flag("trade_imbalance", f"Sudden {side} burst: {b5 + s5:,} trades in 5 min ({b5:,} buys / {s5:,} sells), {(b5 + s5) / avg5:.1f}x the hourly pace", DS)
    if not rc:
        t["notes"].append("RugCheck report unavailable: holder, authority, LP and insider checks skipped")
        return t
    tok = rc.get("token") or {}
    supply = f(tok.get("supply"), 0)
    meta = rc.get("tokenMeta") or {}
    t["symbol"] = t["symbol"] or meta.get("symbol"); t["name"] = t["name"] or meta.get("name")
    metric("rugcheck_score_normalised", rc.get("score_normalised"), RC)
    metric("total_holders", rc.get("totalHolders"), RC)
    # authorities
    ma, fa = rc.get("mintAuthority") or tok.get("mintAuthority"), rc.get("freezeAuthority") or tok.get("freezeAuthority")
    metric("mint_authority", ma, RC); metric("freeze_authority", fa, RC)
    if ma: flag("mint_authority", "Mint authority still on (more supply can be created)", RC)
    if fa: flag("freeze_authority", "Freeze authority still on (wallets can be frozen)", RC)
    # holders, excluding AMM / pool / locker / burn accounts
    known = rc.get("knownAccounts") or {}
    pool_owners = {a for a, v in known.items() if (v or {}).get("type") in ("AMM", "LOCKER")}
    for mkts in rc.get("markets") or []:
        pool_owners.add(mkts.get("pubkey")); pool_owners.add(mkts.get("liquidityA")); pool_owners.add(mkts.get("liquidityB"))
    burn = set(R["burn_addresses"])
    holders = [h for h in rc.get("topHolders") or []
               if h.get("owner") not in pool_owners and h.get("address") not in pool_owners
               and h.get("owner") not in burn and h.get("address") not in burn]
    pcts = sorted([f(h.get("pct"), 0) for h in holders], reverse=True)
    if pcts:
        top10 = sum(pcts[:10]); single = pcts[0]
        metric("top10_pct_ex_pools", round(top10, 2), RC + " topHolders minus AMM/locker/burn")
        metric("largest_holder_pct", round(single, 2), RC)
        if top10 > R["top10_pct"]: flag("top10", f"Top 10 wallets hold {top10:.0f}%", RC)
        if single > R["single_holder_pct"]: flag("single_holder", f"One wallet holds {single:.0f}%", RC)
        # near-identical holdings among top 20 (common bundle footprint)
        tol = R["identical_holdings_tolerance_pct"] / 100
        best = 0; best_v = 0
        for v in pcts[:20]:
            if v < 0.2: continue
            n = sum(1 for w in pcts[:20] if abs(w - v) <= v * tol)
            if n > best: best, best_v = n, v
        metric("identical_holdings_wallets", best, RC + " topHolders (±%s%%)" % R["identical_holdings_tolerance_pct"])
        if best >= R["identical_holdings_min_wallets"]:
            flag("identical_holdings", f"{best} top wallets hold near-identical amounts (~{best_v:.2f}% each), a common bundle footprint", RC)
    else:
        t["notes"].append("no non-pool holders listed by RugCheck")
    # creator / dev wallet
    cb = f(rc.get("creatorBalance"), 0)
    if supply:
        dev = 100 * cb / supply
        metric("creator_wallet_pct", round(dev, 2), RC + " creatorBalance")
        if dev > R["dev_pct"]: flag("dev_wallet", f"Creator wallet still holds {dev:.0f}%", RC)
    # insider / bundle networks (RugCheck graph). Sanity: a cluster of n wallets can't hold more than the n largest
    # non-pool holders combined (+ the 20th holder's % for each wallet beyond the top 20); bigger => pool/exchange mixed in.
    nets = rc.get("insiderNetworks") or []
    ub_list = sorted([f(h.get("pct"), 0) for h in holders], reverse=True)[:20]
    good, unclear = [], []
    for n in nets:
        size = int(n.get("activeAccounts") or n.get("size") or 0)
        pct = 100 * f(n.get("currentHolding"), 0) / supply if supply else 0
        bound = sum(ub_list[:size]) + max(0, size - len(ub_list)) * (ub_list[-1] if ub_list else 0)
        if size > R["insider_max_network_size"] or (ub_list and pct > bound + 0.5):
            unclear.append({"size": size, "pct": round(pct, 2)})
        else:
            good.append({"size": size, "pct": round(pct, 2)})
    ins_pct = sum(x["pct"] for x in good); n_wallets = sum(x["size"] for x in good)
    metric("insider_wallets_detected", rc.get("graphInsidersDetected"), RC)
    metric("insider_networks_used", good, RC + " insiderNetworks (passed sanity check)")
    metric("insider_networks_unclear", unclear, RC + " insiderNetworks (too large or holding exceeds possible; likely pools/exchanges, not used)")
    metric("insider_network_pct", round(ins_pct, 2), RC)
    if good and ins_pct >= R["insider_min_pct"]:
        flag("insiders", f"Linked wallets: {n_wallets} wallets in {len(good)} cluster{'s' if len(good) > 1 else ''} (connected by transfers) hold ~{ins_pct:.0f}%", RC)
        if ins_pct < R["insider_strong_pct"]: t["flags"][-1]["weight"] = R["weights"]["insiders"] - 1
    elif unclear and not good:
        t["notes"].append(f"RugCheck lists {len(unclear)} large wallet network(s) whose holdings can't be verified; not flagged")
    # LP lock / burn on the main market (largest liquidity)
    best_m, best_l = None, -1
    for m in rc.get("markets") or []:
        lp = m.get("lp") or {}
        liq = f(lp.get("quoteUSD"), 0) + f(lp.get("baseUSD"), 0)
        if liq > best_l: best_m, best_l = m, liq
    if best_m:
        mt = best_m.get("marketType") or ""
        lpp = f((best_m.get("lp") or {}).get("lpLockedPct"))
        metric("main_market", {"type": mt, "liquidity_usd": round(best_l), "lp_locked_pct": lpp}, RC + " markets[].lp")
        concentrated = re.search(r"(?i)dlmm|clmm|whirlpool|damm", mt)
        if concentrated:
            t["notes"].append(f"main pool is {mt}: LP lock not applicable/measurable")
        elif best_l >= R["min_liquidity_usd_for_lp_check"] and lpp is not None and lpp < R["lp_locked_min_pct"]:
            flag("lp_unlocked", f"Liquidity not locked/burned: only {lpp:.0f}% of LP locked", RC)
    for risk in rc.get("risks") or []:
        t["notes"].append(f"RugCheck risk: {risk.get('name')} ({risk.get('level')})")
    return t

def passed_ok(t):
    """Clean pass: no flags, both data sources present, no unverifiable wallet networks, no RugCheck risk notes."""
    return (not t.get("liquidity_unverified")
            and t.get("liquidity_check", {}).get("status") == "ok"
            and not t.get("unknowns", ["coverage not verified"])
            and t.get("coverage_verified") is True
            and not t["flags"] and t["data"]["rugcheck"] and t["data"]["dexscreener"]
            and not (t["metrics"].get("insider_networks_unclear") or {}).get("value")
            and not any(n.startswith("RugCheck risk") for n in t["notes"]))

# ---------------- formatting ----------------
def fmt_usd(x):
    x = f(x, 0)
    for div, s in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if x >= div: return f"{x / div:.1f}{s}"
    return f"{x:.0f}"

def fmt_age(h):
    if h is None: return "age unknown"
    if h < 1: return f"{max(1, round(h * 60))} min old"
    if h < 48: return f"{h:.0f}h old"
    return f"{h / 24:.0f} days old"

def safe_label(sym, name):
    sym = re.sub(r"[^\w]", "", (sym or ""))[:14] or "?"
    name = re.sub(r"\s+", " ", (name or "")).strip()[:28]
    bad = lambda s: (not s) or BANNED_WORDS.search(s) or URLISH.search(s) or any(re.search(p, s, re.I) for p in CFG.get("disrespect_patterns", []))
    if bad(sym): sym = "(ticker hidden)"
    return (f"{name} (${sym})" if name and not bad(name) and name.lower() != sym.lower() else f"${sym}"), sym

HEADER = "🚩 Daily Red Flag Alert\nNot scam calls, just on-chain warnings to keep you safe. Always verify yourself. NFA, DYOR."
FOOTER = "More on reading these: /learn bundles · /learn pumpdump"

def short_ca(m):
    """Public text never shows a full contract address (Mike, Nov 17 2026): first 6 + "…" + last 4."""
    m = (m or "").strip()
    return f"{m[:6]}…{m[-4:]}" if len(m) > 12 else (m or "?")

def token_block(t):
    label, _ = safe_label(t.get("symbol"), t.get("name"))
    lines = [f"{label} · {fmt_age(t.get('age_hours'))}", f"CA: {short_ca(t['mint'])}"]
    fl = sorted(t["flags"], key=lambda x: -x["weight"])
    seen = set()
    for x in fl:
        if x["key"] in seen: continue
        seen.add(x["key"]); lines.append("• " + x["text"])
        if len(seen) >= 3: break
    extra = len({x['key'] for x in fl}) - len(seen)
    if extra > 0: lines[-1] += f" (+{extra} more)"
    if t.get("age_hours") is not None and t["age_hours"] < R["young_hours"] and {"top10", "single_holder", "insiders", "identical_holdings"} & {x["key"] for x in fl}:
        lines.append("ℹ️ High concentration is common in the first hours")
    # Verify links would carry the full CA, so they are not in public text; full mint stays in redflags/<date>.json.
    lines.append("🔎 Verify on solscan.io / rugcheck.xyz: match the first 6 and last 4 characters")
    return "\n".join(lines)

def build_message(flagged, passed, checked=None):
    parts = [HEADER]
    body = []
    for t in flagged[:R["post_max"]]:
        blk = token_block(t)
        cur = len("\n\n".join(parts + body + [blk, "{XCOORD}", FOOTER])) + 120
        if len(body) >= R["post_min"] and cur > R["max_chars"]: break
        body.append(blk)
    if not body: body.append("No tokens tripped our red-flag checks today. 👀 Still verify before you buy.")
    parts += body + ["{XCOORD}"]
    if passed:
        labels = []
        for t in passed[:R["passed_max"]]:
            full, sym = safe_label(t.get("symbol"), t.get("name"))
            if sym.startswith("("): continue
            dup = sum(1 for u in (checked or passed) if (u.get("symbol") or "").upper() == sym.upper()) > 1
            labels.append(full if dup else f"${sym.upper()}")
        labels = list(dict.fromkeys(labels))
        if labels: parts.append("Research watchlist (not a safety rating): " + ", ".join(labels))
    parts.append(FOOTER)
    msg = "\n\n".join(parts)
    assert not BANNED_WORDS.search(re.sub(r"rugcheck\.xyz/tokens/\w+", "", msg).replace("Not scam calls", "")), "banned word in draft"
    return msg, len(body)

# ---------------- main ----------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--extra", default=""); ap.add_argument("--date", default=time.strftime("%Y-%m-%d"))
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--snapshot", action="store_true", help="Write unique research snapshots; do not overwrite daily files")
    a = ap.parse_args()
    t0 = time.time()
    cands, src_status = discover(a.extra)
    excl_mints = set(CFG.get("redflag_exclude_mints", [])) | {CFG["contract_address"]}
    excl_sym = {s.upper() for s in CFG.get("redflag_exclude", [])}
    majors = {s.upper() for s in CFG.get("redflag_exclude_majors", [])}
    excluded = []
    mints = [m for m in cands if m not in excl_mints]
    excluded += [{"mint": m, "reason": "excluded mint ($CCAT / major / stable / established)"} for m in cands if m in excl_mints]
    mk = dex_market(mints)
    pool = []
    for m in mints:
        d = mk.get(m)
        if not d:
            excluded.append({"mint": m, "reason": "no Solana pairs on Dexscreener"}); continue
        sym = (d.get("symbol") or "").upper().lstrip("$")
        fdv = max(d.get("fdv") or 0, d.get("mcap") or 0)
        age_d = (time.time() - d["created"] / 1000) / 86400 if d.get("created") else None
        reason = None
        if sym in majors: reason = f"major/stable ({sym})"
        elif sym in excl_sym and fdv >= CFG.get("redflag_exclude_symbol_min_fdv", 20e6): reason = f"established meme ({sym})"
        elif fdv > R["max_fdv_usd"]: reason = f"FDV ${fmt_usd(fdv)} > ${fmt_usd(R['max_fdv_usd'])}"
        elif age_d is not None and age_d > R["max_age_days"]: reason = f"older than {R['max_age_days']} days ({age_d:.0f}d)"
        elif d["vol24"] < R["min_volume_h24_usd"] and not any(s.startswith("extra:") for s in cands[m]["sources"]):
            reason = f"24h volume ${fmt_usd(d['vol24'])} < ${fmt_usd(R['min_volume_h24_usd'])}"
        if reason:
            excluded.append({"mint": m, "symbol": d.get("symbol"), "reason": reason}); continue
        score = cands[m]["attention"] + 0.6 * math.log10(max(d["vol24"], 1))
        pool.append((score, m))
    pool.sort(reverse=True)
    chosen = pool[:R["top_n"]]
    for s, m in pool[R["top_n"]:]:
        excluded.append({"mint": m, "symbol": mk[m].get("symbol"), "reason": "outside top %d by attention" % R["top_n"]})
    checked = []
    for rank, (score, m) in enumerate(chosen, 1):
        rc = rugcheck(m)
        t = analyse(m, mk[m], rc)
        t["attention_rank"] = rank; t["attention_score"] = round(score, 3); t["discovered_via"] = cands[m]["sources"]
        t["severity"] = sum(max(y["weight"] for y in t["flags"] if y["key"] == k) for k in {x["key"] for x in t["flags"]})
        checked.append(t)
    flagged = sorted([t for t in checked if t["flags"]], key=lambda t: (-t["severity"], t["attention_rank"]))
    passed = [t for t in checked if passed_ok(t)]
    msg, n_posted = build_message(flagged, passed, checked)
    os.makedirs(OUT_DIR, exist_ok=True)
    out = {"date": a.date, "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
           "runtime_seconds": round(time.time() - t0, 1), "sources_status": src_status,
           "api_failures": [x for x in API_LOG if not x["ok"]],
           "rules": {k: R[k] for k in ("top10_pct", "single_holder_pct", "dev_pct", "insider_min_pct", "lp_locked_min_pct",
                                       "liq_to_mcap_min_pct", "imbalance_ratio", "imbalance_min_txns_h1", "burst_m5_multiple",
                                       "burst_min_txns_m5", "identical_holdings_min_wallets", "max_fdv_usd", "max_age_days",
                                       "min_volume_h24_usd", "top_n")},
           "counts": {"candidates": len(cands), "checked": len(checked), "excluded": len(excluded), "flagged": len(flagged),
                      "passed": len(passed), "in_message": n_posted},
           "posted_mints": [t["mint"] for t in flagged[:n_posted]],
           "passed_mints": [{"mint": t["mint"], "symbol": t.get("symbol"), "price": mk[t["mint"]].get("price")} for t in passed[:R["passed_max"]]],
           "checked": checked, "excluded": excluded, "message_chars": len(msg)}
    if a.snapshot:
        from research import save_snapshot
        jp, tp = save_snapshot(os.path.join(HERE, "research_drafts"), out, msg)
    else:
        jp = os.path.join(OUT_DIR, a.date + ".json"); tp = os.path.join(OUT_DIR, a.date + ".txt")
    json.dump(out, open(jp, "w"), indent=1, ensure_ascii=False)
    open(tp, "w").write(msg + "\n")
    if not a.quiet:
        print(json.dumps(out["counts"]), "->", jp)
        print(msg)

if __name__ == "__main__":
    main()
