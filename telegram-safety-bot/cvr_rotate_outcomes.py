#!/usr/bin/env python3
"""Rotate caller_vs_random outcomes.jsonl: keep the last 7 days raw, gzip older rows into archives.

Dec 28 2026 (Mike approved morning routine suggestion #1, "Do all suggestions for mike", 10:34 AM PT):
outcomes.jsonl was 2.5 GB and growing ~50 MB/day. The ledger is append-only and sha256 hash-chained, and its
sidecar index (outcomes.jsonl.idx.db) is what stops already-written outcome ids from being written again.
So rotation NEVER drops or rewrites a row: it moves a byte-exact PREFIX of the file (whole lines, every row
written more than KEEP_DAYS ago) into outcomes.rotated-<stamp>.jsonl.gz and leaves the remaining suffix as
outcomes.jsonl. The hash chain stays verifiable by reading the archives (oldest first) and then the live file.
caller_vs_random.Ledger and weekly_paper_scorecard.load_cvr_outcomes read the archives listed in
outcomes.rotation.json. The id index is kept as-is (it still holds every id, archived or live).

Crash safety: a journal (outcomes.rotation.pending.json) is written before the live file is replaced; if the
process dies between the replace and the manifest update, the next run (or the ledger reader) finishes it.

Usage:
  python3 cvr_rotate_outcomes.py            # rotate if something older than 7 days is still raw
  python3 cvr_rotate_outcomes.py --dry-run  # show what would move
  python3 cvr_rotate_outcomes.py --if-due   # rotate only if the last check is > 20 h old (used by the tick)
Never posts, trades or signs.
"""
from __future__ import annotations

import argparse, fcntl, gzip, hashlib, json, os, shutil, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

PT = timezone(timedelta(hours=-7))
ROOT = Path(os.environ.get("CVR_ROOT") or "/workspace/telegram/observations/caller_vs_random")
KEEP_DAYS = 7
MIN_ARCHIVE_BYTES = 32 * 1024 * 1024     # do not bother rotating less than 32 MB of old rows
CHECK_EVERY_S = 20 * 3600
MANIFEST = "outcomes.rotation.json"
PENDING = "outcomes.rotation.pending.json"
STAMP = "outcomes.rotation.stamp"
LIVE = "outcomes.jsonl"


def _now_iso():
    return datetime.now(PT).isoformat(timespec="seconds")


def _sha_file(path, opener=open):
    h = hashlib.sha256()
    with opener(path, "rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _fsync_dir(d):
    fd = os.open(str(d), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_json_atomic(path, obj):
    tmp = Path(str(path) + ".tmp")
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1)
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp, path)
    _fsync_dir(Path(path).parent)


def load_manifest(root=ROOT):
    p = Path(root) / MANIFEST
    if not p.exists():
        return {"archives": []}
    return json.loads(p.read_text())


def _first_prev_hash(path):
    with open(path, "rb") as f:
        for line in f:
            if line.strip():
                return json.loads(line).get("prev_hash")
    return None


def recover_pending(root=ROOT):
    """Finish or discard an interrupted rotation. Caller holds the outcomes ledger lock."""
    root = Path(root)
    pj = root / PENDING
    if not pj.exists():
        return None
    pend = json.loads(pj.read_text())
    live = root / LIVE
    man = load_manifest(root)
    names = [a["file"] for a in man.get("archives", [])]
    if pend["archive"]["file"] in names:
        pj.unlink(); return "already committed"
    st = live.stat()
    replaced = (st.st_ino == pend.get("new_inode")) or (
        _first_prev_hash(live) == pend["archive"]["last_hash"] and st.st_size <= pend["suffix_bytes"] + 64 * 1024 * 1024
        and _sha_prefix(live, pend["suffix_bytes"]) == pend["suffix_sha256"])
    if replaced:
        man.setdefault("archives", []).append(pend["archive"])
        man["updated_at"] = _now_iso()
        _write_json_atomic(root / MANIFEST, man)
        _set_index_off(root, live.stat().st_size if st.st_ino == pend.get("new_inode") else pend["suffix_bytes"])
        pj.unlink()
        return "committed pending rotation " + pend["archive"]["file"]
    # live file was never replaced: the archive (if written) is an unused duplicate of rows still in the live file
    for n in (pend["archive"]["file"], pend["archive"]["file"] + ".tmp", LIVE + ".rotate-tmp"):
        try:
            (root / n).unlink()
        except FileNotFoundError:
            pass
    pj.unlink()
    return "discarded unfinished rotation"


def _sha_prefix(path, nbytes):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        left = nbytes
        while left > 0:
            chunk = f.read(min(8 * 1024 * 1024, left))
            if not chunk:
                break
            h.update(chunk); left -= len(chunk)
    if left:
        return None
    return h.hexdigest()


def _set_index_off(root, off):
    """Point the sidecar id index at the end of the (new, shorter) live file without touching its ids."""
    import sqlite3
    idx = Path(root) / "outcomes.jsonl.idx.db"
    if not idx.exists():
        return
    con = sqlite3.connect(str(idx), timeout=60)
    try:
        con.execute("PRAGMA busy_timeout=60000")
        con.execute("INSERT OR REPLACE INTO kvs(k, v) VALUES('off', ?)", (str(int(off)),))
        con.commit()
        con.execute("PRAGMA wal_checkpoint(PASSIVE)")
    finally:
        con.close()


def find_split(live, cutoff_iso):
    """Byte offset of the first line whose written_at >= cutoff (0 if none older)."""
    off = 0
    with open(live, "rb") as f:
        for line in f:
            if not line.endswith(b"\n"):
                break                      # incomplete tail line: stop before it
            if line.strip():
                w = json.loads(line).get("written_at") or ""
                if w >= cutoff_iso:
                    return off
            off += len(line)
    return off


def rotate(root=ROOT, keep_days=KEEP_DAYS, dry_run=False, min_archive_bytes=MIN_ARCHIVE_BYTES, now=None):
    root = Path(root)
    live = root / LIVE
    lock_path = root / (LIVE + ".lock")
    now = now or datetime.now(PT)
    cutoff = (now - timedelta(days=keep_days)).isoformat(timespec="seconds")
    out = {"cutoff": cutoff, "dry_run": dry_run}
    with open(lock_path, "a") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            rec = recover_pending(root)
            if rec:
                out["recovery"] = rec
            if not live.exists():
                out["skipped"] = "no outcomes.jsonl"; return out
            split = find_split(live, cutoff)
            out["archive_bytes"] = split
            if split < min_archive_bytes:
                out["skipped"] = f"only {split} bytes older than cutoff (min {min_archive_bytes})"
                return out
            size_before = live.stat().st_size
            if dry_run:
                out["live_bytes_before"] = size_before
                out["live_bytes_after"] = size_before - split
                return out
            free = shutil.disk_usage(root).free
            if free < (size_before - split) + split // 4 + 1024 ** 3:
                out["skipped"] = f"not enough free disk ({free} bytes)"; return out
            stamp = now.strftime("%Y%m%d-%H%M%S")
            arc_name = f"outcomes.rotated-{stamp}.jsonl.gz"
            arc = root / arc_name
            arc_tmp = root / (arc_name + ".tmp")
            suffix_tmp = root / (LIVE + ".rotate-tmp")
            pre_sha, suf_sha = hashlib.sha256(), hashlib.sha256()
            rows_arc = rows_suf = 0
            last_hash = first_suffix_prev = None
            pre_carry = b""
            suf_carry = b""
            last_line_full = None
            with open(live, "rb") as src, gzip.open(arc_tmp, "wb", compresslevel=6) as gz, open(suffix_tmp, "wb") as dst:
                pos = 0
                while True:
                    chunk = src.read(8 * 1024 * 1024)
                    if not chunk:
                        break
                    start = pos
                    pos += len(chunk)
                    # split chunk at the boundary
                    if pos <= split:
                        a, b = chunk, b""
                    elif start >= split:
                        a, b = b"", chunk
                    else:
                        a, b = chunk[:split - start], chunk[split - start:]
                    if a:
                        gz.write(a); pre_sha.update(a); rows_arc += a.count(b"\n")
                        buf_all = pre_carry + a
                        cut = buf_all.rfind(b"\n")
                        if cut >= 0:
                            complete = buf_all[:cut]
                            ll = complete.rsplit(b"\n", 1)[-1]
                            if ll.strip():
                                last_line_full = ll
                            pre_carry = buf_all[cut + 1:]
                        else:
                            pre_carry = buf_all
                    if b:
                        dst.write(b); suf_sha.update(b); rows_suf += b.count(b"\n")
                        if first_suffix_prev is None:
                            suf_carry += b
                            if b"\n" in suf_carry:
                                fl = suf_carry.split(b"\n", 1)[0]
                                if fl.strip():
                                    first_suffix_prev = json.loads(fl).get("prev_hash")
                                else:
                                    first_suffix_prev = ""
                dst.flush(); os.fsync(dst.fileno())
            # verify the archive decompresses to the exact prefix and the chain links across the boundary
            if last_line_full is not None:
                last_hash = json.loads(last_line_full)["hash"]
            if _sha_file(arc_tmp, gzip.open) != pre_sha.hexdigest():
                raise RuntimeError("archive verification failed (sha mismatch)")
            if first_suffix_prev is not None and last_hash is not None and first_suffix_prev != last_hash:
                raise RuntimeError("chain does not link across the rotation boundary")
            if _sha_file(suffix_tmp) != suf_sha.hexdigest():
                raise RuntimeError("suffix verification failed")
            os.replace(arc_tmp, arc)
            _fsync_dir(root)
            entry = {"file": arc_name, "rows": rows_arc, "uncompressed_bytes": split,
                     "gz_bytes": arc.stat().st_size, "sha256_uncompressed": pre_sha.hexdigest(),
                     "last_hash": last_hash, "cutoff": cutoff, "rotated_at": _now_iso()}
            pend = {"archive": entry, "suffix_bytes": size_before - split, "suffix_sha256": suf_sha.hexdigest(),
                    "new_inode": suffix_tmp.stat().st_ino, "live_bytes_before": size_before}
            _write_json_atomic(root / PENDING, pend)
            # rows appended meanwhile are impossible: we hold the ledger lock that every append takes
            os.replace(suffix_tmp, live)
            _fsync_dir(root)
            man = load_manifest(root)
            man.setdefault("archives", []).append(entry)
            man["updated_at"] = _now_iso()
            man["keep_days"] = keep_days
            _write_json_atomic(root / MANIFEST, man)
            _set_index_off(root, live.stat().st_size)
            (root / PENDING).unlink()
            out.update(archive=arc_name, rows_archived=rows_arc, rows_live=rows_suf,
                       live_bytes_before=size_before, live_bytes_after=live.stat().st_size,
                       gz_bytes=entry["gz_bytes"])
            return out
        finally:
            try:
                (root / STAMP).write_text(_now_iso())
            except Exception:
                pass
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)


def maybe_rotate(root=ROOT):
    """Called from the collector tick: rotate at most about once a day; never raises."""
    try:
        st = Path(root) / STAMP
        if st.exists() and time.time() - st.stat().st_mtime < CHECK_EVERY_S:
            return None
        return rotate(root)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--if-due", action="store_true")
    ap.add_argument("--keep-days", type=float, default=KEEP_DAYS)
    ap.add_argument("--root", default=str(ROOT))
    a = ap.parse_args(argv)
    if a.if_due:
        print(json.dumps(maybe_rotate(Path(a.root)), indent=1)); return
    print(json.dumps(rotate(Path(a.root), keep_days=a.keep_days, dry_run=a.dry_run), indent=1))


if __name__ == "__main__":
    main()
