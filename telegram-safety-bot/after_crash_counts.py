#!/usr/bin/env python3
"""Per-account after-crash claim counts and claim-type filter (Dec 1 rules I, J).

Mike approved Dec 1 2026, 11:18 AM Pacific ("Do all suggestions"):
  (I) keep a running per-account count of verified after-crash claims
      (deduped by claim URL) to rank tagging priority.
  (J) tag only plain current-gain claims ("Nx on my call", "up Nx from
      my call", "still sending", "now at $X"); never tag past-peak-only
      posts ("touched $126k", "hit 10x earlier", "peaked at", "ATH was").

Counts live in research_work/after_crash_claim_counts.json (backup
before every write). Private ranking data; Telegram is never posted
from this module. Handles still only go on X when the Nov 21 tagging
rule and the run's re-open/verify steps also pass.

  python3 after_crash_counts.py add --handle H --url URL --text T [--mint M]
  python3 after_crash_counts.py rank --handles a,b,c
  python3 after_crash_counts.py select --posts posts.json
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Dawson_Creek")
HERE = Path(__file__).resolve().parent
DEFAULT_PATH = HERE / "research_work" / "after_crash_claim_counts.json"
MAX_TAGS_PER_TOKEN = 4

# Plain current-gain claims (rule J).
_PLAIN = re.compile(
    r"(?i)("
    r"\d+(?:\.\d+)?\s*[xX×]\s*.{0,24}(?:on|from)\s+my\s+(?:private\s+)?calls?"
    r"|(?:up|gained?|profit|pump)\s+(?:of\s+)?\d+(?:\.\d+)?\s*[xX×]"
    r"|\b(?:on|from)\s+my\s+(?:private\s+)?calls?\b"
    r"|\bstill\s+sending\b"
    r"|\bnow\s+at\s+\$?\s*\d"
    r"|\bnow\s+\$\s*\d"
    r"|\b\d+(?:\.\d+)?\s*[xX×]\s+up\b"
    r")"
)

# Past-peak descriptions. A post that only has these is never tagged.
_PAST_PEAK = re.compile(
    r"(?i)("
    r"\btouched\s+\$?\s*\d"
    r"|\bhit\s+\d+(?:\.\d+)?\s*[xX×]\s+earlier\b"
    r"|\bpeaked\s+at\b"
    r"|\bATH\s+was\b"
    r"|\bhit\s+a?\s*high\s+of\b"
    r"|\bearlier\s+(?:hit|reached|peaked|touched)\b"
    r"|\bfrom\s+a\s+(?:high|peak)\s+of\b"
    r")"
)


def now_pt(ts=None) -> datetime:
    if ts is None:
        return datetime.now(PT)
    if isinstance(ts, datetime):
        return ts.astimezone(PT) if ts.tzinfo else ts.replace(tzinfo=PT)
    if isinstance(ts, str):
        d = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=PT)
        return d.astimezone(PT)
    return datetime.fromtimestamp(float(ts), PT)


def iso_pt(ts=None) -> str:
    return now_pt(ts).isoformat(timespec="seconds")


def norm_handle(handle) -> str:
    return str(handle or "").lstrip("@").strip()


def is_plain_call_claim(text) -> bool:
    """True for a plain current-gain claim; False for past-peak-only (or no claim).

    A post that has both a current-gain claim and a past-peak phrase still
    returns True (it is not past-peak-only). Past-peak-only posts return False
    and must never be tagged.
    """
    t = text or ""
    if _PLAIN.search(t):
        return True
    return False


def is_past_peak_only(text) -> bool:
    t = text or ""
    return bool(_PAST_PEAK.search(t)) and not _PLAIN.search(t)


def load_counts(path=None) -> dict:
    path = Path(path or DEFAULT_PATH)
    if not path.exists():
        return {"accounts": {}, "updated_pt": None, "timezone": "America/Dawson_Creek"}
    try:
        data = json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return {"accounts": {}, "updated_pt": None, "timezone": "America/Dawson_Creek"}
    if not isinstance(data, dict):
        return {"accounts": {}, "updated_pt": None, "timezone": "America/Dawson_Creek"}
    data.setdefault("accounts", {})
    return data


def _claim_urls(data) -> set:
    seen = set()
    for rec in (data.get("accounts") or {}).values():
        for c in rec.get("claims") or []:
            u = (c or {}).get("url")
            if u:
                seen.add(str(u).strip())
    return seen


def backup_path(path, now=None) -> Path:
    path = Path(path)
    stamp = now_pt(now).strftime("%Y%m%d-%H%M")
    return path.with_name(path.name + f".bak-{stamp}")


def save_counts(data, path=None, *, now=None, backup=True) -> Path:
    """Write JSON, backing up the previous file first. Never deletes history."""
    path = Path(path or DEFAULT_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    if backup and path.exists():
        bak = backup_path(path, now=now)
        # Same-minute re-writes keep a single backup for that minute.
        shutil.copy2(path, bak)
        # Dec 19 2026 (Mike approved Dec 18 suggestion #3): keep only the newest 3 backups per base file.
        try:
            import sys as _sys
            _sys.path.insert(0, '/workspace/telegram')
            import bak_retention as _BR
            if Path(path).resolve().parent == _BR.DEFAULT_DIR.resolve():
                _BR.prune(only_base=_BR.base_of(Path(bak).name))
        except Exception:
            pass
    data = dict(data or {})
    data["updated_pt"] = iso_pt(now)
    data["timezone"] = "America/Dawson_Creek"
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)
    return path


def add_evidence(handle, url, text=None, mint=None, *, path=None, now=None,
                 extra=None, data=None, write=True):
    """Add one verified after-crash claim. Deduped by claim URL. Returns (data, added)."""
    path = Path(path or DEFAULT_PATH)
    data = data if data is not None else load_counts(path)
    handle = norm_handle(handle)
    url = (url or "").strip()
    if not handle or not url:
        return data, False
    if url in _claim_urls(data):
        return data, False
    rec = data.setdefault("accounts", {}).setdefault(handle, {"count": 0, "claims": []})
    row = {
        "url": url,
        "mint": mint,
        "text": text,
        "added_pt": iso_pt(now),
    }
    if extra:
        row["extra"] = extra
    rec["claims"].append(row)
    rec["count"] = len(rec["claims"])
    if write:
        save_counts(data, path, now=now, backup=True)
    return data, True


def account_count(handle, data=None, path=None) -> int:
    data = data if data is not None else load_counts(path)
    rec = (data.get("accounts") or {}).get(norm_handle(handle)) or {}
    return int(rec.get("count") or 0)


def rank(handles, data=None, path=None) -> list:
    """Return handles sorted by running after-crash claim count (highest first).

    Unknown handles count as 0. Ties keep the input order. Handles are
    returned in their original spelling, stripped of a leading @.
    """
    data = data if data is not None else load_counts(path)
    items = list(handles or [])
    counts = {norm_handle(h): i for i, h in enumerate(items)}

    def key(h):
        name = norm_handle(h)
        return (-account_count(name, data=data), counts.get(name, 0))

    return [norm_handle(h) for h in sorted(items, key=key)]


def _post_text(post) -> str:
    if not isinstance(post, dict):
        return str(post or "")
    for k in ("text", "quote", "claim_text", "full_text"):
        if post.get(k):
            return str(post[k])
    return ""


def _post_handle(post) -> str:
    if not isinstance(post, dict):
        return ""
    for k in ("handle", "username", "author", "screen_name", "user"):
        if post.get(k):
            return norm_handle(post[k])
    return ""


def _post_url(post) -> str:
    if not isinstance(post, dict):
        return ""
    for k in ("url", "claim_url", "post_url"):
        if post.get(k):
            return str(post[k]).strip()
    return ""


def _post_mint(post) -> str:
    if not isinstance(post, dict):
        return ""
    if post.get("mint"):
        return str(post["mint"])
    mints = post.get("mints") or []
    return str(mints[0]) if mints else ""


def select_accounts_to_tag(posts, *, counts=None, path=None, max_per_token=MAX_TAGS_PER_TOKEN):
    """Pick X-tag candidates: plain current-gain claims only, ranked by count.

    Past-peak-only posts are never tagged. Returns a list of dicts
    (handle, url, text, mint, count) capped at max_per_token per mint
    (or overall if mint is missing), already in tag-priority order.
    """
    data = counts if counts is not None else load_counts(path)
    by_mint = {}
    seen_urls = set()
    for post in posts or []:
        text = _post_text(post)
        if is_past_peak_only(text) or not is_plain_call_claim(text):
            continue
        handle = _post_handle(post)
        if not handle:
            continue
        url = _post_url(post)
        if url and url in seen_urls:
            continue
        if url:
            seen_urls.add(url)
        mint = _post_mint(post) or "_none"
        by_mint.setdefault(mint, []).append({
            "handle": handle,
            "url": url,
            "text": text,
            "mint": None if mint == "_none" else mint,
            "count": account_count(handle, data=data),
        })
    out = []
    cap = int(max_per_token) if max_per_token else MAX_TAGS_PER_TOKEN
    for mint, rows in by_mint.items():
        # Rank handles for this token, then take the first row per handle in that order.
        ordered_handles = rank([r["handle"] for r in rows], data=data)
        picked, used = [], set()
        for h in ordered_handles:
            if h in used:
                continue
            for r in rows:
                if r["handle"] == h:
                    picked.append(r)
                    used.add(h)
                    break
            if len(picked) >= cap:
                break
        out.extend(picked)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--path", default=str(DEFAULT_PATH))
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="Add one verified after-crash claim (deduped by URL)")
    a.add_argument("--handle", required=True)
    a.add_argument("--url", required=True)
    a.add_argument("--text", default="")
    a.add_argument("--mint", default="")
    a.add_argument("--dry-run", action="store_true")
    r = sub.add_parser("rank", help="Sort handles by running after-crash claim count")
    r.add_argument("--handles", required=True, help="Comma-separated handles")
    s = sub.add_parser("select", help="Filter posts.json to taggable plain-call claims")
    s.add_argument("--posts", required=True)
    s.add_argument("--max-per-token", type=int, default=MAX_TAGS_PER_TOKEN)
    args = ap.parse_args()
    path = args.path
    if args.cmd == "add":
        data, added = add_evidence(
            args.handle, args.url, text=args.text, mint=args.mint or None,
            path=path, write=not args.dry_run,
        )
        print(json.dumps({"added": added, "handle": norm_handle(args.handle),
                          "count": account_count(args.handle, data=data),
                          "written": (not args.dry_run) and added}, indent=2))
        return
    if args.cmd == "rank":
        handles = [h.strip() for h in args.handles.split(",") if h.strip()]
        data = load_counts(path)
        print(json.dumps({"ranked": rank(handles, data=data),
                          "counts": {norm_handle(h): account_count(h, data=data) for h in handles}},
                         indent=2))
        return
    posts_path = Path(args.posts)
    posts = json.loads(posts_path.read_text())
    if isinstance(posts, dict):
        posts = posts.get("posts") or posts.get("data") or [posts]
    picked = select_accounts_to_tag(posts, path=path, max_per_token=args.max_per_token)
    print(json.dumps({"n": len(picked), "accounts": picked}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
