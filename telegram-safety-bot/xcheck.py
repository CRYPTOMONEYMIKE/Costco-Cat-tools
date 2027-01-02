#!/usr/bin/env python3
"""/xcheck <@handle> for the Costco Cat Telegram group (added Dec 24 2026, Phase 1 of the X CA Receipt Vault).

Free tier: shows the account's archived CA history from the Receipt Vault (/workspace/tools/x-ca-vault) and how each
token turned out (DexScreener + RugCheck snapshots), plus a note that the Deleted-Receipt Vault and username-change
history are holder features.

Live X reads use the same queue pattern as /caller (no public embed endpoint, which returns HTTP 429):
  bot side   /xcheck @handle -> reply from the vault right away, and queue a live read unless one finished recently.
             tick() (every poll loop) feeds saved scanner files into the vault every feed_interval_minutes, and posts
             the refreshed result in the same thread once the agent side has ingested the live posts.
  agent side python3 xcheck.py pending           -> queued handles + the exact x.search_posts_all queries to run,
                                                   plus the archived tweet ids to verify for deletions
             python3 xcheck.py ingest HANDLE FILE [--truncated]
                                                -> FILE = saved X search JSON; archives CA posts, verifies deletions
                                                   only when the read was complete, marks the request ready
             python3 xcheck.py status | feed | enable <off|admins|public>
Config: config.json -> "xcheck" (mode off|admins|public, ...).  State: ./xcheck/
Read-only: never posts anywhere except the reply/refresh in the requesting thread, never signs, never asks for keys.
"""
import datetime
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
VAULT_DIR = os.environ.get("X_CA_VAULT_DIR") or "/workspace/tools/x-ca-vault"
if VAULT_DIR not in sys.path:
    sys.path.insert(0, VAULT_DIR)
import vault  # noqa: E402
import feed_scanners  # noqa: E402

CFG_PATH = os.path.join(HERE, "config.json")
STATE_DIR = os.environ.get("XCHECK_STATE_DIR") or os.path.join(HERE, "xcheck")
QUEUE = os.path.join(STATE_DIR, "requests.jsonl")
POSTS_DIR = os.path.join(STATE_DIR, "posts")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 30, "live_grade": True, "live_reads": True,
            "history_days": 30, "refresh_after_hours": 6, "request_timeout_hours": 6, "max_queue": 25,
            "feed_interval_minutes": 15, "quiet_hours_pt": [0, 6]}
FOOTER_HINT = "Usage: /xcheck @handle   (example: /xcheck @SomeCaller)"
PT = datetime.timezone(datetime.timedelta(hours=-7))
_cool = {}
_lock = threading.RLock()
_last_feed = {"at": 0.0}
SYNC = False          # tests set True to run inline


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("xcheck") or {})
    except Exception as e:
        sys.stderr.write("xcheck config read failed: %s\n" % type(e).__name__)
    return c


def handles(cmd):
    return cmd == "xcheck"


def _cooldown(key, seconds):
    now = time.time()
    with _lock:
        if now - _cool.get(key, 0) < seconds:
            return True
        _cool[key] = now
    return False


def in_quiet(c=None, ts=None):
    c = c or cfg()
    a, b = c.get("quiet_hours_pt", [0, 6])
    h = datetime.datetime.fromtimestamp(ts if ts is not None else time.time(), PT).hour
    if a == b:
        return False
    return a <= h < b if a < b else (h >= a or h < b)


# ------------------------------------------------------------------ queue
def read_queue():
    out = []
    try:
        with open(QUEUE, encoding="utf-8") as f:
            for ln in f:
                ln = ln.strip()
                if ln:
                    try:
                        out.append(json.loads(ln))
                    except ValueError:
                        pass
    except FileNotFoundError:
        pass
    return out


def write_queue(rows):
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = QUEUE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    os.replace(tmp, QUEUE)


def _recent_live_read(conn, handle, hours):
    row = conn.execute("SELECT MAX(checked_at) FROM timeline_checks WHERE username=? COLLATE NOCASE", (handle,)).fetchone()
    if not row or not row[0]:
        return False
    return vault._age_seconds(row[0]) < hours * 3600


def enqueue(handle, msg, thread_id):
    """Queue a live read for handle unless one is already waiting. Returns True if queued or already waiting."""
    with _lock:
        rows = read_queue()
        for r in rows:
            if r["handle"].lower() == handle.lower() and r["status"] in ("queued", "ready"):
                r.setdefault("also_reply", []).append({"message_id": msg["message_id"], "thread_id": thread_id})
                write_queue(rows)
                return True
        if len([r for r in rows if r["status"] == "queued"]) >= int(cfg().get("max_queue", 25)):
            return False
        rows.append({"id": "%d-%s" % (int(time.time()), msg["message_id"]), "handle": handle,
                     "message_id": msg["message_id"], "thread_id": thread_id, "queued_at": time.time(),
                     "status": "queued", "also_reply": []})
        # keep the file small: drop finished rows older than 7 days
        rows = [r for r in rows if r["status"] in ("queued", "ready") or time.time() - r.get("queued_at", 0) < 7 * 86400]
        write_queue(rows)
        return True


# ------------------------------------------------------------------ replies
def build_reply(handle, c=None, db_path=None, note=None):
    """Returns the free-tier reply text for a handle from the vault (no network except DexScreener/RugCheck grading)."""
    c = c or cfg()
    conn = vault.connect(db_path)
    try:
        hist = vault.account_history(handle, conn=conn, live_grade=bool(c.get("live_grade", True)))
    finally:
        conn.close()
    return vault.format_telegram(hist, tier="free", live_note=note)


def _work(B, msg, handle, c):
    tid = B.msg_thread(msg)
    note = None
    try:
        if c.get("live_reads", True):
            conn = vault.connect()
            try:
                fresh = _recent_live_read(conn, handle, float(c.get("refresh_after_hours", 6)))
            finally:
                conn.close()
            if fresh:
                note = "Live X posts for this account were read in the last %d hours." % int(c.get("refresh_after_hours", 6))
            elif enqueue(handle, msg, tid):
                note = ("\U0001F504 Live X read queued. If it finds newer CA posts, the updated result will be posted in this thread"
                        + (" after 6 AM PT." if in_quiet(c) else "."))
        text = build_reply(handle, c, note=note)
    except Exception as e:
        try:
            B.log("xcheck_error", error="%s: %s" % (type(e).__name__, e))
        except Exception:
            sys.stderr.write("xcheck: could not log error\n")
        text = "\U0001F9FE Couldn't finish the X CA history check for @%s. Please try again later." % handle
    try:
        B.send(text, "command:/xcheck:result", reply_to=msg["message_id"], thread=tid)
    except Exception as e:
        try:
            B.log("xcheck_send_error", error="%s: %s" % (type(e).__name__, e))
        except Exception:
            sys.stderr.write("xcheck: could not log send error\n")


def usage_text():
    return ("\U0001F9FE X CA History (/xcheck)\n\nType /xcheck followed by an X handle.\n"
            "Example: /xcheck @SomeCaller\n\nIt shows the contract addresses that account posted and how those tokens "
            "turned out. \U0001F512 Holders also unlock deleted CA posts and username-change history.\n\n"
            "Research aid only. NFA \u00B7 DYOR. Not affiliated with Costco Wholesale.")


def on_command(B, st, msg, rest):
    """Called from bot.handle_command for /xcheck. True = handled. False = behave as if the command doesn't exist."""
    c = cfg()
    mode = str(c.get("mode", "off")).lower()
    if mode == "off":
        return False
    if mode == "admins" and not B.is_privileged(msg):
        return False
    tid = B.msg_thread(msg)
    uid = (msg.get("from") or {}).get("id") or 0
    parts = (rest or "").split()
    if not parts:   # bare /xcheck (e.g. from the /tools menu button) -> how to use it
        if not _cooldown("usage:%s" % uid, 30):
            markup = {"inline_keyboard": [[{"text": "\U0001F4CB Copy /xcheck @", "copy_text": {"text": "/xcheck @"}}]]}
            try:
                B.send(usage_text(), "command:/xcheck:usage", reply_to=msg["message_id"], thread=tid, reply_markup=markup)
            except TypeError:
                B.send(usage_text(), "command:/xcheck:usage", reply_to=msg["message_id"], thread=tid)
        return True
    handle = vault.normalize_handle(parts[0]) if len(parts) == 1 else None
    if not handle:
        if not _cooldown("usage:%s" % uid, 30):
            B.send("\U0001F9FE " + FOOTER_HINT + "\nShows the contract addresses an X account posted and how those tokens turned out.",
                   "command:/xcheck:usage", reply_to=msg["message_id"], thread=tid)
        return True
    if _cooldown("user:%s" % uid, float(c.get("user_cooldown_seconds", 30))) and not B.is_privileged(msg):
        return True
    B.send("\U0001F9FE Checking the X CA history for @%s\u2026" % handle, "command:/xcheck:ack",
           reply_to=msg["message_id"], thread=tid)
    if SYNC:
        _work(B, msg, handle, c)
    else:
        threading.Thread(target=_work, args=(B, msg, handle, c), daemon=True).start()
    return True



def on_menu_callback(B, cb):
    """Tap on the /tools menu 'X CA History' button: answer the tap and post how to use /xcheck in the same topic."""
    try:
        B.act("answerCallbackQuery", "xcheck_menu_ack", callback_query_id=cb.get("id"),
              text="Type /xcheck @handle to check an X account")
    except Exception:
        sys.stderr.write("xcheck: could not answer menu tap\n")
    c = cfg()
    mode = str(c.get("mode", "off")).lower()
    msg = cb.get("message") or {}
    if mode == "off" or (mode == "admins" and not B.is_privileged({"from": cb.get("from") or {}})):
        return False
    uid = (cb.get("from") or {}).get("id") or 0
    if _cooldown("menu:%s" % uid, 20):
        return True
    tid = B.msg_thread(msg) if msg else None
    markup = {"inline_keyboard": [[{"text": "📋 Copy /xcheck @", "copy_text": {"text": "/xcheck @"}}]]}
    B.send(usage_text(), "command:/xcheck:menu", reply_to=msg.get("message_id"), thread=tid, reply_markup=markup)
    return True


def tick(B):
    """Every poll loop: feed saved scanner files into the vault (throttled), post finished live reads, expire stale ones."""
    c = cfg()
    if str(c.get("mode", "off")).lower() == "off":
        return
    now = time.time()
    if now - _last_feed["at"] >= float(c.get("feed_interval_minutes", 15)) * 60:
        _last_feed["at"] = now
        try:
            feed_scanners.run()
        except Exception as e:
            try:
                B.log("xcheck_feed_error", error="%s: %s" % (type(e).__name__, e))
            except Exception:
                sys.stderr.write("xcheck: feed error\n")
    try:
        with _lock:
            rows = read_queue()
            changed = False
            for r in rows:
                if r["status"] == "queued" and now - r["queued_at"] > float(c.get("request_timeout_hours", 6)) * 3600:
                    r["status"] = "expired"
                    changed = True
                elif r["status"] == "ready":
                    if in_quiet(c):
                        continue
                    text = r.get("result_text") or build_reply(r["handle"], c)
                    targets = [{"message_id": r["message_id"], "thread_id": r["thread_id"]}] + list(r.get("also_reply") or [])
                    for t in targets:
                        try:
                            B.send(text, "command:/xcheck:live", reply_to=t["message_id"], thread=t["thread_id"])
                        except Exception as e:
                            B.log("xcheck_live_send_error", error="%s: %s" % (type(e).__name__, e))
                    r["status"] = "sent"
                    r["sent_at"] = now
                    changed = True
            if changed:
                write_queue(rows)
    except Exception as e:
        try:
            B.log("xcheck_tick_error", error="%s: %s" % (type(e).__name__, e))
        except Exception:
            sys.stderr.write("xcheck: tick error\n")


# ------------------------------------------------------------------ agent-side CLI
PAGINATE = ("follow meta.next_token (pagination_token) until there is none or the page cap is hit; every page is one read. "
            "If a next_token is left at the cap, ingest with --truncated. Save all pages merged as one JSON list (or {'data':[...]}).")


def x_queries(handle, days):
    start = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return [{"tool": "x.search_posts_all", "query": "from:%s -is:retweet" % handle, "start_time": start,
             "max_results": 100, "post.fields": "created_at,entities,note_tweet,author_id", "paginate": PAGINATE,
             "max_pages": 3}]


def load_posts(path):
    payload = feed_scanners._load(path)
    tweets, _ = feed_scanners.normalize(payload)
    meta_more = False
    if isinstance(payload, dict) and (payload.get("meta") or {}).get("next_token"):
        meta_more = True
    return tweets, meta_more


def _ts(iso):
    if not iso:
        return None
    try:
        return datetime.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def ingest(handle, path, truncated=False, db_path=None):
    handle = vault.normalize_handle(handle)
    tweets, meta_more = load_posts(path)
    tweets = [t for t in tweets if not t.get("username") or t.get("username").lower() == handle.lower()]
    conn = vault.connect(db_path)
    try:
        vault.apply_timeline(handle, tweets, complete=False, conn=conn)   # archive what is live; never delete on partial
        _, rows = vault._receipts_for(conn, handle)
        live_ids = {str(t.get("id") or t.get("id_str")) for t in tweets}
        # Window searched = [start_time, now]. Compare real times, not strings (X mixes "...:00Z" and "...:00.000Z").
        start_iso = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(
            days=int(cfg().get("history_days", 30)))).strftime("%Y-%m-%dT%H:%M:%SZ")
        window_start = _ts(start_iso)
        complete = (not truncated) and (not meta_more)
        newly_deleted = []
        if complete:
            for r in rows:
                ct = _ts(r["tweet_created_at"])
                if (r["status"] == "active" and r["tweet_id"] not in live_ids and ct is not None
                        and ct >= window_start):
                    newly_deleted.append(r["tweet_id"])
            if newly_deleted:
                vault.apply_id_lookup({tid: False for tid in newly_deleted}, conn=conn)
        os.makedirs(POSTS_DIR, exist_ok=True)
        with open(os.path.join(POSTS_DIR, handle.lower() + ".json"), "w", encoding="utf-8") as f:
            json.dump(tweets, f)
        n_ca = sum(1 for t in tweets if vault.extract_cas((t.get("text") or "") + " " + " ".join(
            (u.get("expanded_url") or "") for u in ((t.get("entities") or {}).get("urls") or []) if isinstance(u, dict))))
        note = "\U0001F504 Live X read: %d recent posts, %d with a contract address%s." % (
            len(tweets), n_ca, "" if complete else " (partial read)")
        text = vault.format_telegram(vault.account_history(handle, conn=conn, live_grade=bool(cfg().get("live_grade", True))),
                                     tier="free", live_note=note)
    finally:
        conn.close()
    with _lock:
        q = read_queue()
        n = 0
        for r in q:
            if r["handle"].lower() == handle.lower() and r["status"] == "queued":
                r["status"] = "ready"
                r["result_text"] = "\U0001F195 Updated " + text
                r["ready_at"] = time.time()
                n += 1
        write_queue(q)
    return {"handle": handle, "live_posts": len(tweets), "with_ca": n_ca, "complete": complete,
            "newly_deleted": newly_deleted, "requests_ready": n}


def pending():
    c = cfg()
    rows = [r for r in read_queue() if r["status"] == "queued"]
    if in_quiet(c):
        return {"quiet_hours": True, "note": "no X reads during quiet hours PT", "pending": len(rows)}
    out, seen = [], set()
    conn = vault.connect()
    try:
        for r in rows:
            h = r["handle"]
            if h.lower() in seen:
                continue
            seen.add(h.lower())
            _, recs = vault._receipts_for(conn, h)
            out.append({"handle": h, "queries": x_queries(h, int(c.get("history_days", 30))),
                        "archived_tweet_ids_to_verify": [x["tweet_id"] for x in recs if x["status"] == "active"][:100],
                        "verify_note": "optional: look up these ids with the X connector get_posts_by_id; ids X does not return "
                                       "can be written as {\"<id>\": false} to vault.py verify. Never mark an id deleted if the lookup errored.",
                        "ingest": "python3 /workspace/telegram/xcheck.py ingest %s <saved_file>" % h})
    finally:
        conn.close()
    return out


def cli(a):
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if a[0] == "pending":
        print(json.dumps(pending(), indent=1))
    elif a[0] == "ingest":
        print(json.dumps(ingest(a[1], a[2], truncated=("--truncated" in a)), indent=1))
    elif a[0] == "feed":
        print(json.dumps(feed_scanners.run(scan_all=("--all" in a)), indent=1))
    elif a[0] == "status":
        rows = read_queue()
        print(json.dumps({"mode": cfg().get("mode"), "queued": len([r for r in rows if r["status"] == "queued"]),
                          "ready": len([r for r in rows if r["status"] == "ready"]),
                          "sent": len([r for r in rows if r["status"] == "sent"]), "vault": vault.stats()}, indent=1))
    elif a[0] == "enable":
        assert a[1] in ("off", "admins", "public")
        with open(CFG_PATH, encoding="utf-8") as f:
            conf = json.load(f)
        conf.setdefault("xcheck", {})["mode"] = a[1]
        tmp = CFG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(conf, f, indent=2, ensure_ascii=False)
        os.replace(tmp, CFG_PATH)
        print("ok", conf["xcheck"])
    else:
        print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(cli(sys.argv[1:]))
