#!/usr/bin/env python3
"""Backup retention for /workspace/telegram/research_work (Dec 19 2026, Mike approved Dec 18 suggestion #3).

Keeps only the newest KEEP (default 3) backup files per base file, ranked by modification time.
Backup files are recognised by ".bak" in the name, e.g.
  repeat_callers.json.bak-20261211-202835, ticker_families.pre_20261219_0845.bak.json,
  redflags_routine_prompt_20261114.bak_0850.md
Base file = the part before ".bak", with any ".pre_<stamp>" suffix removed, plus a trailing extension that
comes after ".bak" (so "...bak_0850.md" belongs to "...md"). ".pre_" snapshots of ticker_families /
repeat_callers therefore count toward the same base as "<name>.json.bak-*".
Only files whose name contains ".bak" are ever deleted. Active files, databases and scripts are never touched.
Only the top level of the folder is scanned.

Usage:
  python3 bak_retention.py                 dry run (default): print what would be deleted
  python3 bak_retention.py --apply         delete
  python3 bak_retention.py --base NAME     only this base file (used by the writer scripts after a backup)
"""
from __future__ import annotations
import argparse, json, os, re
from pathlib import Path

DEFAULT_DIR = Path("/workspace/telegram/research_work")
KEEP = 3


def base_of(name: str) -> str | None:
    if ".bak" not in name:
        return None
    i = name.index(".bak")
    head, tail = name[:i], name[i + 4:]
    head = re.sub(r".pre_.*$", "", head)
    m = re.search(r"(\.[A-Za-z0-9]+)$", tail)   # e.g. "_0850.md" or "-20261115-1756.md"
    if m and "." not in head:
        head += m.group(1)
    return head


STAMP_RE = re.compile(r"(?<!\d)(20\d{6})(?:[-_](\d{2})(\d{2})(\d{2})?)?")
RESTORE_DAY = "20261213"   # box restore that reset mtimes
SHORT_RE = re.compile(r"(?<!\d)(1[0-2]\d{2})[-_](\d{2})(\d{2})(?!\d)")   # e.g. bak-1201-0621 = Dec 1


def recency(p: Path):
    """Newest-first sort key. A Dec 13 2026 box restore reset many mtimes to the restore minute, so the timestamp
    written in the backup's own name is preferred; files without one (e.g. bak_0627) fall back to mtime."""
    import datetime as _dt
    stamps = STAMP_RE.findall(p.name)
    if stamps:
        d, hh, mm, ss = stamps[-1]
        key = d + (hh or "00") + (mm or "00") + (ss or "00")
    elif SHORT_RE.search(p.name):
        md, hh, mm = SHORT_RE.search(p.name).groups()
        key = "2026" + md + hh + mm + "00"
    else:
        mt = _dt.datetime.fromtimestamp(p.stat().st_mtime)
        if mt.strftime("%Y%m%d") == RESTORE_DAY:
            return ("0", 0.0, p.name)   # undated + restore-reset mtime: age unknown, treat as oldest (only kept if <3 dated exist)
        key = mt.strftime("%Y%m%d%H%M%S")
    return ("1" + key, p.stat().st_mtime, p.name)


def plan(folder: Path = DEFAULT_DIR, keep: int = KEEP, only_base: str | None = None):
    groups: dict[str, list[Path]] = {}
    for p in folder.iterdir():
        if not p.is_file() or p.is_symlink():
            continue
        b = base_of(p.name)
        if b is None:
            continue
        if only_base and b != only_base:
            continue
        groups.setdefault(b, []).append(p)
    kept, delete = [], []
    for b, files in groups.items():
        files.sort(key=recency, reverse=True)
        kept += files[:keep]
        delete += files[keep:]
    return groups, kept, delete


def prune(folder: Path | str = DEFAULT_DIR, keep: int = KEEP, only_base: str | None = None) -> list[str]:
    """Delete older backups; returns deleted names. Never raises (backup retention must not break a writer)."""
    try:
        _, _, delete = plan(Path(folder), keep, only_base)
        out = []
        for p in delete:
            if ".bak" in p.name and p.is_file() and not p.is_symlink():
                p.unlink()
                out.append(p.name)
        return out
    except Exception:
        return []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(DEFAULT_DIR))
    ap.add_argument("--keep", type=int, default=KEEP)
    ap.add_argument("--base")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    groups, kept, delete = plan(Path(a.dir), a.keep, a.base)
    freed = sum(p.stat().st_size for p in delete)
    summary = {"mode": "apply" if a.apply else "dry_run", "groups": {b: len(v) for b, v in sorted(groups.items())},
               "bak_total": sum(len(v) for v in groups.values()), "keep": len(kept), "delete": len(delete),
               "freed_bytes": freed, "kept_files": sorted(p.name for p in kept)}
    if a.apply:
        summary["deleted"] = prune(Path(a.dir), a.keep, a.base)
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
