#!/usr/bin/env python3
"""Costco Cat ($CCAT) community safety tools, Phase 1 + Phase 2 (built Dec 18 2026).

  /wallet <public address> Wallet Health Check (Phase 2): SOL, empty accounts + locked rent, delegates, spam/dust
  /bundle <CA>             Launch Bundle X-Ray (Phase 2): who grabbed supply in the first blocks, and do they still hold

  /dev <CA or $TICKER>     Dev Detective: who made the coin and what their earlier coins did
  /twins <CA|$TICKER|name> Copycat Checker: every coin using the same ticker/name, oldest first,
                           with the official Costco Cat CA pinned on top for any CCAT query
  /link <url>              Link Check: phishing / lookalike-domain check before connecting a wallet
  /check upgrade           dev-history line + Token-2022 trap section (features.check_reply calls check_extras)

Free public APIs only (no keys): RugCheck, Jupiter lite-api, DexScreener, GeckoTerminal,
GoPlus Solana token security, GoPlus phishing site, public Solana RPC. Never posts by itself.

CLI (read-only, never posts):
  safety_tools.py dev <CA|$TICKER>
  safety_tools.py twins <CA|$TICKER|name>
  safety_tools.py link <url>
  safety_tools.py traps <CA>
  safety_tools.py check <CA|$TICKER>      full /check reply including the new sections
"""
import json, os, re, sys, time, threading, unicodedata, difflib
from datetime import datetime, timezone
from urllib.parse import urlsplit, quote
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json")))
CA = CFG["contract_address"]
RPC = (CFG.get("features") or {}).get("solana_rpc", "https://api.mainnet-beta.solana.com")
UA = {"User-Agent": "CostcoCatBot/phase1 (+https://costcocat.com)", "Accept": "application/json"}
S = requests.Session(); S.headers.update(UA)
TOKEN_2022 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
SOL_MINT = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
EVM_ADDR = re.compile(r"^0x[0-9a-fA-F]{40}$")
EVM_CHAIN_IDS = {
    "ethereum": "1", "bsc": "56", "polygon": "137", "arbitrum": "42161",
    "base": "8453", "optimism": "10", "avalanche": "43114", "fantom": "250",
    "linea": "59144", "blast": "81457", "scroll": "534352", "zksync": "324",
}
EVM_CHAIN_LABELS = {
    "ethereum": "ETH", "bsc": "BSC", "polygon": "POLYGON", "arbitrum": "ARB",
    "base": "BASE", "optimism": "OP", "avalanche": "AVAX", "fantom": "FTM",
    "linea": "LINEA", "blast": "BLAST", "scroll": "SCROLL", "zksync": "ZKSYNC",
}
EVM_EXPLORERS = {
    "ethereum": "etherscan.io/token/", "bsc": "bscscan.com/token/",
    "polygon": "polygonscan.com/token/", "arbitrum": "arbiscan.io/token/",
    "base": "basescan.org/token/", "optimism": "optimistic.etherscan.io/token/",
    "avalanche": "snowtrace.io/token/", "blast": "blastscan.io/token/",
}
STANDARD_QUOTES = {
    "WETH", "ETH", "USDC", "USDT", "DAI", "USDBC", "WBNB", "BNB", "WMATIC",
    "POL", "WBTC", "WAVAX", "AVAX", "SOL", "WSOL", "CBBTC", "VIRTUAL", "AERO", "USDE",
}
CACHE_PATH = os.path.join(HERE, "safety_tools_cache.json")
CACHE_TTL = 15 * 60
_lock = threading.RLock()

try:
    import redflags as RF
    BANNED = RF.BANNED_WORDS
except Exception:                                   # pragma: no cover
    RF = None
    BANNED = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")

def now(): return time.time()
def pt_time(t=None): return time.strftime("%-I:%M %p", time.localtime(t or now())) + " PT"

# ---------------- HTTP + cache ----------------
def get_json(url, timeout=12, tries=2):
    """GET JSON or None. Never raises. Short retries on 429/5xx."""
    for i in range(tries):
        try:
            r = S.get(url, timeout=timeout)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (429, 500, 502, 503, 504) and i + 1 < tries:
                time.sleep(1.5 * (i + 1) * (2 if r.status_code == 429 else 1)); continue
            return None
        except Exception:
            if i + 1 < tries: time.sleep(1.0); continue
            return None
    return None

def rpc(method, params, timeout=10):
    res, _ = rpc2(method, params, timeout=timeout, tries=3)
    return res

def _cache_load():
    try:
        with open(CACHE_PATH, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}

def cached(key, fn):
    with _lock:
        e = _cache_load().get(key)
        if e and now() - e["at"] < CACHE_TTL: return e["v"]
    v = fn()
    # Review fix: never pin a failed result (ok: False, e.g. RPC 429 / RugCheck down) for the full TTL.
    failed = isinstance(v, dict) and v.get("ok") is False
    if v is not None and not failed:
        with _lock:
            c = _cache_load()
            t = now()
            c = {k: e for k, e in c.items() if t - e.get("at", 0) < CACHE_TTL}
            c[key] = {"at": t, "v": v}
            if len(c) > 500:
                c = dict(sorted(c.items(), key=lambda kv: kv[1].get("at", 0), reverse=True)[:500])
            try:
                tmp = CACHE_PATH + ".tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(c, fh)
                os.replace(tmp, CACHE_PATH)
            except Exception:
                pass
    return v

# ---------------- helpers ----------------
def fnum(x, d=None):
    try:
        if x is None or x == "": return d
        return float(x)
    except Exception:
        return d

def usd(x):
    x = fnum(x)
    if x is None: return "n/a"
    if x >= 1e9: return f"${x/1e9:.2f}B"
    if x >= 1e6: return f"${x/1e6:.2f}M"
    if x >= 1e3: return f"${x/1e3:.1f}K"
    return f"${x:,.0f}"

def parse_iso(s):
    if not s: return None
    try:
        s = str(s).replace("Z", "+00:00")
        s = re.sub(r"\.(\d{6})\d+", r".\1", s)
        d = datetime.fromisoformat(s)
        if d.tzinfo is None: d = d.replace(tzinfo=timezone.utc)
        return d.timestamp()
    except Exception:
        return None

def age_str(ts):
    if not ts: return "age ?"
    h = max(0.0, (now() - ts) / 3600)
    if h < 1: return f"{int(h*60)} min old"
    if h < 48: return f"{h:.0f} hours old"
    d = h / 24
    if d < 60: return f"{d:.0f} days old"
    if d < 730: return f"{d/30.4:.0f} months old"
    return f"{d/365:.1f} years old"

def date_str(ts):
    return time.strftime("%Y-%m-%d", time.gmtime(ts)) if ts else "?"

def clean_label(s, n=24):
    """Token names/symbols are attacker-controlled: hide links, mentions, banned words; trim."""
    s = unicodedata.normalize("NFKC", str(s or ""))
    s = re.sub(r"[\r\n\t]+", " ", s).strip()
    if not s or BANNED.search(s) or re.search(r"(?i)(https?:|www\.|t\.me|@)", s):
        return "(name hidden)"
    s = re.sub(r"[<>&]", "", s)
    return s[:n]

def safe_reply(text, fallback):
    chk = re.sub(r"(?i)rugcheck\.xyz/\S+", "", text).replace("RugCheck", "")
    return fallback if BANNED.search(chk) else text

def short(a, n=4):
    a = str(a or "")
    return a if len(a) <= 2 * n + 1 else f"{a[:n]}…{a[-n:]}"

# ---------------- data sources ----------------
def rugcheck(mint):
    return cached("rc:" + mint, lambda: get_json(f"https://api.rugcheck.xyz/v1/tokens/{mint}/report", timeout=15))

def jup_search(q):
    d = cached("jup:" + q.lower(), lambda: get_json("https://lite-api.jup.ag/tokens/v2/search?query=" + quote(q)))
    return d if isinstance(d, list) else []

def jup_token(mint):
    for x in jup_search(mint):
        if x.get("id") == mint: return x
    return None

def dex_search(q):
    d = cached("dex:" + q.lower(), lambda: get_json("https://api.dexscreener.com/latest/dex/search?q=" + quote(q)))
    return (d or {}).get("pairs") or []

def gt_search(q):
    d = cached("gt:" + q.lower(), lambda: get_json("https://api.geckoterminal.com/api/v2/search/pools?query=" + quote(q) + "&network=solana"))
    return (d or {}).get("data") or []

def goplus_token(mint):
    def f():
        d = get_json("https://api.gopluslabs.io/api/v1/solana/token_security?contract_addresses=" + mint, timeout=15)
        if not d or str(d.get("code")) != "1": return None
        return (d.get("result") or {}).get(mint) or None
    return cached("gp:" + mint, f)

def mint_account(mint):
    def f():
        r = rpc("getAccountInfo", [mint, {"encoding": "jsonParsed"}])
        if r is None: return None
        v = r.get("value")
        if not v: return {"missing": True}
        data = v.get("data")
        parsed = (data.get("parsed") or {}) if isinstance(data, dict) else {}
        return {"owner": v.get("owner"), "type": parsed.get("type"), "info": parsed.get("info") or {}}
    return cached("mint:" + mint, f)

def dex_token(ca):
    """Best DexScreener pair + aggregate info for any Solana or EVM contract address."""
    def _fetch():
        d = get_json(f"https://api.dexscreener.com/latest/dex/tokens/{quote(ca)}", timeout=12, tries=2)
        pairs = (d or {}).get("pairs") if isinstance(d, dict) else None
        if not pairs:
            return None
        ca_low = ca.lower()
        matching = [pr for pr in pairs if ((pr.get("baseToken") or {}).get("address") or "").lower() == ca_low]
        cand = matching or pairs
        cand.sort(key=lambda pr: fnum((pr.get("liquidity") or {}).get("usd"), 0) or 0, reverse=True)
        top = cand[0]
        bt = top.get("baseToken") or {}
        qt = top.get("quoteToken") or {}
        info = top.get("info") or {}
        socials = info.get("socials") or []
        websites = [w.get("url") for w in (info.get("websites") or []) if isinstance(w, dict) and w.get("url")]
        tx24 = (top.get("txns") or {}).get("h24") or {}
        std_liq = sum(
            (fnum((pr.get("liquidity") or {}).get("usd"), 0) or 0)
            for pr in cand
            if ((pr.get("quoteToken") or {}).get("symbol") or "").upper() in STANDARD_QUOTES
        )
        return {
            "chain_id": (top.get("chainId") or "").lower(),
            "pair_address": top.get("pairAddress") or "",
            "dex_id": top.get("dexId") or "",
            "symbol": bt.get("symbol") or "",
            "name": bt.get("name") or "",
            "quote_symbol": qt.get("symbol") or "",
            "price_usd": fnum(top.get("priceUsd")),
            "mc": fnum(top.get("marketCap")) or fnum(top.get("fdv")),
            "fdv": fnum(top.get("fdv")),
            "liquidity_usd": fnum((top.get("liquidity") or {}).get("usd")),
            "volume_24h": fnum((top.get("volume") or {}).get("h24")),
            "change_24h": fnum((top.get("priceChange") or {}).get("h24")),
            "buys_24h": int(tx24.get("buys") or 0),
            "sells_24h": int(tx24.get("sells") or 0),
            "pair_created_at": (fnum(top.get("pairCreatedAt")) or 0) / 1000.0 if top.get("pairCreatedAt") else None,
            "total_pairs": len(cand),
            "std_quote_liq": std_liq,
            "websites": websites[:2],
            "socials": socials[:4],
            "url": top.get("url") or "",
        }
    return cached("dex_tok:" + ca.lower(), _fetch)

def dex_tokens_batch(mints):
    """{mint: best_pair_summary} using free DexScreener batch endpoint (up to 30 mints/call, max 90)."""
    out = {}
    uniq = [m for m in dict.fromkeys(mints) if m][:90]
    for k in range(0, len(uniq), 30):
        chunk = uniq[k:k + 30]
        d = get_json("https://api.dexscreener.com/latest/dex/tokens/" + ",".join(chunk), timeout=10, tries=2)
        pairs = (d or {}).get("pairs") if isinstance(d, dict) else None
        if not pairs:
            continue
        by_mint = {}
        for pr in pairs:
            bt = pr.get("baseToken") or {}
            addr = bt.get("address")
            if not addr:
                continue
            liq = fnum((pr.get("liquidity") or {}).get("usd"), 0) or 0
            cur = by_mint.get(addr)
            if cur is None or liq > (cur.get("liquidity_usd") or 0):
                by_mint[addr] = {
                    "symbol": bt.get("symbol") or "",
                    "name": bt.get("name") or "",
                    "price_usd": fnum(pr.get("priceUsd")),
                    "liquidity_usd": liq,
                    "mc": fnum(pr.get("marketCap")) or fnum(pr.get("fdv")),
                    "volume_24h": fnum((pr.get("volume") or {}).get("h24"), 0) or 0,
                    "change_24h": fnum((pr.get("priceChange") or {}).get("h24")),
                }
        out.update(by_mint)
    return out

def goplus_evm_token(chain_num, ca):
    """GoPlus EVM token_security lookup (free public API, cached)."""
    def _fetch():
        d = get_json(f"https://api.gopluslabs.io/api/v1/token_security/{chain_num}?contract_addresses={ca.lower()}", timeout=12, tries=2)
        res = (d or {}).get("result") if isinstance(d, dict) else None
        if not isinstance(res, dict) or not res:
            return None
        return res.get(ca.lower()) or next(iter(res.values()), None)
    return cached(f"gp_evm:{chain_num}:{ca.lower()}", _fetch)

def goplus_phishing(url):
    d = get_json("https://api.gopluslabs.io/api/v1/phishing_site?url=" + quote(url, safe=""), timeout=12)
    if not d or str(d.get("code")) != "1": return None
    return d.get("result") or {}

# ---------------- resolve CA / ticker ----------------
def resolve(arg, features_resolve=None):
    """Return (mint, note) or (None, error)."""
    a = (arg or "").strip()
    if not a: return None, None
    if SOL_MINT.match(a): return a, None
    if a.upper().lstrip("$") == "CCAT": return CA, None
    if features_resolve:
        m, note = features_resolve(a)
        if m: return m, note
    t = a.lstrip("$")
    best = None
    for x in jup_search(t):
        if (x.get("symbol") or "").upper().lstrip("$") == t.upper():
            if best is None or fnum(x.get("liquidity"), 0) > fnum(best.get("liquidity"), 0): best = x
    if best: return best["id"], f"Several tokens can use ${t.upper()}; this is the one with the most liquidity on Jupiter. Always match the full CA."
    return None, f"Couldn't find a Solana token for {clean_label(a, 30)}. Try the full contract address."

# ================= #1 Dev Detective =================
DEAD_MC = 5000.0

def dev_info(mint):
    rc = rugcheck(mint) or {}
    jp = jup_token(mint) or {}
    creator = rc.get("creator") or jp.get("dev")
    ct = rc.get("creatorTokens")
    earlier = [x for x in ct if x.get("mint") != mint] if isinstance(ct, list) else None
    risks = [r.get("name") or "" for r in (rc.get("risks") or [])]
    audit = jp.get("audit") or {}
    lp = rc.get("launchpad")
    info = {
        "mint": mint, "creator": creator, "rc_ok": bool(rc), "jup_ok": bool(jp),
        "symbol": (rc.get("tokenMeta") or {}).get("symbol") or jp.get("symbol"),
        "name": (rc.get("tokenMeta") or {}).get("name") or jp.get("name"),
        "earlier_listed": None if earlier is None else len(earlier),
        "earlier_dead": None if earlier is None else sum(1 for x in earlier if (fnum(x.get("marketCap"), 0) or 0) < DEAD_MC),
        "creator_history_flag": any(re.search(r"(?i)creator history", r) for r in risks),
        "risk_names": risks,
        "dev_mints": audit.get("devMints"), "dev_migrations": audit.get("devMigrations"),
        "launchpad": (lp.get("name") if isinstance(lp, dict) else None) or jp.get("launchpad"),
        "creator_balance_pct": None,
        "earlier_sample": [],
    }
    try:
        supply = fnum((rc.get("token") or {}).get("supply"))
        cb = fnum(rc.get("creatorBalance"))
        if supply and cb is not None: info["creator_balance_pct"] = round(100 * cb / supply, 2)
    except Exception:
        pass
    if earlier:
        for x in sorted(earlier, key=lambda x: parse_iso(x.get("createdAt")) or 0, reverse=True)[:5]:
            info["earlier_sample"].append({"mint": x.get("mint"), "mc": fnum(x.get("marketCap")), "at": parse_iso(x.get("createdAt"))})
    info["total_launches_est"] = max(info["earlier_listed"] or 0, int(fnum(info["dev_mints"], 0) or 0))
    return info

def dev_verdict(d):
    if not d["rc_ok"] and not d["jup_ok"]:
        return "❓", "Couldn't load creator data for this coin right now. Try again in a few minutes."
    if not d["creator"]:
        return "❓", "Couldn't find who created this coin."
    total = d["total_launches_est"]; dead = d["earlier_dead"] or 0
    if d["creator_history_flag"]:
        return "🚩", "Careful! RugCheck marks this creator's history as a danger sign: coins they made before later crashed to almost nothing."
    if total >= 50:
        return "🚩", f"Careful! This creator makes coins non-stop: about {total:,} coins so far. People who launch that many usually move on fast and leave holders behind."
    if total >= 10:
        return "⚠️", f"Heads up: this creator has launched about {total:,} coins before. Serial launchers often abandon their older coins."
    if dead >= 3:
        return "⚠️", f"Heads up: {dead} of this creator's earlier coins are now worth under {usd(DEAD_MC)}."
    if total >= 2:
        return "🟡", f"This creator has launched about {total - 1} other coin{'s' if total - 1 != 1 else ''} before. See how those did before trusting this one."
    if (d["earlier_listed"] in (0, None)) and (d["dev_mints"] in (None, 0, 1)) and (d["earlier_listed"] == 0 or d["rc_ok"] or d["jup_ok"]):
        return "✅", "No earlier coins found for this creator. That's a good sign, but not a guarantee."
    return "🟡", "Creator history is incomplete. Check the details below."

def dev_lines(d, header=True):
    icon, verdict = dev_verdict(d)
    label = clean_label(d.get("symbol") or d.get("name") or "?")
    lines = []
    if header:
        lines += [f"🕵️ Dev Detective: ${label}", f"CA: {d['mint']}", ""]
    lines += [f"{icon} {verdict}", "", "Details:"]
    lines.append(f"• Creator wallet: {d['creator'] or 'not found'}")
    if d["earlier_listed"] is not None:
        lines.append(f"• Earlier coins by this creator (RugCheck list): {d['earlier_listed']}" + (f" ({d['earlier_dead']} now under {usd(DEAD_MC)} market cap)" if d["earlier_listed"] else ""))
    else:
        lines.append("• Earlier coins list: not provided by RugCheck for this coin")
    if d["dev_mints"] is not None:
        lines.append(f"• Coins launched by this dev, all time (Jupiter): {int(d['dev_mints']):,}" + (f" · graduated: {int(d['dev_migrations']):,}" if d.get("dev_migrations") is not None else ""))
    lines.append(f"• Creator-history danger mark (RugCheck): {'YES' if d['creator_history_flag'] else 'no'}")
    if d["creator_balance_pct"] is not None:
        lines.append(f"• Creator wallet holds now: {d['creator_balance_pct']}% of supply")
    if d.get("launchpad"):
        lines.append(f"• Launchpad: {clean_label(d['launchpad'], 20)}")
    if d["earlier_sample"]:
        lines.append("• Latest earlier coins by this creator:")
        for x in d["earlier_sample"]:
            lines.append(f"   - {short(x['mint'], 5)} · MC {usd(x['mc'])} · made {date_str(x['at'])}")
    if d["mint"] == CA:
        lines.append("• This is the official Costco Cat ($CCAT) CA.")
    return lines

def dev_reply(arg, features_resolve=None):
    if not (arg or "").strip():
        return "🕵️ Dev Detective: add the contract address.\nUse it in 🔎 Contract Scans: /dev <CA>\nExample: /dev " + CA
    mint, note = resolve(arg, features_resolve)
    if not mint: return note
    d = dev_info(mint)
    lines = dev_lines(d)
    if note and mint != CA: lines.insert(3, "ℹ️ " + note)
    lines += [""]
    if d.get("creator"): lines.append(f"🔎 Creator wallet: solscan.io/account/{d['creator']}")
    lines += [f"rugcheck.xyz/tokens/{mint}", f"Checked {pt_time()}. Public on-chain data, not a guarantee or advice. NFA, DYOR."]
    return safe_reply("\n".join(lines), "Couldn't format that dev check safely. Verify: rugcheck.xyz/tokens/" + mint)

def dev_summary_for_check(mint):
    """Short lines for /check. Never raises."""
    try:
        d = dev_info(mint)
        icon, verdict = dev_verdict(d)
        bits = []
        if d["earlier_listed"] is not None: bits.append(f"{d['earlier_listed']} earlier coins listed (RugCheck)")
        if d["dev_mints"] is not None: bits.append(f"{int(d['dev_mints']):,} all-time launches (Jupiter)")
        if d["creator_history_flag"]: bits.append("creator-history danger mark: YES")
        out = [f"🕵️ Dev check: {icon} {verdict}"]
        if bits: out.append("   " + " · ".join(bits))
        if d.get("creator"): out.append(f"   Creator: {d['creator']} · full details: /dev <same CA>")
        return out
    except Exception:
        return []

# ================= #3a Token-2022 trap check =================
def _st(x):
    return isinstance(x, dict) and str(x.get("status", "0")) == "1"

def trap_info(mint):
    gp = goplus_token(mint)
    acct = mint_account(mint)
    program = (acct or {}).get("owner")
    ext = {}
    if acct and acct.get("info"):
        for e in acct["info"].get("extensions") or []:
            ext[e.get("extension")] = e.get("state") or {}
    is2022 = (program == TOKEN_2022) or bool(ext)
    traps, notes = [], []
    t = {"mint": mint, "gp_ok": gp is not None, "rpc_ok": bool(acct) and not acct.get("missing"),
         "program": program, "is2022": is2022, "extensions": sorted(ext.keys())}
    gp = gp or {}
    # transfer fee
    fee_bps = None
    tf = ext.get("transferFeeConfig")
    if tf:
        fee_bps = max(int(fnum((tf.get("newerTransferFee") or {}).get("transferFeeBasisPoints"), 0)),
                      int(fnum((tf.get("olderTransferFee") or {}).get("transferFeeBasisPoints"), 0)))
    gtf = gp.get("transfer_fee") or {}
    if fee_bps is None and isinstance(gtf, dict) and gtf:
        fee_bps = int(round(fnum((gtf.get("current_fee_rate") or {}).get("fee_rate"), 0) * 100))
    fee_up = bool(tf and tf.get("transferFeeConfigAuthority")) or _st(gp.get("transfer_fee_upgradable"))
    if fee_bps:
        traps.append(("high" if fee_bps >= 500 else "med", f"Transfer fee: {fee_bps/100:g}% is taken on every transfer/sell" + (" and the fee can be changed" if fee_up else "")))
    elif fee_bps == 0 and fee_up:
        notes.append("Transfer-fee setting exists at 0%, but an authority could raise it later")
    # transfer hook
    hook_prog = (ext.get("transferHook") or {}).get("programId") if "transferHook" in ext else None
    gp_hooks = gp.get("transfer_hook") or []
    if hook_prog:
        traps.append(("high", f"Transfer hook: every transfer runs an extra program ({short(hook_prog, 5)}) that can block sells"))
    elif gp_hooks:
        traps.append(("high", "Transfer hook: every transfer runs an extra program that can block sells"))
    elif "transferHook" in ext and (ext["transferHook"] or {}).get("authority"):
        notes.append("Transfer-hook slot exists (empty now) and an authority could add a hook later")
    # permanent delegate
    pd = (ext.get("permanentDelegate") or {}).get("delegate") if "permanentDelegate" in ext else None
    if pd:
        traps.append(("high", f"Permanent delegate: {short(pd, 5)} can move or burn this token out of ANY holder's wallet"))
    # freeze / mint
    info = (acct or {}).get("info") or {}
    freeze = info.get("freezeAuthority")
    mintauth = info.get("mintAuthority")
    if freeze or _st(gp.get("freezable")):
        traps.append(("high", "Freeze authority is ON: the creator can freeze your tokens so you can't sell"))
    if mintauth or _st(gp.get("mintable")):
        traps.append(("med", "Mint authority is ON: the creator can print more tokens"))
    # non-transferable
    if ext.get("nonTransferable") is not None or str(gp.get("non_transferable", "0")) == "1":
        traps.append(("high", "Non-transferable: this token cannot be sent or sold"))
    # default frozen
    das = ext.get("defaultAccountState")
    if (isinstance(das, dict) and str(das.get("accountState", "")).lower() == "frozen") or str(gp.get("default_account_state", "1")) == "2":
        traps.append(("high", "New wallets get this token frozen by default; only the creator can unfreeze"))
    if "pausableConfig" in ext:
        traps.append(("high", "Pausable: an authority can pause all transfers"))
    if "mintCloseAuthority" in ext or _st(gp.get("closable")):
        notes.append("The mint account can be closed by its close authority")
    if _st(gp.get("metadata_mutable")):
        notes.append("Name/logo/metadata can still be changed")
    if _st(gp.get("balance_mutable_authority")):
        notes.append("An authority can change holder balances")
    t.update(traps=traps, notes=notes, fee_bps=fee_bps, trusted=bool(gp.get("trusted_token")),
             permanent_delegate=pd, hook=hook_prog)
    return t

def trap_lines(t):
    if not t["gp_ok"] and not t["rpc_ok"]:
        return ["🧪 Token traps (Token-2022): couldn't load this check right now."]
    kind = "Token-2022 (newer token type that can carry hidden rules)" if t["is2022"] else "classic SPL token"
    high = [x for x in t["traps"] if x[0] == "high"]
    if high:
        lines = [f"🧪 Token traps: 🚩 Found {len(t['traps'])} trap{'s' if len(t['traps']) > 1 else ''}. Read before buying:"]
    elif t["traps"]:
        lines = ["🧪 Token traps: ⚠️ Some powers are still switched on. Read before buying:"]
    else:
        lines = ["🧪 Token traps: ✅ No hidden token traps found."]
    lines.append(f"   Type: {kind}")
    for lvl, txt in t["traps"]:
        lines.append(("   🚩 " if lvl == "high" else "   ⚠️ ") + txt)
    for n in t["notes"][:4]:
        lines.append("   ℹ️ " + n)
    if t["extensions"]:
        lines.append("   Extensions on-chain: " + ", ".join(t["extensions"]))
    if t["trusted"]:
        lines.append("   ℹ️ GoPlus lists this as a trusted token (big issuer).")
    src = " + ".join(s for s, ok in (("GoPlus", t["gp_ok"]), ("Solana RPC", t["rpc_ok"])) if ok)
    lines.append(f"   Source: {src}")
    return lines

def check_extras(mint):
    """Lines appended to /check: dev history + Token-2022 traps. Never raises."""
    out = []
    try: out += dev_summary_for_check(mint)
    except Exception: pass
    try: out += trap_lines(trap_info(mint))
    except Exception: pass
    return out

# ================= #2 Copycat Checker =================
def norm_sym(s):
    return re.sub(r"[^A-Z0-9]", "", unicodedata.normalize("NFKC", str(s or "")).upper())

def norm_name(s):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKC", str(s or "")).lower())

def is_ccat_query(q):
    q = (q or "").strip()
    if q == CA: return True
    if norm_sym(q) == "CCAT": return True
    return "costco" in q.lower()

def gather_twins(query):
    q = query.strip()
    by_ca = q if SOL_MINT.match(q) else None
    target_sym = target_name = None
    if by_ca:
        jp = jup_token(by_ca) or {}
        rc = {} if jp else (rugcheck(by_ca) or {})
        target_sym = jp.get("symbol") or (rc.get("tokenMeta") or {}).get("symbol")
        target_name = jp.get("name") or (rc.get("tokenMeta") or {}).get("name")
        if not target_sym and not target_name:
            for p in (get_json("https://api.dexscreener.com/latest/dex/tokens/" + by_ca) or {}).get("pairs") or []:
                b = p.get("baseToken") or {}
                if b.get("address") == by_ca:
                    target_sym, target_name = b.get("symbol"), b.get("name"); break
        if not target_sym and not target_name and by_ca != CA:
            return None, None, None, {}
        term = target_sym or target_name
    else:
        target_name = q
        target_sym = q.lstrip("$") if re.fullmatch(r"\$?[A-Za-z0-9$]{1,12}", q) else None
        term = q.lstrip("$")
    ccat = is_ccat_query(q) or by_ca == CA or norm_sym(target_sym) == "CCAT" or "costco" in (target_name or "").lower()
    if ccat:
        term = "CCAT"; target_sym, target_name = "CCAT", "Costco Cat"
    toks = {}
    def add(mint, src, **kw):
        if not mint or not SOL_MINT.match(mint): return
        t = toks.setdefault(mint, {"mint": mint, "sources": set()})
        t["sources"].add(src)
        for k, v in kw.items():
            if v in (None, ""): continue
            if k == "created":
                t["created"] = min(t["created"], v) if t.get("created") else v
            elif k == "liq":
                t["liq"] = max(fnum(t.get("liq"), 0) or 0, fnum(v, 0) or 0)
            elif not t.get(k):
                t[k] = v
    sources = []
    js = jup_search(term)
    if js: sources.append("Jupiter")
    for x in js:
        add(x.get("id"), "Jupiter", symbol=x.get("symbol"), name=x.get("name"), liq=fnum(x.get("liquidity")),
            created=parse_iso(x.get("createdAt")) or parse_iso((x.get("firstPool") or {}).get("createdAt")), holders=x.get("holderCount"))
    ds = dex_search(term)
    if ds: sources.append("DexScreener")
    for p in ds:
        if p.get("chainId") != "solana": continue
        b = p.get("baseToken") or {}
        created = fnum(p.get("pairCreatedAt"))
        add(b.get("address"), "DexScreener", symbol=b.get("symbol"), name=b.get("name"),
            liq=fnum((p.get("liquidity") or {}).get("usd")), created=created / 1000 if created else None)
        qb = p.get("quoteToken") or {}
        if qb.get("address") and norm_sym(qb.get("symbol")) == norm_sym(term):
            add(qb.get("address"), "DexScreener", symbol=qb.get("symbol"), name=qb.get("name"))
    gs = gt_search(term)
    if gs: sources.append("GeckoTerminal")
    for p in gs:
        a = p.get("attributes") or {}
        rel = (p.get("relationships") or {})
        names = (a.get("name") or "").split(" / ")
        for side, idx in (("base_token", 0), ("quote_token", 1)):
            tid = ((rel.get(side) or {}).get("data") or {}).get("id") or ""
            mint = tid.split("_", 1)[1] if tid.startswith("solana_") else None
            sym = names[idx].strip() if len(names) > idx else None
            if side == "quote_token" and norm_sym(sym) != norm_sym(term): continue
            add(mint, "GeckoTerminal", symbol=sym, liq=fnum(a.get("reserve_in_usd")) if side == "base_token" else None,
                created=parse_iso(a.get("pool_created_at")))
    if ccat:
        for extra in ("Costco Cat", "Costco"):
            for x in jup_search(extra):
                if "costco" in (x.get("name") or "").lower() or norm_sym(x.get("symbol")) == "CCAT":
                    add(x.get("id"), "Jupiter", symbol=x.get("symbol"), name=x.get("name"), liq=fnum(x.get("liquidity")),
                        created=parse_iso(x.get("createdAt")))
    ts, tn = norm_sym(target_sym), norm_name(target_name)
    out = {}
    for m, t in toks.items():
        s, n = norm_sym(t.get("symbol")), norm_name(t.get("name"))
        match = bool(ts and s == ts) or bool(tn and n and n == tn)
        if not by_ca and not target_sym and tn and n: match = tn in n
        if by_ca and m == by_ca: match = True
        if ccat and (s == "CCAT" or ("costco" in n and "cat" in n)): match = True
        if match: out[m] = t
    return target_sym, target_name, by_ca, {"toks": out, "sources": sources, "ccat": ccat}

def twins_reply(query):
    q = (query or "").strip()
    if not q:
        return "👯 Copycat Checker: add a ticker, name or CA.\nUse it in 🔎 Contract Scans: /twins $CCAT\nIt lists every coin using that ticker, oldest first."
    target_sym, target_name, by_ca, res = gather_twins(q)
    if not res:
        return "👯 Couldn't find that token. Try the full contract address or a $TICKER."
    toks = dict(res["toks"])
    ccat = res["ccat"]
    off = None
    if ccat:
        off = toks.pop(CA, None) or {"mint": CA}
        if not off.get("created") or not off.get("liq"):
            jp = jup_token(CA) or {}
            off["created"] = off.get("created") or parse_iso(jp.get("createdAt"))
            off["liq"] = off.get("liq") or fnum(jp.get("liquidity"))
    others = sorted(toks.values(), key=lambda t: (t.get("created") is None, t.get("created") or 0))
    label = clean_label(target_sym or target_name or q, 16).lstrip("$")
    lines = ["👯 Copycat Checker: $" + label, ""]
    n = len(others)
    if ccat:
        lines.append("✅ The ONLY official Costco Cat ($CCAT) is the one pinned at the top 📌")
        lines.append(f"👯 We found {n} other coin{'s' if n != 1 else ''} using the CCAT ticker or Costco name. None of them is Costco Cat.")
        if by_ca and by_ca != CA:
            lines.append(f"🚩 The CA you checked ({by_ca}) is NOT the official Costco Cat.")
    else:
        if n <= 1:
            lines.append(f"✅ Only {n} coin found with this ticker/name in our searches.")
        else:
            lines.append(f"⚠️ {n} different coins use this ticker or name! Always match the full contract address before buying.")
        if by_ca: lines.append(f"You checked: {by_ca}")
    lines.append("")
    if ccat:
        lines.append("📌 OFFICIAL Costco Cat ($CCAT) ✅")
        lines.append(f"CA: {CA}")
        meta = f"   Created {date_str(off.get('created'))} ({age_str(off.get('created'))})"
        if off.get("liq"): meta += f" · Liq {usd(off.get('liq'))}"
        lines.append(meta)
        lines.append("")
    show = others[:10]
    if show:
        lines.append("Other coins with this ticker/name, oldest first:" if ccat else "Coins with this ticker/name, oldest first:")
    for i, t in enumerate(show, 1):
        sym = clean_label(t.get("symbol") or "?", 12).lstrip("$"); nm = clean_label(t.get("name") or "", 22)
        flags = []
        if ccat: flags.append("NOT official")
        if (fnum(t.get("liq"), 0) or 0) < 1000: flags.append("tiny liquidity")
        if t.get("created") and now() - t["created"] < 86400: flags.append("under 1 day old")
        if by_ca and t["mint"] == by_ca: flags.append("← the CA you checked")
        lines.append(f"{i}. {nm} ($" + sym + f") · {age_str(t.get('created'))} · Liq {usd(t.get('liq'))}")
        lines.append(f"   {t['mint']}" + (f" · ⚠️ {', '.join(flags)}" if flags else ""))
    if n > len(show):
        lines.append(f"…and {n - len(show)} more.")
    if not others and not ccat:
        lines.append("No coins found for that search.")
    src = ', '.join(res['sources']) or 'no source answered'
    if ccat:
        lines += ["", f"Searched: {src}. Search results can miss coins, so the official Costco Cat CA is always pinned by us, not by search ranking.",
                  "Tip: copy the CA from /ca, never from a DM or a random post."]
    else:
        lines += ["", f"Searched: {src}.", "Tip: always match the full CA before you buy."]
    lines.append(f"Checked {pt_time()}. NFA, DYOR.")
    return safe_reply("\n".join(lines), "Couldn't format that copycat check safely. Official Costco Cat CA: /ca")

# ================= #3b /link =================
OFFICIAL = {
    "costcocat.com": "Costco Cat", "costcopussycat.com": "Costco Cat", "phantom.com": "Phantom", "phantom.app": "Phantom", "jup.ag": "Jupiter",
    "jupiter.ag": "Jupiter", "raydium.io": "Raydium", "pump.fun": "pump.fun", "solscan.io": "Solscan",
    "dexscreener.com": "DexScreener", "rugcheck.xyz": "RugCheck", "meteora.ag": "Meteora", "backpack.app": "Backpack",
    "solflare.com": "Solflare", "birdeye.so": "Birdeye", "magiceden.io": "Magic Eden", "tensor.trade": "Tensor",
    "orca.so": "Orca", "embercurve.fun": "EmberCurve",
}
BRAND_KEYS = {"phantom": "Phantom", "jupiter": "Jupiter", "raydium": "Raydium", "costcocat": "Costco Cat",
              "costco-cat": "Costco Cat", "solscan": "Solscan", "solflare": "Solflare", "backpack": "Backpack",
              "dexscreener": "DexScreener", "meteora": "Meteora", "magiceden": "Magic Eden", "rugcheck": "RugCheck"}
BAIT_WORDS = ["claim", "airdrop", "connect", "verify", "validate", "reward", "bonus", "gift", "giveaway", "restore",
              "recover", "unlock", "sync", "support", "whitelist", "presale", "drainer", "wallet"]
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "cutt.ly", "is.gd", "shorturl.at", "rb.gy", "rebrand.ly", "s.id", "v.gd", "tiny.cc", "ow.ly", "buff.ly"}
HOMO = str.maketrans({"0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i", "|": "l"})

def defang(u):
    u = re.sub(r"(?i)^http", "hxxp", str(u))
    return u.replace(".", "[.]")

def lev(a, b):
    if a == b: return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]

def skeleton(host):
    h = host.lower()
    if "xn--" in h:
        try: h = h.encode("ascii").decode("idna")
        except Exception: pass
    h = unicodedata.normalize("NFKD", h)
    h = "".join(c for c in h if not unicodedata.combining(c))
    h = h.replace("vv", "w")
    return h.translate(HOMO)

RISKY_TLDS = {"zip", "mov", "xyz", "top", "click", "bond", "rest", "quest", "cfd", "sbs", "icu", "cyou"}
def danger_tld(base):
    return base.rsplit(".", 1)[-1] in RISKY_TLDS

def base_domain(host):
    parts = host.lower().strip(".").split(".")
    if len(parts) >= 3 and parts[-2] in ("co", "com", "org", "net") and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])

def link_checks(raw):
    u = (raw or "").strip().strip("<>()[]{}\"'")
    if not u: return None
    u2 = u if re.match(r"(?i)^[a-z][a-z0-9+.-]*://", u) else "https://" + u
    try:
        sp = urlsplit(u2)
        host = (sp.hostname or "").lower().rstrip(".")
    except Exception:
        return {"input": u, "bad": True}
    r = {"input": u, "scheme": (sp.scheme or "").lower(), "host": host, "path": sp.path or "", "query": sp.query or "",
         "userinfo": bool(sp.username or sp.password), "flags": [], "warn": [], "notes": [], "official": None, "port": None}
    try: r["port"] = sp.port
    except Exception: pass
    if not host or ("." not in host):
        r["bad"] = True; return r
    # full code audit H1 (Jan 1 2027): browsers treat a backslash as "/" and drop hidden characters, so
    # "https://evil.com<backslash>.phantom.com" opens evil.com. Never call such a link official.
    if chr(92) in u or any(ord(c) < 33 or ord(c) == 127 for c in u) or any(c in host for c in "%/?#[]" + chr(92)):
        r["flags"].append("Has a backslash or hidden character in the address: your browser may open a completely different website than the one shown.")
        r["trick_chars"] = True
        try:   # round 3: analyse the site a browser really opens
            host = (urlsplit(u2.replace(chr(92), "/")).hostname or host).lower().rstrip(".")
            r["host"] = host
        except Exception:
            pass
    uni = host
    if "xn--" in host:
        try: uni = host.encode("ascii").decode("idna")
        except Exception: uni = host
        r["flags"].append(f"Punycode domain: written as {host}, shown as {uni}. Punycode is often used to fake real letters.")
    if any(ord(c) > 127 for c in host + uni):
        r["flags"].append("Uses non-English letters that can look exactly like normal letters (lookalike-letter trick).")
    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", host):
        r["warn"].append("Uses a raw IP address instead of a website name.")
    if r["userinfo"]:
        r["flags"].append("Has an @ in the address: the real website is the part AFTER the @.")
    if r["scheme"] != "https":
        r["warn"].append(f"Not HTTPS ({r['scheme']}). Real wallet and trading sites use https.")
    base = base_domain(host)
    r["base"] = base
    if base in OFFICIAL and not r["userinfo"] and not r.get("trick_chars"):
        r["official"] = OFFICIAL[base]
    if not r["official"]:
        skel_base = skeleton(base)
        sb = skel_base.split(".")[0]
        for off, brand in OFFICIAL.items():
            so = skeleton(off); sob = so.split(".")[0]
            if skel_base == so:
                r["flags"].append(f"Lookalike of {off} ({brand}) made with swapped letters.")
            elif len(sob) >= 5 and sb != sob and lev(sb, sob) <= (1 if len(sob) <= 6 else 2):
                r["flags"].append(f"Looks very similar to {off} ({brand}) but is NOT the same site.")
            elif len(sob) >= 3 and sb != sob and (sb.replace("-", "") == sob) :
                r["flags"].append(f"Looks very similar to {off} ({brand}) but is NOT the same site.")
        hostflat = skeleton(host).replace("-", "")
        for key, brand in BRAND_KEYS.items():
            if key.replace("-", "") in hostflat:
                r["flags"].append(f"Uses the {brand} name in a domain that {brand} does not own.")
                break
        for off, brand in OFFICIAL.items():
            if off in host and not (host == off or host.endswith("." + off)):
                msg = f"Contains '{off}' but the real website here is {base}."
                if msg not in r["flags"]: r["flags"].append(msg)
                break
        # jup.ag-style with dash: jup-ag.xyz
        for off, brand in OFFICIAL.items():
            dashed = off.replace(".", "-")
            if dashed in host and off not in host:
                msg = f"Looks like {off} ({brand}) with a dash instead of a dot."
                if msg not in r["flags"]: r["flags"].append(msg)
                break
    words = (host + " " + r["path"] + " " + r["query"]).lower()
    hits = [w for w in BAIT_WORDS if w in words]
    if hits and not r["official"]:
        r["warn"].append("Contains bait words often used by wallet drainers: " + ", ".join(hits[:5]))
    if base in SHORTENERS:
        r["warn"].append("Shortened link: it hides the real website.")
    if r["port"] and r["port"] not in (80, 443):
        r["warn"].append(f"Uses an unusual port ({r['port']}).")
    if len(host) > 40 or host.count("-") >= 3:
        r["notes"].append("Very long or dash-heavy domain.")
    if danger_tld(base):
        r["notes"].append("This domain ending is often used by throwaway fake sites.")
    # de-duplicate flags
    r["flags"] = list(dict.fromkeys(r["flags"]))
    return r

_PHISH_SET = None
_PHISH_LOCK = threading.Lock()
PHISH_FEED_PATH = os.path.join(HERE, "job2a_phishing_drainer_domains.json")

def _get_phish_set():
    """Lazy-load Kepler #2's ~493k phishing/drainer domain feed into an O(1) set."""
    global _PHISH_SET
    if _PHISH_SET is not None:
        return _PHISH_SET
    with _PHISH_LOCK:
        if _PHISH_SET is not None:
            return _PHISH_SET
        s = set()
        if os.path.exists(PHISH_FEED_PATH):
            try:
                with open(PHISH_FEED_PATH, encoding="utf-8") as fh:
                    data = json.load(fh)
                    doms = data.get("domains") if isinstance(data, dict) else data
                    if isinstance(doms, list):
                        s = {str(d).strip().lower() for d in doms if d}
            except Exception:
                s = set()
        _PHISH_SET = s
        return _PHISH_SET

def check_local_phish(host, base):
    """Return True if host (without www.) or base domain is in the local ~493k phishing/drainer list."""
    ps = _get_phish_set()
    if not ps:
        return False
    # Review fix: strip trailing dots (FQDN form "evil.com.") and check every parent suffix, so
    # multi-level subdomains like a.b.evil.com are caught when evil.com is listed.
    h = (host or "").strip().lower().rstrip(".")
    if h.startswith("www."):
        h = h[4:]
    b = (base or "").strip().lower().rstrip(".")
    if (h and h in ps) or (b and b in ps):
        return True
    parts = [p for p in h.split(".") if p]
    return any(".".join(parts[i:]) in ps for i in range(1, max(len(parts) - 1, 1)))

def link_reply(raw):
    raw = (raw or "").strip()
    if not raw:
        return "🔗 Link Check: add the link.\nExample: /link costcocat.com\nWorks in any topic. We don't open the link; we only check its address and reputation."
    c = link_checks(raw.split()[0])
    if not c or c.get("bad"):
        return "🔗 That doesn't look like a website link. Example: /link costcocat.com"
    # Phase 11A: lookalike engine v2 (pumps.fan / pumpp.fun style fakes). Adds flags only; blocklist,
    # GoPlus and formatting below are unchanged. If the module is missing, the old checks still run.
    try:
        import lookalike_v2
        lookalike_v2.augment_link_checks(c)
    except Exception:
        pass
    target = c["input"] if "://" in c["input"] else "https://" + c["input"]
    local_hit = check_local_phish(c["host"], c["base"]) and not c["official"]
    gp = goplus_phishing(target)
    gp_hit = bool(gp) and str(gp.get("phishing_site", 0)) == "1"
    gp_bad = [x for x in ((gp or {}).get("website_contract_security") or []) if x]
    danger = local_hit or gp_hit or (bool(c["flags"]) and not c["official"]) or (c["official"] and c["userinfo"])
    show = defang if (danger or c["warn"] or gp_bad) else (lambda x: x)
    def _safe_url_label(s):
        s2 = show(s)
        return "(link hidden — flagged text)" if BANNED.search(s2) else s2
    lines = [f"🔗 Link Check: {_safe_url_label(c['input'][:120])}", f"Website: {_safe_url_label(c['host'])}", ""]
    if danger:
        lines.append("🚩 DANGER: this looks like a fake or phishing site. Do NOT connect your wallet and NEVER type your seed phrase.")
    elif c["warn"] or gp_bad:
        lines.append("⚠️ Be careful: this link has warning signs. Don't connect your wallet unless you are 100% sure it's real.")
    elif c["official"]:
        lines.append(f"✅ This is the real {c['official']} website ({c['base']}), and no phishing warnings came up.")
    elif gp is None:
        lines.append("🟡 No lookalike tricks found in the address, but the phishing database didn't answer. Stay careful.")
    else:
        lines.append("🟡 No phishing or lookalike tricks found. Still, only connect your wallet on sites you know and typed yourself.")
    lines += ["", "Why:"]
    if c["official"]: lines.append(f"• Domain {c['base']} is the official {c['official']} site.")
    for x in c["flags"]: lines.append("• 🚩 " + x)
    for x in c["warn"]: lines.append("• ⚠️ " + x)
    for x in c["notes"]: lines.append("• ℹ️ " + x)
    phish_n = len(_get_phish_set())
    if phish_n:
        lines.append(f"• Local drainer/phishing blocklist ({phish_n:,} domains): " + ("🚩 LISTED AS KNOWN FAKE/DRAINER SITE" if local_hit else "not listed"))
    lines.append("• GoPlus phishing database: " + ("no answer right now" if gp is None else ("🚩 LISTED AS PHISHING" if gp_hit else "not listed as phishing")))
    if gp_bad:
        lines.append(f"• GoPlus: the site interacts with {len(gp_bad)} risky contract(s)")
    lines += ["", "Rules: real teams never DM you links. Type costcocat.com yourself. Never share your seed phrase.",
              f"Checked {pt_time()}. A clean check is not a guarantee. NFA, DYOR."]
    return safe_reply("\n".join(lines), "Couldn't format that link check safely. When unsure, don't connect your wallet.")

# ================= Phase 2 (Dec 18 2026): #4 Wallet Health Check + #5 Launch Bundle X-Ray =================
import base64
from concurrent.futures import ThreadPoolExecutor

TOKEN_CLASSIC = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
SYSTEM_PROGRAM = "11111111111111111111111111111111"
LAMPORTS = 1_000_000_000
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_pool2 = ThreadPoolExecutor(max_workers=6, thread_name_prefix="p2")

def b58decode(s):
    n = 0
    for ch in s:
        i = _B58.find(ch)
        if i < 0: return None
        n = n * 58 + i
    b = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(s) - len(s.lstrip("1"))
    return b"\x00" * pad + b

def valid_pubkey(s):
    if not s or not SOL_MINT.match(s): return False
    b = b58decode(s)
    return b is not None and len(b) == 32

def rpc2(method, params, timeout=8, deadline=None, tries=3):
    """JSON-RPC with retry/backoff on 429/5xx. Returns (result, error_text). Never raises."""
    err = "no answer"
    for i in range(tries):
        if deadline and now() > deadline: return None, "time limit"
        to = timeout
        if deadline: to = max(1.0, min(timeout, deadline - now()))
        try:
            r = S.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=to)
            if r.status_code == 200:
                d = r.json()
                if "result" in d: return d["result"], None
                e = d.get("error") or {}
                err = f"rpc error {e.get('code')}"
                if e.get("code") in (429, -32429) and i + 1 < tries:
                    time.sleep(1.0 * (i + 1)); continue
                return None, err
            err = f"http {r.status_code}"
            if r.status_code in (429, 500, 502, 503, 504) and i + 1 < tries:
                wait = 0.8 * (i + 1) * (1.5 if r.status_code == 429 else 1)
                if deadline and now() + wait > deadline: return None, err + " (rate limited)"
                time.sleep(wait); continue
            return None, err
        except Exception as e:
            err = type(e).__name__
            if i + 1 < tries and not (deadline and now() + 0.7 > deadline):
                time.sleep(0.7); continue
            return None, err
    return None, err

def sol(lamports):
    return f"{(lamports or 0) / LAMPORTS:.6f}".rstrip("0").rstrip(".") if lamports else "0"

def jup_tokens_batch(mints):
    """{mint: jupiter token info}. Jupiter search accepts comma-separated mints (tested up to 100)."""
    out = {}
    mints = [m for m in dict.fromkeys(mints) if m]
    for k in range(0, min(len(mints), 300), 100):
        d = get_json("https://lite-api.jup.ag/tokens/v2/search?query=" + ",".join(mints[k:k + 100]), timeout=10, tries=2)
        if isinstance(d, list):
            for x in d:
                if x.get("id"): out[x["id"]] = x
    return out

# ---------------- #4 Wallet Health Check ----------------
SPAM_WORDS = re.compile(r"(?i)(https?:|www\.|\.com|\.io|\.xyz|\.net|\.app|\.gift|\.live|\.top|\.site|\.fun|\.club|\.org|t\.me|claim|reward|airdrop|voucher|bonus|visit|redeem|\$ ?\d[\d,.]*|free )")
RECLAIM_WARNING = ("⚠️ Safety first: NEVER connect your main wallet to a random \"free SOL reclaim\" or \"clean your wallet\" site. "
                   "Fake reclaim sites are wallet drainers: one approval and your SOL and tokens are gone. "
                   "Only close empty accounts inside your own wallet app (Phantom or Solflare have a built-in close/clean-up option) "
                   "or with an open-source tool you already trust. Never type your seed phrase anywhere.")

def wallet_usage():
    return ("👛 Wallet Health Check: add a PUBLIC Solana wallet address.\n"
            "Use it in 🔎 Contract Scans: /wallet <public wallet address>\n"
            "Only ever paste a public address. Never share your seed phrase or private key with anyone, including this bot.")

def _token_accounts(owner, program, deadline):
    res, err = rpc2("getTokenAccountsByOwner", [owner, {"programId": program}, {"encoding": "jsonParsed"}], timeout=10, deadline=deadline)
    if res is None: return None, err
    return res.get("value") or [], None

def wallet_info(addr):
    deadline = now() + 20
    out = {"addr": addr}
    f_bal = _pool2.submit(rpc2, "getBalance", [addr], 8, deadline)
    f_acc = _pool2.submit(rpc2, "getAccountInfo", [addr, {"encoding": "jsonParsed"}], 8, deadline)
    f_spl = _pool2.submit(_token_accounts, addr, TOKEN_CLASSIC, deadline)
    f_t22 = _pool2.submit(_token_accounts, addr, TOKEN_2022, deadline)
    bal, bal_err = f_bal.result()
    acc, acc_err = f_acc.result()
    spl, spl_err = f_spl.result()
    t22, t22_err = f_t22.result()
    out.update(balance_ok=bal is not None, lamports=(bal or {}).get("value") if isinstance(bal, dict) else None,
               spl_ok=spl is not None, t22_ok=t22 is not None, errors=[e for e in (bal_err, spl_err, t22_err) if e])
    kind = "wallet"
    if isinstance(acc, dict):
        v = acc.get("value")
        if v:
            data = v.get("data")
            ptype = ((data.get("parsed") or {}).get("type") if isinstance(data, dict) else None)
            if v.get("owner") in (TOKEN_CLASSIC, TOKEN_2022) and ptype == "mint": kind = "mint"
            elif v.get("owner") in (TOKEN_CLASSIC, TOKEN_2022) and ptype == "account": kind = "token_account"
            elif v.get("executable"): kind = "program"
            out["owner_program"] = v.get("owner")
    elif acc is None:
        kind = "unknown"
    out["kind"] = kind
    rows = []
    for prog, lst in (("SPL", spl or []), ("Token-2022", t22 or [])):
        for a in lst:
            try:
                info = a["account"]["data"]["parsed"]["info"]
                ta = info.get("tokenAmount") or {}
                rows.append({"pubkey": a.get("pubkey"), "program": prog, "mint": info.get("mint"),
                             "lamports": int(a["account"].get("lamports") or 0),
                             "amount": int(ta.get("amount") or 0), "ui": fnum(ta.get("uiAmount"), 0) or 0,
                             "delegate": info.get("delegate"),
                             "delegated": int(((info.get("delegatedAmount") or {}).get("amount")) or 0),
                             "delegated_ui": fnum((info.get("delegatedAmount") or {}).get("uiAmount"), 0) or 0,
                             "state": info.get("state"), "native": bool(info.get("isNative")),
                             "close_authority": info.get("closeAuthority")})
            except Exception:
                continue
    out["spl_count"] = len(spl or []) if spl is not None else None
    out["t22_count"] = len(t22 or []) if t22 is not None else None
    empty = [r for r in rows if r["amount"] == 0 and not r["native"]]
    out["accounts"] = len(rows)
    out["empty_count"] = len(empty)
    out["empty_lamports"] = sum(r["lamports"] for r in empty)
    out["empty_other_closer"] = sum(1 for r in empty if r["close_authority"] and r["close_authority"] != addr)
    dels = [r for r in rows if r["delegate"]]
    out["delegates"] = dels
    held = [r for r in rows if r["amount"] > 0 and not r["native"]]
    jp = jup_tokens_batch([r["mint"] for r in held]) if held else {}
    out["jup_ok"] = bool(jp) or not held
    dust, spam, good = [], [], []
    for r in held:
        t = jp.get(r["mint"])
        name = f"{(t or {}).get('name') or ''} {(t or {}).get('symbol') or ''}"
        tags = (t or {}).get("tags") or []
        verified = bool((t or {}).get("isVerified")) or "verified" in tags or "strict" in tags
        liq = fnum((t or {}).get("liquidity"))
        why = None
        if SPAM_WORDS.search(name):
            why = "name looks like an ad or link"
        elif r["state"] == "frozen":
            why = "frozen by the token's creator"
        elif t is None and jp:
            why = "unknown token (not listed on Jupiter)"
        elif t is not None and not verified and (liq is None or liq < 100):
            why = "no real trading market"
        if why:
            r["why"] = why; r["label"] = clean_label((t or {}).get("symbol") or short(r["mint"], 4), 16); spam.append(r)
        elif r["ui"] < 1 and not verified:
            r["label"] = clean_label((t or {}).get("symbol") or short(r["mint"], 4), 16); dust.append(r)
        else:
            good.append(r)
    # Phase 6 /wallet v2: free DexScreener batch lookup for token health radar & top holdings
    dex_map = {}
    if held:
        try:
            dex_map = dex_tokens_batch([r["mint"] for r in held])
        except Exception:
            dex_map = {}
    health_liquid, health_thin, health_collapsed = [], [], []
    top_holdings = []
    for r in held:
        dm = dex_map.get(r["mint"]) or {}
        jt = jp.get(r["mint"]) or {}
        sym = clean_label(dm.get("symbol") or jt.get("symbol") or short(r["mint"], 4), 14)
        liq = dm.get("liquidity_usd")
        if liq is None:
            liq = fnum(jt.get("liquidity"))
        price = dm.get("price_usd")
        if price is None:
            price = fnum(jt.get("usdPrice"))
        est_usd = (r["ui"] * price) if (price is not None and r["ui"] > 0) else None
        entry = {
            "mint": r["mint"],
            "symbol": sym,
            "ui": r["ui"],
            "price_usd": price,
            "est_usd": est_usd,
            "liquidity_usd": liq,
        }
        if liq is not None and liq >= 5000:
            health_liquid.append(entry)
        elif liq is not None and liq >= 100:
            health_thin.append(entry)
        else:
            health_collapsed.append(entry)
        if est_usd is not None and est_usd >= 0.01:
            top_holdings.append(entry)
    top_holdings.sort(key=lambda x: x.get("est_usd") or 0, reverse=True)
    out.update(
        held=len(held), dust=dust, spam=spam, normal=len(good),
        native_accounts=sum(1 for r in rows if r["native"]),
        dex_ok=bool(dex_map) or not held,
        health_liquid=health_liquid,
        health_thin=health_thin,
        health_collapsed=health_collapsed,
        top_holdings=top_holdings[:5],
        total_est_tokens_usd=sum(x.get("est_usd") or 0 for x in top_holdings),
    )
    return out

def wallet_reply(arg):
    a = (arg or "").strip().split()[0] if (arg or "").strip() else ""
    if not a: return wallet_usage()
    if re.search(r"(?i)^(seed|private|secret)", a) or len((arg or "").split()) >= 6:
        return "🛑 Stop! That looks like secret words. NEVER share a seed phrase or private key with anyone. /wallet only needs your PUBLIC address. If you typed a seed phrase anywhere online, move your funds to a new wallet."
    if not valid_pubkey(a):
        return ("❌ That doesn't look like a valid Solana address.\n"
                "A Solana address is 32 to 44 letters and numbers (no spaces, no 0, O, I or l).\n"
                "Try: /wallet <public wallet address>. Only use a PUBLIC address, never a seed phrase.")
    try:
        w = wallet_info(a)
    except Exception:
        return "Couldn't read that wallet right now (public Solana data didn't answer). Please try again in a minute."
    if w["kind"] == "mint":
        return (f"ℹ️ {a} is a token contract (CA), not a wallet.\n"
                "/wallet checks a PUBLIC wallet address. To scan a coin, use /check <CA> in 🔎 Contract Scans.")
    if w["kind"] == "token_account":
        return (f"ℹ️ {a} is a token account, not a wallet address.\n"
                "/wallet needs the PUBLIC wallet address (the one you copy from Phantom or Solflare with Receive).")
    if w["kind"] == "program":
        return f"ℹ️ {a} is a program account, not a wallet. /wallet needs a PUBLIC wallet address."
    if not w["balance_ok"] and not w["spl_ok"] and not w["t22_ok"]:
        return "Couldn't read that wallet right now (public Solana data is busy or rate limited). Please try again in a minute."
    lines = [f"👛 Wallet Health Check", f"Wallet: {a}", ""]
    # plain-English summary
    summ = []
    if w["balance_ok"]:
        summ.append(f"This wallet holds {sol(w['lamports'])} SOL.")
    if w["empty_count"]:
        summ.append(f"It has {w['empty_count']} empty token account{'s' if w['empty_count'] != 1 else ''} holding about {sol(w['empty_lamports'])} SOL of locked rent. "
                    "That SOL comes back to you if the empty accounts are closed safely.")
    elif w["spl_ok"] and w["t22_ok"]:
        summ.append("No empty token accounts, so no SOL is stuck in locked rent.")
    nd = len(w["delegates"])
    if nd:
        summ.append(f"{nd} token approval{'s' if nd != 1 else ''} (delegate{'s' if nd != 1 else ''}) {'are' if nd != 1 else 'is'} still active. "
                    "That means another address is allowed to move those tokens. If you don't know who it is, revoke it in your wallet app.")
    else:
        summ.append("No active token approvals (delegates) found. Good.")
    ns = len(w["spam"]); ndust = len(w["dust"])
    if ns or ndust:
        summ.append(f"{ns} token{'s look' if ns != 1 else ' looks'} like spam or junk, and {ndust} {'are' if ndust != 1 else 'is'} tiny dust leftover{'s' if ndust != 1 else ''}. "
                    "Don't open links or scan codes inside spam tokens.")
    if w.get("held"):
        n_liq = len(w.get("health_liquid") or [])
        n_thin = len(w.get("health_thin") or [])
        n_col = len(w.get("health_collapsed") or [])
        summ.append(f"💧 Across {w['held']} held token{'s' if w['held'] != 1 else ''}: {n_liq} active/liquid, {n_thin} thin-liquidity, and {n_col} collapsed/zero-liquidity.")
    icon = "⚠️" if nd else ("🟡" if (ns or w["empty_count"]) else "✅")
    lines.append(icon + " " + " ".join(summ) + " 🛡️")
    lines += ["", RECLAIM_WARNING, "", "Details:"]
    lines.append(f"• SOL balance: {sol(w['lamports']) + ' SOL' if w['balance_ok'] else 'could not load'}")
    lines.append(f"• Token accounts: classic SPL {w['spl_count'] if w['spl_ok'] else 'could not load'} · Token-2022 {w['t22_count'] if w['t22_ok'] else 'could not load'}"
                 + (f" · holding tokens: {w['held']}" if (w['spl_ok'] or w['t22_ok']) else ""))
    if w["spl_ok"] or w["t22_ok"]:
        lines.append(f"• Empty token accounts: {w['empty_count']} · locked rent in them: {sol(w['empty_lamports'])} SOL (sum of the actual lamports on those accounts)")
        if w["empty_other_closer"]:
            lines.append(f"• ⚠️ {w['empty_other_closer']} empty account(s) have a close authority that is NOT this wallet. Leave those alone and don't sign anything for them.")
        lines.append(f"• Active token approvals (delegates): {nd}")
        for r in w["delegates"][:5]:
            lines.append(f"   - token {short(r['mint'], 5)}: delegate {short(r['delegate'], 5)} can move up to {r['delegated_ui']:g}")
        labs = ", ".join(r["label"] for r in w["spam"][:5]) + (", …" if ns > 5 else "")
        lines.append(f"• Likely spam/junk tokens: {ns}" + (f" ({labs})" if ns else ""))
        for why in sorted({r["why"] for r in w["spam"]}):
            lines.append(f"   - {sum(1 for r in w['spam'] if r['why'] == why)}: {why}")
        lines.append(f"• Tiny dust leftovers (under 1 token, unverified): {ndust}")
        if w["native_accounts"]:
            lines.append(f"• Wrapped SOL accounts: {w['native_accounts']} (not counted as empty)")
        # Phase 6 Token Health Radar & Top Holdings Snapshot
        if w.get("held"):
            n_liq = len(w.get("health_liquid") or [])
            n_thin = len(w.get("health_thin") or [])
            n_col = len(w.get("health_collapsed") or [])
            lines.append(f"• 💧 Token Health Radar ({w['held']} held): {n_liq} active/liquid (>=$5K liq) · {n_thin} thin liquidity (<$5K) · {n_col} collapsed/zero-liquidity")
            th = w.get("top_holdings") or []
            if th:
                tot_u = w.get("total_est_tokens_usd") or 0
                lines.append(f"• 📊 Top Priced Holdings (est. {usd(tot_u)} across priced tokens):")
                for h in th[:5]:
                    lq_txt = usd(h["liquidity_usd"]) if h.get("liquidity_usd") is not None else "n/a"
                    lines.append(f"   - ${h['symbol']}: ~{usd(h['est_usd'])} (liq {lq_txt})")
    if not (w["spl_ok"] and w["t22_ok"]):
        lines.append("• Note: one token list didn't load (public RPC busy), so counts may be incomplete. Try again in a minute.")
    lines += ["", f"solscan.io/account/{a}",
              "🛡️ Read-only check: only the public address was used, nothing was connected or signed.",
              f"Checked {pt_time()}. Public on-chain data, not a guarantee. Not financial advice. DYOR. Not affiliated with Costco."]
    return safe_reply("\n".join(lines), "Couldn't format that wallet check safely. Verify: solscan.io/account/" + a)

# ---------------- #5 Launch Bundle X-Ray ----------------
LAUNCH_WINDOW_SLOTS = 2          # launch slot + next 2 slots = "first blocks"
MAX_SIG_PAGES = 3               # 3 x 1000 signatures max
MAX_EARLY_TX = 14               # getTransaction calls max
MAX_HOLD_LOOKUPS = 10

def bundle_usage():
    return ("📦 Launch Bundle X-Ray: add the contract address.\n"
            "Use it in 🔎 Contract Scans: /bundle <CA>\nExample: /bundle " + CA)

def _pct(part, whole):
    try:
        return 100.0 * float(part) / float(whole) if whole else None
    except Exception:
        return None

def _fp(x):
    if x is None: return "n/a"
    if x >= 10: return f"{x:.1f}%"
    if x >= 0.01: return f"{x:.2f}%"
    return "under 0.01%" if x > 0 else "0%"

def _tx_deltas(tx, mint):
    """Wave 8D fix: /early RPC discovery calls ST._tx_deltas(tx, mint); same result as _owner_balances(mint, tx)."""
    return _owner_balances(mint, tx)

def _owner_balances(mint, tx):
    def side(lst):
        o = {}
        for b in lst or []:
            if b.get("mint") != mint: continue
            try: o[b.get("owner")] = o.get(b.get("owner"), 0) + int(b["uiTokenAmount"]["amount"])
            except Exception: pass
        return o
    pre = side((tx.get("meta") or {}).get("preTokenBalances"))
    post = side((tx.get("meta") or {}).get("postTokenBalances"))
    return {k: post.get(k, 0) - pre.get(k, 0) for k in set(pre) | set(post)}

def _sig_walk(mint, deadline):
    """Walk signatures newest -> oldest, bounded. Returns dict."""
    out = {"reached_launch": False, "sigs": [], "pages": 0, "error": None, "total_seen": 0}
    before = None
    allt = []
    while out["pages"] < MAX_SIG_PAGES:
        p = {"limit": 1000}
        if before: p["before"] = before
        res, err = rpc2("getSignaturesForAddress", [mint, p], timeout=8, deadline=deadline, tries=3)
        if res is None:
            out["error"] = err; break
        out["pages"] += 1
        allt.extend(res)
        if len(res) < 1000:
            out["reached_launch"] = True; break
        before = res[-1]["signature"]
    out["total_seen"] = len(allt)
    out["sigs"] = allt
    return out

def _holder_now(owner, mint, deadline):
    res, err = rpc2("getTokenAccountsByOwner", [owner, {"mint": mint}, {"encoding": "jsonParsed"}], timeout=6, deadline=deadline, tries=2)
    if res is None: return None
    tot = 0
    for a in res.get("value") or []:
        try: tot += int(a["account"]["data"]["parsed"]["info"]["tokenAmount"]["amount"])
        except Exception: pass
    return tot

def bundle_info(mint):
    t0 = now()
    deadline = t0 + 7.5
    f_rc = _pool2.submit(rugcheck, mint)
    f_jup = _pool2.submit(jup_token, mint)
    f_walk = _pool2.submit(_sig_walk, mint, t0 + 5.0)
    rc = f_rc.result() or {}
    jp = f_jup.result() or {}
    walk = f_walk.result()
    tok = rc.get("token") or {}
    supply = fnum(tok.get("supply")) or (fnum(jp.get("totalSupply"), 0) or 0) * (10 ** int(jp.get("decimals") or 0))
    creator = rc.get("creator") or jp.get("dev")
    known = rc.get("knownAccounts") or {}
    pools = {k for k, v in known.items() if (v or {}).get("type") in ("AMM", "LOCKER")}
    for m in rc.get("markets") or []:
        for k in ("pubkey", "liquidityA", "liquidityB"):
            if m.get(k): pools.add(m[k])
        for k in ("liquidityAAccount", "liquidityBAccount"):
            o = (m.get(k) or {}).get("owner") if isinstance(m.get(k), dict) else None
            if o: pools.add(o)                      # pool vault authority (e.g. Meteora DBC pool owner)
    known_amm_accounts = {k for k, v in known.items() if (v or {}).get("type") in ("AMM", "LOCKER")}
    for h in rc.get("topHolders") or []:
        if h.get("address") in known_amm_accounts and h.get("owner"): pools.add(h["owner"])
    info = {
        "mint": mint, "rc_ok": bool(rc), "jup_ok": bool(jp), "supply": supply, "creator": creator,
        "symbol": (rc.get("tokenMeta") or {}).get("symbol") or jp.get("symbol"),
        "launchpad": ((rc.get("launchpad") or {}).get("name") if isinstance(rc.get("launchpad"), dict) else None) or jp.get("launchpad"),
        "created": parse_iso(jp.get("createdAt")) or parse_iso((jp.get("firstPool") or {}).get("createdAt")),
        "holders": rc.get("totalHolders") or jp.get("holderCount"),
    }
    # holders now (excluding pools / lockers)
    tops = rc.get("topHolders") or []
    real = [h for h in tops if h.get("owner") not in pools and h.get("address") not in pools]
    info["top_holders_listed"] = len(tops)
    info["top10_pct"] = sum(fnum(h.get("pct"), 0) or 0 for h in real[:10]) if real else None
    info["top10_incl_pools_pct"] = sum(fnum(h.get("pct"), 0) or 0 for h in tops[:10]) if tops else None
    info["biggest"] = real[0] if real else None
    info["pool_pct"] = sum(fnum(h.get("pct"), 0) or 0 for h in tops if h.get("owner") in pools or h.get("address") in pools)
    cb = fnum(rc.get("creatorBalance"))
    info["creator_pct"] = _pct(cb, supply) if cb is not None and supply else None
    if info["creator_pct"] is None and creator:
        for h in tops:
            if h.get("owner") == creator: info["creator_pct"] = fnum(h.get("pct"))
    nets = rc.get("insiderNetworks") or []
    info["insider_networks"] = len(nets)
    info["insider_wallets"] = sum(int(fnum(n.get("size"), 0) or 0) for n in nets)
    info["graph_insiders"] = rc.get("graphInsidersDetected")
    info["insider_now_pct"] = _pct(sum(fnum(n.get("currentHolding"), 0) or 0 for n in nets), supply) if nets and supply else (0.0 if rc else None)
    info["insider_start_pct"] = _pct(sum(fnum(n.get("tokenAmount"), 0) or 0 for n in nets), supply) if nets and supply else (0.0 if rc else None)
    top_ins = [h for h in real if h.get("insider")]
    info["top_insiders"] = len(top_ins)
    info["risk_names"] = [r.get("name") or "" for r in (rc.get("risks") or [])]

    # launch walk
    info["launch_checked"] = False
    info["walk_pages"] = walk.get("pages")
    info["walk_sigs"] = walk.get("total_seen")
    info["walk_error"] = walk.get("error")
    info["reached_launch"] = walk.get("reached_launch")
    if walk.get("reached_launch") and walk.get("sigs"):
        sigs = [s for s in walk["sigs"] if not s.get("err")]
        sigs.sort(key=lambda s: (s.get("slot") or 0, s.get("transactionIndex") if s.get("transactionIndex") is not None else 0))
        if sigs:
            slot0 = sigs[0]["slot"]
            info["launch_time"] = sigs[0].get("blockTime")
            window = [s for s in sigs if (s.get("slot") or 0) <= slot0 + LAUNCH_WINDOW_SLOTS]
            info["window_txs"] = len(window)
            buyers = {}
            fetched = 0; failed = 0
            todo = window[:MAX_EARLY_TX]
            futs = [(s, _pool2.submit(rpc2, "getTransaction", [s["signature"], {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}], 6, deadline, 2)) for s in todo]
            launch_supply_to_pool = None
            for idx, (s, f) in enumerate(futs):
                tx, err = f.result()
                if not tx: failed += 1; continue
                fetched += 1
                ch = _owner_balances(mint, tx)
                for owner, d in ch.items():
                    if d <= 0 or not owner or owner in pools or owner == mint: continue
                    b = buyers.setdefault(owner, {"owner": owner, "got": 0, "slot": s["slot"], "first_tx": idx})
                    b["got"] += d
            info["early_tx_read"] = fetched
            info["early_tx_failed"] = failed
            info["window_truncated"] = len(window) > MAX_EARLY_TX
            bl = sorted(buyers.values(), key=lambda b: -b["got"])
            for b in bl:
                b["got_pct"] = _pct(b["got"], supply)
                b["is_creator"] = b["owner"] == creator
                b["slot_offset"] = b["slot"] - slot0
            # current holdings
            top_map = {h.get("owner"): fnum(h.get("pct")) for h in tops}
            lookups = 0
            for b in bl[:MAX_HOLD_LOOKUPS]:
                if b["owner"] in top_map and top_map[b["owner"]] is not None:
                    b["now_pct"] = top_map[b["owner"]]
                elif now() < deadline and lookups < MAX_HOLD_LOOKUPS:
                    lookups += 1
                    amt = _holder_now(b["owner"], mint, deadline)
                    b["now_pct"] = _pct(amt, supply) if amt is not None else None
                else:
                    b["now_pct"] = None
            info["early_buyers"] = bl
            info["launch_checked"] = fetched > 0
            noncreator = [b for b in bl if not b["is_creator"]]
            info["early_count"] = len(bl)
            info["early_pct"] = sum(b["got_pct"] or 0 for b in bl)
            info["early_noncreator_pct"] = sum(b["got_pct"] or 0 for b in noncreator)
            info["early_biggest"] = bl[0] if bl else None
            known_now = [b for b in bl if b.get("now_pct") is not None]
            info["early_now_pct"] = sum(b["now_pct"] for b in known_now) if known_now else None
            info["early_now_known"] = len(known_now)
            info["same_slot_buyers"] = sum(1 for b in bl if b["slot_offset"] == 0)
    info["elapsed"] = round(now() - t0, 2)
    return info

def bundle_verdict(d):
    if not d["rc_ok"] and not d["jup_ok"] and not d.get("walk_sigs"):
        return "❓", "Couldn't load data for this coin right now. Try again in a few minutes."
    if d.get("launch_checked"):
        bl = d.get("early_buyers") or []
        big = d.get("early_biggest")
        early = d.get("early_pct") or 0
        nowp = d.get("early_now_pct")
        if not bl:
            return "✅", "No wallet grabbed tokens in the first blocks. The supply went to the launch pool, which is normal."
        held = ""
        if nowp is not None and early > 0:
            ratio = nowp / early
            if ratio >= 0.7: held = f" Those wallets still hold most of it (about {_fp(nowp)} of supply now)."
            elif ratio >= 0.25: held = f" Those wallets have sold part of it (about {_fp(nowp)} of supply left now)."
            else: held = f" Those wallets have already sold most of it (about {_fp(nowp)} of supply left now)."
        bigtxt = f" The biggest one took {_fp(big['got_pct'])}" + (" (the creator)" if big.get("is_creator") else "") + "." if big else ""
        n = len(bl)
        who = f"{n} wallet{'s' if n != 1 else ''}"
        if early >= 30 or (big and (big["got_pct"] or 0) >= 20):
            return "🚩", f"Careful! {who} grabbed about {_fp(early)} of the supply in the first blocks after launch.{bigtxt}{held}"
        if early >= 10 or (big and (big["got_pct"] or 0) >= 5) or n >= 5:
            return "⚠️", f"Heads up: {who} took about {_fp(early)} of the supply in the first blocks after launch.{bigtxt}{held}"
        return "✅", f"No big early grab seen: {who} got about {_fp(early)} of the supply in the first blocks.{bigtxt}{held}"
    # launch not reachable: use holder + insider picture
    ins = d.get("insider_now_pct") or 0
    top10 = d.get("top10_pct")
    big = d.get("biggest")
    bits = []
    if big and (fnum(big.get("pct"), 0) or 0) >= 20:
        bits.append(f"one wallet holds {_fp(fnum(big.get('pct')))} of supply")
    if ins >= 10:
        bits.append(f"linked insider wallets hold about {_fp(ins)}")
    if top10 is not None and top10 >= 50:
        bits.append(f"the top 10 wallets hold about {_fp(top10)}")
    if bits:
        return "⚠️", "Heads up: " + ", and ".join(bits) + ". That is a concentration warning, even though the launch itself couldn't be replayed."
    if d["rc_ok"]:
        return "🟡", "No big holder concentration or linked insider group shows up right now. The launch itself couldn't be replayed (see note below)."
    return "❓", "Not enough data to judge this launch right now."

def bundle_reply(arg, features_resolve=None):
    a = (arg or "").strip()
    if not a: return bundle_usage()
    mint, note = resolve(a, features_resolve)
    if not mint: return note
    if not valid_pubkey(mint):
        return "❌ That doesn't look like a valid Solana contract address.\nUse: /bundle <CA>"
    try:
        d = bundle_info(mint)
    except Exception:
        return "Couldn't run the launch check right now. Please try again in a minute."
    icon, verdict = bundle_verdict(d)
    label = clean_label(d.get("symbol") or "?")
    lines = [f"📦 Launch Bundle X-Ray: ${label}", f"CA: {mint}", ""]
    if note and mint != CA: lines.append("ℹ️ " + note)
    lines += [f"{icon} {verdict}", "", "Details:"]
    if d.get("launch_checked"):
        lines.append(f"• Launch found on-chain: {date_str(d.get('launch_time'))}. First blocks checked: launch slot + {LAUNCH_WINDOW_SLOTS} slots ({d.get('window_txs')} transaction{'s' if d.get('window_txs') != 1 else ''})"
                     + (f", first {MAX_EARLY_TX} read" if d.get("window_truncated") else ""))
        bl = d.get("early_buyers") or []
        lines.append(f"• Wallets that received tokens in the first blocks (not counting the pool): {len(bl)} · same slot as launch: {d.get('same_slot_buyers', 0)}")
        lines.append(f"• Supply they took in the first blocks: {_fp(d.get('early_pct'))}" + (f" · still held by them now: {_fp(d.get('early_now_pct'))}" if d.get("early_now_pct") is not None else ""))
        for b in bl[:5]:
            tag = " (creator)" if b.get("is_creator") else ""
            lines.append(f"   - {short(b['owner'], 4)}{tag}: got {_fp(b['got_pct'])} at slot +{b['slot_offset']} · holds now {_fp(b.get('now_pct'))}")
        if len(bl) > 5: lines.append(f"   - and {len(bl) - 5} more")
        if d.get("early_tx_failed"):
            lines.append(f"• Note: {d['early_tx_failed']} early transaction(s) couldn't be read (public RPC busy), so early buys may be undercounted.")
    else:
        if d.get("reached_launch") is False and not d.get("walk_error"):
            lines.append(f"• Launch replay: not possible on free public RPC. This coin has more than {d.get('walk_sigs') or 0:,} transactions on its mint, too many to walk back to the first block quickly.")
        elif d.get("walk_error"):
            lines.append(f"• Launch replay: public Solana RPC didn't answer in time ({d['walk_error']}). Holder and insider data below still apply.")
        else:
            lines.append("• Launch replay: no transactions found for this mint.")
    if d["top10_pct"] is not None:
        lines.append(f"• Top 10 wallets now (not counting pools/lockers): {_fp(d['top10_pct'])} of supply")
    big = d.get("biggest")
    if big:
        lines.append(f"• Biggest single wallet now: {_fp(fnum(big.get('pct')))} ({short(big.get('owner'), 4)})")
    if d.get("pool_pct"):
        lines.append(f"• Held by pools/lockers (top holders list): {_fp(d['pool_pct'])}")
    if d["creator_pct"] is not None:
        lines.append(f"• Creator wallet holds now: {_fp(d['creator_pct'])}")
    if d["rc_ok"]:
        gi = d.get("graph_insiders")
        lines.append(f"• Linked insider groups (RugCheck): {d['insider_networks']} groups, {d['insider_wallets']} wallets"
                     + (f" · insiders flagged: {gi}" if gi is not None else "")
                     + (f" · they hold about {_fp(d['insider_now_pct'])} now" if d["insider_networks"] else ""))
    if d.get("holders"):
        lines.append(f"• Holders: {int(d['holders']):,}")
    if d.get("launchpad"):
        lines.append(f"• Launchpad: {clean_label(d['launchpad'], 20)}" + (f" · created {age_str(d['created'])}" if d.get("created") else ""))
    risky = [clean_label(r, 40) for r in d["risk_names"] if re.search(r"(?i)holder|insider|bundle", r)]
    if risky:
        lines.append("• RugCheck holder warnings: " + "; ".join(risky[:4]))
    if mint == CA:
        lines.append("• This is the official Costco Cat ($CCAT) CA.")
    lines += ["", f"rugcheck.xyz/tokens/{mint}",
              f"Checked {pt_time()} in {d.get('elapsed')}s. Bundles can be hidden across fresh wallets, so a clean result is not a guarantee. NFA, DYOR."]
    return safe_reply("\n".join(lines), "Couldn't format that launch check safely. Verify: rugcheck.xyz/tokens/" + mint)

# ================= Full Safety Report (/scan <CA>, Phase 5) =================
def _default_safety_lab_url():
    try:
        with open(os.path.join(HERE, "config.json"), "r", encoding="utf-8") as f:
            u = (json.load(f).get("safety_lab_url") or "").strip()
            if u:
                return u.rstrip("/")
    except Exception:
        pass
    return "https://www.costcocat.com"

def scan_usage():
    return ("🛡️ Multi-Chain Safety Report (/scan)\n\n"
            "Send: /scan <CA> (Solana or 0x… Base/ETH/BSC, or /scan $CCAT)\n"
            "Runs a 4-pillar 0-100 plain-English safety report with a shareable scorecard image. "
            "Works in any topic and in private DMs! 🐾")

def scan_info(mint):
    """Run #1 Dev Detective, #2 Copycat Checker, #3 Token-2022 Traps, and #5 Launch Bundle X-Ray in parallel."""
    from concurrent.futures import ThreadPoolExecutor
    t0 = now()
    out = {"mint": mint, "chain": "solana", "chain_label": "SOLANA", "dev": None, "twins": None, "traps": None, "bundle": None, "dex": None, "errors": []}

    def _run_dev():
        return dev_info(mint)
    def _run_twins():
        sym, name, by_ca, res = gather_twins(mint)
        return {"sym": sym, "name": name, "by_ca": by_ca, "res": res}
    def _run_traps():
        return trap_info(mint)
    def _run_bundle():
        return bundle_info(mint)
    def _run_dex():
        return dex_token(mint)

    ex = ThreadPoolExecutor(max_workers=5)
    futs = {
        "dev": ex.submit(_run_dev),
        "twins": ex.submit(_run_twins),
        "traps": ex.submit(_run_traps),
        "bundle": ex.submit(_run_bundle),
        "dex": ex.submit(_run_dex),
    }
    for k, fut in futs.items():
        try:
            out[k] = fut.result(timeout=25)
        except Exception as e:
            out["errors"].append(f"{k}:{type(e).__name__}")
            out[k] = None
    ex.shutdown(wait=False, cancel_futures=True)

    out["elapsed"] = round(now() - t0, 2)
    return out

def _audit_cap(total, flags, incomplete):
    """Full code audit H2/H3 (Jan 1 2027): one red flag caps the score below yellow, two or more cap it in red,
    and a score can only be green when every check finished."""
    red = sum(1 for f in flags if f and f[0] == 3)
    if red >= 2:
        total = min(total, 39)
    elif red == 1:
        total = min(total, 59)
    if incomplete and total >= 80:
        total = 79
        flags.append((2, "⚠️ Some checks could not finish (" + ", ".join(incomplete)[:90] + "), so this can't be rated green"))
    return total


def scan_score(data):
    """Compute a 0-100 Safety Score across 4 equal 25-point pillars. Pure function for easy testing."""
    mint = data.get("mint") or ""
    d = data.get("dev") or {}
    tw = data.get("twins") or {}
    tr = data.get("traps") or {}
    bn = data.get("bundle") or {}

    flags = []          # (severity: 3=high, 2=med, 1=good/info, text)
    pillars = {}
    incomplete = []     # full code audit H3: checks that did not finish

    # --- Pillar 1: Dev Detective (0-25) ---
    if not d or (not d.get("rc_ok") and not d.get("jup_ok")):
        p_dev = 12
        dev_note = "Creator data unavailable right now"
        incomplete.append("creator history")
    elif not d.get("creator"):
        p_dev = 14
        dev_note = "Creator wallet not listed"
        incomplete.append("creator history (no creator listed)")
    else:
        p_dev = 25
        if not d.get("rc_ok"):
            incomplete.append("creator history (RugCheck)")
        total = d.get("total_launches_est") or 0
        dead = d.get("earlier_dead") or 0
        if d.get("creator_history_flag"):
            p_dev -= 20
            flags.append((3, "🚩 Creator has a danger-flagged history of coins that crashed"))
        if total >= 50:
            p_dev -= 18
            flags.append((3, f"🚩 Creator launched ~{total:,} coins before (heavy serial launcher)"))
        elif total >= 10:
            p_dev -= 12
            flags.append((2, f"⚠️ Creator launched ~{total:,} coins before"))
        elif total >= 2:
            p_dev -= 5
        if dead >= 3:
            p_dev -= 10
            flags.append((2, f"⚠️ {dead} earlier coins from this creator are worth under {usd(DEAD_MC)}"))
        p_dev = max(0, min(25, p_dev))
        if p_dev >= 22:
            flags.append((1, "✅ Creator history looks clean (no big serial-launcher warning)"))
        dev_note = f"{total:,} est. launches · {dead} dead (<{usd(DEAD_MC)})" if total else "No earlier launches found"
    pillars["dev"] = {"score": p_dev, "max": 25, "note": dev_note}

    # --- Pillar 2: Copycat Checker (0-25) ---
    tw_res = tw.get("res") if isinstance(tw, dict) else None
    if mint == CA:
        p_twins = 25
        twins_note = "Verified official Costco Cat ($CCAT) CA"
        flags.append((1, "✅ Official Costco Cat ($CCAT) contract address"))
    elif not tw_res:
        p_twins = 15
        twins_note = "Copycat lookup unavailable"
        incomplete.append("copycat lookup")
    else:
        toks = tw_res.get("toks") or {}
        ccat = bool(tw_res.get("ccat"))
        n_toks = len(toks)
        if ccat and mint != CA:
            p_twins = 0
            twins_note = f"NOT the official $CCAT CA ({n_toks} matching tokens found)"
            flags.append((3, "🚩 Lookalike $CCAT token — this is NOT the official Costco Cat CA"))
        elif n_toks <= 1:
            p_twins = 25
            twins_note = "No copycats sharing this ticker found"
        else:
            me = toks.get(mint) or {}
            my_created = me.get("created")
            if not my_created:
                incomplete.append("copycat age check")
            older = [t for m, t in toks.items() if m != mint and t.get("created") and my_created and t["created"] < my_created - 3600]
            if older:
                p_twins = 13 - (4 if n_toks >= 4 else 0)
                twins_note = f"{n_toks} coins share this ticker · {len(older)} older coin(s) exist"
                flags.append((2, f"⚠️ {len(older)} older coin(s) already use this same ticker ({n_toks} total)"))
            else:
                p_twins = 22
                twins_note = f"{n_toks} coins share this ticker · this one looks like the oldest"
        p_twins = max(0, min(25, p_twins))
    pillars["twins"] = {"score": p_twins, "max": 25, "note": twins_note}

    # --- Pillar 3: Token-2022 Traps (0-25) ---
    if not tr or (not tr.get("gp_ok") and not tr.get("rpc_ok")):
        p_traps = 12
        traps_note = "Token-trap check unavailable"
        incomplete.append("token traps")
    else:
        p_traps = 25
        if not tr.get("rpc_ok"):
            incomplete.append("mint/freeze check (Solana RPC)")
        if not tr.get("gp_ok"):
            incomplete.append("token-trap check (GoPlus)")
        traps = tr.get("traps") or []
        notes = tr.get("notes") or []
        high_traps = [txt for lvl, txt in traps if lvl == "high"]
        med_traps = [txt for lvl, txt in traps if lvl != "high"]
        p_traps -= 12 * len(high_traps)
        p_traps -= 6 * len(med_traps)
        p_traps -= min(3, len(notes))
        p_traps = max(0, min(25, p_traps))
        for txt in high_traps[:2]:
            flags.append((3, "🚩 " + txt))
        for txt in med_traps[:1]:
            flags.append((2, "⚠️ " + txt))
        if not traps:
            flags.append((1, "✅ No hidden Token-2022 traps or active freeze/mint powers found"))
        kind = "Token-2022" if tr.get("is2022") else "classic SPL"
        traps_note = f"{kind} · {len(high_traps)} high / {len(med_traps)} med trap(s)"
    pillars["traps"] = {"score": p_traps, "max": 25, "note": traps_note}

    # --- Pillar 4: Launch Bundle X-Ray (0-25) ---
    if not bn or (not bn.get("rc_ok") and not bn.get("jup_ok") and not bn.get("walk_sigs")):
        p_bundle = 12
        bundle_note = "Launch & holder data unavailable"
        incomplete.append("launch & holders")
    else:
        p_bundle = 25
        if not bn.get("rc_ok"):
            incomplete.append("holder data (RugCheck)")
        if bn.get("launch_checked"):
            bl = bn.get("early_buyers") or []
            early = bn.get("early_pct") or 0
            big = bn.get("early_biggest")
            big_pct = (big.get("got_pct") or 0) if big else 0
            if early >= 30 or big_pct >= 20:
                p_bundle -= 20
                flags.append((3, f"🚩 Early wallets grabbed {_fp(early)} of supply right at launch"))
            elif early >= 10 or big_pct >= 5 or len(bl) >= 5:
                p_bundle -= 10
                flags.append((2, f"⚠️ {len(bl)} early wallet(s) grabbed {_fp(early)} at launch"))
            elif early >= 3:
                p_bundle -= 4
            else:
                flags.append((1, "✅ No heavy early launch grab detected in the first blocks"))
            bundle_note = f"{len(bl)} early buyer(s) took {_fp(early)} at launch"
        else:
            ins = bn.get("insider_now_pct") or 0
            top10 = bn.get("top10_pct")
            big = bn.get("biggest")
            big_pct = fnum(big.get("pct"), 0) if big else 0
            if big_pct >= 20:
                p_bundle -= 10
                flags.append((2, f"⚠️ One single wallet holds {_fp(big_pct)} of supply"))
            if ins >= 10:
                p_bundle -= 10
                flags.append((2, f"⚠️ Linked insider wallets hold ~{_fp(ins)}"))
            if top10 is not None and top10 >= 50:
                p_bundle -= 8
                flags.append((2, f"⚠️ Top 10 wallets hold {_fp(top10)} of supply"))
            if p_bundle >= 22:
                flags.append((1, "✅ No major holder concentration or linked insider cluster seen"))
            bundle_note = f"Top 10: {_fp(top10)} · Insiders: {_fp(ins)}"
        p_bundle = max(0, min(25, p_bundle))
    pillars["bundle"] = {"score": p_bundle, "max": 25, "note": bundle_note}

    total_score = p_dev + p_twins + p_traps + p_bundle
    if mint != CA:
        total_score = _audit_cap(total_score, flags, incomplete)
    if mint == CA:
        total_score = max(total_score, 85)
        flags = [f for f in flags if f[0] == 1]
        if not any("Official Costco Cat" in txt for _, txt in flags):
            flags.insert(0, (1, "✅ Official Costco Cat ($CCAT) contract address"))
    if total_score >= 80:
        band_icon, band_label = "🟢", "Strong Safety Signals"
        plain = "This coin passed most of our automated safety checks with few warning signs. Still double-check before buying anything!"
    elif total_score >= 60:
        band_icon, band_label = "🟡", "Caution — Mixed Signals"
        plain = "Some things look fine, but a few yellow flags popped up. Read the warnings below before you put any money in."
    elif total_score >= 40:
        band_icon, band_label = "🟠", "High Risk Signals"
        plain = "Multiple warning signs showed up on this coin. Be extra careful and check every detail below before touching it."
    else:
        band_icon, band_label = "🔴", "Extreme Risk Signals"
        plain = "Major danger signs tripped across our checks. Think twice and look closely at the red flags below."

    flags.sort(key=lambda x: -x[0])
    return {
        "score": total_score,
        "band_icon": band_icon,
        "band_label": band_label,
        "plain_verdict": plain,
        "flags": [txt for _, txt in flags[:4]],
        "pillars": pillars,
    }

def format_scan_report(data, scored=None, safety_lab_url=None, note=None):
    """Format the 13-year-old-friendly summary first, then Technical Breakdown below."""
    mint = data["mint"]
    sc = scored or scan_score(data)
    d = data.get("dev") or {}
    bn = data.get("bundle") or {}
    sym = clean_label(d.get("symbol") or bn.get("symbol") or ((data.get("twins") or {}).get("sym")) or "?", 20)
    lab_base = (safety_lab_url or _default_safety_lab_url()).rstrip("/")
    lab_link = f"{lab_base}/?tool=scan&q={mint}"

    lines = [
        "🛡️ Full Safety Report: $" + sym + " 🐾",
        f"📊 Safety Score: {sc['score']}/100 — {sc['band_icon']} {sc['band_label']}",
        f"CA: {mint}",
        "",
        f"💬 Plain-English Take: {sc['plain_verdict']}",
    ]
    if note and mint != CA:
        lines.append("ℹ️ " + note)
    if sc["flags"]:
        lines += ["", "🔎 Top Things We Found:"]
        for fl in sc["flags"]:
            lines.append("• " + fl)

    p = sc["pillars"]
    lines += [
        "",
        "── Technical Breakdown ──",
        f"🕵️ Dev Detective ({p['dev']['score']}/25): {p['dev']['note']}",
        f"👯 Copycat Check ({p['twins']['score']}/25): {p['twins']['note']}",
        f"🧪 Token-2022 Traps ({p['traps']['score']}/25): {p['traps']['note']}",
        f"📦 Launch Bundle ({p['bundle']['score']}/25): {p['bundle']['note']}",
        "",
        f"🔗 Shareable Safety Lab report: {lab_link}",
        f"🔎 Verify:\n• solscan.io/token/{mint}\n• rugcheck.xyz/tokens/{mint}",
        f"⚠️ Checked {pt_time()} in {data.get('elapsed', 0)}s. Automated on-chain data only — not financial advice. DYOR. Not affiliated with Costco.",
    ]
    return safe_reply("\n".join(lines), f"🛡️ Couldn't format full safety report safely. Verify on-chain: solscan.io/token/{mint}")

# ---------------- Phase 6: Multi-chain EVM /scan (Base, ETH, BSC, Arb, Polygon) ----------------
def _gp_bool(gp, key):
    return str((gp or {}).get(key, "")).strip() == "1"

def _gp_pct(gp, key):
    v = fnum((gp or {}).get(key))
    if v is None:
        return None
    return v * 100.0 if v <= 1.0 else v

def evm_scan_info(addr):
    """Fetch DexScreener market/pool info + GoPlus EVM token security for a 0x… contract address."""
    from concurrent.futures import ThreadPoolExecutor
    t0 = now()
    out = {"addr": addr, "chain": "evm", "chain_id": "", "chain_label": "EVM", "dex": None, "gp": None, "errors": []}
    dex = dex_token(addr)
    out["dex"] = dex
    chain_id = (dex or {}).get("chain_id") or ""
    gp = None
    if chain_id and chain_id in EVM_CHAIN_IDS:
        gp = goplus_evm_token(EVM_CHAIN_IDS[chain_id], addr)
    elif not chain_id:
        # Fallback probe Base, ETH, BSC in parallel if DexScreener has no pairs yet
        with ThreadPoolExecutor(max_workers=3) as ex:
            probes = {cid: ex.submit(goplus_evm_token, EVM_CHAIN_IDS[cid], addr) for cid in ("base", "ethereum", "bsc")}
            for cid, fut in probes.items():
                try:
                    r = fut.result(timeout=10)
                    if r and (r.get("token_symbol") or r.get("token_name") or r.get("holder_count")):
                        chain_id = cid
                        gp = r
                        break
                except Exception:
                    pass
    out["chain_id"] = chain_id or "evm"
    out["chain_label"] = EVM_CHAIN_LABELS.get(chain_id, (chain_id or "EVM").upper()[:8])
    out["gp"] = gp
    out["elapsed"] = round(now() - t0, 2)
    return out

def evm_scan_score(data):
    """Compute a 0-100 four-pillar EVM Safety Score (pure function for easy testing)."""
    dex = data.get("dex") or {}
    gp = data.get("gp") or {}
    flags = []   # (severity: 3=high, 2=med, 1=good, text)
    pillars = {}
    incomplete = []   # full code audit H4

    # Pillar 1: Contract Security (0-25)
    if not gp:
        p_con = 12
        con_note = "GoPlus contract security data unavailable"
        incomplete.append("contract security")
    else:
        p_con = 25
        issues = []
        _missing = [k for k in ("is_honeypot", "is_open_source", "cannot_sell_all", "is_mintable", "buy_tax", "sell_tax")
                    if str(gp.get(k, "")).strip() == ""]
        if _missing:
            incomplete.append("contract fields missing: " + ", ".join(_missing[:3]))
        if _gp_bool(gp, "is_honeypot"):
            p_con -= 25; issues.append("honeypot flagged")
            flags.append((3, "🚩 GoPlus flags a honeypot pattern (selling may be blocked)"))
        if _gp_bool(gp, "cannot_sell_all"):
            p_con -= 20; issues.append("cannot sell all")
            flags.append((3, "🚩 Contract restricts selling full balance"))
        if str(gp.get("is_open_source", "")).strip() == "0":
            p_con -= 12; issues.append("unverified source")
            flags.append((3, "🚩 Contract source code is not verified/open-source"))
        if _gp_bool(gp, "is_mintable"):
            p_con -= 8; issues.append("mintable")
            flags.append((2, "⚠️ Supply is mintable (more tokens can be created)"))
        if _gp_bool(gp, "is_proxy"):
            p_con -= 5; issues.append("proxy")
            flags.append((2, "⚠️ Upgradeable proxy contract (code can change)"))
        if _gp_bool(gp, "selfdestruct"):
            p_con -= 10; issues.append("selfdestruct")
            flags.append((3, "🚩 Contract has selfdestruct capability"))
        if _gp_bool(gp, "transfer_pausable"):
            p_con -= 6; issues.append("pausable")
            flags.append((2, "⚠️ Transfers can be paused"))
        if _gp_bool(gp, "owner_change_balance"):
            p_con -= 12; issues.append("balance-edit")
            flags.append((3, "🚩 Owner can modify holder balances"))
        if _gp_bool(gp, "is_blacklisted"):
            p_con -= 5; issues.append("blacklist")
            flags.append((2, "⚠️ Blacklist function present"))
        p_con = max(0, min(25, p_con))
        if not issues and not _missing:
            con_note = "Open-source, no honeypot/mint/proxy traps"
            flags.append((1, "✅ Contract checks clean (open-source, no honeypot or mint traps)"))
        elif not issues:
            con_note = "Some contract fields missing from GoPlus"
        else:
            con_note = ", ".join(issues[:3])
    pillars["contract"] = {"score": p_con, "max": 25, "note": con_note}

    # Pillar 2: Liquidity & Pool Health (0-25)
    liq = dex.get("liquidity_usd")
    quote_sym = (dex.get("quote_symbol") or "").upper()
    lp_holders = (gp or {}).get("lp_holders") or []
    lp_locked_pct = None
    if lp_holders:
        lp_locked_pct = sum((fnum(h.get("percent"), 0) or 0) * 100.0 for h in lp_holders if str(h.get("is_locked", "0")) == "1")
    if liq is None:
        p_liq = 6
        liq_note = "No active DEX liquidity pool found"
        flags.append((3, "🚩 No active DEX liquidity pool found on DexScreener"))
    else:
        if liq >= 100_000:
            p_liq = 25
        elif liq >= 25_000:
            p_liq = 21
        elif liq >= 5_000:
            p_liq = 15
        else:
            p_liq = 8
            flags.append((2, f"⚠️ Thin liquidity ({usd(liq)}) — high slippage risk"))
        notes = [f"{usd(liq)} liq"]
        if quote_sym and quote_sym not in STANDARD_QUOTES:
            p_liq -= 5
            notes.append(f"paired vs {quote_sym}")
            flags.append((2, f"⚠️ Main pool is paired against {quote_sym} (not USDC/ETH), so exit liquidity also depends on {quote_sym}"))
        if lp_locked_pct is not None:
            notes.append(f"LP locked {lp_locked_pct:.0f}%")
            if lp_locked_pct < 1.0:
                p_liq -= 4
                flags.append((2, "⚠️ LP locked shows 0% on GoPlus — verify whether LP is unlocked or a V3/V4 position"))
        created = dex.get("pair_created_at")
        if created and (now() - created) < 86400:
            p_liq -= 3
            notes.append("pool <24h old")
        p_liq = max(0, min(25, p_liq))
        liq_note = " · ".join(notes)
    pillars["liquidity"] = {"score": p_liq, "max": 25, "note": liq_note}

    # Pillar 3: Holder Distribution (0-25)
    holders = (gp or {}).get("holders") or []
    holder_count = int(fnum((gp or {}).get("holder_count"), 0) or 0)
    creator_pct = _gp_pct(gp, "creator_percent")
    if not gp or (not holders and not holder_count):
        p_hold = 13
        hold_note = "Holder distribution unavailable"
        incomplete.append("holder distribution")
    else:
        p_hold = 25
        if not holders:
            incomplete.append("holder list")
        top10_all = sum((fnum(h.get("percent"), 0) or 0) * 100.0 for h in holders[:10])
        burn_addrs = {"0x000000000000000000000000000000000000dead", "0x0000000000000000000000000000000000000000"}
        top10_live = sum(
            (fnum(h.get("percent"), 0) or 0) * 100.0
            for h in holders[:10]
            if (h.get("address") or "").lower() not in burn_addrs and str(h.get("is_locked", "0")) != "1"
        )
        if top10_live >= 70:
            p_hold -= 14
            flags.append((3, f"🚩 Very concentrated holders: top 10 hold {top10_all:.1f}%"))
        elif top10_live >= 50:
            p_hold -= 9
            flags.append((2, f"⚠️ Top 10 holders hold {top10_all:.1f}% of supply"))
        elif top10_live >= 35:
            p_hold -= 5
            flags.append((2, f"⚠️ Top 10 holders hold {top10_all:.1f}% across {holder_count:,} holders"))
        if creator_pct is not None and creator_pct >= 20:
            p_hold -= 8
            flags.append((3, f"🚩 Creator wallet holds {creator_pct:.1f}% of supply"))
        elif creator_pct is not None and creator_pct >= 10:
            p_hold -= 4
            flags.append((2, f"⚠️ Creator wallet holds {creator_pct:.1f}% of supply"))
        if holder_count and holder_count < 50:
            p_hold -= 6
        elif holder_count and holder_count < 200:
            p_hold -= 3
        p_hold = max(0, min(25, p_hold))
        hold_note = f"Top 10: {top10_all:.1f}% · {holder_count:,} holders" + (f" · creator {creator_pct:.2f}%" if creator_pct is not None else "")
    pillars["holders"] = {"score": p_hold, "max": 25, "note": hold_note}

    # Pillar 4: Tax & Ownership (0-25)
    if not gp:
        p_tax = 13
        tax_note = "Tax & ownership data unavailable"
        incomplete.append("tax & ownership")
    else:
        p_tax = 25
        btax = _gp_pct(gp, "buy_tax") or 0.0
        stax = _gp_pct(gp, "sell_tax") or 0.0
        max_tax = max(btax, stax)
        if max_tax > 10:
            p_tax -= 12
            flags.append((3, f"🚩 High swap tax: {btax:.1f}% buy / {stax:.1f}% sell"))
        elif max_tax > 5:
            p_tax -= 6
            flags.append((2, f"⚠️ Moderate swap tax: {btax:.1f}% buy / {stax:.1f}% sell"))
        elif max_tax > 1:
            p_tax -= 2
        if _gp_bool(gp, "hidden_owner"):
            p_tax -= 10
            flags.append((3, "🚩 Hidden owner detected in contract"))
        if _gp_bool(gp, "can_take_back_ownership"):
            p_tax -= 10
            flags.append((3, "🚩 Ownership can be reclaimed after renouncing"))
        owner_addr = (gp.get("owner_address") or "").strip().lower()
        renounced = (not owner_addr) or owner_addr in ("0x0000000000000000000000000000000000000000", "0x000000000000000000000000000000000000dead")
        if not renounced:
            p_tax -= 4
            flags.append((2, "⚠️ Active owner address still attached to contract"))
        p_tax = max(0, min(25, p_tax))
        tax_note = f"{btax:.0f}%/{stax:.0f}% tax · " + ("no active owner" if renounced else "active owner")
    pillars["tax_owner"] = {"score": p_tax, "max": 25, "note": tax_note}

    total = _audit_cap(sum(v["score"] for v in pillars.values()), flags, incomplete)
    if total >= 80:
        grade, label = "🟢", "Looks Clean"
    elif total >= 60:
        grade, label = "🟡", "Mixed Signals"
    elif total >= 40:
        grade, label = "🟠", "Elevated Caution"
    else:
        grade, label = "🔴", "High Caution"

    flags.sort(key=lambda x: -x[0])
    return {"total": total, "grade": grade, "label": label, "pillars": pillars, "flags": flags, "is_evm": True}

def format_evm_scan_report(data, scored=None, safety_lab_url=None, note=None):
    """Format multi-chain EVM /scan report: plain-English first (13yo clarity, 3+ emojis), technical breakdown below."""
    addr = data.get("addr") or ""
    dex = data.get("dex") or {}
    gp = data.get("gp") or {}
    chain_id = data.get("chain_id") or "evm"
    chain_lbl = data.get("chain_label") or "EVM"
    s = scored or evm_scan_score(data)
    p = s["pillars"]

    sym = clean_label(dex.get("symbol") or (gp or {}).get("token_symbol") or short(addr, 4), 16)
    name = clean_label(dex.get("name") or (gp or {}).get("token_name") or "", 28)
    title_tok = f"${sym}" + (f" ({name})" if name and name.lower() != sym.lower() else "")

    top_flags = [f[1] for f in s["flags"][:4]]
    if not top_flags:
        top_flags = ["✅ Automated EVM contract checks came back clean — still verify liquidity & holders yourself."]

    # Plain-English 13-year-old summary
    mc_s = usd(dex.get("mc")) if dex.get("mc") is not None else "n/a"
    liq_s = usd(dex.get("liquidity_usd")) if dex.get("liquidity_usd") is not None else "n/a"
    vol_s = usd(dex.get("volume_24h")) if dex.get("volume_24h") is not None else "n/a"
    plain_intro = (
        f"{s['grade']} Quick take: {title_tok} on {chain_lbl} scored {s['total']}/100 ({s['label']}). "
        f"💧 Market cap is {mc_s} with {liq_s} in liquidity and {vol_s} in 24h volume. "
        "🔍 A high score only means automated contract traps didn't fire — always check who holds the supply and what the pool is paired against!"
    )

    exp_prefix = EVM_EXPLORERS.get(chain_id, "etherscan.io/token/")
    dex_link = f"dexscreener.com/{chain_id}/{dex.get('pair_address') or addr}" if chain_id != "evm" else f"dexscreener.com/search?q={addr}"

    lines = []
    if note:
        lines.append(note)
    lines += [
        f"🛡️ Costco Cat Safety Report · {title_tok} [{chain_lbl}]",
        f"{s['grade']} Safety Score: {s['total']}/100 ({s['label']})",
        "",
        plain_intro,
        "",
        "Key findings:",
    ]
    lines += top_flags
    lines += [
        "",
        "── Technical Breakdown ──",
        f"• Chain & CA: {chain_lbl} · {addr}",
        f"• Market: MC {mc_s} · Liq {liq_s} · 24h Vol {vol_s}"
        + (f" · Pair: {sym}/{dex.get('quote_symbol')}" if dex.get("quote_symbol") else "")
        + (f" · Age: {age_str(dex.get('pair_created_at'))}" if dex.get("pair_created_at") else ""),
        f"🔐 Contract Security ({p['contract']['score']}/25): {p['contract']['note']}",
        f"💧 Liquidity & Pool ({p['liquidity']['score']}/25): {p['liquidity']['note']}",
        f"👥 Holder Distribution ({p['holders']['score']}/25): {p['holders']['note']}",
        f"⚖️ Tax & Ownership ({p['tax_owner']['score']}/25): {p['tax_owner']['note']}",
        "",
        f"🔎 Verify: {dex_link} · {exp_prefix}{addr}",
        f"⚠️ Checked {pt_time()} in {data.get('elapsed', 0)}s. Automated on-chain data only — Not financial advice. DYOR. Not affiliated with Costco.",
    ]
    return safe_reply("\n".join(lines), f"🛡️ Couldn't format full EVM safety report safely. Verify on-chain: {exp_prefix}{addr}")

def build_scan_card_payload(data, scored):
    """Build normalized payload dict for scan_card.render_scan_card() from Solana or EVM scan data."""
    is_evm = bool(scored.get("is_evm") or data.get("chain") == "evm")
    dex = data.get("dex") or {}
    p = scored["pillars"]
    if is_evm:
        gp = data.get("gp") or {}
        sym = clean_label(dex.get("symbol") or gp.get("token_symbol") or short(data.get("addr"), 4), 16)
        name = clean_label(dex.get("name") or gp.get("token_name") or "", 28)
        ca = data.get("addr") or ""
        chain_lbl = data.get("chain_label") or "EVM"
        pillars_list = [
            {"title": "Contract Security", "score": p["contract"]["score"], "max": 25, "note": p["contract"]["note"]},
            {"title": "Liquidity & Pool Health", "score": p["liquidity"]["score"], "max": 25, "note": p["liquidity"]["note"]},
            {"title": "Holder Distribution", "score": p["holders"]["score"], "max": 25, "note": p["holders"]["note"]},
            {"title": "Tax & Ownership", "score": p["tax_owner"]["score"], "max": 25, "note": p["tax_owner"]["note"]},
        ]
    else:
        tw = data.get("twins") or {}
        d = data.get("dev") or {}
        ca = data.get("mint") or ""
        sym = clean_label(dex.get("symbol") or tw.get("sym") or d.get("symbol") or short(ca, 4), 16)
        name = clean_label(dex.get("name") or tw.get("name") or d.get("name") or "", 28)
        chain_lbl = "SOLANA"
        pillars_list = [
            {"title": "Dev Detective", "score": p["dev"]["score"], "max": 25, "note": p["dev"]["note"]},
            {"title": "Copycat Checker", "score": p["twins"]["score"], "max": 25, "note": p["twins"]["note"]},
            {"title": "Token-2022 Traps", "score": p["traps"]["score"], "max": 25, "note": p["traps"]["note"]},
            {"title": "Launch Bundle X-Ray", "score": p["bundle"]["score"], "max": 25, "note": p["bundle"]["note"]},
        ]
    mc_v = dex.get("mc")
    liq_v = dex.get("liquidity_usd")
    vol_v = dex.get("volume_24h")
    if not is_evm and (mc_v is None or liq_v is None):
        tw_tok = (((data.get("twins") or {}).get("res") or {}).get("toks") or {}).get(ca) or {}
        if mc_v is None:
            mc_v = fnum(tw_tok.get("mc"))
        if liq_v is None:
            liq_v = fnum(tw_tok.get("liq"))
        if vol_v is None:
            vol_v = fnum(tw_tok.get("vol"))
        if mc_v is None or liq_v is None:
            jt = jup_token(ca) or {}
            if mc_v is None:
                mc_v = fnum(jt.get("mcap")) or fnum(jt.get("fdv"))
            if liq_v is None:
                liq_v = fnum(jt.get("liquidity"))
    mc_s = usd(mc_v) if mc_v is not None else "N/A"
    liq_s = usd(liq_v) if liq_v is not None else "N/A"
    vol_s = usd(vol_v) if vol_v is not None else "N/A"

    tot = int(scored.get("total") if scored.get("total") is not None else scored.get("score") or 0)
    lbl = scored.get("label") or scored.get("verdict") or ("Looks Clean" if tot >= 80 else "Mixed Signals" if tot >= 60 else "High Caution")
    # Strip leading emoji from grade_label for PNG badge
    lbl_clean = re.sub(r"^[^A-Za-z0-9]+", "", str(lbl)).strip() or "SAFETY CHECK"
    raw_flags = scored.get("flags") or []
    if raw_flags:
        f0 = raw_flags[0]
        top_flag = f0[1] if isinstance(f0, (tuple, list)) and len(f0) > 1 else str(f0)
    else:
        top_flag = "Automated checks complete. Always verify on-chain."
    verdict = f"{lbl_clean} ({tot}/100) - {top_flag}"
    return {
        "chain_label": chain_lbl,
        "symbol": sym,
        "name": name,
        "ca": ca,
        "score": tot,
        "grade_label": lbl_clean.upper(),
        "mc_str": mc_s,
        "liq_str": liq_s,
        "vol_str": vol_s,
        "pillars": pillars_list,
        "verdict": verdict,
        "checked_at": time.strftime("%b %-d, %Y · %-I:%M %p PT", time.localtime()),
    }

def scan_full(arg, features_resolve=None, safety_lab_url=None):
    """Run Solana or EVM /scan and return (reply_text, card_payload_or_None)."""
    a = (arg or "").strip()
    if not a:
        return scan_usage(), None
    tok = a.split()[0].strip()
    if EVM_ADDR.match(tok):
        try:
            data = evm_scan_info(tok)
            if not data.get("dex") and not data.get("gp"):
                return (
                    f"❌ Couldn't find token data for {tok} on DexScreener or GoPlus (Base/ETH/BSC).\n"
                    "Double-check the contract address and try again. Not financial advice. DYOR. Not affiliated with Costco."
                ), None
            scored = evm_scan_score(data)
            try:
                import track_record
                track_record.log_from_scan(data, scored)
            except Exception:
                pass
            txt = format_evm_scan_report(data, scored=scored, safety_lab_url=safety_lab_url)
            return txt, build_scan_card_payload(data, scored)
        except Exception:
            return "🛡️ Couldn't run the EVM safety scan right now. Please try again in a minute.", None

    mint, note = resolve(a, features_resolve)
    if not mint:
        return note, None
    if not valid_pubkey(mint):
        return "❌ That doesn't look like a valid Solana or EVM (0x…) contract address.\nUse: /scan <CA>", None
    try:
        data = scan_info(mint)
        scored = scan_score(data)
    except Exception:
        return "🛡️ Couldn't run the full safety scan right now. Please try again in a minute.", None
    try:
        import track_record
        track_record.log_from_scan(data, scored)
    except Exception:
        pass
    txt = format_scan_report(data, scored=scored, safety_lab_url=safety_lab_url, note=note)
    return txt, build_scan_card_payload(data, scored)

def scan_reply(arg, features_resolve=None, safety_lab_url=None):
    txt, _ = scan_full(arg, features_resolve=features_resolve, safety_lab_url=safety_lab_url)
    return txt

def caller_reply(arg):
    import caller_history
    return caller_history.caller_reply(arg)

def caller_full(arg):
    import caller_history
    info = caller_history.lookup_caller(arg)
    txt = caller_history.format_caller_report(info)
    return txt, (info if (info and info.get("ok")) else None)

def fund_reply(arg, resolver=None):
    import phase7_tools
    return phase7_tools.fund_reply(arg, resolver)

def map_full(arg, resolver=None):
    import phase7_tools
    return phase7_tools.map_full(arg, resolver)

def map_reply(arg, resolver=None):
    import phase7_tools
    return phase7_tools.map_reply(arg, resolver)

def poison_reply(arg):
    import phase7_tools
    return phase7_tools.poison_reply(arg)

# ---- Wave 7C wrappers ----
def exit_reply(arg, resolver=None):
    import phase7c_tools
    return phase7c_tools.exit_reply(arg, resolver)

def fresh_reply(arg, resolver=None):
    import phase7c_tools
    return phase7c_tools.fresh_reply(arg, resolver)

def launchcheck_reply(arg=""):
    import phase7c_tools
    return phase7c_tools.launchcheck_reply(arg)

# ---- Wave 8A wrappers ----
def hype_full(arg, resolver=None):
    import phase8a_tools
    return phase8a_tools.hype_full(arg, resolver)

def hype_reply(arg, resolver=None):
    import phase8a_tools
    return phase8a_tools.hype_reply(arg, resolver)

def socials_reply(arg, resolver=None):
    import phase8a_tools
    return phase8a_tools.socials_reply(arg, resolver)

def trackrecord_full(arg=""):
    import track_record
    return track_record.trackrecord_full(arg)

def trackrecord_reply(arg=""):
    import track_record
    return track_record.trackrecord_reply(arg)

# ---- Wave 8B wrappers ----
def early_full(arg, resolver=None):
    import phase8b_tools
    return phase8b_tools.early_full(arg, resolver)

def early_reply(arg, resolver=None):
    import phase8b_tools
    return phase8b_tools.early_reply(arg, resolver)

def brandwatch_reply(db_path=None):
    import impersonation_watch
    return impersonation_watch.brandwatch_reply(db_path=db_path)

# ---- Wave 8C wrappers ----
def walletstory_full(arg):
    import phase8c_tools
    return phase8c_tools.walletstory_full(arg)

def walletstory_reply(arg):
    import phase8c_tools
    return phase8c_tools.walletstory_reply(arg)

def tx_reply(arg):
    import phase9a_tools
    return phase9a_tools.tx_reply(arg)

# ---- Phase 9A wrappers ----
def wrapped_full(arg):
    import phase9a_tools
    return phase9a_tools.wrapped_full(arg)

def wrapped_reply(arg):
    import phase9a_tools
    return phase9a_tools.wrapped_reply(arg)

def pegs_reply():
    # Phase 9B: Market Safety Board (Kepler #2 package, reviewed + fixed)
    import market_safety_board_tools
    return market_safety_board_tools.pegs_reply()

def funding_reply(arg=""):
    # Phase 9B: Market Safety Board (Kepler #2 package, reviewed + fixed)
    import market_safety_board_tools
    return market_safety_board_tools.funding_reply(arg)

def fees_reply(arg="", resolver=None):
    # Phase 9B: bare /fees stays on the Phase 8C SOL/ETH gas check; /fees <CA> -> creator-fee routing check.
    import market_safety_board_tools
    return market_safety_board_tools.fees_reply(arg, resolver)

def evm_reply(arg=""):
    # Phase 10A: /evm <0xAddress> [chain] - EVM Safety Check (Kepler #2 package, reviewed + fixed)
    import phase10_tools
    return phase10_tools.evm_reply(arg)

# ---------------- Phase 11B /presign + Phase 11C /drain (wired Dec 19 2026) ----------------
PRESIGN_MAX_CHARS = 16 * 1024   # /presign accepts base64/base58 unsigned transactions up to 16 KB
DRAIN_MAX_CHARS = 400          # /drain accepts one public wallet address (or a Solscan account link)


def phase11bc_secret_pasted(cmd, arg):
    """True if the argument after /presign or /drain looks like a seed phrase / private key / keypair."""
    try:
        from phase11bc.safety import looks_like_secret
        return bool(looks_like_secret("/" + cmd + " " + (arg or ""), context=cmd))
    except Exception:
        return False


def phase11bc_bound_arg(cmd, arg):
    """Bound /presign (16 KB) and /drain (400 chars) arguments. A pasted secret is NEVER truncated
    (truncation could hide it from the Stop! guard); it is passed through as '/<cmd> <secret>' so the
    reply is the Stop! warning with zero echo."""
    arg = arg or ""
    limit = PRESIGN_MAX_CHARS if cmd == "presign" else DRAIN_MAX_CHARS
    if len(arg) <= limit:
        return arg
    if phase11bc_secret_pasted(cmd, arg):
        return "/" + cmd + " " + arg
    return arg[:limit + 1]   # one char over the limit -> the reply says it is too long, never echoes it


def presign_reply(arg="", simulate=False):
    """Phase 11B: /presign <unsigned tx> - Before-You-Sign Solana transaction decoder (offline by default)."""
    try:
        from phase11bc.presign import presign_reply as _reply
        from phase11bc.safety import NFA_LINE
    except Exception:
        return "🛡️ Couldn't run /presign right now. Please try again in a minute."
    try:
        a = (arg or "").strip()
        if a.startswith("/presign "):
            return _reply(a, simulate=simulate)
        if len(a) > PRESIGN_MAX_CHARS:
            if phase11bc_secret_pasted("presign", a):
                return _reply("/presign " + a, simulate=simulate)
            return ("🟡 That transaction text is too long (over 16 KB), so I didn't read it. 🔎\n\n"
                    "💡 Copy just the base64 or base58 unsigned transaction.\n\n" + NFA_LINE)
        return _reply("/presign " + a if a else "/presign", simulate=simulate)
    except Exception:
        return "🛡️ Couldn't decode that transaction right now. Please try again in a minute."


def drain_reply(arg=""):
    """Phase 11C: /drain <public Solana wallet> - post-drain 1-2 hop outbound tracer."""
    try:
        from phase11bc.drain import drain_reply as _reply
        from phase11bc.safety import NFA_LINE, looks_like_secret
    except Exception:
        return "🛡️ Couldn't run /drain right now. Please try again in a minute."
    try:
        a = (arg or "").strip()
        if a.startswith("/drain "):
            return _reply(a)
        if len(a) > DRAIN_MAX_CHARS:
            if looks_like_secret("/drain " + a, context="drain"):
                return _reply("/drain " + a)
            return ("🟡 That is too long for /drain. 🔎\n\n"
                    "💡 Send just the PUBLIC wallet address: /drain <public Solana wallet>\n\n" + NFA_LINE)
        return _reply("/drain " + a if a else "/drain")
    except Exception:
        return "🛡️ Couldn't trace that wallet right now. Please try again in a minute."


# ---------------- Phase 12A (/admincheck, /scamcheck, /sendcheck) + Phase 12B (/sweeper, /approvals) ----------------
PHASE12_CMDS = ("admincheck", "scamcheck", "sendcheck", "sweeper", "approvals")
PHASE12_TEXT_MAX = 4000    # /scamcheck + /admincheck soft display cap
PHASE12_TEXT_SCAN_MAX = 20000  # hard scan cap so padded payloads past 4,000 chars are still caught
PHASE12_ADDR_MAX = 400     # /sendcheck, /sweeper, /approvals
_PHASE12_ADMIN_CACHE = {"at": 0.0, "roster": None}
_PHASE12_ADMIN_TTL = 600


def phase12_secret_pasted(cmd, arg):
    """True if the argument after a Phase 12 command looks like a seed phrase / private key / keypair."""
    arg = arg or ""
    if not arg.strip():
        return False
    text = "/" + cmd + " " + arg
    try:
        if cmd in ("sweeper", "approvals"):
            from phase12b.safety import looks_like_secret as _b_secret
            if _b_secret(text):
                return True
        else:
            from phase12a.safety import looks_like_secret as _a_secret
            if _a_secret(text, context=cmd):
                return True
    except Exception:
        pass
    return False


def phase12_bound_arg(cmd, arg):
    """Bound Phase 12 arguments (/scamcheck + /admincheck 4,001 chars via head+tail so padded lures
    past 4,000 chars are caught AND truncation is flagged; address commands 400 chars).
    A pasted secret is NEVER truncated: it is passed through as '/<cmd> <secret>' so the Stop! guard
    answers with zero echo."""
    arg = arg or ""
    limit = PHASE12_TEXT_MAX if cmd in ("admincheck", "scamcheck") else PHASE12_ADDR_MAX
    if len(arg) <= limit:
        return arg
    if phase12_secret_pasted(cmd, arg):
        return "/" + cmd + " " + arg
    if cmd in ("admincheck", "scamcheck"):
        half = limit // 2
        return arg[:half] + "\n" + arg[-half:]  # 4,001 chars: preserves head + tail & signals > 4,000
    return arg[:limit + 1]


def _phase12_body(cmd, arg):
    a = (arg or "").strip()
    pre = "/" + cmd
    if a.lower().startswith(pre + " "):
        return a[len(pre):].strip(), True
    if a.lower() == pre:
        return "", True
    return a, False


def phase12_admin_roster():
    """Live group admin list (one cached getChatAdministrators call per 10 min) + the configured brand roster.
    Falls back to the configured roster if the live list can't be read. Never raises."""
    import time as _t
    try:
        from phase12a.admincheck import DEFAULT_ADMIN_ROSTER
        base = list(DEFAULT_ADMIN_ROSTER)
    except Exception:
        base = []
    now_ = _t.time()
    if _PHASE12_ADMIN_CACHE["roster"] is not None and now_ - _PHASE12_ADMIN_CACHE["at"] < _PHASE12_ADMIN_TTL:
        return _PHASE12_ADMIN_CACHE["roster"]
    live = None
    try:
        import bot as _bot
        res = _bot.api("getChatAdministrators", http_timeout=8, chat_id=_bot.CHAT_ID)
        if isinstance(res, dict) and res.get("ok") and isinstance(res.get("result"), list):
            live = res["result"]
    except Exception:
        live = None
    if live is None:
        return base or None
    roster = base + [x for x in live if isinstance(x, dict)]
    _PHASE12_ADMIN_CACHE.update(at=now_, roster=roster)
    return roster


def _phase12_too_long(cmd):
    from_nfa = "Read-only safety check. Not financial advice (NFA). Not affiliated with Costco Wholesale. 🛡️🐈"
    if cmd in ("admincheck", "scamcheck"):
        return ("🟡 That pasted text is too long (over 4,000 characters), so I didn't check it. 🔎\n\n"
                "💡 Paste just the DM, email or post you want checked.\n\n" + from_nfa)
    return ("🟡 That is too long for /" + cmd + ". 🔎\n\n"
            "💡 Send just the PUBLIC address" + (" (0x…)" if cmd in ("sweeper", "approvals") else "") +
            ": /" + cmd + " <public address>\n\n" + from_nfa)


def _phase12_dispatch(cmd, arg, real_admins=None):
    body, prefixed = _phase12_body(cmd, arg)
    limit = PHASE12_TEXT_SCAN_MAX if cmd in ("admincheck", "scamcheck") else PHASE12_ADDR_MAX
    if len(body) > limit:
        if phase12_secret_pasted(cmd, body):
            body = body  # keep whole so the package Stop! guard runs
        elif cmd in ("admincheck", "scamcheck"):
            # Keep full body for phase12a to handle head+tail scanning and explicit truncation warning
            # (never silently slice at 4,000 chars and allow a false-clean 0/100 verdict).
            body = body
        else:
            return _phase12_too_long(cmd)
    text = "/" + cmd + (" " + body if body else "")
    if cmd == "admincheck":
        from phase12a import admincheck_reply as _f
        if real_admins is None:
            real_admins = phase12_admin_roster()
        return _f(text, real_admins=real_admins)
    if cmd == "scamcheck":
        from phase12a import scamcheck_reply as _f
        return _f(text)
    if cmd == "sendcheck":
        from phase12a import sendcheck_reply as _f
        return _f(text)
    if cmd == "sweeper":
        from phase12b import sweeper_reply as _f
        return _f(text)
    from phase12b import approvals_reply as _f
    return _f(text)


def _phase12_safe(cmd, arg, real_admins=None):
    try:
        out = _phase12_dispatch(cmd, arg, real_admins=real_admins)
        return out if isinstance(out, str) and out.strip() else "🛡️ Couldn't finish /%s right now. Please try again in a minute." % cmd
    except Exception:
        return "🛡️ Couldn't finish /%s right now. Please try again in a minute." % cmd


def admincheck_reply(arg="", real_admins=None):
    """Phase 12A: /admincheck <name | @username | DM text> - Fake Admin / Impersonation Checker."""
    return _phase12_safe("admincheck", arg, real_admins=real_admins)


def scamcheck_reply(arg=""):
    """Phase 12A: /scamcheck <pasted DM / email / post> - message checker."""
    return _phase12_safe("scamcheck", arg)


def sendcheck_reply(arg=""):
    """Phase 12A: /sendcheck <address> [vs <address>] - Before-You-Send address check."""
    return _phase12_safe("sendcheck", arg)


def sweeper_reply(arg=""):
    """Phase 12B: /sweeper <0xWallet> - EIP-7702 sweeper / delegation check."""
    return _phase12_safe("sweeper", arg)


def approvals_reply(arg=""):
    """Phase 12B: /approvals <0xWallet> [chain] - EVM token & NFT approval viewer."""
    return _phase12_safe("approvals", arg)


def phase12_dm_text(text):
    """DM banned-word filter for Phase 12 replies. Same rule as watch_bot.safe_text, except the command
    name '/scamcheck' itself (which contains a banned word) is not treated as a banned word."""
    import re as _re
    t = str(text or "")
    try:
        import watch_bot as _wb
        chk = _re.sub(r"(?i)rugcheck\.xyz/tokens/\w+", "", t).replace("RugCheck", "")
        chk = _re.sub(r"(?i)/scamcheck\b", "/messagecheck", chk)
        if _wb.BANNED.search(chk):
            return _wb.safe_text("scam")  # falls back to the standard safe message
    except Exception:
        pass
    return t


# ---------------- Phase 13A (/nftcheck — Solana Spam/Drainer NFT & cNFT Link/Metadata Checker) ----------------
PHASE13A_CMDS = ("nftcheck",)
PHASE13A_ADDR_MAX = 400


def phase13a_secret_pasted(cmd, arg):
    """True if the argument after /nftcheck looks like a seed phrase / private key / keypair."""
    arg = arg or ""
    if not arg.strip():
        return False
    text = "/" + cmd + " " + arg
    try:
        from phase13a.safety import looks_like_secret as _p13_secret
        if _p13_secret(text, context=cmd):
            return True
    except Exception:
        pass
    return False


def phase13a_bound_arg(cmd, arg):
    """Bound Phase 13A arguments (/nftcheck 400 chars). Pasted secrets are NEVER truncated before Stop!"""
    arg = arg or ""
    if len(arg) <= PHASE13A_ADDR_MAX:
        return arg
    if phase13a_secret_pasted(cmd, arg):
        return "/" + cmd + " " + arg
    return arg[:PHASE13A_ADDR_MAX + 1]


def nftcheck_reply(arg="", client=None, url_checker=None):
    """Phase 13A: /nftcheck <public Solana wallet or NFT mint> — Spam/Drainer NFT & cNFT Link Checker."""
    try:
        a = (arg or "").strip()
        if a.lower().startswith("/nftcheck "):
            body = a[len("/nftcheck"):].strip()
        elif a.lower() == "/nftcheck":
            body = ""
        else:
            body = a
        if len(body) > PHASE13A_ADDR_MAX:
            if not phase13a_secret_pasted("nftcheck", body):
                return (
                    "🟡 That is too long for /nftcheck. 🔎\n\n"
                    "💡 Send just the PUBLIC Solana wallet or NFT mint address: "
                    "/nftcheck <public Solana wallet or NFT mint>\n\n"
                    "Read-only safety check. Not financial advice (NFA). Not affiliated with Costco Wholesale. 🛡️🐈"
                )
        from phase13a import nftcheck_reply as _f
        text = "/nftcheck" + (" " + body if body else "")
        out = _f(text, client=client, url_checker=url_checker)
        return out if isinstance(out, str) and out.strip() else "🛡️ Couldn't finish /nftcheck right now. Please try again in a minute."
    except Exception:
        return "🛡️ Couldn't finish /nftcheck right now. Please try again in a minute."


def sandwich_reply(arg):
    import phase8c_tools
    return phase8c_tools.sandwich_reply(arg)

def weeklyreport_full(arg=""):
    import community_weekly
    return community_weekly.weeklyreport_full(arg)

# ---------------- CLI ----------------
if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 1 or a[0] in ("-h", "--help"):
        print(__doc__); sys.exit(0)
    rest = " ".join(a[1:])
    if a[0] == "dev": print(dev_reply(rest))
    elif a[0] == "twins": print(twins_reply(rest))
    elif a[0] == "link": print(link_reply(rest))
    elif a[0] == "traps" and rest: print("\n".join(trap_lines(trap_info(rest.strip()))))
    elif a[0] == "wallet": print(wallet_reply(rest))
    elif a[0] == "bundle": print(bundle_reply(rest))
    elif a[0] == "scan": print(scan_reply(rest))
    elif a[0] == "caller": print(caller_reply(rest))
    elif a[0] == "fund": print(fund_reply(rest))
    elif a[0] == "map": print(map_reply(rest))
    elif a[0] == "poison": print(poison_reply(rest))
    elif a[0] == "check":
        sys.path.insert(0, HERE)
        import features
        print(features.check_reply(rest)[0])
    else:
        print(__doc__); sys.exit(2)

# ---- Wave 8D wrappers ----
def report_full(arg, resolver=None):
    import deep_report
    return deep_report.report_full(arg, resolver)

def report_reply(arg, resolver=None):
    import deep_report
    return deep_report.report_reply(arg, resolver)


# ---------------- Phase 13B (/meet — Meeting & Invite Link Checker) ----------------
PHASE13B_CMDS = ("meet",)
PHASE13B_TEXT_MAX = 4000


def phase13b_secret_pasted(cmd, arg):
    """True if the argument after /meet looks like a seed phrase / private key / keypair."""
    arg = arg or ""
    if not arg.strip():
        return False
    text = "/" + cmd + " " + arg
    try:
        from phase13b_meet.safety import looks_like_secret as _p13b_secret
        return bool(_p13b_secret(text))
    except Exception:
        return False


def phase13b_bound_arg(cmd, arg):
    """Bound Phase 13B arguments (/meet 4,000 chars). Pasted secrets are NEVER truncated before Stop!"""
    arg = arg or ""
    if len(arg) <= PHASE13B_TEXT_MAX:
        return arg
    if phase13b_secret_pasted(cmd, arg):
        return "/" + cmd + " " + arg
    return arg[:PHASE13B_TEXT_MAX + 1]


def meet_reply(arg="", rdap=True, rdap_fetcher=None, now=None):
    """Phase 13B: /meet <link or meeting invite text> — Fake Zoom/Teams/Meet/Calendly Checker."""
    a = (arg or "").strip()
    if a.lower().startswith("/meet "):
        body = a[len("/meet"):].strip()
    elif a.lower() == "/meet":
        body = ""
    else:
        body = a
    try:
        from phase13b_meet import meet_reply as _f
        out = _f(body, rdap=rdap, rdap_fetcher=rdap_fetcher, now=now)
        return out if isinstance(out, str) and out.strip() else "🛡️ Couldn't finish /meet right now. Please try again in a minute."
    except Exception:
        return "🛡️ Couldn't finish /meet right now. Please try again in a minute."
# ---------------- Phase 13C (/repocheck & /locks — GitHub/npm/PyPI/MCP & Solana Token Locks) ----------------
PHASE13C_CMDS = ("repocheck", "locks")
PHASE13C_MAX = {"repocheck": 4000, "locks": 400}


def phase13c_secret_pasted(cmd, arg):
    """True if the argument after /repocheck or /locks looks like a seed phrase / private key / token."""
    arg = arg or ""
    if not arg.strip():
        return False
    text = "/" + cmd + " " + arg
    try:
        from phase13c.safety import looks_like_secret as _p13c_secret
        return bool(_p13c_secret(text))
    except Exception:
        return False


def phase13c_bound_arg(cmd, arg):
    """Bound Phase 13C arguments (/repocheck 4,000 chars, /locks 400 chars). Pasted secrets are NEVER truncated before Stop!"""
    arg = arg or ""
    cap = PHASE13C_MAX.get(cmd, 400)
    if len(arg) <= cap:
        return arg
    if phase13c_secret_pasted(cmd, arg):
        return "/" + cmd + " " + arg
    return arg[:cap + 1]


def repocheck_reply(arg="", now_dt=None):
    """Phase 13C: /repocheck <github/npm/pypi/mcp> — Repo, Package & MCP Safety Checker."""
    a = (arg or "").strip()
    if a.lower().startswith("/repocheck "):
        body = a[len("/repocheck"):].strip()
    elif a.lower() == "/repocheck":
        body = ""
    else:
        body = a
    try:
        from phase13c import check_repo_or_package as _check, format_repocheck_reply as _fmt
        res = _check(body, now_dt=now_dt) if now_dt is not None else _check(body)
        out = _fmt(res)
        return out if isinstance(out, str) and out.strip() else "🛡️ Couldn't finish /repocheck right now. Please try again in a minute."
    except Exception:
        return "🛡️ Couldn't finish /repocheck right now. Please try again in a minute."


def locks_reply(arg="", now_ts=None, check_streamflow_rpc=True):
    """Phase 13C: /locks <Solana CA> — Solana Token Locks & Unlock Dates Checker."""
    a = (arg or "").strip()
    if a.lower().startswith("/locks "):
        body = a[len("/locks"):].strip()
    elif a.lower() == "/locks":
        body = ""
    else:
        body = a
    if len(body) > PHASE13C_MAX["locks"]:
        if not phase13c_secret_pasted("locks", body):
            return (
                "🟡 That is too long for /locks. 🔒\n\n"
                "💡 Send just the PUBLIC Solana token mint (contract address): "
                "/locks <Solana CA>\n\n"
                "Read-only safety check. Not financial advice (NFA). Not affiliated with Costco Wholesale. 🛡️🐈"
            )
    try:
        from phase13c import check_solana_locks as _check, format_locks_reply as _fmt
        res = _check(body, now_ts=now_ts, check_streamflow_rpc=check_streamflow_rpc)
        out = _fmt(res)
        return out if isinstance(out, str) and out.strip() else "🛡️ Couldn't finish /locks right now. Please try again in a minute."
    except Exception:
        return "🛡️ Couldn't finish /locks right now. Please try again in a minute."


# ---------------- Phase 14A (/hlwallet, /copytrap, /polycheck — Trader Safety & Research) ----------------
PHASE14A_CMDS = ("hlwallet", "copytrap", "polycheck")
PHASE14A_MAX = {"hlwallet": 400, "copytrap": 400, "polycheck": 2000}


def phase14a_secret_pasted(cmd, arg):
    """True if the argument after /hlwallet, /copytrap, or /polycheck looks like a seed phrase / private key / token."""
    arg = arg or ""
    if not arg.strip():
        return False
    text = "/" + cmd + " " + arg
    try:
        from phase14a.safety import detect_secret_paste as _p14a_secret
        return bool(_p14a_secret(text, allow_hex64_in_url=(cmd == "polycheck")))
    except Exception:
        return False


def phase14a_bound_arg(cmd, arg):
    """Bound Phase 14A arguments (/hlwallet 400, /copytrap 400, /polycheck 2,000). Pasted secrets are NEVER truncated before Stop!"""
    arg = arg or ""
    cap = PHASE14A_MAX.get(cmd, 400)
    if len(arg) <= cap:
        return arg
    if phase14a_secret_pasted(cmd, arg):
        return "/" + cmd + " " + arg
    return arg[:cap + 1]


def hlwallet_reply(arg="", fetcher=None):
    """Phase 14A: /hlwallet <0x address> — Hyperliquid Wallet & Whale Position Checker."""
    a = (arg or "").strip()
    if a.lower().startswith("/hlwallet "):
        body = a[len("/hlwallet"):].strip()
    elif a.lower() == "/hlwallet":
        body = ""
    else:
        body = a
    if len(body) > PHASE14A_MAX["hlwallet"]:
        if not phase14a_secret_pasted("hlwallet", body):
            return (
                "🟡 That is too long for /hlwallet. 🐋\n\n"
                "💡 Send just a PUBLIC 0x EVM wallet address: /hlwallet <0x address>\n\n"
                "Read-only safety check. Not financial advice (NFA). Not affiliated with Costco Wholesale. 🛡️🐈"
            )
    try:
        from phase14a import check_hlwallet as _check
        res = _check(body, fetcher=fetcher)
        out = res.get("text") if isinstance(res, dict) else str(res or "")
        return out if isinstance(out, str) and out.strip() else "🛡️ Couldn't finish /hlwallet right now. Please try again in a minute."
    except Exception:
        return "🛡️ Couldn't finish /hlwallet right now. Please try again in a minute."


def copytrap_reply(arg="", rpc_fetcher=None, dex_fetcher=None):
    """Phase 14A: /copytrap <wallet> [token_CA] — Solana Copy-Trader Trap Checker."""
    a = (arg or "").strip()
    if a.lower().startswith("/copytrap "):
        body = a[len("/copytrap"):].strip()
    elif a.lower() == "/copytrap":
        body = ""
    else:
        body = a
    if len(body) > PHASE14A_MAX["copytrap"]:
        if not phase14a_secret_pasted("copytrap", body):
            return (
                "🟡 That is too long for /copytrap. 🪤\n\n"
                "💡 Send just a PUBLIC Solana wallet address (and optional token CA): /copytrap <wallet>\n\n"
                "Read-only safety check. Not financial advice (NFA). Not affiliated with Costco Wholesale. 🛡️🐈"
            )
    try:
        from phase14a import check_copytrap as _check
        res = _check(body, rpc_fetcher=rpc_fetcher, dex_fetcher=dex_fetcher)
        out = res.get("text") if isinstance(res, dict) else str(res or "")
        return out if isinstance(out, str) and out.strip() else "🛡️ Couldn't finish /copytrap right now. Please try again in a minute."
    except Exception:
        return "🛡️ Couldn't finish /copytrap right now. Please try again in a minute."


def polycheck_reply(arg="", fetcher=None, now_ts=None):
    """Phase 14A: /polycheck <0x address or market/slug> — Polymarket Market & Fresh-Wallet Checker."""
    a = (arg or "").strip()
    if a.lower().startswith("/polycheck "):
        body = a[len("/polycheck"):].strip()
    elif a.lower() == "/polycheck":
        body = ""
    else:
        body = a
    try:
        from phase14a import check_polycheck as _check
        res = _check(body, fetcher=fetcher, now_ts=now_ts)
        out = res.get("text") if isinstance(res, dict) else str(res or "")
        return out if isinstance(out, str) and out.strip() else "🛡️ Couldn't finish /polycheck right now. Please try again in a minute."
    except Exception:
        return "🛡️ Couldn't finish /polycheck right now. Please try again in a minute."


# ---------------- Phase 15 (/airdrop & /bridge — Airdrop/EIP-712 Trap & Canonical Bridge/Token Verifier) ----------------
PHASE15_CMDS = ("airdrop", "bridge")
PHASE15_MAX = {"airdrop": 6000, "bridge": 1500}


def phase15_secret_pasted(cmd, arg):
    """True if the argument after /airdrop or /bridge looks like a seed phrase / private key / token."""
    arg = arg or ""
    if not arg.strip():
        return False
    text = "/" + cmd + " " + arg
    try:
        from phase15.safety import detect_secret_paste as _p15_secret
        return bool(_p15_secret(text, allow_eip712_hashes=(cmd == "airdrop")))
    except Exception:
        return False


def phase15_bound_arg(cmd, arg):
    """Bound Phase 15 arguments (/airdrop 6,000, /bridge 1,500). Pasted secrets are NEVER truncated before Stop!"""
    arg = arg or ""
    cap = PHASE15_MAX.get(cmd, 1500)
    if len(arg) <= cap:
        return arg
    if phase15_secret_pasted(cmd, arg):
        return arg
    # Preserve head+tail for /airdrop so phase15/airdrop.py never silently truncates to a false-clean verdict
    if cmd == "airdrop":
        half = cap // 2
        return arg[:half] + "\n...\n" + arg[-half:] + " "
    return arg[:cap + 1]


def airdrop_reply(arg="", offline=False, fetcher=None, now_dt=None):
    """Phase 15: /airdrop <url, claim text, or EIP-712 JSON> — Airdrop & EIP-712 Drain Trap Checker."""
    a = (arg or "").strip()
    if a.lower().startswith("/airdrop "):
        body = a[len("/airdrop"):].strip()
    elif a.lower() == "/airdrop":
        body = ""
    else:
        body = a
    try:
        from phase15 import check_airdrop as _check, format_airdrop_reply as _fmt
        res = _check(body, offline=offline, fetcher=fetcher, now_dt=now_dt)
        out = _fmt(res)
        return out if isinstance(out, str) and out.strip() else "🛡️ Couldn't finish /airdrop right now. Please try again in a minute."
    except Exception:
        return "🛡️ Couldn't finish /airdrop right now. Please try again in a minute."


def bridge_reply(arg="", offline=False, fetcher=None):
    """Phase 15: /bridge <url, token CA, or ticker> — Canonical Bridge & Wrapped/Stablecoin Verifier."""
    a = (arg or "").strip()
    if a.lower().startswith("/bridge "):
        body = a[len("/bridge"):].strip()
    elif a.lower() == "/bridge":
        body = ""
    else:
        body = a
    try:
        from phase15 import check_bridge as _check, format_bridge_reply as _fmt
        res = _check(body, offline=offline, fetcher=fetcher)
        out = _fmt(res)
        return out if isinstance(out, str) and out.strip() else "🛡️ Couldn't finish /bridge right now. Please try again in a minute."
    except Exception:
        return "🛡️ Couldn't finish /bridge right now. Please try again in a minute."


# ---------------- Phase 16 (/nonce & aliases /nonces, /noncecheck — Durable Nonce & Wallet-Takeover Check) ----------------
PHASE16_NONCE_CMDS = ("nonce", "nonces", "noncecheck")
NONCE_STOP_PREFIX = "🛑 STOP!"


def nonce_secret_pasted(arg):
    """True if the text after /nonce looks like a seed phrase / private key / keypair. Checked on the FULL text."""
    arg = arg or ""
    if not arg.strip():
        return False
    try:
        from phase16_nonce.safety import detect_secret_paste as _p16_secret
        return bool(_p16_secret("/nonce " + arg))
    except Exception:
        # Fail safe: if the guard cannot load, treat long word lists / key-looking blobs as secret
        return len(arg.split()) >= 11


def nonce_reply(arg="", raw=None):
    """Phase 16: /nonce <public Solana wallet> — durable nonce & wallet-takeover check (read-only).

    The secret guard must see the complete, untruncated message (INTEGRATION.md High #2), so the
    full '/nonce <arg>' text is passed through and nothing is bounded here."""
    full = raw if raw is not None else ("/nonce " + (arg or ""))
    try:
        from phase16_nonce.telegram_handler import handle_nonce_command
        out = handle_nonce_command(full)
        return out if isinstance(out, str) and out.strip() else "🛡️ Couldn't finish /nonce right now. Please try again in a minute."
    except Exception:
        return "🛡️ Couldn't finish /nonce right now. Please try again in a minute."
