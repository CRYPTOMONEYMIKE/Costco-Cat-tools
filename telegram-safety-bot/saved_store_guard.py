#!/usr/bin/env python3
"""Shared saved-state helpers for the Dec 30 2026 personal Costco Cat tools.

Review fixes for the medium tools round:
- a store is empty only when the file is missing; any other read error keeps a copy and refuses writes
- saves flush and fsync before the atomic replace, and keep mode 0600
- read-modify-write happens under one thread lock plus a file lock, so concurrent commands and a second process cannot lose entries
- global caps on stored users and store size
"""
import contextlib
import threading
import fcntl
import json
import os
import shutil
import sys
import time
import tempfile

MAX_USERS = 20000
MAX_STORE_BYTES = 5 * 1024 * 1024


class StoreError(Exception):
    """The saved file exists but could not be read safely. Writes are refused."""


class StoreFull(Exception):
    """The store reached its user or size limit."""


MAX_CORRUPT_COPIES = 3


def keep_corrupt(path, label, why):
    # v3 N3: one copy per distinct corrupt content (named by its hash), at most MAX_CORRUPT_COPIES kept,
    # and the log says whether a copy was actually saved (same approach as My Holdings).
    import glob
    import hashlib
    kept = False
    try:
        with open(path, "rb") as cf:
            digest = hashlib.sha256(cf.read()).hexdigest()[:16]
        dst = "%s.corrupt-%s" % (path, digest)
        existing = glob.glob(glob.escape(path) + ".corrupt-*")
        if os.path.exists(dst):
            kept = True
        elif len(existing) < MAX_CORRUPT_COPIES:
            shutil.copy2(path, dst)
            os.chmod(dst, 0o600)
            kept = True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("%s could not keep corrupt copy: %s\n" % (label, type(e).__name__))
    sys.stderr.write("%s store unreadable (%s); writes refused, %s\n" % (
        label, why, "copy kept" if kept else "NO copy kept"))


def _check_entry(value, kind, label):
    """v3 N2: a present user entry of the wrong type is never treated as empty (the next write would replace it)."""
    if not isinstance(value, kind):
        sys.stderr.write("%s user entry has the wrong type; refused\n" % label)
        raise StoreError("bad_user_entry")
    return value


def load(path, label):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except Exception as e:  # noqa: BLE001
        keep_corrupt(path, label, type(e).__name__)
        raise StoreError(type(e).__name__) from None
    if not isinstance(data, dict):
        keep_corrupt(path, label, "not_a_dict")
        raise StoreError("not_a_dict")
    return data


def serialize(data):
    """v3 N4: the exact text written to disk, so the size check measures the real file."""
    return json.dumps(data, indent=2, sort_keys=True) + "\n"


def save(path, data, prefix, text=None):
    folder = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(prefix=prefix, dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text if text is not None else serialize(data))
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


@contextlib.contextmanager
def locked(path, thread_lock):
    held = getattr(_LOCAL, "held", None)
    if held is not None and held[0] == path:
        yield
        return
    with thread_lock:
        fd = os.open(path + ".lock", os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)


def read_user(path, thread_lock, label, uid, kind):
    if _ensure_held(path, thread_lock):
        data = load(path, label)
    else:
        with locked(path, thread_lock):
            data = load(path, label)
    key = str(uid)
    if key not in data:
        return kind()
    return _check_entry(data[key], kind, label)


def write_user(path, thread_lock, label, prefix, uid, value):
    update_user(path, thread_lock, label, prefix, uid, lambda _old: (value, None),
                dict if isinstance(value, dict) else list)


def update_user(path, thread_lock, label, prefix, uid, fn, kind):
    """fn(current) -> (new_value, result). new_value None means no write."""
    with locked(path, thread_lock):
        data = load(path, label)
        key = str(uid)
        if key in data:
            current = _check_entry(data[key], kind, label)
        else:
            current = kind()
        if kind is list:
            current = [dict(r) if isinstance(r, dict) else r for r in current]
        else:
            current = dict(current)
        new_value, result = fn(current)
        if new_value is None:
            return result
        if new_value:
            if key not in data and len(data) >= MAX_USERS:
                raise StoreFull("users")
            data[key] = new_value
        else:
            data.pop(key, None)
        text = serialize(data)
        size = len(text.encode("utf-8"))
        if size > MAX_STORE_BYTES:
            # v3 N4: removals and clears that shrink an oversized store are always allowed.
            try:
                before = os.path.getsize(path)
            except OSError:
                before = 0
            if size >= before:
                raise StoreFull("bytes")
        save(path, data, prefix, text)
        return result


_LOCAL = threading.local()


def begin_mutation():
    """Hold the store lock from the first read of a mutating command until the command ends."""
    _LOCAL.mutate = True
    _LOCAL.held = None


def end_mutation():
    held = getattr(_LOCAL, "held", None)
    _LOCAL.mutate = False
    _LOCAL.held = None
    if held is not None:
        held[1].__exit__(None, None, None)


def _held_for(path):
    held = getattr(_LOCAL, "held", None)
    return held is not None and held[0] == path


def _ensure_held(path, thread_lock):
    if not getattr(_LOCAL, "mutate", False):
        return False
    held = getattr(_LOCAL, "held", None)
    if held is None:
        cm = locked(path, thread_lock)
        cm.__enter__()
        _LOCAL.held = (path, cm)
        return True
    return held[0] == path
