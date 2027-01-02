"""Component 5: dump-risk watcher (paper). Watchlist = data/watchlist.json (manual/CLI adds, later group tag command) + every prepump_watch flag
+ late-party flags + scan/caller ingests (tier A, full triggers) + research universe (tier B, price/liquidity/volume/holder triggers).
Triggers (thresholds frozen in config 'dump'): dev/top-10 wallet selling, liquidity pulled/dropping, holder count falling,
large wallet sending to a known CEX deposit address (Helius/Solana RPC, credit-budgeted), volume fading after a spike.
Each trigger is logged with facts; price is re-measured +1h/+6h/+24h to see whether it preceded a drop. Wording stays factual."""
import sys
from common import *
import sources, outcomes

LED = lambda: Ledger("dumprisk")

def cex_set():
    p = CODE / "cex_addresses.json"
    d = json.loads(p.read_text()) if p.exists() else {}
    return {a: v.get("label", "CEX") for a, v in d.get("addresses", {}).items()}

def _cooldown_ok(mint, ttype, t, cfg):
    r = db().execute("SELECT last_ts FROM dump_state WHERE mint=? AND ttype=?", (mint, ttype)).fetchone()
    return r is None or t - r["last_ts"] >= cfg["cooldown_h"] * 3600

def _emit(mint, ttype, t, facts, cfg, cur_price, symbol=None):
    if not _cooldown_ok(mint, ttype, t, cfg): return None
    facts = dict(facts or {})
    try:
        import sys
        from pathlib import Path as _P
        tg = str(_P(__file__).resolve().parent.parent)
        if tg not in sys.path: sys.path.insert(0, tg)
        import venue_warning as VW
        vline = VW.line_for_mint(mint, short=True)
        if vline:
            facts["venue_warning"] = vline
            facts["venue"] = VW.venue_for_mint(mint)
    except Exception:
        pass
    led = LED()
    row = led.append("trigger", f"{mint}|{ttype}|{int(t // 3600)}", {"mint": mint, "symbol": symbol, "trigger": ttype, "t0": iso(t), "t0_unix": t, "entry_price_paper": cur_price,
                     "facts": facts, "paper_only": True,
                     "wording_if_ever_used": "factual alert: 'on-chain data shows ...'; educational only, never 'sell now'"}, ts=t)
    if row: db().execute("INSERT OR REPLACE INTO dump_state VALUES(?,?,?)", (mint, ttype, t))
    return row

# ---------------- price/liquidity/volume triggers (pure over the prices table) ----------------
def price_triggers(w, cfg, t=None):
    t = t or now(); out = []
    rows = db().execute("SELECT ts, price, liq, vol_m5, pair FROM prices WHERE mint=? AND ts>=? ORDER BY ts", (w["mint"], t - 3 * 3600)).fetchall()
    if len(rows) < 3: return out
    cur = rows[-1]; cur_price = next((r["price"] for r in reversed(rows) if r["price"]), None)
    if not cur_price: return out
    win = [r for r in rows if r["ts"] >= t - cfg["liq_ref_min"] * 60 and r["pair"] == cur["pair"] and r["ts"] < cur["ts"]]
    gone = cur["pair"] == "GONE"
    ref_rows = [r for r in rows if r["ts"] >= t - cfg["liq_ref_min"] * 60 and r["pair"] != "GONE" and r["liq"]]
    if gone and ref_rows and max(r["liq"] for r in ref_rows) >= cfg["min_ref_liq"]:
        ref = max(r["liq"] for r in ref_rows)
        out.append(("liquidity_pulled", {"liq_ref_usd_last_hr": ref, "liq_now_usd": 0, "detail": "pair no longer returned by DexScreener", "price_last_seen": cur_price}))
    elif win:
        ref_r = max(win, key=lambda r: r["liq"] or 0); ref = ref_r["liq"] or 0
        if ref >= cfg["min_ref_liq"] and cur["liq"] is not None:
            drop = (1 - cur["liq"] / ref) * 100
            pr = (cur_price / ref_r["price"] - 1) * 100 if ref_r["price"] else None
            facts = {"liq_ref_usd": round(ref, 0), "liq_now_usd": round(cur["liq"], 0), "liq_change_pct": round(-drop, 1), "price_change_pct_over_same_window": round(pr, 1) if pr is not None else None,
                     "ref_time": iso(ref_r["ts"]), "note": "bonding-curve pools shrink in USD terms when price falls; compare with price change"}
            if drop >= cfg["liq_pulled_pct"]: out.append(("liquidity_pulled", facts))
            elif drop >= cfg["liq_drop_pct"]: out.append(("liquidity_drop", facts))
    # volume fade after spike
    vr = [r for r in rows if r["vol_m5"] is not None and r["pair"] != "GONE"]
    if len(vr) >= 8:
        vols = [r["vol_m5"] for r in vr]; peak = max(vols); i = vols.index(peak); mean = sum(vols) / len(vols)
        if peak >= cfg["vol_spike_min_usd"] and peak >= cfg["vol_spike_x"] * max(mean, 1) and (cur["ts"] - vr[i]["ts"]) >= cfg["vol_fade_min_age_min"] * 60:
            last = [r["vol_m5"] for r in vr[-2:] if r["vol_m5"] is not None]
            if last and max(last) <= cfg["vol_fade_ratio"] * peak:
                out.append(("volume_fade_after_spike", {"peak_vol_5m_usd": round(peak, 0), "peak_at": iso(vr[i]["ts"]), "vol_5m_now_usd": round(last[-1], 0),
                            "mean_vol_5m_usd_3h": round(mean, 0), "price_at_peak": vr[i]["price"], "price_now": cur_price,
                            "price_change_since_peak_pct": round((cur_price / vr[i]["price"] - 1) * 100, 1) if vr[i]["price"] else None}))
    return out

# ---------------- holder / wallet triggers (from RugCheck refreshes) ----------------
def holder_triggers(w, cfg, t=None):
    out = []
    rows = db().execute("SELECT * FROM holder_hist WHERE mint=? ORDER BY ts DESC LIMIT 8", (w["mint"],)).fetchall()
    if len(rows) < 2: return out
    cur = rows[0]; prev = rows[1:]; t = t or cur["ts"]
    prev_max_h = max((r["holders"] or 0) for r in prev)
    if cur["holders"] is not None and prev_max_h and (prev_max_h - cur["holders"]) >= cfg["holders_drop_abs"] and (1 - cur["holders"] / prev_max_h) * 100 >= cfg["holders_drop_pct"]:
        out.append(("holders_falling", {"holders_now": cur["holders"], "holders_prev_max": prev_max_h, "change_pct": round((cur["holders"] / prev_max_h - 1) * 100, 1)}))
    ct = json.loads(cur["toph"] or "[]"); ref = prev[0]; rt = json.loads(ref["toph"] or "[]")
    refmap = {h["owner"]: h for h in rt if not h.get("pool")}
    sellers = []
    for h in [x for x in ct if not x.get("pool")][:10]:
        o = refmap.get(h["owner"])
        if o and o.get("amt") and h.get("amt") is not None and o["amt"] > 0 and (1 - h["amt"] / o["amt"]) * 100 >= cfg["wallet_drop_rel_pct"]:
            sellers.append({"wallet": h["owner"], "token_acct": h.get("acct"), "pct_supply_before": o["pct"], "pct_supply_now": h["pct"], "amount_change_pct": round((h["amt"] / o["amt"] - 1) * 100, 1),
                            "is_creator": h["owner"] == cur["creator"]})
    # top-10 wallets that left the top-10 entirely count as sold/moved when the aggregate fell
    if cur["top10_ex_pool"] is not None and ref["top10_ex_pool"]:
        rel = (1 - cur["top10_ex_pool"] / ref["top10_ex_pool"]) * 100
        if rel >= cfg["top10_drop_rel_pct"]:
            out.append(("top10_selling", {"top10_ex_pool_pct_before": ref["top10_ex_pool"], "top10_ex_pool_pct_now": cur["top10_ex_pool"], "relative_change_pct": round(-rel, 1),
                        "wallets_reducing": sellers, "measured_between": [iso(ref["ts"]), iso(cur["ts"])], "note": "holdings fell; a reduction can be a sale or a transfer"}))
    elif sellers:
        out.append(("top10_selling", {"wallets_reducing": sellers, "measured_between": [iso(ref["ts"]), iso(cur["ts"])]}))
    # dev wallet
    if cur["creator_bal"] is not None:
        prev_bal = max((r["creator_bal"] or 0) for r in prev)
        if prev_bal > 0 and (1 - cur["creator_bal"] / prev_bal) * 100 >= cfg["dev_drop_rel_pct"]:
            out.append(("dev_selling", {"creator": cur["creator"], "creator_balance_before": prev_bal, "creator_balance_now": cur["creator_bal"],
                        "change_pct": round((cur["creator_bal"] / prev_bal - 1) * 100, 1), "note": "creator-wallet token balance fell; may be a sale or transfer"}))
    for s in sellers:
        if s["is_creator"]:
            out.append(("dev_selling", {"creator": s["wallet"], "wallet_amount_change_pct": s["amount_change_pct"], "pct_supply_before": s["pct_supply_before"], "pct_supply_now": s["pct_supply_now"]}))
    return out

# ---------------- CEX transfers via Helius / Solana RPC ----------------
def parse_cex_transfers(tx, mint, src_acct, cex):
    """Pure parser: transfers of `mint` out of token account `src_acct` landing in a known CEX owner/token account."""
    if not tx: return []
    msg = tx["transaction"]["message"]; keys = [k["pubkey"] if isinstance(k, dict) else k for k in msg["accountKeys"]]
    meta = tx.get("meta") or {}; owners = {}
    for b in (meta.get("postTokenBalances") or []) + (meta.get("preTokenBalances") or []):
        if b.get("mint") == mint and b.get("owner"): owners[keys[b["accountIndex"]]] = b["owner"]
    insts = list(msg.get("instructions", []))
    for inner in meta.get("innerInstructions") or []: insts += inner.get("instructions", [])
    found = []
    for ins_ in insts:
        pr = ins_.get("parsed")
        if not isinstance(pr, dict) or pr.get("type") not in ("transfer", "transferChecked"): continue
        info = pr["info"]
        if info.get("source") != src_acct: continue
        dest = info.get("destination"); down = owners.get(dest) or info.get("authority") and None
        label = cex.get(dest) or cex.get(owners.get(dest, ""))
        amt = info.get("tokenAmount", {}).get("uiAmount") if "tokenAmount" in info else info.get("amount")
        if label: found.append({"dest_token_acct": dest, "dest_owner": owners.get(dest), "cex_label": label, "amount": amt, "tx": (tx["transaction"].get("signatures") or [None])[0]})
    return found

def cex_scan(w, cfg, budget):
    """Tier A only. Baseline the newest signature per top-10 token account on first call, then inspect new signatures (<=3 per account)."""
    cex = cex_set()
    if not cex or budget[0] <= 0: return []
    hh = db().execute("SELECT toph, creator FROM holder_hist WHERE mint=? ORDER BY ts DESC LIMIT 1", (w["mint"],)).fetchone()
    if not hh: return []
    out = []
    for h in [x for x in json.loads(hh["toph"] or "[]") if not x.get("pool")][:10]:
        acct = h.get("acct")
        if not acct or budget[0] <= 0: continue
        key_ = f"lastsig|{acct}"; last = meta_get(key_)
        sigs = sources.rpc_sigs(acct, limit=5 if last else 1, until=last, prio="low"); budget[0] -= 1
        if not isinstance(sigs, list) or not sigs: continue
        meta_set(key_, sigs[0]["signature"])
        if not last: continue                              # baseline only
        for s in sigs[:3]:
            if budget[0] <= 0: break
            if db().execute("SELECT 1 FROM cex_seen WHERE mint=? AND sig=?", (w["mint"], s["signature"])).fetchone(): continue
            db().execute("INSERT OR IGNORE INTO cex_seen VALUES(?,?)", (w["mint"], s["signature"]))
            tx = sources.rpc_tx(s["signature"], prio="low"); budget[0] -= 1
            for f in parse_cex_transfers(tx, w["mint"], acct, cex):
                f.update({"from_wallet": h["owner"], "wallet_pct_supply": h["pct"], "is_creator": h["owner"] == hh["creator"], "block_time": iso(tx.get("blockTime")) if tx and tx.get("blockTime") else None})
                out.append(("cex_deposit_transfer", f))
    return out

# ---------------- driver ----------------
def refresh_holders(w, cfg_all):
    rc = sources.rugcheck(w["mint"])
    t = now(); db().execute("UPDATE watch SET last_enrich=? WHERE mint=?", (t, w["mint"]))
    if not rc or rc.get("_http"): return False
    db().execute("INSERT OR IGNORE INTO holder_hist VALUES(?,?,?,?,?,?,?)", (w["mint"], t, rc["holders"], rc["top10_ex_pool"], rc["creator"], rc["creator_bal"], json.dumps(rc["toph"])))
    return True

def load_manual():
    """data/watchlist.json: [{"mint": "...", "symbol": "...", "note": "..."}] -> tier A watch (first-seen price fixed on first successful poll)."""
    from collector import watch_add
    p = P.data / "watchlist.json"
    if not p.exists(): return 0
    n = 0
    for e in json.loads(p.read_text()):
        if watch_add(e["mint"], "manual_watchlist", "A", None, e.get("symbol"), note=e.get("note"), track_h=load_config()["poller"]["manual_track_days"] * 24):
            n += 1
            import latecomer; latecomer.check_first_sight(e["mint"], "manual_watchlist", symbol=e.get("symbol"))
    return n

def tick(budget_rc=10, score=True):
    cfg_all = load_config(); cfg = cfg_all["dump"]; t = now(); n = 0
    load_manual()
    # holder refresh scheduling
    for w in db().execute("SELECT * FROM watch WHERE active=1 ORDER BY last_enrich LIMIT 40").fetchall():
        if budget_rc <= 0: break
        gap = cfg_all["enrich_refresh_min"][w["tier"]] * 60
        if t - (w["last_enrich"] or 0) >= gap and (w["tier"] == "A" or (t - w["first_ts"]) > 600):
            refresh_holders(w, cfg_all); budget_rc -= 1
    rpc_budget = [cfg["cex_max_rpc_calls_per_tick"]]
    for w in db().execute("SELECT * FROM watch WHERE active=1").fetchall():
        trig = price_triggers(w, cfg, t) + holder_triggers(w, cfg)
        if w["tier"] == "A": trig += cex_scan(w, cfg, rpc_budget)
        last = db().execute("SELECT price FROM prices WHERE mint=? AND price IS NOT NULL ORDER BY ts DESC LIMIT 1", (w["mint"],)).fetchone()
        for ttype, facts in trig:
            if last and _emit(w["mint"], ttype, t, dict(facts, tier=w["tier"], watch_source=w["source"]), cfg, last["price"], w["symbol"]): n += 1
    if score: score_outcomes()
    return n

def score_outcomes(cfg=None):
    cfg = cfg or load_config(); led = LED(); n = 0; t = now(); d_ = cfg["dump"]
    for r in led.rows("trigger"):
        d = r["data"]; t0 = d["t0_unix"]
        for h in (1, 6, 24):
            oid = f"{r['id']}|{h}h"
            if led.has("outcome", oid) or t < t0 + h * 3600 + 900: continue
            pts = outcomes.series(d["mint"], t0, t0 + h * 3600 + 1800)
            res = outcomes.score_window(pts, t0, d["entry_price_paper"], h, cfg["outcome"], expected_gap_min=10)
            if res.get("n_points"):
                res["dump_ge50_within"] = 1 if res["min_ret_within"] <= -d_["dump_pct"] / 100 else 0
                res["dump_ge30_within"] = 1 if res["min_ret_within"] <= -d_["dump_pct_soft"] / 100 else 0
                res["dump_ge50_at_end"] = 1 if res["ret_end"] <= -d_["dump_pct"] / 100 else 0
            res.update({"ref": r["id"], "mint": d["mint"], "trigger": d["trigger"], "t0": d["t0"]})
            led.append("outcome", oid, res); n += 1
    return n

def cli(argv):
    """python3 dumpwatch.py add MINT [SYMBOL] | list | remove MINT"""
    p = P.data / "watchlist.json"; cur = json.loads(p.read_text()) if p.exists() else []
    if argv and argv[0] == "add":
        m = argv[1]
        if not MINT_RE.fullmatch(m): print("not a Solana mint"); return 1
        if not any(e["mint"] == m for e in cur): cur.append({"mint": m, "symbol": argv[2] if len(argv) > 2 else None, "added": iso(), "note": "manual CLI add"})
        p.write_text(json.dumps(cur, indent=1)); print("added; collector picks it up within ~1 tick")
    elif argv and argv[0] == "remove":
        cur = [e for e in cur if e["mint"] != argv[1]]; p.write_text(json.dumps(cur, indent=1)); db().execute("UPDATE watch SET active=0 WHERE mint=?", (argv[1],))
    else: print(json.dumps(cur, indent=1))
    return 0
if __name__ == "__main__": sys.exit(cli(sys.argv[1:]))
