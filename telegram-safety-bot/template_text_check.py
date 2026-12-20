#!/usr/bin/env python3
"""Cross-mint copied promo-text helper (added Nov 21, 2026, 3:29 PM Pacific).

Mike approved the 2:41 PM Red Flags suggestions ("Always do this").

Finds near-identical promotional wording posted against *different* mints
inside a 24-hour window, and accounts that call >=3 different mints within
2 hours. Supporting evidence only: this is never a standalone Red Flag and
never public on its own. From Nov 22, 2026 1:57 PM Pacific it also counts
as an early lead (watch / shortlist priority), still not proof. A factual
one-liner can be appended to an already qualified Red Flag, e.g.
"Same promo text posted on 2 other tokens in the last 24h."

Pure analysis does not write files. record_families() is append-only to
research_work/template_text_families.json and backs that file up before
editing. No network, no Telegram, no Buffer, no X posts.
Times are Pacific / Vancouver (America/Dawson_Creek).
"""
from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from pathlib import Path
from zoneinfo import ZoneInfo

import fake_mcap_check as FMC
import promo_pattern_flags as PPF

PT = ZoneInfo("America/Dawson_Creek")
TZ_LABEL = "Vancouver time"
KEY = "copied_promo_text_cross_mint"
HERE = Path(__file__).resolve().parent
DEFAULT_PATH = HERE / "research_work" / "template_text_families.json"
WINDOW = timedelta(hours=24)
MULTI_MINT_WINDOW = timedelta(hours=2)
MULTI_MINT_MIN = 3
MIN_NORM_LEN = 20
NEAR_RATIO = 0.85
NEAR_JACCARD = 0.80
TEMPLATES = PPF.COPIED_PROMO_TEMPLATES  # ("tg eating massively", "dm for entry")
STANDALONE = False

_BANNED = re.compile(
    r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid\s*shill\w*|avoid\w*|liar\w*|lying|lies)\b"
)
_URL_RE = re.compile(r"(?i)\bhttps?://\S+|t\.co/\S+")
_TICKER_RE = re.compile(r"\$[A-Za-z][A-Za-z0-9]*")
_HANDLE_RE = re.compile(r"@\w+")
_HASHTAG_RE = re.compile(r"#\w+")
_CA_RE = FMC._MINT_RE
_NUM_RE = re.compile(r"\d+(?:\.\d+)?")
# Leftover base58-ish tokens after number stripping (x_scan can leave "c#elvjqa...")
_LEFTOVER_CA_RE = re.compile(r"\b[1-9a-hj-np-z]{20,}\b", re.I)


def now_pt(now=None) -> datetime:
    return FMC.now_pt(now)


def _fmt_when(t):
    t = now_pt(t)
    try:
        return t.strftime("%-I:%M %p")
    except ValueError:
        return t.strftime("%I:%M %p").lstrip("0")


def iso_pt(t=None) -> str:
    return now_pt(t).isoformat(timespec="seconds")


def normalize_text(text):
    """Lowercase and strip $tickers, CAs, URLs, numbers, emojis, and handles."""
    t = text or ""
    # Strip CAs before lowercasing: base58 excludes lowercase L, so a mint
    # containing "L" would otherwise survive and get split on digits.
    t = _URL_RE.sub(" ", t)
    t = _CA_RE.sub(" ", t)
    t = t.lower()
    t = _TICKER_RE.sub(" ", t)
    t = _HANDLE_RE.sub(" ", t)
    t = _HASHTAG_RE.sub(" ", t)
    t = _NUM_RE.sub(" ", t)
    t = _LEFTOVER_CA_RE.sub(" ", t)
    t = re.sub(r"[^a-z\s]+", " ", t)
    t = re.sub(r"\b[a-z]{20,}\b", " ", t)  # leftover mint fragments
    return re.sub(r"\s+", " ", t).strip()


def templates_in(norm_or_text):
    if not norm_or_text:
        return []
    blob = norm_or_text if isinstance(norm_or_text, str) else ""
    if any(ch.isupper() for ch in blob) or "http" in blob.lower() or "$" in blob:
        blob = normalize_text(blob)
    return [p for p in TEMPLATES if p in blob]


def _post_time(post):
    return PPF.post_time(post)


def _mints(post):
    return PPF.post_mints(post)


def _author(post):
    if not isinstance(post, dict):
        return None
    return post.get("username") or post.get("author_id")


def _in_window(t, now, window=WINDOW):
    if t is None:
        return False
    t = now_pt(t)
    now = now_pt(now)
    return (now - window) <= t <= now + timedelta(minutes=1)


def _eligible_post(post) -> bool:
    if not isinstance(post, dict):
        return False
    if FMC.is_retweet(post):
        return False
    kind = str(post.get("kind") or "").lower()
    if kind == "retweet":
        return False
    return True


def _token_jaccard(a, b):
    sa, sb = set(a.split()), set(b.split())
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def near_identical(a, b) -> bool:
    """True when two already-normalized strings are the same or nearly so."""
    if not a or not b:
        return False
    if a == b:
        return True
    if min(len(a), len(b)) < MIN_NORM_LEN:
        return False
    if _token_jaccard(a, b) >= NEAR_JACCARD:
        return True
    return SequenceMatcher(None, a, b).ratio() >= NEAR_RATIO


def _post_record(post, mint=None, symbol=None):
    t = _post_time(post)
    return {
        "id": post.get("id"),
        "url": post.get("url"),
        "username": post.get("username"),
        "author_id": post.get("author_id"),
        "created_at": iso_pt(t) if t is not None else None,
        "created_pt": post.get("created_pt") or (_fmt_when(t) + f" {TZ_LABEL}" if t is not None else None),
        "mint": mint,
        "symbol": symbol,
        "text_span": (post.get("text") or "")[:180],
    }


def _union_find(n):
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[rj] = ri

    return find, union


def _symbols_for(mints, mint_symbols=None):
    mint_symbols = mint_symbols or {}
    return [mint_symbols.get(m) for m in mints]


def _family_dict(*, kind, template, norm_text, posts, mints, accounts,
                 mint_symbols=None, checked_at=None):
    times = [p.get("created_at") for p in posts if p.get("created_at")]
    checked_at = now_pt(checked_at)
    fam = {
        "kind": kind,
        "template": template,
        "norm_text": (norm_text or "")[:200],
        "mints": list(mints),
        "symbols": _symbols_for(mints, mint_symbols),
        "accounts": list(accounts),
        "posts": posts,
        "n_mints": len(mints),
        "n_accounts": len(accounts),
        "n_posts": len(posts),
        "first_seen_pt": min(times) if times else None,
        "last_seen_pt": max(times) if times else None,
        "checked_at": iso_pt(checked_at),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
    }
    return fam


def _cluster_near_identical(rows, mint_symbols, checked_at):
    """rows: list of (norm, post, mint, author). Cluster near-identical norms
    that cover at least two distinct mints."""
    if not rows:
        return []
    find, union = _union_find(len(rows))
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            if near_identical(rows[i][0], rows[j][0]):
                union(i, j)
    groups = {}
    for i, row in enumerate(rows):
        groups.setdefault(find(i), []).append(row)
    families = []
    for members in groups.values():
        mints, accounts, posts, seen_ids = [], [], [], set()
        norms = []
        for norm, post, mint, author in members:
            if mint and mint not in mints:
                mints.append(mint)
            if author and author not in accounts:
                accounts.append(author)
            pid = post.get("id") or id(post)
            if pid not in seen_ids:
                seen_ids.add(pid)
                posts.append(_post_record(post, mint=mint, symbol=(mint_symbols or {}).get(mint)))
            if norm not in norms:
                norms.append(norm)
        if len(mints) < 2 or len(posts) < 2:
            continue
        # Representative template = the most common (or longest shared) norm
        template = max(norms, key=lambda s: (norms.count(s), len(s)))
        families.append(_family_dict(
            kind="near_identical",
            template=template,
            norm_text=template,
            posts=posts,
            mints=mints,
            accounts=accounts,
            mint_symbols=mint_symbols,
            checked_at=checked_at,
        ))
    return families


def _cluster_templates(rows, mint_symbols, checked_at):
    """One family per frozen template phrase (and one combined family when a
    post uses more than one of the phrases) across different mints."""
    by_phrase = {p: [] for p in TEMPLATES}
    both = []
    for norm, post, mint, author in rows:
        hits = templates_in(norm)
        if not hits:
            continue
        for p in hits:
            by_phrase[p].append((norm, post, mint, author))
        if len(hits) >= 2:
            both.append((norm, post, mint, author, hits))

    families = []

    def flush(label, members, kind="template_phrase"):
        if not members:
            return
        mints, accounts, posts, seen_ids = [], [], [], set()
        for item in members:
            norm, post, mint, author = item[:4]
            if mint and mint not in mints:
                mints.append(mint)
            if author and author not in accounts:
                accounts.append(author)
            pid = post.get("id") or id(post)
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            posts.append(_post_record(post, mint=mint, symbol=(mint_symbols or {}).get(mint)))
        if len(mints) < 2:
            return
        families.append(_family_dict(
            kind=kind,
            template=label,
            norm_text=label,
            posts=posts,
            mints=mints,
            accounts=accounts,
            mint_symbols=mint_symbols,
            checked_at=checked_at,
        ))

    for phrase, members in by_phrase.items():
        flush(phrase, members, kind="template_phrase")
    if both:
        # Combined label in the order the frozen tuple is defined
        label = " / ".join(TEMPLATES)
        flush(label, [b[:4] for b in both], kind="template_phrase")
    return families


def _multi_mint_accounts(rows, mint_symbols, checked_at, window=MULTI_MINT_WINDOW,
                         min_mints=MULTI_MINT_MIN):
    """Accounts that named >= min_mints distinct mints inside some 2-hour window."""
    by_author = {}
    for norm, post, mint, author in rows:
        if not author or not mint:
            continue
        t = _post_time(post)
        if t is None:
            continue
        by_author.setdefault(author, []).append((t, mint, post, norm))

    families = []
    for author, items in by_author.items():
        items.sort(key=lambda r: r[0])
        best = None
        for i, (t0, _m0, _p0, _n0) in enumerate(items):
            mints, posts, seen = [], [], set()
            for t, mint, post, _norm in items[i:]:
                if t - t0 > window:
                    break
                if mint not in mints:
                    mints.append(mint)
                pid = post.get("id") or id(post)
                if pid not in seen:
                    seen.add(pid)
                    posts.append(_post_record(post, mint=mint, symbol=(mint_symbols or {}).get(mint)))
            if len(mints) >= min_mints and (best is None or len(mints) > len(best[0])):
                best = (mints, posts, t0, t0 + window)
        if not best:
            continue
        mints, posts, _t0, _t1 = best
        families.append(_family_dict(
            kind="multi_mint_account",
            template=f"{author} called {len(mints)} mints within 2 hours",
            norm_text="",
            posts=posts,
            mints=mints,
            accounts=[author],
            mint_symbols=mint_symbols,
            checked_at=checked_at,
        ))
    return families


def _prepare_rows(posts, *, now=None, window=WINDOW, mint_symbols=None,
                   min_norm_len=MIN_NORM_LEN):
    now = now_pt(now)
    mint_symbols = dict(mint_symbols or {})
    rows = []
    for post in posts or []:
        if not _eligible_post(post):
            continue
        t = _post_time(post)
        if not _in_window(t, now, window=window):
            continue
        raw = post.get("text") or ""
        # Always re-normalize so leftover CAs / tickers do not split clusters
        norm = normalize_text(raw)
        if min_norm_len and (not norm or len(norm) < min_norm_len):
            # Still allow short template-only lines if a frozen phrase is present
            if not templates_in(norm or raw):
                continue
        author = _author(post)
        mints = _mints(post)
        if not mints:
            continue
        # Attach the post once per mint it names so a caller of several
        # contracts is visible to the 2-hour multi-mint account check.
        for mint in mints:
            rows.append((norm, post, mint, author))
    return rows, mint_symbols, now


def analyze(posts, *, now=None, window=WINDOW, mint_symbols=None,
            checked_at=None, include_multi_mint_accounts=True):
    """Return families and per-mint one-liners. No file writes.

    posts: this run's (and optionally recent runs') raw x_scan post dicts.
    """
    checked_at = now_pt(checked_at if checked_at is not None else now)
    rows, mint_symbols, now = _prepare_rows(
        posts, now=now, window=window, mint_symbols=mint_symbols,
    )
    # Multi-mint account rows keep short "Nx on my call" posts that would
    # otherwise be dropped by the promo-text length floor.
    multi_rows, _, _ = _prepare_rows(
        posts, now=now, window=window, mint_symbols=mint_symbols, min_norm_len=0,
    )
    families = []
    families.extend(_cluster_near_identical(rows, mint_symbols, checked_at))
    families.extend(_cluster_templates(rows, mint_symbols, checked_at))
    if include_multi_mint_accounts:
        families.extend(_multi_mint_accounts(multi_rows, mint_symbols, checked_at))

    # Stable order: more mints first, then more posts, then kind, then template
    families.sort(key=lambda f: (-f["n_mints"], -f["n_posts"], f["kind"], f["template"] or ""))

    one_liners = {mint: one_liner_for_mint(mint, families) for mint in
                  {m for f in families if f["kind"] != "multi_mint_account" for m in f["mints"]}}

    result = {
        "key": KEY,
        "fires": any(f["kind"] != "multi_mint_account" and f["n_mints"] >= 2 for f in families),
        "standalone": STANDALONE,
        "public": False,
        "early_lead": False,
        "status": "compared" if posts else "incomplete",
        "n_families": len(families),
        "families": families,
        "one_liners": one_liners,
        "checked_at": iso_pt(checked_at),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
        "window_hours": window.total_seconds() / 3600.0,
        "note": None,
    }
    n_text = sum(1 for f in families if f["kind"] != "multi_mint_account")
    n_acct = sum(1 for f in families if f["kind"] == "multi_mint_account")
    if n_text or n_acct:
        bits = []
        if n_text:
            bits.append(f"{n_text} cross-mint promo-text famil{'y' if n_text == 1 else 'ies'} in the last 24h")
        if n_acct:
            bits.append(
                f"{n_acct} account{'s' if n_acct != 1 else ''} calling "
                f"{MULTI_MINT_MIN}+ mints within 2 hours"
            )
        result["note"] = (
            "; ".join(bits) + ". Supporting evidence only, not a standalone Red Flag."
        )
        if _BANNED.search(result["note"]) or FMC._BANNED.search(result["note"]):
            raise ValueError("banned wording in template-text note")
    else:
        result["note"] = "No near-identical promo text across different mints in the last 24h."
    # Cross-mint copied text is an early watch/priority lead, never proof alone.
    result["early_lead"] = bool(result["fires"])
    return result


def one_liner_for_mint(mint, families) -> str | None:
    """Factual one-liner for a Red Flag body. None if this mint has no cross-mint text family."""
    other = set()
    for f in families or []:
        if f.get("kind") == "multi_mint_account":
            continue
        mints = f.get("mints") or []
        if mint in mints and len(mints) >= 2:
            for m in mints:
                if m != mint:
                    other.add(m)
    if not other:
        return None
    n = len(other)
    text = (
        f"Same promo text posted on {n} other token{'s' if n != 1 else ''} "
        f"in the last 24h."
    )
    if _BANNED.search(text) or FMC._BANNED.search(text):
        raise ValueError("banned wording in template-text one-liner")
    return text


def result_for_mint(analysis, mint, symbol=None):
    """Slice of analyze() to hang on a classification row as template_text_check."""
    analysis = analysis or {}
    families = [f for f in (analysis.get("families") or []) if mint in (f.get("mints") or [])]
    one = (analysis.get("one_liners") or {}).get(mint) or one_liner_for_mint(mint, families)
    return {
        "key": KEY,
        "fires": bool(one),
        "standalone": False,
        "public": False,
        "early_lead": bool(one),
        "mint": mint,
        "symbol": symbol,
        "one_liner": one,
        "note": one,
        "n_families": len(families),
        "families": families,
        "checked_at": analysis.get("checked_at"),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
    }


def load_posts_from_run(run_dir):
    """Load raw x_scan posts.json from a research_drafts run directory."""
    path = Path(run_dir) / "x_scan" / "posts.json"
    if not path.is_file():
        # Some runs nest posts one level deeper
        alt = Path(run_dir) / "posts.json"
        path = alt if alt.is_file() else path
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return []
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("posts", "data", "items"):
            if isinstance(data.get(key), list):
                return data[key]
    return []


def discover_run_dirs(drafts_root=None):
    root = Path(drafts_root or (HERE / "research_drafts"))
    if not root.is_dir():
        return []
    found = []
    for day in sorted(root.iterdir()):
        if not day.is_dir():
            continue
        for run in sorted(day.iterdir()):
            if (run / "x_scan" / "posts.json").is_file() or (run / "posts.json").is_file():
                found.append(run)
    return found


def load_recent_posts(*, now=None, window=WINDOW, drafts_root=None, posts=None,
                      extra_dirs=None):
    """This run's posts plus raw x_scan posts from recent research_drafts runs.

    Dedupes by post id. `posts` (this run) are always included when they fall
    inside the window. extra_dirs are additional run directories to load.
    """
    now = now_pt(now)
    seen = set()
    out = []

    def add(batch):
        for p in batch or []:
            if not isinstance(p, dict):
                continue
            pid = p.get("id")
            if pid and pid in seen:
                continue
            t = _post_time(p)
            # Keep a post with no clock only if it came from the explicit `posts` arg
            if t is not None and not _in_window(t, now, window=window):
                continue
            if pid:
                seen.add(pid)
            out.append(p)

    add(posts)
    dirs = list(discover_run_dirs(drafts_root))
    for d in extra_dirs or []:
        if d not in dirs:
            dirs.append(Path(d))
    for run in dirs:
        add(load_posts_from_run(run))
    return out


def _family_identity(fam):
    posts = tuple(sorted(
        (p.get("id") or p.get("url") or "") for p in (fam.get("posts") or [])
    ))
    mints = tuple(sorted(fam.get("mints") or []))
    accounts = tuple(sorted(str(a) for a in (fam.get("accounts") or [])))
    return (fam.get("kind"), fam.get("template") or "", mints, accounts, posts)


def _backup_path(path, now=None):
    now = now_pt(now)
    stamp = now.strftime("%Y%m%d-%H%M%S")
    return Path(str(path) + f".bak-{stamp}")


def record_families(families, path=None, *, now=None, backup_dir=None):
    """Append-only write of new families. Backs up the file before editing.

    Existing records are never rewritten. Exact-identity duplicates are skipped.
    Returns the written document plus counts.
    """
    path = Path(path or DEFAULT_PATH)
    now = now_pt(now)
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = {"updated_at": None, "timezone": "America/Dawson_Creek", "families": []}
    if path.is_file():
        bak = _backup_path(path, now=now)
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
        if backup_dir:
            Path(backup_dir).mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, Path(backup_dir) / path.name)
        try:
            loaded = json.loads(path.read_text())
            if isinstance(loaded, dict) and isinstance(loaded.get("families"), list):
                existing = loaded
            elif isinstance(loaded, list):
                existing = {"updated_at": None, "timezone": "America/Dawson_Creek", "families": loaded}
        except (OSError, json.JSONDecodeError):
            # Keep a copy of the unreadable file (already backed up) and start fresh
            existing = {"updated_at": None, "timezone": "America/Dawson_Creek", "families": [],
                        "note": "prior file was unreadable; new records appended after backup"}

    seen = {_family_identity(f) for f in existing.get("families") or [] if isinstance(f, dict)}
    added = 0
    records = list(existing.get("families") or [])
    for fam in families or []:
        ident = _family_identity(fam)
        if ident in seen:
            continue
        rec = dict(fam)
        rec["recorded_at"] = iso_pt(now)
        records.append(rec)
        seen.add(ident)
        added += 1
    doc = {
        "updated_at": iso_pt(now),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
        "n_families": len(records),
        "families": records,
    }
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1, ensure_ascii=False, default=str) + "\n")
    os.replace(tmp, path)
    return {"path": str(path), "added": added, "total": len(records), "updated_at": doc["updated_at"]}


def check(posts, *, now=None, window=WINDOW, mint_symbols=None, checked_at=None,
          record=False, path=None, backup_dir=None, drafts_root=None,
          extra_dirs=None, load_recent=False):
    """Analyze posts (optionally including recent runs) and optionally record families."""
    batch = list(posts or [])
    if load_recent:
        batch = load_recent_posts(
            now=now, window=window, drafts_root=drafts_root,
            posts=batch, extra_dirs=extra_dirs,
        )
    analysis = analyze(
        batch, now=now, window=window, mint_symbols=mint_symbols, checked_at=checked_at,
    )
    if record:
        analysis["record"] = record_families(
            analysis.get("families") or [], path=path, now=now, backup_dir=backup_dir,
        )
    return analysis


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run-dir", help="research_drafts run directory with x_scan/posts.json")
    ap.add_argument("--record", action="store_true", help="append families to the JSON store")
    ap.add_argument("--path", help="override template_text_families.json path")
    args = ap.parse_args()
    posts = load_posts_from_run(args.run_dir) if args.run_dir else []
    if not posts:
        raise SystemExit("Need --run-dir pointing at a run with x_scan/posts.json")
    result = check(posts, record=args.record, path=args.path, now=now_pt())
    print(json.dumps({
        "n_posts": len(posts),
        "n_families": result["n_families"],
        "kinds": {k: sum(1 for f in result["families"] if f["kind"] == k)
                  for k in ("near_identical", "template_phrase", "multi_mint_account")},
        "one_liners": result["one_liners"],
        "note": result["note"],
        "record": result.get("record"),
        "families_brief": [
            {"kind": f["kind"], "template": f["template"], "n_mints": f["n_mints"],
             "n_accounts": f["n_accounts"], "n_posts": f["n_posts"],
             "symbols": f["symbols"], "accounts": f["accounts"][:8]}
            for f in result["families"]
        ],
    }, indent=2, default=str))
