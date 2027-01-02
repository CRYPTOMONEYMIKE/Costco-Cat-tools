#!/usr/bin/env python3
"""Dec 17 2026 lock fix: read-only process/file-descriptor guard for the pre-pump system and caller_vs_random.

Detects the Dec 17 failure modes that pid files and heartbeats missed:
  * more than one copy of watchdog_loop.sh, run.sh (supervisor), collector.py run, stream_watch.py run,
    or caller_vs_random.py run;
  * a daemon holding a DELETED database file open, or holding a different inode than the file now on disk
    (split database: the daemon writes one file while status/watchdog read another);
  * a daemon running without its single-instance lock (started before the lock fix).
Never writes, starts, stops or signals anything. Prints one line per problem prefixed 'proc-guard:'.
Usage: proc_guard.py prepump | cvr | all      exit 0 = clean, 1 = problem found, 2 = guard error.
"""
import os, sys
from pathlib import Path

TG = Path("/workspace/telegram")
PP = TG / "prepump_system"
CVR = TG / "observations" / "caller_vs_random"

def _procs():
    out = []
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            args = [a.decode(errors="replace") for a in (d / "cmdline").read_bytes().split(b"\0") if a]
            cwd = os.readlink(d / "cwd")
        except Exception:
            continue
        if args:
            out.append((int(d.name), args, cwd))
    return out

def _base(a):
    return Path(a).name

def _is_bash(args):
    return _base(args[0]) in ("bash", "sh", "dash")

def find(kind, procs=None):
    procs = procs if procs is not None else _procs()
    hits = []
    for pid, args, cwd in procs:
        if kind == "watchdog_loop" and _is_bash(args) and len(args) >= 2 and _base(args[1]) == "watchdog_loop.sh" and cwd == str(PP):
            hits.append(pid)
        elif kind == "supervisor" and _is_bash(args) and len(args) >= 2 and args[1] in ("./run.sh", str(PP / "run.sh")) and cwd == str(PP):
            hits.append(pid)
        elif kind == "collector" and "python" in _base(args[0]) and len(args) >= 3 and _base(args[1]) == "collector.py" and args[2] == "run" and cwd == str(PP):
            hits.append(pid)
        elif kind == "stream_watch" and "python" in _base(args[0]) and len(args) >= 3 and _base(args[1]) == "stream_watch.py" and args[2] == "run" and cwd == str(PP):
            hits.append(pid)
        elif kind == "cvr" and "python" in _base(args[0]) and len(args) >= 3 and _base(args[1]) == "caller_vs_random.py" and args[2] == "run":
            hits.append(pid)
    return sorted(hits)

def deleted_or_split_fds(pid, paths):
    """Return problems for fds of pid that point at a deleted file, or at an inode different from the path on disk."""
    probs = []
    want = {str(p) for p in paths}
    try:
        fds = list(Path(f"/proc/{pid}/fd").iterdir())
    except Exception as e:
        return [f"cannot read /proc/{pid}/fd: {e}"]
    for fd in fds:
        try:
            tgt = os.readlink(fd)
        except Exception:
            continue
        deleted = tgt.endswith(" (deleted)")
        clean = tgt[:-10] if deleted else tgt
        # match the path itself, or a renamed/moved copy of it (same directory, name starts with the db name)
        match = None
        for w in want:
            nm = Path(clean).name
            if clean == w or (Path(clean).parent == Path(w).parent and nm.startswith(Path(w).name)
                              and nm[len(Path(w).name):] not in ("-wal", "-shm", "-journal", ".idx.db", ".idx.db-wal", ".idx.db-shm", ".lock")):
                match = w; break
        if match is None:
            continue
        if clean != match and not deleted:
            probs.append(f"pid {pid} holds {match} open under a different name: {clean} (fd {fd.name}) - file was moved/renamed")
            continue
        clean = match
        if deleted:
            probs.append(f"pid {pid} holds DELETED file open: {clean} (fd {fd.name})")
            continue
        try:
            fd_ino = os.stat(fd).st_ino
            disk_ino = os.stat(clean).st_ino
            if fd_ino != disk_ino:
                probs.append(f"pid {pid} has {clean} open as inode {fd_ino} but the file on disk is inode {disk_ino} (split database)")
        except FileNotFoundError:
            probs.append(f"pid {pid} holds {clean} open but that path no longer exists on disk")
        except Exception:
            pass
    return probs

def holds_lock(pid, lock_path):
    """True if pid has lock_path open (necessary, not sufficient, for holding the flock)."""
    try:
        for fd in Path(f"/proc/{pid}/fd").iterdir():
            try:
                if os.readlink(fd) == str(lock_path):
                    return True
            except Exception:
                pass
    except Exception:
        pass
    return False

def check(scope="all"):
    procs = _procs()
    problems = []
    summary = []
    groups = []
    if scope in ("prepump", "all"):
        groups += [("watchdog_loop", 1), ("supervisor", 1), ("collector", 1), ("stream_watch", 1)]
    if scope in ("cvr", "all"):
        groups += [("cvr", 1)]
    found = {}
    for kind, _ in groups:
        pids = find(kind, procs)
        found[kind] = pids
        summary.append(f"{kind}={len(pids)}")
        if len(pids) > 1:
            problems.append(f"DUPLICATE {kind}: {len(pids)} processes {pids}")
        if len(pids) == 0:
            problems.append(f"{kind} is not running")
    db_paths = [PP / "data" / "state.db", PP / "data" / "state.db-wal", PP / "data" / "state.db-shm"]
    for kind in ("collector", "stream_watch"):
        for pid in found.get(kind, []):
            problems += deleted_or_split_fds(pid, db_paths)
    for pid in found.get("cvr", []):
        problems += deleted_or_split_fds(pid, [CVR / "outcomes.jsonl.idx.db", CVR / "outcomes.jsonl.idx.db-wal", CVR / "outcomes.jsonl.idx.db-shm",
                                               CVR / "samples.db", CVR / "samples.db-wal", CVR / "samples.db-shm", CVR / "outcomes.jsonl"])
    for pid in found.get("watchdog_loop", []):
        if not holds_lock(pid, PP / "data" / "watchdog_loop.lock"):
            problems.append(f"watchdog_loop pid {pid} does not hold data/watchdog_loop.lock (started before the lock fix?)")
    for pid in found.get("cvr", []):
        if not holds_lock(pid, CVR / "run.lock"):
            problems.append(f"caller_vs_random run pid {pid} does not hold run.lock (started before the lock fix?)")
    # stray files literally named '<db> (deleted)' in the data dirs (seen Dec 17)
    for d in (PP / "data", CVR):
        try:
            for f in d.iterdir():
                if f.name.endswith(" (deleted)"):
                    problems.append(f"stray file {f}")
        except Exception:
            pass
    return problems, " ".join(summary)

if __name__ == "__main__":
    scope = sys.argv[1] if len(sys.argv) > 1 else "all"
    try:
        problems, summary = check(scope)
    except Exception as e:
        print(f"proc-guard: ERROR {type(e).__name__}: {e}")
        sys.exit(2)
    if problems:
        for p in problems:
            print("proc-guard: ATTENTION", p)
        print("proc-guard: counts", summary)
        sys.exit(1)
    print("proc-guard: OK", summary, "| no duplicates, no deleted/split database fds")
    sys.exit(0)
