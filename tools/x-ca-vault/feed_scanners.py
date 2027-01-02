#!/usr/bin/env python3
"""Feed saved X scan results into the X CA Receipt Vault (added Dec 24 2026).

Red Flags runs, the Red Flags X scan helper (x_scan.py) and /caller lookups already save the X posts they read.
This script finds those saved files and archives every post that contains a contract address, so the vault grows
automatically without any extra X reads.

    python3 feed_scanners.py            # feed new/changed files only (state: data/feed_state.json)
    python3 feed_scanners.py --all      # re-scan every file
    python3 feed_scanners.py --dry-run  # list files that would be fed

Safe to run often: unchanged files are skipped, re-ingesting a tweet never duplicates it. Never posts anywhere.
"""
import argparse
import glob
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import vault  # noqa: E402

STATE = os.path.join(HERE, "data", "feed_state.json")
SOURCES = [
    ("redflags", "/workspace/redflags/**/x_posts_raw.json"),
    ("redflags", "/workspace/redflags/**/x_posts.json"),
    ("redflags", "/workspace/redflags/**/x_scan/posts.json"),
    ("redflags", "/workspace/redflags/**/x_scan/raw/*.json"),
    ("caller-lookup", "/workspace/telegram/caller/posts/*.json"),
    ("xcheck-live", "/workspace/telegram/xcheck/posts/*.json"),
]


def _load(path):
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    starts = [i for i in (raw.find("{"), raw.find("[")) if i >= 0]
    if not starts:
        return None
    return json.JSONDecoder().raw_decode(raw[min(starts):])[0]


def normalize(payload):
    """Return a list of tweet dicts (with username when known) from any saved format."""
    users = {}
    items = []
    if isinstance(payload, dict) and isinstance(payload.get("posts"), list):
        items = payload["posts"]
    elif isinstance(payload, dict) and isinstance(payload.get("tweets"), list):
        items = payload["tweets"]
    elif isinstance(payload, dict) and "data" in payload:
        data = payload["data"]
        items = data if isinstance(data, list) else ([data] if isinstance(data, dict) else [])
        for u in (payload.get("includes") or {}).get("users") or []:
            if isinstance(u, dict) and u.get("id"):
                users[str(u["id"])] = u
    elif isinstance(payload, list):
        for x in payload:
            if isinstance(x, dict) and isinstance(x.get("data"), list):   # merged pages
                sub, _ = normalize(x)
                items.extend(sub)
            elif isinstance(x, dict):
                items.append(x)
    out = []
    for t in items:
        if not isinstance(t, dict):
            continue
        t = dict(t)
        if isinstance(t.get("raw"), dict):   # x_scan wrapper
            raw = dict(t["raw"])
            for k in ("username", "url"):
                if t.get(k) and not raw.get(k):
                    raw[k] = t[k]
            t = raw
        if not t.get("created_at") and t.get("created_at_utc"):
            t["created_at"] = t["created_at_utc"]
        uid = t.get("author_id")
        if uid and str(uid) in users:
            t.setdefault("username", users[str(uid)].get("username"))
            t.setdefault("display_name", users[str(uid)].get("name"))
        if t.get("author_name") and not t.get("display_name"):
            t["display_name"] = t["author_name"]
        out.append(t)
    return out, users


def feed_file(path, source, conn):
    payload = _load(path)
    tweets, users = normalize(payload)
    res = {"file": path, "source": source, "seen": 0, "stored": 0}
    for t in tweets:
        res["seen"] += 1
        # mark_active=False: a saved file may be old; it must not undo a later "deleted" finding
        r = vault.ingest_tweet(t, source=source, conn=conn, users_by_id=users, mark_active=False)
        if r["stored"]:
            res["stored"] += 1
    return res


def run(scan_all=False, dry_run=False, db_path=None, state_path=STATE, sources=None):
    try:
        with open(state_path, encoding="utf-8") as f:
            state = json.load(f)
    except Exception:
        state = {}
    files = []
    for source, pattern in (sources or SOURCES):
        for p in glob.glob(pattern, recursive=True):
            files.append((source, p))
    todo = []
    for source, p in sorted(set(files)):
        try:
            st = os.stat(p)
        except OSError:
            continue
        sig = "%d:%d" % (int(st.st_mtime), st.st_size)
        if scan_all or state.get(p) != sig:
            todo.append((source, p, sig))
    summary = {"files_found": len(set(files)), "files_fed": 0, "posts_seen": 0, "receipts_stored": 0, "errors": []}
    if dry_run:
        summary["would_feed"] = [p for _, p, _ in todo]
        return summary
    conn = vault.connect(db_path)
    try:
        for source, p, sig in todo:
            try:
                r = feed_file(p, source, conn)
                summary["files_fed"] += 1
                summary["posts_seen"] += r["seen"]
                summary["receipts_stored"] += r["stored"]
                state[p] = sig
            except Exception as e:
                summary["errors"].append("%s: %s: %s" % (p, type(e).__name__, e))
    finally:
        conn.close()
    os.makedirs(os.path.dirname(state_path), exist_ok=True)
    tmp = state_path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)
    os.replace(tmp, state_path)
    summary["ran_at"] = time.strftime("%Y-%m-%d %H:%M:%S %Z")
    return summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--db")
    a = ap.parse_args(argv)
    s = run(scan_all=a.all, dry_run=a.dry_run, db_path=a.db)
    print(json.dumps(s, indent=1))
    return 1 if s["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
