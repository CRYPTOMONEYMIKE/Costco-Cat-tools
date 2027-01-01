#!/usr/bin/env python3
"""Standing big-brand copycat-ticker watch for the Red Flags system.

PRIVATE, PAPER-ONLY. Never posts. Never writes the live flush queue
(research_work/redflags_queue.jsonl) — that file is flushed after 6 AM PT.
Hits are appended as private drafts and, append-only, to ticker_families.json
after a timestamped backup.

This script is not a routine. Run by hand:

  python3 copycat_ticker_watch.py
  python3 copycat_ticker_watch.py --run-dir /path/to/redflags/run
  python3 copycat_ticker_watch.py --pairs-json pairs.json --no-network

Matching is exact ticker (plus listed aliases) on Solana. Official mints are
excluded. official_contract is a verified Solana mint or the exact string
'none official'; this script never invents a contract.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
TELEGRAM = HERE.parent
PT = ZoneInfo("America/Dawson_Creek")

DEFAULT_BRANDS = HERE / "copycat_brand_tickers.json"
DEFAULT_FAMILIES = TELEGRAM / "research_work" / "ticker_families.json"
DEFAULT_DRAFTS = TELEGRAM / "research_work" / "redflags_copycat_drafts.jsonl"
DEFAULT_HITS = TELEGRAM / "research_work" / "copycat_ticker_watch.jsonl"
LIVE_QUEUE = TELEGRAM / "research_work" / "redflags_queue.jsonl"
NONE_OFFICIAL = "none official"
DX_SEARCH = "https://api.dexscreener.com/latest/dex/search?q="
DEFAULT_LOOKBACK_H = 36
DEFAULT_SLEEP_S = 1.2
UA = "Mozilla/5.0 research (copycat_ticker_watch paper-only)"


def now_pt(now=None):
    if now is None:
        return datetime.now(PT)
    if now.tzinfo is None:
        return now.replace(tzinfo=PT)
    return now.astimezone(PT)


def iso(dt):
    return now_pt(dt).isoformat(timespec="seconds")


def norm_ticker(s):
    if not s:
        return ""
    s = str(s).strip()
    if s.startswith("$"):
        s = s[1:]
    return "".join(ch for ch in s.upper() if ch.isalnum())


def official_mint(brand):
    ca = (brand.get("official_contract") or "").strip()
    if not ca or ca.lower() == NONE_OFFICIAL:
        return None
    return ca


def load_brands(path=None):
    path = Path(path or DEFAULT_BRANDS)
    data = json.loads(path.read_text())
    brands = data.get("brands") or []
    if not brands:
        raise ValueError(f"no brands in {path}")
    out = []
    seen = set()
    for b in brands:
        t = norm_ticker(b.get("ticker"))
        if not t:
            raise ValueError(f"brand missing ticker: {b}")
        if t in seen:
            raise ValueError(f"duplicate brand ticker {t}")
        seen.add(t)
        ca = (b.get("official_contract") or "").strip()
        if not ca:
            raise ValueError(f"{t}: official_contract is required (mint or 'none official')")
        if ca.lower() != NONE_OFFICIAL and len(ca) < 32:
            raise ValueError(f"{t}: official_contract looks too short to be a mint (do not invent a CA)")
        aliases = [norm_ticker(a) for a in (b.get("aliases") or []) if norm_ticker(a)]
        hints = {norm_ticker(x) for x in (b.get("alias_requires_name_hint") or [])}
        out.append({**b, "_ticker": t, "_aliases": aliases, "_hints": hints, "_official": official_mint(b)})
    return data, out


def ticker_map(brands):
    """Map normalized ticker/alias -> brand. Primary tickers win over aliases."""
    m = {}
    for b in brands:
        m[b["_ticker"]] = b
    for b in brands:
        for a in b["_aliases"]:
            m.setdefault(a, b)
    return m


def name_hints_ok(brand, symbol, name, mapped_key):
    """Some aliases (e.g. SAM) only match when the token name points at the brand."""
    if mapped_key not in brand.get("_hints") or not brand["_hints"]:
        return True
    blob = f"{symbol or ''} {name or ''}".upper()
    # primary ticker or label words must appear in the name/symbol blob
    label = (brand.get("label") or brand["_ticker"]).upper()
    words = [w for w in [brand["_ticker"], *label.replace("(", " ").replace(")", " ").split()] if len(w) >= 3]
    return any(w in blob for w in words if w != mapped_key)


def match_pair(pair, brands_by_ticker, *, now=None, lookback_h=DEFAULT_LOOKBACK_H):
    """Return (brand, reason) if this DexScreener-style pair is a copycat hit, else None."""
    if not pair or (pair.get("chainId") or pair.get("chain") or "").lower() != "solana":
        return None
    base = pair.get("baseToken") or {}
    mint = (base.get("address") or pair.get("mint") or "").strip()
    if not mint:
        return None
    symbol = base.get("symbol") or pair.get("symbol") or ""
    name = base.get("name") or pair.get("name") or ""
    key = norm_ticker(symbol)
    if not key:
        return None
    brand = brands_by_ticker.get(key)
    if not brand:
        return None
    if not name_hints_ok(brand, symbol, name, key):
        return None
    official = brand.get("_official")
    if official and mint == official:
        return None
    created = pair.get("pairCreatedAt") or pair.get("created_ms")
    if lookback_h is not None and created:
        now = now_pt(now)
        try:
            ct = datetime.fromtimestamp(int(created) / 1000, PT)
        except (TypeError, ValueError, OSError):
            ct = None
        if ct is not None and now - ct > timedelta(hours=lookback_h):
            return None
    return brand, "exact_ticker_match" if key == brand["_ticker"] else f"alias_match:{key}"


def dx_get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def search_pairs(ticker, *, get_json=None):
    get_json = get_json or dx_get
    url = DX_SEARCH + urllib.parse.quote(ticker)
    data = get_json(url) or {}
    return data.get("pairs") or []


def best_by_mint(pairs):
    best = {}
    for p in pairs:
        base = p.get("baseToken") or {}
        mint = (base.get("address") or "").strip()
        if not mint:
            continue
        liq = ((p.get("liquidity") or {}).get("usd")) or 0
        prev = best.get(mint)
        prev_liq = ((prev.get("liquidity") or {}).get("usd")) or 0 if prev else -1
        if prev is None or liq > prev_liq:
            best[mint] = p
    return best


def load_families(path):
    path = Path(path)
    if not path.exists():
        return {"_note": "PRIVATE. Copycat ticker families = Red Flag lead / private classification note only; never publish or name a family as a scam; never classify on ticker alone. Append-only; back up before edits.", "families": {}}
    data = json.loads(path.read_text())
    data.setdefault("families", {})
    return data


def backup_families(path, dest_dir=None):
    path = Path(path)
    if not path.exists():
        return None
    dest_dir = Path(dest_dir or path.parent)
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = now_pt().strftime("%Y%m%d_%H%M")
    dest = dest_dir / f"ticker_families.pre_{stamp}.bak.json"
    if dest.exists():
        dest = dest_dir / f"ticker_families.pre_{stamp}_{now_pt().strftime('%S')}.bak.json"
    shutil.copy2(path, dest)
    # Dec 19 2026 (Mike approved Dec 18 suggestion #3): keep only the newest 3 backups per base file.
    try:
        import sys as _sys
        _sys.path.insert(0, '/workspace/telegram')
        import bak_retention as _BR
        if dest_dir.resolve() == _BR.DEFAULT_DIR.resolve():
            _BR.prune(only_base='ticker_families.json')
    except Exception:
        pass
    return dest


def append_family_member(families, brand_ticker, member):
    """Append-only. Never edits an existing member. Returns True if added."""
    fams = families.setdefault("families", {})
    key = brand_ticker
    f = fams.get(key)
    if f is None:
        f = {
            "root": f"{key} (big-brand copycat ticker; LEAD only; never classify on ticker alone)",
            "created_at": member.get("added_at") or iso(None),
            "members": [],
        }
        fams[key] = f
    have = {m.get("mint") for m in f.get("members") or []}
    if member.get("mint") in have:
        return False
    # do not persist helper fields
    row = {k: v for k, v in member.items() if k != "added_at"}
    f.setdefault("members", []).append(row)
    return True


def member_from_pair(pair, brand, *, batch, classification=None, called=False, now=None):
    now = now_pt(now)
    base = pair.get("baseToken") or {}
    mint = base.get("address")
    created = pair.get("pairCreatedAt")
    if created:
        ct = datetime.fromtimestamp(int(created) / 1000, PT)
        first_seen = "pair created " + ct.strftime("%b %d %-I:%M %p") + " PT (DexScreener)"
    else:
        first_seen = "first seen " + now.strftime("%b %d %-I:%M %p") + " PT (copycat watch)"
    official = official_mint(brand)
    return {
        "chain": "solana",
        "mint": mint,
        "ticker": base.get("symbol") or brand["_ticker"],
        "first_seen_pt": first_seen,
        "batch": batch,
        "classification": classification or "not reviewed (big-brand copycat watch hit only; LEAD / private draft)",
        "called_in_x_sample": bool(called),
        "outcome_checks": [{
            "checked_at": iso(now),
            "source": "DexScreener latest/dex/search or supplied pair",
            "fdv_usd": pair.get("fdv"),
            "liquidity_usd": (pair.get("liquidity") or {}).get("usd"),
            "price_change_h24": (pair.get("priceChange") or {}).get("h24"),
            "pair_created_ms": created,
        }],
        "source_urls": [f"https://dexscreener.com/solana/{mint}"],
        "official_contract": official or NONE_OFFICIAL,
        "brand": brand["_ticker"],
        "added_at": iso(now),
    }


def member_from_classification(row, brand, *, batch, now=None):
    now = now_pt(now)
    mint = row.get("mint")
    return {
        "chain": row.get("chain") or "solana",
        "mint": mint,
        "ticker": row.get("symbol") or brand["_ticker"],
        "first_seen_pt": "classified " + now.strftime("%b %d %-I:%M %p") + " PT (" + (batch or "run") + ")",
        "batch": batch,
        "classification": f"{row.get('section')} ({batch})" if row.get("section") else "not reviewed",
        "called_in_x_sample": True,
        "outcome_checks": [],
        "source_urls": [f"https://dexscreener.com/solana/{mint}"],
        "official_contract": official_mint(brand) or NONE_OFFICIAL,
        "brand": brand["_ticker"],
        "added_at": iso(now),
    }


def decision_from_hit(member, brand, *, now=None):
    official = official_mint(brand) or NONE_OFFICIAL
    reason = (
        f"Big-brand copycat ticker: ${brand['_ticker']} matches the maintained brand list. "
        f"Official Solana contract: {official}."
    )
    if official == NONE_OFFICIAL:
        note = (
            f"${member.get('ticker') or brand['_ticker']} uses the {brand.get('label') or brand['_ticker']} "
            "ticker. There is no verified official Solana contract for this brand. "
            "Private lead only — ticker alone is not a public classification."
        )
    else:
        note = (
            f"${member.get('ticker') or brand['_ticker']} uses the {brand.get('label') or brand['_ticker']} "
            f"ticker but is not the official mint (official contract starts {official[:6]} and ends {official[-4:]}). "
            "Private lead only — ticker alone is not a public classification."
        )
    return {
        "version": "copycat-watch-v1",
        "chain": "solana",
        "mint": member["mint"],
        "symbol": member.get("ticker") or brand["_ticker"],
        "section": "red_flags",
        "draft_only": True,
        "reasons": [reason],
        "note": note,
        "review_notes": note + " copycat ticker watch; not posted.",
        "batch": member.get("batch"),
        "official_contract": official,
        "brand": brand["_ticker"],
        "paper_only": True,
        "do_not_publish": True,
    }


def append_jsonl(path, rec):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def existing_mints(*paths):
    have = set()
    for path in paths:
        path = Path(path) if path else None
        if not path or not path.exists():
            continue
        if path.suffix == ".json":
            data = json.loads(path.read_text())
            for fam in (data.get("families") or {}).values():
                for m in fam.get("members") or []:
                    if m.get("mint"):
                        have.add(m["mint"])
        else:
            for line in path.read_text().splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                for d in rec.get("decisions") or []:
                    if d.get("mint"):
                        have.add(d["mint"])
                if rec.get("mint"):
                    have.add(rec["mint"])
                data = rec.get("data") or {}
                if data.get("mint"):
                    have.add(data["mint"])
    return have


REDFLAGS_ROOT = Path("/workspace/redflags")


def newest_redflags_run_dir(root=REDFLAGS_ROOT):
    """Newest Red Flags run directory under /workspace/redflags.

    Since about Dec 12 2026 the Red Flags routine writes each run as a direct
    child of /workspace/redflags named candidates_YYYY-MM-DD[_am|_pm|_eve|_night]
    or batch_YYYY-MM-DD. research_drafts/ and research_work/r* are older layouts
    and are not written any more. Returns None if the folder has no run dirs.
    """
    root = Path(root)
    if not root.is_dir():
        return None
    runs = [
        p for p in root.iterdir()
        if p.is_dir() and (p.name.startswith("candidates_") or p.name.startswith("batch_"))
    ]
    if not runs:
        return None
    return max(runs, key=lambda p: (p.stat().st_mtime, p.name))


def load_run_dir(run_dir):
    run_dir = Path(run_dir)
    rows = []
    for name in ("classifications_this_run.json", "classifications_publish.json"):
        p = run_dir / name
        if p.exists():
            data = json.loads(p.read_text())
            if isinstance(data, list):
                rows.extend(data)
            break
    called = set()
    summary = run_dir / "x_scan" / "summary.json"
    if not summary.exists():
        # Current Red Flags runs (since ~Dec 12) keep the X scan under xrun/.
        summary = run_dir / "xrun" / "x_scan" / "summary.json"
    if summary.exists():
        try:
            s = json.loads(summary.read_text())
            for m in s.get("mints") or []:
                if isinstance(m, dict) and m.get("mint"):
                    called.add(m["mint"])
                elif isinstance(m, str):
                    called.add(m)
        except Exception:
            pass
    batch = run_dir.name
    # prefer rYYYYMMDD_HHMM style if present in notes
    notes = run_dir / "RUN_NOTES.md"
    if notes.exists():
        head = notes.read_text()[:200]
        if "r20" in head:
            import re
            m = re.search(r"r20\d{6}_\d{4}", head)
            if m:
                batch = m.group(0)
    return rows, called, batch


def assert_not_live_queue(path, live_queue=LIVE_QUEUE):
    path = Path(path).resolve()
    live = Path(live_queue).resolve()
    if path == live:
        raise RuntimeError(
            f"refusing to write private drafts to the live Red Flags queue ({live}). "
            "That file is flushed after 6 AM PT. Use redflags_copycat_drafts.jsonl."
        )


def run_watch(
    *,
    brands_path=None,
    families_path=None,
    drafts_path=None,
    hits_path=None,
    live_queue=LIVE_QUEUE,
    run_dir=None,
    pairs=None,
    lookback_h=DEFAULT_LOOKBACK_H,
    sleep_s=DEFAULT_SLEEP_S,
    get_json=None,
    network=True,
    dry_run=False,
    now=None,
    backup_dir=None,
):
    now = now_pt(now)
    batch = "copycat_watch_" + now.strftime("%Y%m%d_%H%M")
    _meta, brands = load_brands(brands_path)
    by_ticker = ticker_map(brands)
    families_path = Path(families_path or DEFAULT_FAMILIES)
    drafts_path = Path(drafts_path or DEFAULT_DRAFTS)
    hits_path = Path(hits_path or DEFAULT_HITS)
    assert_not_live_queue(drafts_path, live_queue)
    assert_not_live_queue(hits_path, live_queue)

    live_before = Path(live_queue).read_bytes() if Path(live_queue).exists() else None

    families = load_families(families_path)
    seen = existing_mints(families_path, drafts_path, hits_path)
    hits = []
    searched = []
    errors = []

    # 1) pairs already in hand (tests, or a run's classifications)
    supplied = list(pairs or [])
    run_rows, run_called, run_batch = ([], set(), batch)
    run_dir_source = "explicit" if run_dir else None
    if not run_dir:
        auto = newest_redflags_run_dir()
        if auto is not None:
            run_dir = str(auto)
            run_dir_source = "auto:/workspace/redflags"
    if run_dir:
        run_rows, run_called, run_batch = load_run_dir(run_dir)
        for row in run_rows:
            if (row.get("chain") or "solana").lower() not in ("solana", ""):
                continue
            key = norm_ticker(row.get("symbol") or row.get("ticker"))
            brand = by_ticker.get(key)
            if not brand or not row.get("mint"):
                continue
            if official_mint(brand) and row["mint"] == official_mint(brand):
                continue
            if not name_hints_ok(brand, row.get("symbol"), row.get("name"), key):
                continue
            member = member_from_classification(row, brand, batch=run_batch or batch, now=now)
            hits.append((brand, member, "run_dir_classification"))

    for p in supplied:
        got = match_pair(p, by_ticker, now=now, lookback_h=lookback_h)
        if not got:
            continue
        brand, why = got
        member = member_from_pair(p, brand, batch=batch, called=False, now=now)
        hits.append((brand, member, why))

    # 2) DexScreener search per brand (primary + aliases as queries)
    if network:
        queries = []
        seen_q = set()
        for b in brands:
            for q in [b["_ticker"], *b["_aliases"]]:
                if q in b.get("_hints") or not q or q in seen_q:
                    continue  # skip ambiguous aliases as search queries
                seen_q.add(q)
                queries.append((q, b))
        for i, (q, _b) in enumerate(queries):
            try:
                raw = search_pairs(q, get_json=get_json)
                searched.append({"query": q, "n_pairs": len(raw)})
            except Exception as e:
                errors.append({"query": q, "error": str(e)})
                searched.append({"query": q, "n_pairs": 0, "error": str(e)})
                continue
            for mint, p in best_by_mint(raw).items():
                got = match_pair(p, by_ticker, now=now, lookback_h=lookback_h)
                if not got:
                    continue
                brand, why = got
                cls = None
                called = mint in run_called
                for row in run_rows:
                    if row.get("mint") == mint:
                        if row.get("section"):
                            cls = f"{row['section']} ({run_batch})"
                        called = True
                        break
                member = member_from_pair(p, brand, batch=run_batch or batch, classification=cls, called=called, now=now)
                hits.append((brand, member, why))
            if sleep_s and i < len(queries) - 1:
                time.sleep(sleep_s)

    # Dedupe hits by mint (first wins)
    uniq = []
    seen_hit = set()
    for brand, member, why in hits:
        m = member.get("mint")
        if not m or m in seen_hit:
            continue
        seen_hit.add(m)
        uniq.append((brand, member, why))

    added_family = []
    added_drafts = []
    skipped_existing = []
    for brand, member, why in uniq:
        mint = member["mint"]
        if mint in seen:
            skipped_existing.append(mint)
            continue
        added_family.append(member)
        added_drafts.append(decision_from_hit(member, brand, now=now))
        seen.add(mint)

    backup = None
    if not dry_run:
        if added_family and families_path.exists():
            backup = backup_families(families_path, backup_dir)
        for member in added_family:
            append_family_member(families, member["brand"], member)
        if added_family:
            families_path.parent.mkdir(parents=True, exist_ok=True)
            families_path.write_text(json.dumps(families, indent=1, ensure_ascii=False) + "\n")
        if added_drafts:
            rec = {
                "queued_at": iso(now),
                "reason": "copycat_ticker_watch",
                "batch": run_batch or batch,
                "private_draft": True,
                "do_not_publish": True,
                "do_not_flush": True,
                "paper_only": True,
                "note": "PRIVATE DRAFT only. Not written to redflags_queue.jsonl. Nothing is posted without Mike's OK.",
                "decisions": added_drafts,
            }
            append_jsonl(drafts_path, rec)
        append_jsonl(hits_path, {
            "ts": iso(now),
            "batch": run_batch or batch,
            "lookback_h": lookback_h,
            "network": network,
            "dry_run": dry_run,
            "n_hits": len(uniq),
            "n_new": len(added_family),
            "n_skipped_existing": len(skipped_existing),
            "n_searched": len(searched),
            "errors": errors,
            "backup": str(backup) if backup else None,
            "new_mints": [m["mint"] for m in added_family],
            "brands_hit": sorted({m["brand"] for m in added_family}),
            "paper_only": True,
        })

    # Safety: live queue bytes must be unchanged
    live_after = Path(live_queue).read_bytes() if Path(live_queue).exists() else None
    if live_before != live_after:
        raise RuntimeError("live redflags_queue.jsonl changed during the watch; aborting")

    report = {
        "ok": True,
        "dry_run": dry_run,
        "batch": run_batch or batch,
        "run_dir": str(run_dir) if run_dir else None,
        "run_dir_source": run_dir_source,
        "run_dir_classifications": len(run_rows),
        "run_dir_called_mints": len(run_called),
        "n_brands": len(brands),
        "n_hits": len(uniq),
        "n_new": len(added_family),
        "n_skipped_existing": len(skipped_existing),
        "n_searched": len(searched),
        "errors": errors,
        "backup": str(backup) if backup else None,
        "families_path": str(families_path),
        "drafts_path": str(drafts_path),
        "hits_path": str(hits_path),
        "live_queue_untouched": True,
        "new_members": [{"brand": m["brand"], "mint": m["mint"], "ticker": m.get("ticker"), "classification": m.get("classification")} for m in added_family],
        "searched": searched,
        "paper_only": True,
    }
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description="Big-brand copycat-ticker watch (private drafts only; never posts)")
    ap.add_argument("--brands", default=str(DEFAULT_BRANDS))
    ap.add_argument("--families", default=str(DEFAULT_FAMILIES))
    ap.add_argument("--drafts", default=str(DEFAULT_DRAFTS))
    ap.add_argument("--hits", default=str(DEFAULT_HITS))
    ap.add_argument("--run-dir", default=None, help="Red Flags run dir to ingest. Default: newest candidates_* or batch_* dir under /workspace/redflags")
    ap.add_argument("--pairs-json", default=None, help="Optional JSON list of DexScreener-style pairs")
    ap.add_argument("--lookback-hours", type=float, default=DEFAULT_LOOKBACK_H)
    ap.add_argument("--sleep", type=float, default=DEFAULT_SLEEP_S)
    ap.add_argument("--no-network", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--backup-dir", default=None)
    args = ap.parse_args(argv)
    pairs = None
    if args.pairs_json:
        pairs = json.loads(Path(args.pairs_json).read_text())
        if isinstance(pairs, dict):
            pairs = pairs.get("pairs") or []
    report = run_watch(
        brands_path=args.brands,
        families_path=args.families,
        drafts_path=args.drafts,
        hits_path=args.hits,
        run_dir=args.run_dir,
        pairs=pairs,
        lookback_h=args.lookback_hours,
        sleep_s=args.sleep,
        network=not args.no_network,
        dry_run=args.dry_run,
        backup_dir=args.backup_dir,
    )
    print(json.dumps(report, indent=2, default=str))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
