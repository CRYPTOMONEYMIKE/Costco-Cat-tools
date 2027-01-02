#!/usr/bin/env python3
"""Shared locking, daily quota, and sequential Claude reviews. Never applies fixes."""
import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HOME_DIR = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("CLAUDE_REVIEW_WORKSPACE", "/workspace")).resolve()
STATE = HOME_DIR / "state"
ZONE = ZoneInfo("America/Whitehorse")
DAILY_CAP = 40  # raised from 20 for the Jan 2027 full audit (backup in backups/)

CENTRAL = [
    "kepler2_reviews",
    "costco_cat_tools/kepler2_reviews",
    "claude_review/inbox",
]

# Dated bundles follow the existing naming convention. The dedicated inbox
# accepts any .txt bundle, including one with a nonstandard name.
DATED = re.compile(r"(?:^|[_-])bundle(?:[_-].*)?(?:20\d{2}-\d{2}-\d{2}|20\d{6})", re.I)
REVIEW_NAME = re.compile(r"(?:^|[_-])(?:review[_-]bundle|review[_-]fixes[_-]bundle)(?:[_-]|\.txt$)", re.I)

EXCLUDED_DIRS = {
    "telegram", "node_modules", "observations", "__pycache__", "claude_review",
    "wix", "routine_reviews", "seo_push2_1223", "browser-cdp",
}


def say(message, error=False):
    print(message, file=sys.stderr if error else sys.stdout, flush=True)


def today():
    return datetime.now(ZONE).strftime("%Y-%m-%d")


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load(name, default):
    p = STATE / name
    if not p.exists():
        raise RuntimeError(f"Missing state file: {p}. Refusing to run without saved limits.")
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, type(default)):
        raise RuntimeError(f"Invalid state file: {p}")
    return data


def save(name, data):
    fd, tmp = tempfile.mkstemp(prefix=".state-", dir=STATE)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, STATE / name)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def output_for(bundle):
    return bundle.with_name(bundle.name[:-4] + ".review.md")


def has_review(bundle):
    p = output_for(bundle)
    return p.is_file() and not p.is_symlink() and p.stat().st_size > 0


def excluded_dir(name):
    n = name.lower()
    return name.startswith(".") or n in EXCLUDED_DIRS or "backup" in n


def within(path, parent):
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def validate(path):
    p = Path(path).expanduser()
    if p.is_symlink():
        raise ValueError(f"Refusing symlink bundle: {p}")
    p = p.resolve()
    live = (ROOT / "telegram").resolve()
    if within(p, live):
        raise ValueError(f"Refusing to write in the live bot folder: {p}")
    if p.suffix != ".txt" or not p.is_file() or not os.access(p, os.R_OK):
        raise ValueError(f"Not a readable .txt bundle: {p}")
    size = p.stat().st_size
    if size == 0 or size > 10_000_000:
        raise ValueError(f"Bundle must contain between 1 byte and 10 MB: {p}")
    out = output_for(p)
    if out.is_symlink() or (out.exists() and not out.is_file()):
        raise ValueError(f"Unsafe output path: {out}")
    return p


def discover():
    folders = {}

    def add(folder, inbox=False):
        if folder.is_dir() and not folder.is_symlink():
            resolved = folder.resolve()
            if within(resolved, (ROOT / "telegram").resolve()):
                return
            folders[folder] = folders.get(folder, False) or inbox

    def children(folder):
        if not folder.is_dir() or folder.is_symlink():
            return []
        return [
            p for p in sorted(folder.iterdir())
            if p.is_dir() and not p.is_symlink() and not excluded_dir(p.name)
        ]

    add(ROOT)
    for child in children(ROOT):
        add(child)
    for parent in [ROOT / "costco_cat_tools", ROOT / "review_fresh_2026-12-30"]:
        for child in children(parent):
            add(child)
    for tool in children(ROOT / "tools"):
        add(tool / "releases")
    for rel in CENTRAL:
        folder = (HOME_DIR / "inbox") if rel == "claude_review/inbox" else ROOT / rel
        add(folder, inbox=(rel == "claude_review/inbox"))

    found = set()
    for folder, inbox in folders.items():
        for p in folder.iterdir():
            n = p.name
            if n.startswith(".") or not n.endswith(".txt"):
                continue
            if p.is_symlink() or not p.is_file():
                continue
            lower = n.lower()
            if re.search(r"(?:^|[_-])(reply|response|summary|header|sha256)(?:[_-]|\.txt$)", lower):
                continue
            if inbox or DATED.search(n) or REVIEW_NAME.search(n):
                found.add(p.resolve())
    return sorted(found, key=lambda p: (p.stat().st_mtime, str(p)))


class Lock:
    def __init__(self, name):
        self.name = name
        self.file = None

    def acquire(self, blocking=False):
        fd = os.open(STATE / self.name, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
        self.file = os.fdopen(fd, "r+")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except BlockingIOError:
            self.file.close()
            self.file = None
            return False
        return True

    def release(self):
        if self.file is not None:
            self.file.close()
            self.file = None


def count_today(usage):
    count = usage.get(today(), 0)
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        raise RuntimeError("Invalid daily review count")
    return count


def update_queue(add=(), remove=()):
    lock = Lock("queue.lock")
    lock.acquire(blocking=True)
    try:
        q = load("queue.json", [])
        for p in remove:
            if str(p) in q:
                q.remove(str(p))
        for p in add:
            if str(p) not in q:
                q.append(str(p))
        save("queue.json", q)
        return q
    finally:
        lock.release()


def snapshot(path):
    """Called only while holding the shared review lock."""
    usage = load("usage.json", {})
    count = count_today(usage)
    if count >= DAILY_CAP:
        say(f"Daily cap reached ({count}/{DAILY_CAP}); remaining bundles stay pending.", error=True)
        return 75

    # Snapshot the bundle so the recorded hash matches exactly what Claude reads.
    with tempfile.TemporaryDirectory(prefix=".snapshot-", dir=STATE) as tmpdir:
        work = Path(tmpdir)
        snap = work / path.name
        shutil.copyfile(path, snap)
        before = digest(snap)
        usage[today()] = count + 1
        save("usage.json", usage)
        say(f"Reviewing {path} (daily attempt {count + 1}/{DAILY_CAP})")
        env = os.environ.copy()
        if ACTIVE_LOCK is None or ACTIVE_LOCK.file is None:
            raise RuntimeError("Review lock is not held")
        lockfd = ACTIVE_LOCK.file.fileno()
        proc = subprocess.Popen(
            ["/bin/bash", str(HOME_DIR / "review_bundle_core.sh"), str(snap)],
            env=env,
            pass_fds=(lockfd,),
            stdout=subprocess.DEVNULL,
            start_new_session=True,
        )
        try:
            rc = proc.wait()
        except BaseException:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
                proc.wait(timeout=10)
            except (ProcessLookupError, subprocess.TimeoutExpired):
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
            raise
        result = output_for(snap)
        if rc != 0 or not result.is_file() or result.stat().st_size == 0:
            say(f"Review failed: {path}", error=True)
            return rc or 1
        if not path.is_file() or digest(path) != before:
            say(f"Bundle changed during review; discard result and retry later: {path}", error=True)
            return 1

        out = output_for(path)
        if out.is_symlink() or (out.exists() and not out.is_file()):
            raise RuntimeError(f"Unsafe output path: {out}")
        fd, tmp = tempfile.mkstemp(prefix=".claude-review-", dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(result.read_bytes())
                f.flush()
                os.fsync(f.fileno())
            os.chmod(tmp, 0o644)
            os.replace(tmp, out)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

        completed = load("completed.json", {})
        completed[str(path)] = {
            "sha256": before,
            "reviewed_at": datetime.now(ZONE).isoformat(),
        }
        save("completed.json", completed)
        update_queue(remove=[path])
        say(f"Review saved: {out}")
        return 0


ACTIVE_LOCK = None


def pending_for(args):
    count_today(load("usage.json", {}))
    baseline = load("baseline.json", {})
    completed = load("completed.json", {})
    queue = load("queue.json", [])
    candidates = []
    explicit = set()

    for item in args.bundles:
        p = validate(item)
        explicit.add(p)
        candidates.append(p)

    if not args.bundles or args.also_scan:
        for item in queue:
            p = Path(item)
            if p.exists():
                explicit.add(p)
                candidates.append(p)
            else:
                say(f"Warning: queued bundle is missing: {p}", error=True)
        candidates.extend(discover())

    pending = []
    seen = set()
    for p in candidates:
        if p in seen:
            continue
        seen.add(p)
        try:
            p = validate(p)
        except ValueError as e:
            say(f"Warning: {e}", error=True)
            continue
        current = digest(p)
        if has_review(p):
            old = completed.get(str(p), {}).get("sha256")
            if old and old != current:
                say(f"Warning: {p} changed after its review. Create a new uniquely named bundle.", error=True)
            continue
        if p not in explicit and not args.include_backlog and baseline.get(str(p)) == current:
            continue
        pending.append(p)
    return pending


def defer_active_interrupt(signum, frame):
    raise KeyboardInterrupt


def main():
    global ACTIVE_LOCK
    parser = argparse.ArgumentParser(
        description="Review Costco Cat bundles with Claude, one at a time. Never applies fixes."
    )
    parser.add_argument("bundles", nargs="*", help="Specific .txt bundles; queued if another review is running")
    parser.add_argument("--dry-run", action="store_true", help="List pending bundles without calling Claude")
    parser.add_argument("--include-backlog", action="store_true", help="Also review old bundles excluded during setup")
    parser.add_argument("--also-scan", action="store_true", help="With specific bundles, also scan for other pending bundles")
    parser.add_argument("--single", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    STATE.mkdir(mode=0o700, exist_ok=True)
    if args.dry_run:
        pending = pending_for(args)
        for p in pending:
            say(f"Pending: {p}")
        say(f"{len(pending)} pending; {count_today(load('usage.json', {}))}/{DAILY_CAP} attempts used today ({today()}).")
        return 0

    requested = [validate(p) for p in args.bundles]
    if args.single and len(requested) != 1:
        parser.error("--single requires exactly one bundle")

    # Save explicit requests before taking the run lock, so concurrent builders
    # never lose a bundle submitted while another review is in progress.
    if requested:
        update_queue(add=[p for p in requested if not has_review(p)])

    ACTIVE_LOCK = Lock("review.lock")
    if not ACTIVE_LOCK.acquire():
        if requested:
            say("Another Claude review is running. Requested bundle(s) saved in the queue; run review_pending.sh later.")
            return 73
        say("Another Claude review is running. Exiting without starting a review.")
        return 73

    try:
        signal.signal(signal.SIGTERM, defer_active_interrupt)
        pending = pending_for(args)
        exit_code = 0
        for p in pending:
            if has_review(p):
                update_queue(remove=[p])
                continue
            completed = load("completed.json", {})
            current = digest(p)
            duplicate = None
            for old_path, record in completed.items():
                old = Path(old_path)
                if record.get("sha256") == current and has_review(old) and old.is_file() and digest(old) == current:
                    duplicate = old
                    break
            if duplicate is not None:
                out = output_for(p)
                fd, tmp = tempfile.mkstemp(prefix=".claude-review-", dir=p.parent)
                try:
                    with os.fdopen(fd, "wb") as f:
                        f.write(output_for(duplicate).read_bytes())
                    os.chmod(tmp, 0o644)
                    os.replace(tmp, out)
                finally:
                    if os.path.exists(tmp):
                        os.unlink(tmp)
                completed[str(p)] = {
                    "sha256": current,
                    "reviewed_at": datetime.now(ZONE).isoformat(),
                    "copied_from": str(duplicate),
                }
                save("completed.json", completed)
                update_queue(remove=[p])
                say(f"Copied identical bundle review from {output_for(duplicate)} to {out}")
                continue

            rc = snapshot(p)
            if rc != 0:
                say("Stopping. Remaining bundles are still pending.", error=True)
                return rc
        for p in requested:
            if has_review(p):
                update_queue(remove=[p])
                if p not in pending:
                    say(f"Already reviewed: {output_for(p)}")
        if not pending:
            say("No pending bundles.")
        return exit_code
    finally:
        ACTIVE_LOCK.release()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        say("Interrupted.", error=True)
        sys.exit(130)
    except Exception as exc:
        say(f"Error: {exc}", error=True)
        sys.exit(2)
