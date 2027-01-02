#!/usr/bin/env python3
"""Component 8: results ledger reader + scorecard. Writes reports/scorecard_YYYY-MM-DD.md (+ exports/*.csv, reports/scorecard_YYYY-MM-DD.json,
reports/ledger_heads.jsonl). Read-only on the ledgers (they are append-only, hash chained); verifies chains first.
Usage: scorecard.py [--date YYYY-MM-DD] [--stdout] [--weekly]   (Sundays PT also write reports/weekly_review_DATE.md)"""
import sys, csv, argparse
from common import *
import outcomes, caller_timing

COMPONENTS = ["prepump_watch", "botwallets", "caller_timing", "dumprisk", "takeprofit", "late_party", "callercluster", "exit_v1", "variant_t10rf", "variant_t10exit", "dumpwarn_exit"]

def pct(x, d=0): return "n/a" if x is None else f"{x * 100:.{d}f}%"
def rate(k, n):
    if not n: return "n/a (n=0)"
    lo, hi = wilson(k, n); return f"{k}/{n} = {k / n * 100:.0f}% (95% CI {lo * 100:.0f}-{hi * 100:.0f}%)"
def fnm(x, d=2): return "n/a" if x is None else f"{x:,.{d}f}"
def ca(m): return m
def table(rows, header):
    if not rows: return "_none yet_\n"
    s = "| " + " | ".join(header) + " |\n|" + "|".join("---" for _ in header) + "|\n"
    for r in rows: s += "| " + " | ".join(str(c) for c in r) + " |\n"
    return s

def universe_outcomes(h, cfg):
    """Baseline: every evaluated eligible NON-flagged coin, scored from stored price series with the same rules (computed at report time)."""
    out = []; t = now()
    for e in db().execute("SELECT pool, mint, ts, features FROM evals WHERE flagged=0 AND rule NOT IN ('hard_block','no_candles','stale_candles') AND ts + ? < ?", (h * 3600 + 900, t)).fetchall():
        f = json.loads(e["features"]); price = f.get("price60")
        if not price: continue
        res = outcomes.score_window(outcomes.series(e["mint"], e["ts"], e["ts"] + h * 3600 + 1800), e["ts"], price, h, cfg["outcome"])
        if res.get("n_points"): out.append(res)
    return out

def outcome_rows(led, typ_of, h):
    rows = []
    for r in led.rows("outcome"):
        d = r["data"]
        if d.get("of") == typ_of and d.get("horizon_h") == h: rows.append(d)
    return rows

def hit_stats(rs, require_cov=True):
    ok = [r for r in rs if r.get("n_points") and (r.get("coverage_ok") or not require_cov)]
    return {"n": len(ok), "hits": sum(r["hit_2x"] for r in ok), "med_ret": median([r["ret_end"] for r in ok]), "med_mdd": median([r["max_drawdown_from_peak"] for r in ok]),
            "med_peak_x": median([r["peak_x"] for r in ok]), "n_all": len([r for r in rs if r.get("n_points")])}

def md_prepump(cfg, out):
    led = Ledger("prepump_watch"); flags = led.rows("flag"); ctrls = led.rows("control"); n_eval = db().execute("SELECT COUNT(*), SUM(flagged) FROM evals").fetchone()
    s = "## 2. `prepump_watch` hidden paper flag vs random controls\n"
    s += f"Frozen rule `{cfg['config_version']}`: eligible at +60 min, first-hour return >= +50% and/or up-candle share >= 0.75, organic (non-bot) volume share >= 0.5 and >= $2,000, no hard block.\n\n"
    s += f"- Coins evaluated at +60 min: **{n_eval[0]}**; flagged: **{n_eval[1] or 0}** ({len(flags)} flag rows in ledger); matched controls drawn: **{len(ctrls)}**\n"
    res = {}
    for h in cfg["outcome"]["horizons_h"]:
        f = hit_stats(outcome_rows(led, "flag", h)); c = hit_stats(outcome_rows(led, "control", h)); u = hit_stats(universe_outcomes(h, cfg))
        res[h] = (f, c, u)
    s += "\n**Hit = peak (poll-sample) price >= 2x the +60 min price within the horizon.** Rows with poor price coverage are excluded from rates (counted separately).\n\n"
    rows = []
    for h, (f, c, u) in res.items():
        rows.append([f"{h}h", rate(f["hits"], f["n"]), rate(c["hits"], c["n"]), rate(u["hits"], u["n"]), pct(f["med_ret"]), pct(c["med_ret"]), pct(f["med_mdd"]), pct(c["med_mdd"])])
    s += table(rows, ["Horizon", "Flagged 2x rate", "Matched controls 2x", "All non-flagged eligible 2x", "Flag median return", "Control median return", "Flag median max drawdown", "Control median max drawdown"])
    # sub-rules
    sub = {}
    for r in outcome_rows(led, "flag", 24):
        rule = next((fl["data"]["rule"] for fl in flags if fl["id"] == r["ref"]), "?"); sub.setdefault(rule, []).append(r)
    if sub: s += "\nBy sub-rule (24h): " + "; ".join(f"{k}: {rate(hit_stats(v)['hits'], hit_stats(v)['n'])}" for k, v in sorted(sub.items())) + "\n"
    n24 = res[24][0]["n"]; p0 = 0.27; pc_ = (res[24][1]["hits"] / res[24][1]["n"]) if res[24][1]["n"] else 0.17
    need = n_per_arm(p0, max(pc_, 0.11))
    verdict = ("INSUFFICIENT DATA (n<30) - no conclusion" if n24 < 30 else "PRELIMINARY (30<=n<100) - directional only" if n24 < 100 else "DECISIVE ENOUGH TO READ (n>=100) - check CIs do not overlap")
    s += f"\n**Sample size:** {n24} flags with a scored 24h window. Verdict: **{verdict}**. To detect 27% vs ~{pc_ * 100:.0f}% (80% power) needs ~{need} per arm; the Nov 9 in-sample lead (27% vs 17%) was never validated out of sample.\n"
    # wins / misses
    wins = []; miss = []
    for r in outcome_rows(led, "flag", 24):
        fl = next((x for x in flags if x["id"] == r["ref"]), None)
        if not fl or not r.get("n_points"): continue
        row = [fl["data"]["t0"], f"`{fl['data']['mint']}`", fl["data"]["features"].get("name"), fl["data"]["rule"], f"{r['peak_x']:.2f}x", pct(r["ret_end"]), pct(r["max_drawdown_from_peak"]), "yes" if r["coverage_ok"] else "no"]
        (wins if r["hit_2x"] else miss).append(row)
    hdr = ["Flagged at", "Contract (CA)", "Name", "Rule", "Peak x", "24h return", "Max DD", "Coverage ok"]
    s += "\n### Wins (24h window, >=2x hit)\n" + table(wins[-15:], hdr) + "\n### Misses\n" + table(miss[-15:], hdr)
    pending = [fl for fl in flags if not led.has("outcome", f"{fl['id']}|24h")]
    s += f"\nFlags awaiting 24h outcome: {len(pending)}\n"
    out["prepump"] = {"flags": len(flags), "controls": len(ctrls), "res": {h: [v for v in r] for h, r in res.items()}}
    return s

def md_bots():
    from botwallets import seed_wallets, dynamic_wallets
    led = Ledger("botwallets"); rows = led.rows("bot_wallet_added"); auto = [r for r in rows if r["data"]["source"] == "auto_detect"]
    oc = db().execute("SELECT organic_share, bot_buyers, uniq_buyers, stage FROM trades_sum WHERE organic_share IS NOT NULL").fetchall()
    s = "## 3. Sniper-bot discount (organic volume)\n"
    s += f"- Bot-like wallets excluded: **{len(seed_wallets())}** research seed + **{len(dynamic_wallets())}** auto-detected (rule: bought within 15s of launch in >=3 distinct launches, or within 60s in >=8). Pattern labels only, not claims about intent or identity.\n"
    if oc:
        sh = [r["organic_share"] for r in oc]
        s += f"- Trade samples: {len(oc)}; median organic share {pct(median(sh))}; samples where bot-like wallets were >=30% of sampled volume: {sum(1 for x in sh if x <= 0.7)} ({pct(sum(1 for x in sh if x <= 0.7) / len(sh))}).\n"
    else: s += "- No trade samples yet.\n"
    s += "\nNewly detected wallets (evidence in ledger `botwallets.jsonl`):\n" + table([[r["ts"], f"`{r['id']}`", r["data"]["rule"], r["data"]["confidence"]] for r in auto[-15:]], ["Added", "Wallet", "Rule met", "Confidence"])
    return s

def md_callers():
    p = P.data / "caller_scores.json"
    if not p.exists(): caller_timing.run()
    d = json.loads(p.read_text()); cfg = load_config()["caller"]
    s = "## 4. Caller timing score (Caller Receipts history)\n"
    s += f"Posts scored: **{d['posts_scored']}**; overall median change since post **{fnm(d['overall_median_pct_since_post'], 1)}%**; classified early {pct(d['overall_early_share'])} / late {pct(d['overall_late_share'])}. "
    s += "Early = price >=+25% higher later; late = price <=-50% later or posted within 15% of the pool high then lower. Measures timing only.\n\n"
    ear = [c for c in d["callers"] if c["n"] >= cfg["min_posts_listed"] and c["early_share"] >= 0.5]
    late = caller_timing.late_callers()
    s += "**Early-caller list (positive signal)**\n" + table([[c["handle"], c["n"], f"{c['median_pct_since_post']}%", pct(c["early_share"]), ", ".join(c["cohorts"])] for c in ear], ["Handle", "Posts", "Median since post", "Early share", "Cohort"])
    s += "\n**Late-caller list (warning)**\n" + table([[c["handle"], c["n"], f"{c['median_pct_since_post']}%", pct(c["late_share"]), ", ".join(c["cohorts"])] for c in late], ["Handle", "Posts", "Median since post", "Late share", "Cohort"])
    fw = Ledger("caller_timing").rows("post_outcome")
    s += f"\nForward-measured posts (ingested within 60 min of posting, 24h outcome): **{len(fw)}**; posts ingested so far: {len(Ledger('caller_timing').rows('post'))}.\n"
    return s

def trig_stats(led, key, horizons=(1, 6, 24), flagfn=None):
    res = {}
    for h in horizons:
        rs = [r["data"] for r in led.rows("outcome") if r["data"].get("horizon_h") == h and r["data"].get("n_points")]
        res[h] = rs
    return res

def dump_baseline(h, cfg, cap=1500):
    """Unconditional rate: share of sampled (coin, time) points in the watched universe whose next-h min return <= -50%."""
    rows = db().execute("SELECT mint, ts, price FROM prices WHERE price IS NOT NULL AND ts < ? ORDER BY ts", (now() - h * 3600 - 900,)).fetchall()
    if not rows: return 0, 0
    step = max(1, len(rows) // cap); k = n = 0
    for r in rows[::step]:
        pts = outcomes.series(r["mint"], r["ts"], r["ts"] + h * 3600)
        res = outcomes.score_window(pts, r["ts"], r["price"], h, cfg["outcome"], expected_gap_min=10)
        if res.get("n_points"): n += 1; k += 1 if res["min_ret_within"] <= -cfg["dump"]["dump_pct"] / 100 else 0
    return k, n

def md_dump(cfg):
    led = Ledger("dumprisk"); trig = led.rows("trigger"); s = "## 5. Dump-risk watcher (paper)\n"
    s += f"Triggers logged: **{len(trig)}** across {len({t['data']['mint'] for t in trig})} coins. 'Dump' = price fell >=50% below the price at trigger time within the horizon.\n\n"
    types = sorted({t["data"]["trigger"] for t in trig}); rows = []
    for ty in types:
        ids = {t["id"] for t in trig if t["data"]["trigger"] == ty}
        row = [ty, len(ids)]
        for h in (1, 6, 24):
            rs = [r["data"] for r in led.rows("outcome") if r["data"].get("horizon_h") == h and r["data"]["ref"] in ids and r["data"].get("n_points")]
            row.append(rate(sum(r["dump_ge50_within"] for r in rs), len(rs)))
        rows.append(row)
    s += table(rows, ["Trigger", "Events", "Dump>=50% within 1h", "within 6h", "within 24h"])
    b = []
    for h in (1, 6, 24):
        k, n = dump_baseline(h, cfg); b.append(rate(k, n))
    s += f"\n**Unconditional baseline** (random sampled watched-coin moments, same rule): within 1h {b[0]}; 6h {b[1]}; 24h {b[2]}. A trigger only 'works' if its dump rate is clearly above this.\n"
    wins = []
    for t in trig[-60:]:
        o = [r["data"] for r in led.rows("outcome") if r["data"]["ref"] == t["id"] and r["data"]["horizon_h"] == 6 and r["data"].get("n_points")]
        if o: wins.append([t["data"]["t0"], f"`{t['data']['mint']}`", t["data"]["trigger"], pct(o[0]["min_ret_within"]), pct(o[0]["ret_end"]), "dump" if o[0]["dump_ge50_within"] else "no dump"])
    s += "\nRecent trigger outcomes (6h):\n" + table(wins[-12:], ["Trigger time", "Contract (CA)", "Type", "Worst return within 6h", "Return at 6h", "Result"])
    return s

def md_tp(cfg):
    led = Ledger("takeprofit"); ev = led.rows("nudge"); s = "## 6. Take-profit nudges at 2x / 3x / 5x (paper)\n"
    s += f"Nudge events logged: **{len(ev)}** ({', '.join(f'{k}x: ' + str(sum(1 for e in ev if e['data']['multiple'] == k)) for k in (2, 3, 5))}).\n\n"
    rows = []
    for k in (2, 3, 5):
        ids = {e["id"] for e in ev if e["data"]["multiple"] == k}; row = [f"{k}x", len(ids)]
        for h in (1, 6, 24):
            rs = [r["data"] for r in led.rows("outcome") if r["data"]["horizon_h"] == h and r["data"]["ref"] in ids and r["data"].get("n_points")]
            row.append(f"{rate(sum(r['lower_at_end_than_nudge'] for r in rs), len(rs))}; med {pct(median([r['ret_end'] for r in rs]))}")
        rows.append(row)
    s += "Share ending **lower** than the nudge price (i.e. taking initials at the nudge beat holding), plus median return after nudge:\n\n" + table(rows, ["Level", "Events", "+1h", "+6h", "+24h"])
    rt = [r["data"] for r in led.rows("outcome") if r["data"]["horizon_h"] == 24 and r["data"].get("n_points")]
    s += f"\nReturned to the first-seen price within 24h after the nudge: {rate(sum(r['back_to_first_seen_within'] for r in rt), len(rt))}\n"
    return s

def md_late(cfg):
    led = Ledger("late_party"); fl = led.rows("flag"); s = "## 7. 'Late to the party' flags\n"
    seen = db().execute("SELECT COUNT(*) FROM ingest_seen WHERE k LIKE 'nolate|%'").fetchone()[0]
    s += f"Flags: **{len(fl)}** ({', '.join(sorted({f['data']['trigger'].split('|')[0] for f in fl})) or 'none yet'}); scan/caller coins checked and NOT late: {seen}.\n\n"
    rows = []
    for h in (1, 6, 24):
        rs = [r["data"] for r in led.rows("outcome") if r["data"]["horizon_h"] == h and r["data"].get("n_points")]
        rows.append([f"+{h}h", len(rs), pct(median([r["ret_end"] for r in rs])), rate(sum(r["fell_50pct"] for r in rs), len(rs)), rate(sum(r["hit_2x"] for r in rs), len(rs))])
    s += table(rows, ["Horizon", "Scored", "Median return after flag", "Fell >=50% within window", "Another 2x within window"])
    s += "\nRecent flags:\n" + table([[f["data"]["t0"], f"`{f['data']['mint']}`", f["data"]["trigger"]] for f in fl[-10:]], ["Time", "Contract (CA)", "Trigger"])
    return s

def md_health(cfg):
    import sources
    h = json.loads((P.data / "health.json").read_text()) if (P.data / "health.json").exists() else {}
    d = db(); st = {r[0]: (r[1], r[2] or 0) for r in d.execute("SELECT stage, COUNT(*), SUM(missed) FROM snapshots GROUP BY stage")}
    s = "## 1. Data health\n"
    s += f"- Collector heartbeat: {iso(float(meta_get('heartbeat'))) if meta_get('heartbeat') else 'never'}; pools discovered: **{h.get('pools_total', 0)}**; by status: {h.get('by_status')}\n"
    s += "- Snapshots (captured / missed): " + ", ".join(f"{k}: {v[0] - v[1]}/{v[1]}" for k, v in sorted(st.items())) + "\n"
    s += f"- Watch list active: {h.get('watch_active')}; price samples: {h.get('prices_rows')}; early-buyer rows: {h.get('early_buys')}; DB {h.get('db_mb')} MB; step errors: {h.get('errors_total')}\n"
    c = sources.helius_credits()
    s += f"- Helius credits used this month: **{c['month']:,} / 1,000,000** (today {c['day']:,}); key present: {c['key_present']}\n"
    b = sources.birdeye_usage(); s += f"- Birdeye compute units this month: **{b['month_cu']:,} / ~30,000** (cap {load_config()['birdeye']['monthly_cu_cap']:,}; flagged/manual coins only)\n"

    try:
        import moralis_feeds
        m = moralis_feeds.status()
        s += (
            "- Moralis Data Feeds Starter (paid, stub disabled; not the Web3 Data API): state **"
            + str(m["state"]) + "**; calls today " + format(m["calls_today"], ",")
            + "; fields filled that free sources lacked " + format(m["fields_filled_today"], ",")
            + ". These counts inform the 7 Dec keep-or-cancel reminder. See reports/moralis_data_feeds_design.md.\n"
        )
    except Exception as e:
        s += "- Moralis Data Feeds: unavailable (" + str(e) + ")\n"
    try:
        import variant_t10exit as TX
        s += TX.launch_health_md()
    except Exception as e:
        s += f"- Launch-capture health: unavailable ({e})\n"
    return s

def exports():
    for comp in COMPONENTS:
        led = Ledger(comp); rows = led.rows()
        if not rows: continue
        with open(P.exports / f"{comp}.csv", "w", newline="") as f:
            w = csv.writer(f); w.writerow(["seq", "ts", "type", "id", "config_version", "data_json", "hash"])
            for r in rows: w.writerow([r["seq"], r["ts"], r["type"], r["id"], r["config_version"], json.dumps(r["data"], sort_keys=True), r["hash"]])

STANDING_NOTE = ("\n> **Standing rule:** everything above is PRIVATE and PAPER-ONLY. Nothing goes to the group (or anywhere public) without Mike's approval and a pinned how-to post first. "
                 "Frozen thresholds are never tuned on these results; a change means a new pre-registered version evaluated side by side. Only FORWARD rows count as evidence; sample sizes are shown in every table and `*` / `insufficient data` means too few to conclude anything.\n\n")

def weekly_review(date=None, heads=None):
    """Sunday honest review: one page that restates every v1.2 piece with sample sizes and vs-random comparisons. Written to reports/weekly_review_YYYY-MM-DD.md."""
    date = date or datetime.datetime.now(TZ).strftime("%Y-%m-%d")
    import exitsim as X, rugwarn as RW, rugfilter as RF
    ent, results, metrics = X.entries_and_results(); xc = X.xcfg(); W, O = RW.rows_by_type(); cl = RF.classes()
    done24 = {p for p, m in metrics.items() if m.get("path_complete")}
    n_src = lambda src: sum(1 for p, e in ent.items() if e["source"] == src)
    fwd24 = sum(1 for p, e in ent.items() if e["source"] == "forward" and p in done24); sys24 = sum(1 for p, e in ent.items() if e["source"] == "backfill_system" and p in done24)
    out = f"# Weekly honest review - {date} ({datetime.datetime.now(TZ):%A})\nGenerated {iso()} ({TZ_LABEL}). PRIVATE, PAPER-ONLY. Not advice.\n\n"
    out += STANDING_NOTE.replace("everything above is", "everything in this review is")
    pw = [r for r in __import__('prepump_watch').LED().rows("flag")]; 
    rows = [["Flags logged (prepump-v1, frozen)", len(pw), "see section 1 of the daily scorecard for flagged-vs-matched-controls with 24h outcomes"],
            ["Exit-sim coins entered: forward / backfill_system / backfill_study", f"{n_src('forward')} / {n_src('backfill_system')} / {n_src('backfill_study')}", f"with complete 24h path: forward {fwd24}, backfill_system {sys24}"],
            ["Rug warnings logged (backfill + forward)", len(W), f"complete 6h outcomes: {sum(1 for o in O.values() if o.get('status')=='complete' and o['horizon_h']==6 and not o['already_drained_at_warning'])} (pre-drain warnings only)"],
            ["Rug filter classified coins", len(cl), f"passing rf1_lenient: {sum(1 for c in cl.values() if c['variants'].get('rf1_lenient'))}; forward passing rf1_strict: {sum(1 for c in cl.values() if c['source']=='forward' and c['variants'].get('rf1_strict'))}"],
            ["Caller-cluster observations (8+ known repeat callers in 15 min of launch)", len(__import__('callercluster').observations()), "neutral observation only; not a scam verdict; 20+ hits with 24h outcomes needed to read"],
            ["Default paper exit exit-v1 (tp30_s30) + shadow exit-v1b", len(__import__('exit_v1').entries()), "profit metrics (EV after 3% each-way costs, win rate, avg win/loss, cumulative P&L) lead this review; flag+exit vs random+exit"],
            ["t10exit-v1 pack (top-10 <=18.6% filter, 30-min default exit, partial 2x)", len(__import__('variant_t10exit').classes()), "30-minute exit still running; old exit-v1 and half2x_t30m retired for new trades (history kept)"],
            ["dumpwarn-exit-v1 (exit at first topholder_dump_rpc warning, 6h fallback)", sum(1 for _ in __import__('dumpwarn_exit').LED().rows("outcome")), "forward only is official evidence; reported next to t30m and random"],
            ["Minimum for any statement", f"{xc['min_closed_for_result']} closed trades / 30 warnings / 20 caller-cluster 24h outcomes", "below that every number is directional only"]]
    out += "## Sample sizes at a glance\n" + table(rows, ["Item", "n", "Note"]) + "\n"
    out += "## What the week says (read the tables, not the headline)\n- 0. Paper profit is the #1 goal: section 0 leads with expected value after a 3% each-way Solana cost assumption, win rate, average win and average loss, and the cumulative paper P&L curve for flags+exit vs random+exit. Say plainly whether anything is profitable yet.\n- 1. Early rug/dump warnings: section 11 (precision, false-alarm rate, lift vs the unconditional base rate, event recall and lead time).\n- 2. Rug filter on the first-hour signal: section 12 (signal vs random, filtered and unfiltered, per exit rule).\n- 3. Shorter exits (30 min, 1 h, sell-all-at-2x) and the time-to-peak distribution: section 10.\n- 4. Caller-cluster observation (8+ known repeat callers in 15 min of launch): section 13 (pumped / drained / rugged / median return vs random-control coins). Neutral only; not a scam verdict. Nothing is posted until Mike approves the data.\n- 5. Default paper exit exit-v1 (tp30_s30) and shadow exit-v1b, with outcome tags and the pre-registered fresh-only split (forward rows only): section 18.\n- 6. Worth a Second Look stays draft-only (section 19) until it beats matched random after 3% each-way costs on a pre-registered 90-pick forward sample (raised from 50 by Mike-approved addendum A2, 2026-11-10 10:15 PM PT), with bootstrap CIs, and Mike approves going live. Possible Mooners stays draft-only on the same 90-pick, beat-random-after-costs, Mike-approval gate (EVALUATION_PROTOCOL.md amendment A2). Repeat-caller-blocked coins are tracked separately. The all-launch random sample is sized as 2% of that day's captured launches (floor 400, cap 800).\n- 7. New paper pack t10exit-v1 (section 0c, Mike approved Nov 15 2026, 10:25 PM Pacific): flags with top-10 holder concentration <= 18.6% vs unfiltered flags on the same entries; new default 30-minute exit, with the old exit-v1 tp30_s30 kept as a comparison; partial take-profit (50% at 2x, remainder at 30 minutes or the -30% stop) on both groups; fixed $100 size until a filtered group shows positive EV across at least 100 forward trades. Say whether any of these is profitable yet, and suggest the next paper-only test if the data supports one. Also read the launch-capture warning in section 1 if unique mints fall below about 15,000/day.\n- 8. Dump-warning exit dumpwarn-exit-v1 (section 0d, Mike approved Nov 29 2026, 11:23 PM Pacific): exit at the first top-holder dump warning from live wallet checks, 6-hour fallback, forward trades only, reported next to t30m and random. The old +30/-30 and half-at-2x exits are retired for new paper trades; history is kept.\n- 9. Nothing here is a recommendation to buy or sell; the only decision rule is: forward n large enough, expected value after costs is positive, signal beats random after costs on forward rows, misses shown next to wins.\n\n"
    out += X.md_section(date) + "\n" + RW.md_section(date) + "\n" + RF.md_section(date) + "\n"
    try:
        import callercluster as CC
        out += CC.md_section(date) + "\n"
    except Exception as e:
        out += f"## 13. Caller-cluster observation\n(unavailable: {e})\n"
    try:
        import exit_v1 as EV
        profit_md, _ = EV.profit_block(date=date); out += profit_md + "\n" + EV.md_section(date) + "\n"
    except Exception as e:
        out += f"## 0/18. Paper exit-v1 profit\n(unavailable: {e})\n"
    try:
        import variant_t10rf as VT
        VT.tick(force=True); out += VT.md_section(date) + "\n"
    except Exception as e:
        out += f"## 0b. Side-by-side variant t10rf-v1\n(unavailable: {e})\n"
    try:
        import variant_t10exit as TX
        TX.tick(force=True); out += TX.md_section(date) + "\n"
    except Exception as e:
        out += f"## 0c. Side-by-side pack t10exit-v1\n(unavailable: {e})\n"
    try:
        import dumpwarn_exit as DW
        DW.tick(force=True); out += DW.md_section(date) + "\n"
    except Exception as e:
        out += f"## 0d. Dump-warning exit dumpwarn-exit-v1\n(unavailable: {e})\n"
    try:                                  # v13 sections 14-17 (stream watch, Possible-Mooner arms, early callers, group-alert dry run)
        import stream_watch, mooner_variants, caller_early, alerts
        for _m in (stream_watch, mooner_variants, caller_early, alerts): out += _m.md_section() + "\n"
    except Exception as e: out += f"## 14-17. v13 sections\n(unavailable: {e})\n"
    try:
        import sys
        from pathlib import Path as _P
        tg = str(_P(__file__).resolve().parent.parent)
        if tg not in sys.path:
            sys.path.insert(0, tg)
        import second_look_eval as SL
        sl_md, _ = SL.md_section(date); out += sl_md + "\n"
    except Exception as e:
        out += f"## 19. Worth a Second Look (draft-only) vs random\n(unavailable: {e})\n"
    out += STANDING_NOTE
    p = P.reports / f"weekly_review_{date}.md"; p.write_text(out); return out, p

def build(date=None):
    cfg = load_config(); date = date or datetime.datetime.now(TZ).strftime("%Y-%m-%d"); out = {}
    heads = {}; bad = []
    for comp in COMPONENTS:
        ok, n, head, err = Ledger(comp).verify(); heads[comp] = {"rows": n, "head": head, "ok": ok}
        if not ok: bad.append((comp, err))
    s = f"# Pre-pump system scorecard - {date}\nGenerated {iso()} ({TZ_LABEL}). **PRIVATE, PAPER-ONLY.** Nothing here was posted and nothing was traded. Not advice; no person or wallet is called a scammer. **Research/defense mode: no memecoin buy rule is net positive after costs.** t10exit/t10rf stay running for evidence; no new buy-rule variants.\n\n"
    if bad: s += "> **LEDGER INTEGRITY FAILURE:** " + "; ".join(f"{c}: {e}" for c, e in bad) + "\n\n"
    try:
        import exit_v1 as EV
        profit_md, profit_sum = EV.profit_block(date=date); s += profit_md + "\n"; out["profit"] = profit_sum
    except Exception as e:
        s += f"## 0. Paper profit (the #1 goal)\n(unavailable: {e})\n\n"
    try:                                  # 0b. t10rf-v1 side-by-side variant (Mike approved Nov 11 2026 ~10:25 PM PT): same exit_v1 outcomes, flags vs variant vs random
        import variant_t10rf as VT
        VT.tick(force=True); s += VT.md_section(date) + "\n"; VT.export_csv(); heads["variant_t10rf"] = dict(zip(("ok", "rows", "head"), (lambda v: (v[0], v[1], v[2]))(Ledger("variant_t10rf").verify())))
    except Exception as e:
        s += f"## 0b. Side-by-side variant t10rf-v1\n(unavailable: {e})\n\n"
    try:                                  # 0c. t10exit-v1 pack (Mike approved Nov 15 2026, 10:25 PM Pacific)
        import variant_t10exit as TX
        TX.tick(force=True); s += TX.md_section(date) + "\n"; TX.export_csv(); heads["variant_t10exit"] = dict(zip(("ok", "rows", "head"), (lambda v: (v[0], v[1], v[2]))(Ledger("variant_t10exit").verify())))
    except Exception as e:
        s += f"## 0c. Side-by-side pack t10exit-v1\n(unavailable: {e})\n\n"
    try:
        import dumpwarn_exit as DW
        DW.tick(force=True); s += DW.md_section(date) + "\n"; DW.export_csv()
        heads["dumpwarn_exit"] = dict(zip(("ok", "rows", "head"), (lambda v: (v[0], v[1], v[2]))(Ledger("dumpwarn_exit").verify())))
    except Exception as e:
        s += f"## 0d. Dump-warning exit dumpwarn-exit-v1\n(unavailable: {e})\n\n"
    s += md_health(cfg) + "\n" + md_prepump(cfg, out) + "\n" + md_bots() + "\n" + md_callers() + "\n" + md_dump(cfg) + "\n" + md_tp(cfg) + "\n" + md_late(cfg) + "\n"
    try:
        import exitsim; s += exitsim.md_section(date) + "\n"; exitsim.export_csv(); heads.update({c: dict(zip(("ok", "rows", "head"), (lambda v: (v[0], v[1], v[2]))(Ledger(c).verify()))) for c in ("exitsim_raw", "exitsim_results")})
    except Exception as e: s += f"## 10. Exit-rule paper simulation\n(unavailable: {e})\n"
    for nm, mod, num in (("rugwarn", "rugwarn", 11), ("rugfilter", "rugfilter", 12), ("callercluster", "callercluster", 13), ("exit_v1", "exit_v1", 18)):
        try:
            m = __import__(mod); s += m.md_section(date) + "\n"; m.export_csv(); heads[nm] = dict(zip(("ok", "rows", "head"), (lambda v: (v[0], v[1], v[2]))(Ledger(nm).verify())))
        except Exception as e: s += f"## {num}. {nm}\n(unavailable: {e})\n"
    try:                                  # v13 sections 14-17 (stream watch, Possible-Mooner arms, early callers, group-alert dry run)
        import stream_watch, mooner_variants, caller_early, alerts
        for _m in (stream_watch, mooner_variants, caller_early, alerts): s += _m.md_section() + "\n"
    except Exception as e: s += f"## 14-17. v13 sections\n(unavailable: {e})\n"
    try:
        import sys
        from pathlib import Path as _P
        tg = str(_P(__file__).resolve().parent.parent)
        if tg not in sys.path:
            sys.path.insert(0, tg)
        import second_look_eval as SL
        sl_md, _ = SL.md_section(date); s += sl_md + "\n"
    except Exception as e:
        s += f"## 19. Worth a Second Look (draft-only) vs random\n(unavailable: {e})\n"
    s += STANDING_NOTE
    try:                                  # 2026-11-19 (Mike): paper/reporting honesty fixes; no frozen/ledger edits
        import scorecard_cleanup as SCC
        s += SCC.md_sections(date) + "\n"
    except Exception as e:
        s += f"## 20. Scorecard honesty fixes (paper/reporting only)\n(unavailable: {e})\n"
    s += "## 8. Ledger integrity (append-only, hash-chained)\n" + table([[c, v["rows"], "OK" if v["ok"] else "BROKEN", f"`{v['head'][:16]}...`"] for c, v in heads.items()], ["Ledger", "Rows", "Chain", "Head hash"])
    s += "\n## 9. Honest limits\n- Universe = new GeckoTerminal pools that survived the frozen alive/eligible filters; hit = 2x on ~5-15 min polled prices (wicks missed; no fees/slippage/liquidity depth).\n- Thin pump.fun liquidity makes 'price' and 'liquidity' noisy; bonding-curve liquidity falls when price falls.\n- Controls are matched on launch window + liquidity bucket only; the baseline row uses all non-flagged eligible coins.\n- Holder, top-holder and CEX data come from RugCheck snapshots and Helius/Solana RPC with strict call budgets; CEX detection only sees transfers to listed exchange hot/main wallets, not per-user deposit addresses.\n- **Holder lookahead:** RugCheck S15 enrich lands ~26 min after the S15 snapshot (median pool age ~+43 min); S60 enrich lands ~31 min after the S60 snapshot (median age ~+93 min). Those holder / top-10 / lp_locked fields were not known at the stage time. See section 20a.\n- **From-birth vs from-caller-call** are reported separately in section 20b, both after 3% each-way costs. Official profit figures already apply 3% each way (section 0); that flat haircut understates impact on thin/draining pools (section 20d). Drain-v1 is a paper observation only (section 20c), not a frozen buy rule.\n- Thresholds were frozen before data (config_version above). Any change starts a new evaluation; past rows are never edited.\n"
    REP = P.reports; REP.mkdir(exist_ok=True)
    (REP / f"scorecard_{date}.md").write_text(s); (REP / f"scorecard_{date}.json").write_text(json.dumps({"date": date, "generated": iso(), "ledger_heads": heads, "summary": out}, indent=1, default=str))
    with open(REP / "ledger_heads.jsonl", "a") as f: f.write(json.dumps({"at": iso(), "heads": heads}) + "\n")
    exports()
    if datetime.datetime.now(TZ).weekday() == 6 or WEEKLY[0]:       # Sunday (PT): also write the weekly honest review
        try: weekly_review(date, heads)
        except Exception as e: (REP / f"weekly_review_{date}.md").write_text(f"weekly review failed: {e}\n")
    return s, REP / f"scorecard_{date}.md"

WEEKLY = [False]
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--date"); ap.add_argument("--stdout", action="store_true"); ap.add_argument("--weekly", action="store_true", help="also write reports/weekly_review_DATE.md (done automatically on Sundays PT)"); a = ap.parse_args(); WEEKLY[0] = a.weekly
    s, p = build(a.date); print(s if a.stdout else f"wrote {p}")
