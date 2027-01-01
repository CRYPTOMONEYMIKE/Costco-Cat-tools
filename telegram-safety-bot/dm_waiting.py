#!/usr/bin/env python3
"""One shared per-user "waiting for your answer" state for DM prompts (Dec 29 2026).

Bag Watch and the guided /tools (guided_tools.py) both ask a question in DM and take the member's next message as the
answer. They share this one state so the MOST RECENT prompt gets the next message and no tool can capture a reply
meant for another. In memory only (nothing written to disk), monotonic clock, swept regularly, hard-capped.
"""
import threading
import time

CLOCK = time.monotonic
MAX_ENTRIES = 20000
SWEEP_EVERY = 60.0
_state = {}
_taken = {}   # uid -> last consumed (key, expiry), so a tool can restore it
_meta = {"swept": 0.0}
_lock = threading.Lock()


def _sweep_locked(now):
    if now - _meta["swept"] < SWEEP_EVERY and len(_state) < MAX_ENTRIES:
        return
    _meta["swept"] = now
    for k in [k for k, v in _state.items() if v[1] <= now]:
        _state.pop(k, None)
    if len(_state) >= MAX_ENTRIES:
        for k in sorted(_state, key=lambda k: _state[k][1])[:len(_state) - MAX_ENTRIES + 1]:
            _state.pop(k, None)


def set_waiting(uid, key, seconds):
    """This member's next DM goes to <key> (replaces any other tool's pending prompt)."""
    now = CLOCK()
    with _lock:
        _sweep_locked(now)
        _state[int(uid)] = (str(key), now + float(seconds))


def current(uid):
    now = CLOCK()
    with _lock:
        v = _state.get(int(uid))
        if not v:
            return None
        if v[1] <= now:
            _state.pop(int(uid), None)
            return None
        return v[0]


def take(uid, key):
    """Consume the pending prompt if it belongs to <key>. Returns True if it did."""
    now = CLOCK()
    with _lock:
        v = _state.get(int(uid))
        if v and v[0] == key and v[1] > now:
            _state.pop(int(uid), None)
            if len(_taken) >= MAX_ENTRIES:
                _taken.clear()
            _taken[int(uid)] = v
            return True
        return False


def restore(uid, key, seconds=None):
    """Put back the prompt take() consumed in THIS request (cooldown / busy), with its original expiry.
    Review fixes: only a prompt consumed by the current request can come back (the router calls end_take() before a
    direct command and after every tool run), nothing new is ever created, a newer prompt always wins, and the entry
    cap is enforced. "seconds" is ignored (kept for callers)."""
    now = CLOCK()
    with _lock:
        old = _taken.pop(int(uid), None)
        if not old or old[0] != key or old[1] <= now:
            return False
        if int(uid) in _state and _state[int(uid)][1] > now:
            return False
        _sweep_locked(now)
        _state[int(uid)] = old
        return True


def end_take(uid):
    """Forget the consumed prompt once the request that consumed it is finished (or before a direct command)."""
    with _lock:
        _taken.pop(int(uid), None)


def clear(uid, key=None):
    with _lock:
        v = _state.get(int(uid))
        if v and (key is None or v[0] == key):
            _state.pop(int(uid), None)


def size():
    with _lock:
        return len(_state)
