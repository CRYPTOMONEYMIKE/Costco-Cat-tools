#!/usr/bin/env python3
"""v13 (Nov 10 2026) glue: one safe tick hook for the collector, status, report, draft generator. PRIVATE, PAPER-ONLY. Nothing posts anywhere.
Commands: tick | status | report | drafts | register   (register = record the sha256 of v13_config.json in frozen_hashes_v13.json, once)"""
import sys, hashlib, traceback
from common import *
from v13util import *

def _safe(name, fn, *a):
    try: return fn(*a)
    except Exception as e:
        get_logger("v13").error("v13 step %s failed: %s\n%s", name, e, traceback.format_exc()); meta_set(f"err_v13_{name}", f"{iso()} {type(e).__name__}"); meta_add("errors_total", 1); return None

def tick(score=True):
    """Called from collector.tick (~5 min, score=True) - every step isolated so it can never break the live collector."""
    import mooner_variants, alerts, caller_early, stream_watch
    out = {}
    out["mooner"] = _safe("mooner", mooner_variants.tick, score)
    out["alerts"] = _safe("alerts", alerts.tick, score)
    if score:
        stamp = datetime.datetime.now(TZ).strftime("%Y-%m-%d")
        if not Ledger("caller_early").has("snapshot", stamp): out["caller_early"] = bool(_safe("caller_early", caller_early.snapshot))
        out["stream_timing"] = _safe("stream_timing", stream_watch.score_timing)
    meta_set("v13_last_run", now()); return out

def register():
    p = CODE / "frozen_hashes_v13.json"
    if p.exists(): print("already registered:", p.read_text()); return
    p.write_text(json.dumps({"registered_at": iso(), "note": "sha256 of v13_config.json at pre-registration. A change = a new version (v13-2) evaluated side by side; `python3 v13.py status` fails if it changes.",
                             "files": {"v13_config.json": cfg_hash()}}, indent=1)); print("registered", cfg_hash()[:16])

def private_alert_check():
    """Suggestion 9: the liquidity-drop warning (and every dump-risk/rugwarn/cluster/prepump flag) is private. Returns list of problems."""
    import alerts, re
    bad = [k for k in v13cfg()["alerts"]["never_group_alert"] if k in alerts.GROUP_ALERT_KINDS]
    for fn in ("dumpwatch.py", "rugwarn.py", "prepump_watch.py", "callercluster.py", "alerts.py", "stream_watch.py", "mooner_variants.py", "coinfacts.py"):
        src = (CODE / fn).read_text() if (CODE / fn).exists() else ""
        if re.search(r"(?m)^\s*(import|from)\s+(telegram|tg)\b|api\.telegram\.org|sendMessage|X_BEARER|api\.twitter", src): bad.append(f"{fn} contains a posting path")
    return bad

def status():
    import stream_watch, alerts, backup_sources
    bad = False; fz = json.loads((CODE / "frozen_hashes_v13.json").read_text()) if (CODE / "frozen_hashes_v13.json").exists() else None
    if fz is None: print("v13 config: NOT REGISTERED (run `python3 v13.py register`)"); bad = True
    else:
        ok = fz["files"]["v13_config.json"] == cfg_hash(); bad |= not ok; print("v13 config:", "OK (unchanged since " + fz["registered_at"] + ")" if ok else "CHANGED since pre-registration")
    for comp in ("stream_watch", "mooner_variants", "caller_early", "alerts"):
        ok, n, head, err = Ledger(comp).verify(); bad |= not ok; print(f"ledger {comp}: {n} rows, chain {'OK' if ok else 'BROKEN ' + str(err)}")
    s = stream_watch.timing_summary(); pid = (P.data / "stream_watch.pid").read_text().strip() if (P.data / "stream_watch.pid").exists() else None
    alive = bool(pid) and os.path.exists(f"/proc/{pid}"); print(f"stream_watch: pid {pid} {'ALIVE' if alive else 'DOWN'} | mode {s['mode']} ({s['mode_why']}) | heartbeat {s['last_beat_age_s']}s | credits today {s['stream_credits_today']}/{s['daily_cap']} | events {s['events']} | targets {s['targets_watched']}")
    bad |= (not alive) or (s["last_beat_age_s"] is None or s["last_beat_age_s"] > 300)
    lr = meta_get("v13_last_run"); age = int(now() - float(lr)) if lr else None; print(f"v13 tick hook: last run {age}s ago"); bad |= age is None or age > 1200
    p = private_alert_check(); print("private-alert check (liquidity-drop warning stays private, nothing can post):", "OK" if not p else p); bad |= bool(p)
    print("alerts live:", v13cfg()["alerts"]["live"], "| helius credits:", sources_credits()); print("backups:", backup_sources.status())
    try:
        import moralis_feeds
        print("moralis data feeds:", moralis_feeds.status())
    except Exception as e:
        print("moralis data feeds: unavailable:", e)
    return 1 if bad else 0
def sources_credits():
    import sources; return sources.helius_credits()

def report():
    import stream_watch, mooner_variants, caller_early, alerts
    s = f"# v13 report - {datetime.datetime.now(TZ).strftime('%Y-%m-%d')}\nGenerated {iso()} ({TZ_LABEL}). PRIVATE, PAPER-ONLY, nothing posted.\n\n"
    for m in (stream_watch, mooner_variants, caller_early, alerts):
        try: s += m.md_section() + "\n"
        except Exception as e: s += f"## {m.__name__}\n(unavailable: {e})\n"
    p = P.reports / f"v13_{datetime.datetime.now(TZ).strftime('%Y-%m-%d')}.md"; p.write_text(s); return p

# ------------------------------------------------------------------ drafts for Mike (generated from live ledgers; regenerate before posting)
HEAD = ("# DRAFT - DO NOT POST\nStatus: private draft for Mike's approval. Generated {ts}. NOTHING here has been posted or sent. Numbers are computed from our ledgers at generation time: regenerate (`python3 v13.py drafts`) right before going live.\n"
        "Rules applied: factual only, never calls anyone paid or a scammer; includes NFA and 'not affiliated with Costco'; the only links are costcocat.com and t.me/costcopussycat; no new Telegram section without this pinned how-to first.\n\n")
def build_drafts(example_reply=None):
    import alerts, coinfacts
    example_reply = example_reply or (lambda: coinfacts.run('BQn2Wz514RzRoMSg32wAa8YZa4xDvNSzh127SmYYpump')['text'])
    out = P.root / "drafts" / "v13"; out.mkdir(parents=True, exist_ok=True); ts = iso(); ls = alerts.late_party_stats(); tp = alerts.takeprofit_stats(3); L6, L1 = ls["6h"], ls["1h"]
    late = [c for c in alerts.late_party_candidates() if c["facts"]["liq"] and c["facts"]["gain_pct"]]; late = late[-1] if late else {"kind": "late_party", "id": "x", "mint": "<MINT>", "symbol": "SYMBOL", "facts": {"gain_pct": 240, "age_min": 15, "liq": 8000}}
    nud = alerts.takeprofit_example_nudge()
    A = alerts.FOOTER
    docs = {}
    docs["06_LATE_TO_THE_PARTY_alert_and_pinned_howto.md"] = HEAD.format(ts=ts) + f"""# Suggestion 6 - Late to the Party live alert
**Status:** built + tested, dry-run only (alerts.live=false, no sender exists). Goes live only after Mike approves BOTH texts below.
**Where:** a NEW Telegram topic "⏰ Late to the Party" (create it only after approval, then post the pinned how-to FIRST and pin it). Binance Square/X: not used.
**Graphics:** NO IMAGE for the pinned how-to and NO IMAGE for the alerts (text only).
**Rules the engine enforces:** gain >= +100% since launch at first sight, pool liquidity >= $5,000 and reported, max 3 alerts/day, 30 min apart, alert within 60 min of the trigger, nothing 12-6 AM PT (held; dropped if stale at 6 AM).

## A. Pinned how-to (post + pin FIRST)
```
📌 How "Late to the Party" works
What it is: a heads-up when a new Solana coin was already up 100% or more from its launch the first time our scanner saw it (we look about 15 minutes after launch).
What each alert shows: the coin and its exact CA, how far it had already run, the pool liquidity at that moment, and how coins in the same situation did in our own tracking.
What it is NOT: not a buy or sell signal, not financial advice, and not a statement about anyone behind a coin.
How it has done so far: {L6['fell50']} of {L6['n']} such coins (with pool liquidity still reported afterwards) dropped 50% or more at some point within 6 hours; the median 6-hour move was {('n/a' if L6['median_ret_end_pct'] is None else format(L6['median_ret_end_pct'], '+.0f'))}%. {L6['n'] - L6['fell50']} did not drop that far. Misses are shown in the weekly scorecard too.
Limits: small sample, past results don't predict the next coin. Coins with no liquidity data afterwards are left out of those numbers, which could bias them. We only see coins our scanner caught. Max 3 alerts a day, none between 12 and 6 AM PT.
How to use it: as a timing check. Some members prefer to wait for a reset or skip a coin that has already run. Always verify the exact CA yourself.

{A}
```

## B. The alert (copy-paste template; the bracketed values come from the logged trigger, example below is a REAL logged trigger rendered by the engine)
```
{alerts.late_party_text(late)}
```
"""
    docs["08_TAKE_PROFIT_NUDGE_alert_and_pinned_howto.md"] = HEAD.format(ts=ts) + f"""# Suggestion 8 - Take-profit nudge alert (3x milestone)
**Status:** built + tested, dry-run only. NOT live. **Small-sample warning:** the original read was 5 of 6; with more data it is now {tp['1h']['lower']} of {tp['1h']['n']} lower after 1h and {tp['6h']['lower']} of {tp['6h']['n']} lower after 6h. Still small; the texts say so.
**Where:** a NEW Telegram topic "🎯 Milestones" (create only after approval; pinned how-to first). **Graphics:** NO IMAGE for both posts.
**Rules the engine enforces:** only the 3x milestone, confirmed by 2 consecutive price checks, pool liquidity >= $5,000, alert within 60 min, max 3/day, 30 min apart, nothing 12-6 AM PT. Wording is education ("some members consider..."), never "sell now".

## A. Pinned how-to (post + pin FIRST)
```
📌 How "Milestones" works
What it is: a note when a coin we flagged is 3x from the price we first logged for it (confirmed by two checks in a row).
What each note shows: the coin and exact CA, the first-logged price and the current price, hours since, pool liquidity, and how past 3x milestones went in our tracking.
What it is NOT: not a sell signal, not financial advice. Some members consider taking their initial amount back out at milestones like this; that is each person's call.
How it has done so far: after a 3x milestone the price was lower one hour later in {tp['1h']['lower']} of {tp['1h']['n']} cases and lower six hours later in {tp['6h']['lower']} of {tp['6h']['n']}. {tp['1h']['further_2x_vs_nudge']} of {tp['1h']['n']} later doubled again from the milestone price. Small sample, so treat it as context, not a rule.
Limits: price checks every 5-15 minutes can miss spikes; thin pools can move fast; only coins we tracked are included. Max 3 notes a day, none between 12 and 6 AM PT.

{A}
```

## B. The alert (REAL logged trigger rendered by the engine)
```
{alerts.takeprofit_text(nud)}
```
"""
    docs["07_CHECK_MY_COIN_pinned_howto.md"] = HEAD.format(ts=ts) + f"""# Suggestion 7 - "Check my coin" (/mycoin)
**Status:** built and tested against the bot code, DISABLED: telegram/config.json -> "coin_facts" -> "mode": "off" (command is ignored for everyone). bot.py has the hook but the running bot process only loads it at its next restart; with mode off nothing changes either way.
**Command name:** `/mycoin <contract address>` (the existing `/check` scan command is untouched).
**Where:** the existing 🔎 Contract Scans topic (the command redirects elsewhere). **Graphics:** NO IMAGE for the pinned how-to and none for replies.
**Go-live after approval:** (1) post + pin the how-to in Contract Scans, (2) `python3 telegram/coin_facts.py mode admins` to test as an admin, (3) `python3 telegram/coin_facts.py mode public` (live-read config, no restart needed once the bot has been restarted with the new bot.py).
**Limits:** 3 lookups per person per day, 90 s apart, 150 per day overall; admins exempt from the per-person limit.

## A. Pinned how-to (post + pin FIRST, in Contract Scans)
```
📌 How /mycoin works
What it is: paste /mycoin and a Solana contract address and the bot replies with a fact sheet for that coin.
What you get: pool liquidity and 24h volume; RugCheck's own items (mint/freeze authority, LP locked or burned, holders, largest holder %, top-10 holders excluding the pool, anything RugCheck lists); the caller-network facts we track (how many repeat callers we follow posted it, and whether 8+ callers posted it within 15 minutes of launch); and our Late to the Party measure (how far it has already run).
What it is NOT: it is not a verdict, not a rating, not financial advice, and not a statement about anyone behind a coin. A short or empty list is not an all-clear, and many callers posting a coin can also be normal marketing.
Where the data comes from: public sources (RugCheck, DexScreener, the Solana network, Bitquery as a backup) at the moment you ask. It can change fast, and a source can be down; the reply says which.
Limits: Solana coins only. 3 lookups per person per day, one every 90 seconds. Always check the exact CA yourself.

{A}
```

## B. Example reply (REAL, built live by the code on a real coin)
```
{example_reply()}
```
"""
    docs["12_WEEKLY_SCORECARD_first_post_and_pinned_howto.md"] = HEAD.format(ts=ts) + f"""# Suggestion 12 - Weekly scorecard group post
**Status:** generator built and tested; first post drafted from today's ledgers. NOT posted. Regenerate right before posting (numbers move).
**Where:** Announcements or a new "📊 Scorecard" topic (Mike's choice; if new: pinned how-to first). **Graphics:** NO IMAGE (text only). Optional later: a simple CCAT-branded chart, only if Mike asks.
**Note for Mike:** the early-momentum (Possible Mooner) test stays private until the Nov 14 report, so it is not in this post. The caller-cluster line is intentionally left out until that data has outcomes (add it with your asterisk then).
**Binance Square version:** same text but delete the line with links.

## A. Pinned how-to (post + pin FIRST)
```
📌 How the weekly scorecard works
What it is: once a week we post how our experiments did. We track coins on paper only: nothing is traded and nothing here is a signal.
What it shows: what worked, what missed, and what is too early to say, always with how many cases each number rests on.
Why we post misses: a scorecard that only shows wins isn't a scorecard. Every result is timestamped in an append-only log, so past rows can't be quietly edited.
How to read it: under about 50 cases a number is a hint, not a result. A thing that worked once can stop working. We never label a coin or a person; we only measure timing and price.
Not financial advice. Do your own research.

{A}
```

## B. First post (generated from the ledgers right now)
```
{alerts.weekly_scorecard_text()}
```
"""
    for fn, txt in docs.items(): (out / fn).write_text(txt)
    return sorted(docs)

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "tick": print(tick())
    elif cmd == "register": register()
    elif cmd == "report": print(report())
    elif cmd == "drafts": print(build_drafts())
    else: sys.exit(status())
