#!/usr/bin/env python3
"""Small shared helpers for the guided /tools modules (Dec 29 2026): replies, secret-paste deletion, per-user cooldown,
and a bounded job counter so a burst of requests can't pile up unlimited worker threads."""
import re
import sys
import threading
import time


class Jobs:
    """At most max_running checks at once and at most max_waiting more queued; beyond that callers get 'busy'."""

    def __init__(self, max_running=2, max_waiting=4):
        self._run = threading.BoundedSemaphore(max_running)
        self._lock = threading.Lock()
        self._open = 0
        self._cap = max_running + max_waiting

    def try_start(self, target, args, sync=False):
        with self._lock:
            if self._open >= self._cap:
                return False
            self._open += 1

        def job():
            try:
                with self._run:
                    target(*args)
            finally:
                with self._lock:
                    self._open -= 1
        if sync:
            job()
            return True
        try:
            threading.Thread(target=job, daemon=True).start()
        except Exception:  # noqa: BLE001 - e.g. can't start new thread: give the slot back
            with self._lock:
                self._open -= 1
            return False
        return True


class Cooldown:
    def __init__(self):
        self._d = {}
        self._lock = threading.Lock()

    def hit(self, key, seconds):
        now = time.monotonic()
        with self._lock:
            if now - self._d.get(key, -1e9) < seconds:
                return True
            self._d[key] = now
            if len(self._d) > 5000:
                for k in sorted(self._d, key=self._d.get)[:2500]:
                    self._d.pop(k, None)
        return False

    def clear(self):
        with self._lock:
            self._d.clear()


def cmd_re(names):
    """Matches '/name', '/name@bot', then ANY following text (punctuation included), like the bot's command parser."""
    return re.compile(r"(?i)^\s*/(?:%s)(?:@\w+)?(?![A-Za-z0-9_])" % "|".join(re.escape(n) for n in names))


def send(B, msg, text, private, why, reply=True, markup=None):
    if private:
        return B.send(text, why, chat_id=(msg.get("chat") or {}).get("id"), reply_markup=markup)
    return B.send(text, why, reply_to=msg.get("message_id") if reply else None, thread=B.msg_thread(msg), reply_markup=markup)


def delete(B, msg, private, why):
    """Delete a pasted secret. Returns True only when Telegram confirmed the deletion (or it was a DRY_RUN
    simulation), False otherwise (Dec 30 2026, Transaction Explainer review issue 6). Callers may ignore the result."""
    try:
        chat_id = (msg.get("chat") or {}).get("id") if private else B.CHAT_ID
        if getattr(B, "DRY_RUN", False):
            B.log("WOULD_deleteMessage", why=why, message_id=msg.get("message_id"))
            return True
        res = B.act("deleteMessage", why, chat_id=chat_id, message_id=int(msg.get("message_id")))
        if not (res and res.get("ok")):
            B.log("secret_delete_failed", why=why)
            return False
        return True
    except Exception:  # noqa: BLE001
        sys.stderr.write("%s: could not delete secret paste\n" % why)
        return False
