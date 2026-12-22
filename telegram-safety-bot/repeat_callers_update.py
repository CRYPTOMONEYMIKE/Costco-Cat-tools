#!/usr/bin/env python3
"""Append-only updater for the PRIVATE repeat-caller list (research_work/repeat_callers.json).

Input: <run dir>/x_scan/posts.json from x_scan.py summary (author usernames already
pre-fetched from the search expansions). Outcomes: DexScreener public API (read-only),
cached immutably in <run dir>/x_scan/outcomes_dexscreener.json.

  python3 repeat_callers_update.py --run-dir <run dir> --batch <batch id> [--fetch-outcomes] [--dry-run]

Adds a row when a post is an "Nx on/from my call"-style claim with an exact mint AND
  (a) the account is already on the list, or (b) the mint is down 90%+ (6h or 24h) at
  check time, or (c) the mint is already a published Red Flag.
Never edits or removes existing rows (dedupe by claim_url). Backs up first.
PRIVATE: never publish, name or tag these accounts. Lead/private note only.
"""
import argparse, copy, datetime as dt, json, os, shutil, sys, time, urllib.request
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
RW = os.path.join(HERE, "research_work")
LIST_PATH = os.path.join(RW, "repeat_callers.json")
POSTED_PATH = os.path.join(RW, "redflags_posted.json")
PT = ZoneInfo("America/Vancouver")
DOWN_THRESHOLD = -90.0


def now_pt():
    return dt.datetime.now(PT)


def fetch_dexscreener(mint, timeout=15):
    url = f"https://api.dexscreener.com/latest/dex/tokens/{mint}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (research, read-only)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def summarize_pairs(dx):
    pairs = [p for p in (dx or {}).get("pairs") or [] if p.get("chainId") == "solana"]
    if not pairs:
        return {"pool_found": False}
    p = max(pairs, key=lambda x: ((x.get("liquidity") or {}).get("usd") or 0))
    pc = p.get("priceChange") or {}
    return {"pool_found": True, "pair": p.get("pairAddress"), "dex": p.get("dexId"),
            "symbol": (p.get("baseToken") or {}).get("symbol"), "fdv_now": p.get("fdv"),
            "liquidity_usd": (p.get("liquidity") or {}).get("usd"),
            "pct_change_6h": pc.get("h6"), "pct_change_24h": pc.get("h24"),
            "pair_created_ms": p.get("pairCreatedAt")}


def outcome_text(o, flagged):
    if not o or not o.get("pool_found"):
        s = "pool unavailable at check (not the same as delisted)"
    else:
        bits = []
        if o.get("pct_change_6h") is not None:
            bits.append(f"{o['pct_change_6h']:+.1f}% 6h")
        if o.get("pct_change_24h") is not None:
            bits.append(f"{o['pct_change_24h']:+.1f}% 24h")
        if o.get("fdv_now") is not None:
            bits.append(f"FDV ${o['fdv_now']:,.0f}")
        s = ", ".join(bits) or "no price-change data"
    if flagged:
        s += "; already a published Red Flag"
    return s + " (DexScreener at check)"


def load_outcomes(run_dir, mints, fetch, fetcher=fetch_dexscreener):
    p = os.path.join(run_dir, "x_scan", "outcomes_dexscreener.json")
    cache = {}
    if os.path.exists(p):
        cache = json.load(open(p))
    changed = False
    for m in mints:
        if m in cache or not fetch:
            continue
        try:
            raw = fetcher(m)
            cache[m] = {"checked_pt": now_pt().strftime("%Y-%m-%d %H:%M PT"), "summary": summarize_pairs(raw)}
        except Exception as e:  # network errors are recorded, never guessed
            cache[m] = {"checked_pt": now_pt().strftime("%Y-%m-%d %H:%M PT"), "error": str(e)[:200], "summary": None}
        changed = True
        time.sleep(0.25)
    if changed:
        tmp = p + ".tmp"
        json.dump(cache, open(tmp, "w"), indent=1)
        os.replace(tmp, p)
    return cache


def qualifies(acct, mint, o, listed_accts, posted):
    reasons = []
    if acct in listed_accts:
        reasons.append("already_listed_caller")
    s = (o or {}).get("summary") or {}
    for k in ("pct_change_6h", "pct_change_24h"):
        v = s.get(k)
        if v is not None and v <= DOWN_THRESHOLD:
            reasons.append(f"mint_down_90pct_{k[-3:]}")
            break
    if mint in posted:
        reasons.append("mint_is_published_red_flag")
    return reasons


def build_rows(posts, data, outcomes, posted, batch):
    """One row per (account, mint) per run; repeated claims are folded into n_claim_posts."""
    listed = set(data.keys())
    seen = {e.get("claim_url") for rows in data.values() for e in rows if e.get("claim_url")}
    seen |= {e.get("first_claim_url") for rows in data.values() for e in rows if e.get("first_claim_url")}
    groups, skipped = {}, {"no_claim": 0, "no_mint": 0, "no_username": 0, "duplicate": 0, "not_qualified": 0}
    for p in posts:
        if not (p.get("claim_multiples") or p.get("call_phrase")) or p.get("kind") == "retweet":
            skipped["no_claim"] += 1; continue
        mints = p.get("mints") or p.get("mints_via_referenced") or []
        if not mints:
            skipped["no_mint"] += 1; continue
        if not p.get("username"):
            skipped["no_username"] += 1; continue
        if p.get("url") in seen:
            skipped["duplicate"] += 1; continue
        mint = mints[0]
        why = qualifies(p["username"], mint, outcomes.get(mint), listed, posted)
        if not why:
            skipped["not_qualified"] += 1; continue
        groups.setdefault((p["username"], mint), []).append((p, why))
        seen.add(p.get("url"))
    new = []
    for (acct, mint), items in groups.items():
        items.sort(key=lambda x: x[0].get("created_at_utc") or "")
        first, last = items[0][0], items[-1][0]
        why = sorted({w for _, ws in items for w in ws})
        o = outcomes.get(mint)
        s = (o or {}).get("summary") or {}
        mults = [m for p, _ in items for m in (p.get("claim_multiples") or [])]
        new.append({"acct": acct, "sym": (last.get("tickers") or [s.get("symbol") or "?"])[0], "mint": mint,
                    "claim_quote": (last.get("text") or "").split("\n")[0][:200], "claim_url": last.get("url"),
                    "first_claim_url": first.get("url"), "claim_time_pt": last.get("created_pt"),
                    "first_claim_time_pt": first.get("created_pt"), "claim_created_at_utc": last.get("created_at_utc"),
                    "n_claim_posts": len(items), "claim_multiples": [min(mults), max(mults)] if mults else [],
                    "post_kinds": sorted({p.get("kind") for p, _ in items}),
                    "mint_source": "post text" if mint in (last.get("mints") or []) else "quoted/referenced post",
                    "fdv_now": s.get("fdv_now"), "pct_change_6h": s.get("pct_change_6h"),
                    "pct_change_24h": s.get("pct_change_24h"), "later_flagged": mint in posted,
                    "outcome": outcome_text(s, mint in posted), "qualify_reason": why,
                    "source": f"X search sample {batch} (x_scan.py) + DexScreener",
                    "checked_at": (o or {}).get("checked_pt") or now_pt().strftime("%Y-%m-%d %H:%M PT"),
                    "batch": batch, "private": True})
    return new, skipped


def apply_append(data, new):
    out = copy.deepcopy(data)
    for r in new:
        out.setdefault(r["acct"], []).append(r)
    return out


def verify_append_only(old, new):
    for acct, rows in old.items():
        if acct not in new or new[acct][: len(rows)] != rows:
            return False
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-dir", required=True); ap.add_argument("--batch", required=True)
    ap.add_argument("--fetch-outcomes", action="store_true"); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list-path", default=LIST_PATH); ap.add_argument("--posted-path", default=POSTED_PATH)
    a = ap.parse_args(argv)
    posts = json.load(open(os.path.join(a.run_dir, "x_scan", "posts.json")))
    data = json.load(open(a.list_path))
    posted = json.load(open(a.posted_path)) if os.path.exists(a.posted_path) else {}
    cand_mints = sorted({(p.get("mints") or p.get("mints_via_referenced") or [None])[0] for p in posts
                         if (p.get("claim_multiples") or p.get("call_phrase")) and p.get("kind") != "retweet"} - {None})
    outcomes = load_outcomes(a.run_dir, cand_mints, a.fetch_outcomes)
    new, skipped = build_rows(posts, data, outcomes, posted, a.batch)
    result = {"dry_run": a.dry_run, "candidate_mints": len(cand_mints), "new_rows": len(new),
              "new_accounts": sorted({r["acct"] for r in new} - set(data)), "skipped": skipped,
              "existing_rows": sum(len(v) for v in data.values())}
    if new and not a.dry_run:
        bak = f"{a.list_path}.bak-{now_pt().strftime('%Y%m%d-%H%M%S')}"
        shutil.copy2(a.list_path, bak)
        # Dec 19 2026 (Mike approved Dec 18 suggestion #3): keep only the newest 3 backups per base file.
        try:
            import sys as _sys
            _sys.path.insert(0, '/workspace/telegram')
            import bak_retention as _BR
            if Path(a.list_path).resolve().parent == _BR.DEFAULT_DIR.resolve():
                _BR.prune(only_base=_BR.base_of(Path(bak).name))
        except Exception:
            pass
        merged = apply_append(data, new)
        if not verify_append_only(data, merged):
            print(json.dumps({"error": "append-only check failed; nothing written"})); return 3
        tmp = a.list_path + ".tmp"
        json.dump(merged, open(tmp, "w"), indent=1, ensure_ascii=False)
        os.replace(tmp, a.list_path)
        result["backup"] = bak
        result["rows_after"] = sum(len(v) for v in merged.values())
    # private log of what was added (counts only go in Mike's summary; never publish names)
    result["private_note"] = "PRIVATE list. Never publish, name or tag these accounts. Lead only."
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
