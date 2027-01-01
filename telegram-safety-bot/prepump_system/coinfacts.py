#!/usr/bin/env python3
"""Suggestion 7 (v13): 'check my coin' fact sheet. READ-ONLY, FACTS ONLY. Used by the Telegram bot module telegram/coin_facts.py (DISABLED behind a config flag until Mike approves the pinned how-to).
Given a Solana contract address it returns RugCheck facts, DEX liquidity/volume, top-holder %, the caller-network facts we already track for that coin and the late-to-the-party measure.
It never gives a verdict (no 'scam', no 'safe'), always carries NFA + 'not affiliated with Costco', and uses backups (Bitquery liquidity, RPC authorities/holders) when a primary source is down.
CLI: python3 coinfacts.py <MINT> [--json]"""
import sys, re
from common import *
from v13util import *
import sources, backup_sources, alerts

MINT_OK = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")

def _rc_raw(mint):
    d = sources.http_json(f"{sources.RC}/{mint}/report", "rc", tries=2)
    if not isinstance(d, dict) or d.get("_http") or "mint" not in d: return None, None
    return sources.rc_norm(d), d

def caller_network(mint):
    """Facts from our own data: how many tracked repeat callers posted this coin, how those callers' posts have measured, and any 8+-callers-in-15-min observation."""
    out = {"callers_posted": 0, "posts": 0, "callers_measured_late_share": None, "cluster_observation": False}
    try:
        sc = json.loads((P.data / "caller_scores.json").read_text())["callers"]
        hit = [(c, p) for c in sc for p in c["posts"] if p.get("mint") == mint]
        if hit:
            out["callers_posted"] = len({c["handle"] for c, _ in hit}); out["posts"] = len(hit)
            lates = [c["late_share"] for c, _ in hit]; out["callers_measured_late_share"] = round(sum(lates) / len(lates), 2)
    except Exception: pass
    try:
        out["cluster_observation"] = any(r["data"].get("mint") == mint for r in Ledger("callercluster").rows("observation"))
    except Exception: pass
    return out

def late_measure(mint, dx_pair):
    """Gain since launch (candles if the pool is <=24h old, else 24h change) and whether our late-to-the-party ledger flagged this coin."""
    import latecomer
    x = None
    try:
        if dx_pair and dx_pair.get("created_ts") and dx_pair.get("price"): x = latecomer.since_launch_x(dx_pair["pair"], dx_pair["created_ts"] * 1000, dx_pair["price"])
    except Exception: x = None
    gain = (x - 1) * 100 if x else None
    basis = "since launch (15-min candles)" if x else "last 24h (DexScreener)"
    if gain is None and dx_pair: gain = dx_pair.get("pc_h24")
    flagged = any(r["data"]["mint"] == mint for r in Ledger("late_party").rows("flag"))
    return {"gain_pct": gain, "basis": basis, "meets_100pct_definition": (gain is not None and gain >= load_config()["late"]["min_gain_pct"]), "in_our_late_party_ledger": flagged}

def gather(mint):
    t = now(); facts = {"mint": mint, "ts": iso(t), "sources_used": [], "sources_failed": []}
    rc, raw = _rc_raw(mint)
    if rc:
        facts["rugcheck"] = {"score_normalised": raw.get("score_normalised"), "rugged_flag": bool(raw.get("rugged")), "mint_authority_active": bool(rc["mint_auth"]), "freeze_authority_active": bool(rc["freeze_auth"]),
                             "lp_locked_pct": rc["lp_locked_pct"], "holders": rc["holders"], "top1_pct": rc["top1_pct"], "top10_ex_pool_pct": rc["top10_ex_pool"], "risk_labels": rc["risks"][:8], "n_risks": rc["n_risks"],
                             "insider_networks_n": rc.get("insiders_n"), "total_market_liquidity_usd": fnum(raw.get("totalMarketLiquidity")), "symbol": ((raw.get("tokenMeta") or {}).get("symbol"))}
        facts["sources_used"].append("RugCheck")
    else:
        facts["sources_failed"].append("RugCheck"); bk = backup_sources.rugcheck_backup(mint)
        if bk: facts["rpc_backup"] = bk; facts["sources_used"].append("Solana RPC (backup for RugCheck)")
    dx = (sources.dx_tokens([mint]) or {}).get(mint)
    if dx: facts["dex"] = {"symbol": dx.get("symbol"), "pair": dx.get("pair"), "dex": dx.get("dex"), "liq_usd": dx.get("liq"), "vol_h24": dx.get("vol_h24"), "vol_h1": dx.get("vol_h1"), "pc_h1": dx.get("pc_h1"), "pc_h24": dx.get("pc_h24"),
                           "pair_age_h": round((t - dx["created_ts"]) / 3600, 1) if dx.get("created_ts") else None}; facts["sources_used"].append("DexScreener")
    else: facts["sources_failed"].append("DexScreener")
    if not dx or dx.get("liq") is None:
        bq = backup_sources.bitquery_pools(mint)
        if bq: facts["bitquery_pools"] = bq[:2]; facts["sources_used"].append("Bitquery (backup for liquidity)")
    facts["callers"] = caller_network(mint); facts["late"] = late_measure(mint, dx)
    return facts

def _fmt_pct(x, d=1): return "unknown" if x is None else f"{x:.{d}f}%"
def render(f):
    sym = (f.get("dex") or {}).get("symbol") or (f.get("rugcheck") or {}).get("symbol") or "coin"; m = f["mint"]
    L = [f"🔎 Coin facts: ${sym} ({alerts.short(m)})", f"CA: {m}", f"Snapshot: {pt(parse_iso(f['ts']))}. Sources: {', '.join(f['sources_used']) or 'none available right now'}" + (f" (unavailable: {', '.join(f['sources_failed'])})" if f["sources_failed"] else "") + ".", ""]
    d = f.get("dex"); L.append("Liquidity and trading")
    if d: L.append(f"• Pool liquidity {money(d['liq_usd'])} on {d['dex']} | 24h volume {money(d['vol_h24'])} | price change 1h {_fmt_pct(d['pc_h1'], 0)}, 24h {_fmt_pct(d['pc_h24'], 0)}" + (f" | pool age {d['pair_age_h']}h" if d["pair_age_h"] is not None else ""))
    elif f.get("bitquery_pools"): b = f["bitquery_pools"][0]; L.append(f"• Pool balance (Bitquery, backup source): {money(b['quote_usd'])} in {b['quote_symbol']} on {b['dex']}")
    else: L.append("• No trading pool data found.")
    r = f.get("rugcheck"); L.append("RugCheck says")
    if r:
        L += [f"• Mint authority: {'ACTIVE' if r['mint_authority_active'] else 'none'} | Freeze authority: {'ACTIVE' if r['freeze_authority_active'] else 'none'}",
              f"• Pool LP locked/burned: {_fmt_pct(r['lp_locked_pct'], 0)} | Holders: {r['holders'] if r['holders'] is not None else 'unknown'}",
              f"• Largest holder {_fmt_pct(r['top1_pct'])} of supply | top 10 holders excluding the pool {_fmt_pct(r['top10_ex_pool_pct'])}"]
        labels = [x for x in r["risk_labels"] if x and not alerts.BANNED.search(str(x))]
        L.append("• RugCheck items listed: " + ("; ".join(f'"{x}"' for x in labels) if labels else "none") + (" | RugCheck 'rugged' flag: yes" if r["rugged_flag"] else ""))
        if r.get("insider_networks_n"): L.append(f"• RugCheck detected {r['insider_networks_n']} linked-wallet group(s) among holders")
    elif f.get("rpc_backup"):
        b = f["rpc_backup"]; L += ["• RugCheck was unavailable, so this comes from the Solana network directly:", f"• Mint authority: {'ACTIVE' if b['mint_authority'] else 'none'} | Freeze authority: {'ACTIVE' if b['freeze_authority'] else 'none'}",
              f"• Largest token account {_fmt_pct(b['top1_account_pct'])} of supply, top 10 accounts {_fmt_pct(b['top10_accounts_pct'])} (these include the pool's own account)"]
    else: L.append("• RugCheck data unavailable right now.")
    c = f["callers"]; L.append("Caller network (our Caller Receipts tracking)")
    L.append(f"• Tracked repeat callers who posted this coin: {c['callers_posted']}" + (f" ({c['posts']} posts)" if c["posts"] else "") + (f" | their past posts measured late on average {c['callers_measured_late_share'] * 100:.0f}% of the time" if c["callers_measured_late_share"] is not None else "") + " | " + ("8+ callers posted it within 15 min of launch (observation only; that can also be normal marketing)" if c["cluster_observation"] else "no 8+ caller burst logged"))
    l = f["late"]; L.append("Late to the Party")
    L.append(f"• Price change {_fmt_pct(l['gain_pct'], 0)} {l['basis']} " + ("(meets our 100%+ 'already ran' definition)" if l["meets_100pct_definition"] else "(below our 100%+ 'already ran' definition)" if l["gain_pct"] is not None else "(unknown)") + (" | it is in our late-to-the-party log" if l["in_our_late_party_ledger"] else ""))
    L += ["", "These are facts from public data at the time of the check, which can change fast. An empty or short list is not an all-clear, and nothing here is a verdict about the coin or anyone behind it. Check the exact CA yourself.", "", alerts.FOOTER]
    return "\n".join(L)

def run(mint):
    mint = (mint or "").strip()
    if re.fullmatch(r"(?i)0x[0-9a-f]{40}", mint): return {"ok": False, "text": "Solana coins only for now: paste a Solana contract address."}
    if not MINT_OK.match(mint): return {"ok": False, "text": "That doesn't look like a Solana contract address. Paste the full address."}
    f = gather(mint); text = render(f); problems = alerts.lint_group_text(text)
    if problems: text = f"🔎 Coin facts for {alerts.short(mint)} could not be formatted safely right now. Please try again later.\n\n{alerts.FOOTER}"
    return {"ok": not problems, "text": text, "facts": f, "lint": problems}

if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit("usage: coinfacts.py MINT [--json]")
    r = run(sys.argv[1]); print(json.dumps(r, indent=1, default=str) if "--json" in sys.argv else r["text"])
