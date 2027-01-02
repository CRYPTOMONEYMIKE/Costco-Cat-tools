#!/usr/bin/env python3
"""Costco Cat X CA Receipt Vault ("CA Receipt Vault") - Phase 1 backend.

Keeps receipts of contract addresses (CAs) that X accounts posted, so a later check can show:
  * the account's CA history and how each token turned out (DexScreener + RugCheck),
  * CA posts that were archived earlier but are gone from X now (deleted receipts),
  * @username changes (tracked by the permanent numeric X user id).

Read-only research aid. Never posts, never signs, never asks for keys.

Library use (Red Flags / Launch Radar / Copycat Radar can feed spotted CA tweets):
    import sys; sys.path.insert(0, "/workspace/tools/x-ca-vault")
    import vault
    vault.ingest_tweet({"id": "123", "text": "...", "author_id": "42", "username": "someone",
                        "created_at": "2026-12-24T10:00:00Z"}, source="redflags")
    vault.ingest_x_payload(x_api_json, source="launch-radar")   # X API v2 {"data": [...], "includes": {"users": [...]}}

CLI:
    python3 vault.py init
    python3 vault.py ingest FILE [--source NAME]        # one tweet dict, a list, or an X API v2 payload
    python3 vault.py check @handle [--live] [--json]    # history + grading (+ live X timeline if --live)
    python3 vault.py timeline @handle FILE [--complete] # ingest a fetched timeline; --complete = FILE is the full timeline
    python3 vault.py verify RESULTS.json                # RESULTS = {"<tweet_id>": true|false|null} from per-id lookups
    python3 vault.py extract "text"
    python3 vault.py stats
    python3 vault.py export [--out FILE]                # static JSON snapshot (free view hides deletions)

Deleted detection safety: an archived tweet is only marked deleted with positive evidence
(a per-id lookup says it is gone, or a timeline fetch known to be complete does not contain it).
A partial timeline never marks anything deleted. If a tweet marked deleted shows up again, it goes back to active.
"""
import argparse
import datetime as dt
import json
import os
import re
import sqlite3
import sys

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.environ.get("X_CA_VAULT_DB") or os.path.join(HERE, "data", "receipt_vault.sqlite")
UA = {"User-Agent": "Mozilla/5.0 (compatible; CCATReceiptVault/1.0; read-only research)"}
DEX_URL = "https://api.dexscreener.com/latest/dex/tokens/{ca}"
RUGCHECK_URL = "https://api.rugcheck.xyz/v1/tokens/{ca}/report/summary"
SNAPSHOT_TTL_SECONDS = 6 * 3600

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    user_id      TEXT PRIMARY KEY,
    username     TEXT,
    display_name TEXT,
    first_seen   TEXT NOT NULL,
    last_seen    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_accounts_username ON accounts(username COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS username_history (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id  TEXT NOT NULL,
    username TEXT NOT NULL,
    seen_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_uname_hist_user ON username_history(user_id);
CREATE INDEX IF NOT EXISTS idx_uname_hist_name ON username_history(username COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS ca_receipts (
    tweet_id           TEXT PRIMARY KEY,
    user_id            TEXT,
    username_at_time   TEXT,
    tweet_text         TEXT,
    tweet_created_at   TEXT,
    extracted_cas      TEXT NOT NULL DEFAULT '[]',
    sources            TEXT NOT NULL DEFAULT '[]',
    first_archived_at  TEXT NOT NULL,
    last_verified_at   TEXT,
    status             TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'deleted')),
    deleted_detected_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_receipts_user ON ca_receipts(user_id);
CREATE INDEX IF NOT EXISTS idx_receipts_uname ON ca_receipts(username_at_time COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS token_snapshots (
    ca             TEXT PRIMARY KEY,
    chain          TEXT,
    symbol         TEXT,
    name           TEXT,
    peak_mcap      REAL,
    latest_mcap    REAL,
    liquidity_usd  REAL,
    rugcheck_score REAL,
    verdict        TEXT NOT NULL DEFAULT 'unknown' CHECK (verdict IN ('alive', 'dead', 'rugged', 'unknown')),
    details        TEXT,
    updated_at     TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS timeline_checks (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    TEXT,
    username   TEXT,
    checked_at TEXT NOT NULL,
    complete   INTEGER NOT NULL DEFAULT 0,
    live_count INTEGER NOT NULL DEFAULT 0
);
"""


def now_iso():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def connect(db_path=None):
    path = db_path or DEFAULT_DB
    if path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn


# ------------------------------------------------------------------ CA extraction
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_IDX = {c: i for i, c in enumerate(B58)}
EVM_RE = re.compile(r"(?<![0-9A-Za-z])0x[0-9a-fA-F]{40}(?![0-9A-Fa-f])")
SOL_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")
URL_RE = re.compile(
    r"(?i)(?:https?://)?(?:www\.)?"
    r"(?P<host>pump\.fun|dexscreener\.com|birdeye\.so|solscan\.io)"
    r"/(?P<path>[^\s\"'<>]+)")
DEX_CHAINS = {"solana", "ethereum", "base", "bsc", "arbitrum", "polygon", "avalanche", "optimism", "pulsechain",
              "tron", "sui", "ton", "blast", "linea", "mantle", "sonic", "hyperevm", "abstract", "berachain",
              "cronos", "fantom", "celo", "zksync", "scroll", "unichain", "aptos", "near", "sei", "worldchain"}


def b58decode(s):
    n = 0
    for ch in s:
        if ch not in _B58_IDX:
            raise ValueError("bad base58")
        n = n * 58 + _B58_IDX[ch]
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(s) - len(s.lstrip("1"))
    return b"\x00" * pad + raw


def is_solana_address(s):
    if not s or not (32 <= len(s) <= 44):
        return False
    try:
        return len(b58decode(s)) == 32
    except ValueError:
        return False


def _looks_like_word(s):
    return s.isalpha() and (s.islower() or s.istitle())


def _clean_url_part(p):
    return p.split("?")[0].split("#")[0].strip("/").rstrip(".,;:!)")


def extract_cas(text):
    """Return a de-duplicated list of {"ca", "chain", "via"} found in tweet text.

    chain: "solana" | "evm" | a DexScreener chain slug.
    via:   "text" | "pump.fun" | "dexscreener" | "solscan" | "birdeye".
    """
    text = text or ""
    found, seen = [], set()

    def add(ca, chain, via):
        key = ca.lower() if ca.lower().startswith("0x") else ca
        if key in seen:
            return
        seen.add(key)
        found.append({"ca": key, "chain": chain, "via": via})

    for m in URL_RE.finditer(text):
        host = m.group("host").lower()
        parts = [_clean_url_part(p) for p in m.group("path").split("/") if p]
        if not parts:
            continue
        if host == "pump.fun":
            cand = parts[1] if parts[0].lower() == "coin" and len(parts) > 1 else parts[0]
            if is_solana_address(cand):
                add(cand, "solana", "pump.fun")
        elif host == "dexscreener.com":
            if len(parts) >= 2 and parts[0].lower() in DEX_CHAINS:
                cand = parts[1]
                if cand.lower().startswith("0x") and EVM_RE.fullmatch(cand):
                    add(cand, parts[0].lower(), "dexscreener")
                elif is_solana_address(cand):
                    add(cand, parts[0].lower(), "dexscreener")
        elif host in ("solscan.io", "birdeye.so"):
            if len(parts) >= 2 and parts[0].lower() == "token":
                cand = parts[1]
                via = "solscan" if host == "solscan.io" else "birdeye"
                if cand.lower().startswith("0x") and EVM_RE.fullmatch(cand):
                    add(cand, "evm", via)
                elif is_solana_address(cand):
                    add(cand, "solana", via)

    for m in EVM_RE.finditer(text):
        add(m.group(0), "evm", "text")

    for m in SOL_RE.finditer(text):
        s = m.group(0)
        if _looks_like_word(s) or not is_solana_address(s):
            continue
        # real addresses almost always mix digits with upper and lower case; skips long plain words
        if not (re.search(r"\d", s) and re.search(r"[A-Z]", s) and re.search(r"[a-z]", s)):
            continue
        add(s, "solana", "text")
    return found


# ------------------------------------------------------------------ accounts
def normalize_handle(h):
    h = (h or "").strip()
    m = re.match(r"(?i)^(?:https?://)?(?:www\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})(?:[/?#].*)?$", h)
    if m:
        return m.group(1)
    h = h.lstrip("@").rstrip(".,!?")
    return h if re.fullmatch(r"[A-Za-z0-9_]{1,15}", h) else None


def _placeholder_id(username):
    return "u:" + (username or "").lower()


def observe_account(conn, user_id, username, display_name=None, seen_at=None):
    """Record an account sighting. Returns True if a username change was recorded."""
    seen_at = seen_at or now_iso()
    user_id = str(user_id)
    username = (username or "").lstrip("@") or None
    row = conn.execute("SELECT * FROM accounts WHERE user_id=?", (user_id,)).fetchone()
    changed = False
    if row is None:
        conn.execute("INSERT INTO accounts(user_id, username, display_name, first_seen, last_seen) VALUES (?,?,?,?,?)",
                     (user_id, username, display_name, seen_at, seen_at))
        if username:
            conn.execute("INSERT INTO username_history(user_id, username, seen_at) VALUES (?,?,?)",
                         (user_id, username, seen_at))
    else:
        old = row["username"]
        if username and (not old or username.lower() != old.lower()):
            changed = bool(old)
            conn.execute("INSERT INTO username_history(user_id, username, seen_at) VALUES (?,?,?)",
                         (user_id, username, seen_at))
        conn.execute("UPDATE accounts SET username=COALESCE(?, username), display_name=COALESCE(?, display_name), "
                     "last_seen=? WHERE user_id=?", (username, display_name, seen_at, user_id))
    # If we first saw this handle without an id (placeholder) and now learn the real id, merge.
    if username and not user_id.startswith("u:"):
        ph = _placeholder_id(username)
        if conn.execute("SELECT 1 FROM accounts WHERE user_id=?", (ph,)).fetchone():
            conn.execute("UPDATE ca_receipts SET user_id=? WHERE user_id=?", (user_id, ph))
            conn.execute("UPDATE username_history SET user_id=? WHERE user_id=?", (user_id, ph))
            conn.execute("DELETE FROM accounts WHERE user_id=?", (ph,))
    return changed


def resolve_user_ids(conn, handle):
    """All user ids ever tied to this handle (current or past username)."""
    h = normalize_handle(handle)
    if not h:
        return []
    ids = []
    for sql in ("SELECT user_id FROM accounts WHERE username=? COLLATE NOCASE",
                "SELECT DISTINCT user_id FROM username_history WHERE username=? COLLATE NOCASE",
                "SELECT DISTINCT user_id FROM ca_receipts WHERE username_at_time=? COLLATE NOCASE AND user_id IS NOT NULL"):
        for r in conn.execute(sql, (h,)):
            if r["user_id"] not in ids:
                ids.append(r["user_id"])
    # prefer real numeric ids over placeholders
    return sorted(ids, key=lambda i: i.startswith("u:"))


def username_history(conn, user_ids):
    if not user_ids:
        return []
    # ids bound as one JSON array parameter (no SQL string building)
    rows = conn.execute("SELECT user_id, username, seen_at FROM username_history "
                        "WHERE user_id IN (SELECT value FROM json_each(?)) ORDER BY seen_at, id",
                        (json.dumps(list(user_ids)),)).fetchall()
    out = []
    for r in rows:
        if out and out[-1]["username"].lower() == r["username"].lower() and out[-1]["user_id"] == r["user_id"]:
            continue
        out.append(dict(r))
    return out


# ------------------------------------------------------------------ ingest
def _tweet_fields(t, users_by_id=None):
    users_by_id = users_by_id or {}
    tid = t.get("id") or t.get("tweet_id") or t.get("id_str") or t.get("rest_id")
    text = t.get("text") or t.get("full_text") or t.get("tweet_text") or ""
    note = t.get("note_tweet")
    if isinstance(note, dict) and note.get("text") and len(note["text"]) > len(text):
        text = note["text"]
    uid = t.get("author_id") or t.get("user_id")
    uname = t.get("username") or t.get("screen_name")
    dname = t.get("display_name") or t.get("name")
    if not uname:
        m = re.match(r"https?://(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/status/", t.get("url") or "")
        if m:
            uname = m.group(1)
    if uid and str(uid) in users_by_id:
        u = users_by_id[str(uid)]
        uname = uname or u.get("username")
        dname = dname or u.get("name")
    created = t.get("created_at") or t.get("tweet_created_at")
    return (str(tid) if tid else None), text, (str(uid) if uid else None), uname, dname, created


def _cas_from_entities(tweet):
    out = []
    for u in (tweet.get("entities") or {}).get("urls") or []:
        if isinstance(u, dict):
            for key in ("expanded_url", "unwound_url", "url"):
                if u.get(key):
                    out.extend(extract_cas(u[key]))
    return out


def ingest_tweet(tweet, source="manual", conn=None, db_path=None, seen_at=None, users_by_id=None, mark_active=True):
    """Archive one tweet if it contains a CA.

    Returns {"stored": bool, "tweet_id", "cas": [...], "username_changed": bool, "reason"}.
    Re-ingesting a known tweet refreshes it and marks it active (it was seen live).
    """
    own = conn is None
    conn = conn or connect(db_path)
    try:
        tid, text, uid, uname, dname, created = _tweet_fields(tweet, users_by_id)
        if not tid or not re.fullmatch(r"\d{1,25}", tid):
            return {"stored": False, "tweet_id": tid, "cas": [], "username_changed": False, "reason": "missing tweet id"}
        cas = extract_cas(text)
        for c in _cas_from_entities(tweet):
            if c["ca"] not in [x["ca"] for x in cas]:
                cas.append(c)
        seen_at = seen_at or now_iso()
        changed = False
        if not uid and uname:
            ids = [i for i in resolve_user_ids(conn, uname) if not i.startswith("u:")]
            uid = ids[0] if ids else _placeholder_id(uname)
        if uid:
            changed = observe_account(conn, uid, uname, dname, seen_at)
        if not cas:
            conn.commit()
            return {"stored": False, "tweet_id": tid, "cas": [], "username_changed": changed, "reason": "no CA"}
        row = conn.execute("SELECT * FROM ca_receipts WHERE tweet_id=?", (tid,)).fetchone()
        flag = 1 if mark_active else 0
        if row is None:
            conn.execute(
                "INSERT INTO ca_receipts(tweet_id, user_id, username_at_time, tweet_text, tweet_created_at, extracted_cas, "
                "sources, first_archived_at, last_verified_at, status) VALUES (?,?,?,?,?,?,?,?,?, 'active')",
                (tid, uid, uname, text, created, json.dumps(cas), json.dumps([source]), seen_at,
                 seen_at if mark_active else None))
        else:
            old_cas = json.loads(row["extracted_cas"] or "[]")
            merged = old_cas + [c for c in cas if c["ca"] not in [x["ca"] for x in old_cas]]
            srcs = json.loads(row["sources"] or "[]")
            if source not in srcs:
                srcs.append(source)
            conn.execute(
                "UPDATE ca_receipts SET user_id=COALESCE(user_id, ?), username_at_time=COALESCE(username_at_time, ?), "
                "tweet_text=CASE WHEN length(?) > length(COALESCE(tweet_text, '')) THEN ? ELSE tweet_text END, "
                "tweet_created_at=COALESCE(tweet_created_at, ?), extracted_cas=?, sources=?, "
                "last_verified_at=CASE WHEN ? THEN ? ELSE last_verified_at END, "
                "status=CASE WHEN ? THEN 'active' ELSE status END, "
                "deleted_detected_at=CASE WHEN ? THEN NULL ELSE deleted_detected_at END WHERE tweet_id=?",
                (uid, uname, text, text, created, json.dumps(merged), json.dumps(srcs),
                 flag, seen_at, flag, flag, tid))
        conn.commit()
        return {"stored": True, "tweet_id": tid, "cas": cas, "username_changed": changed, "reason": "ok"}
    finally:
        if own:
            conn.close()


def _payload_tweets(payload):
    if isinstance(payload, dict) and isinstance(payload.get("tweets"), list):
        payload = payload["tweets"]
    if isinstance(payload, list):
        return payload, {}
    if isinstance(payload, dict) and "data" in payload:
        data = payload["data"]
        users = {str(u.get("id")): u for u in ((payload.get("includes") or {}).get("users") or [])}
        if isinstance(data, dict):
            data = [data]
        return data or [], users
    if isinstance(payload, dict):
        return [payload], {}
    return [], {}


def ingest_x_payload(payload, source="manual", conn=None, db_path=None, seen_at=None):
    """Archive every CA tweet in one tweet dict, a list of tweets, or an X API v2 response."""
    own = conn is None
    conn = conn or connect(db_path)
    try:
        tweets, users = _payload_tweets(payload)
        res = {"seen": 0, "stored": 0, "username_changes": 0, "tweet_ids": []}
        for t in tweets:
            if not isinstance(t, dict):
                continue
            res["seen"] += 1
            r = ingest_tweet(t, source=source, conn=conn, seen_at=seen_at, users_by_id=users)
            if r["stored"]:
                res["stored"] += 1
                res["tweet_ids"].append(r["tweet_id"])
            if r["username_changed"]:
                res["username_changes"] += 1
        return res
    finally:
        if own:
            conn.close()


feed_tweet = ingest_tweet          # simple names for scanner scripts
feed_payload = ingest_x_payload


# ------------------------------------------------------------------ deleted detection
def _receipts_for(conn, handle=None, user_ids=None):
    ids = list(user_ids or []) or resolve_user_ids(conn, handle)
    h = normalize_handle(handle) if handle else None
    rows = []
    if ids:
        rows = conn.execute("SELECT * FROM ca_receipts WHERE user_id IN (SELECT value FROM json_each(?))",
                            (json.dumps(list(ids)),)).fetchall()
    if h:
        extra = conn.execute("SELECT * FROM ca_receipts WHERE username_at_time=? COLLATE NOCASE", (h,)).fetchall()
        have = {r["tweet_id"] for r in rows}
        rows += [r for r in extra if r["tweet_id"] not in have]
    return ids, rows


def apply_timeline(handle, payload, complete=False, conn=None, db_path=None, checked_at=None):
    """Ingest a fetched timeline for a handle and, ONLY if complete=True, mark archived CA tweets
    missing from it as deleted. A partial timeline never marks deletions."""
    own = conn is None
    conn = conn or connect(db_path)
    try:
        checked_at = checked_at or now_iso()
        tweets, users = _payload_tweets(payload)
        live_ids = set()
        before = {r["tweet_id"]: r["status"] for r in _receipts_for(conn, handle)[1]}
        for t in tweets:
            if isinstance(t, dict):
                tid = _tweet_fields(t, users)[0]
                if tid:
                    live_ids.add(tid)
                ingest_tweet(t, source="timeline", conn=conn, seen_at=checked_at, users_by_id=users)
        ids, rows = _receipts_for(conn, handle)
        newly_deleted, restored = [], []
        for r in rows:
            if r["tweet_id"] in live_ids:
                # ingest above may already have flipped a deleted receipt back to active; use the pre-ingest status
                if before.get(r["tweet_id"]) == "deleted":
                    restored.append(r["tweet_id"])
                conn.execute("UPDATE ca_receipts SET status='active', deleted_detected_at=NULL, last_verified_at=? "
                             "WHERE tweet_id=?", (checked_at, r["tweet_id"]))
            elif complete and r["status"] == "active":
                conn.execute("UPDATE ca_receipts SET status='deleted', deleted_detected_at=?, last_verified_at=? "
                             "WHERE tweet_id=?", (checked_at, checked_at, r["tweet_id"]))
                newly_deleted.append(r["tweet_id"])
        conn.execute("INSERT INTO timeline_checks(user_id, username, checked_at, complete, live_count) VALUES (?,?,?,?,?)",
                     (ids[0] if ids else None, normalize_handle(handle), checked_at, 1 if complete else 0, len(live_ids)))
        conn.commit()
        return {"handle": normalize_handle(handle), "live_tweets": len(live_ids), "complete": bool(complete),
                "newly_deleted": newly_deleted, "restored": restored}
    finally:
        if own:
            conn.close()


def apply_id_lookup(results, conn=None, db_path=None, checked_at=None):
    """results: {"<tweet_id>": True (still on X) | False (gone) | None (lookup failed, ignored)}."""
    own = conn is None
    conn = conn or connect(db_path)
    try:
        checked_at = checked_at or now_iso()
        out = {"newly_deleted": [], "restored": [], "still_active": [], "skipped": []}
        for tid, present in (results or {}).items():
            tid = str(tid)
            row = conn.execute("SELECT status FROM ca_receipts WHERE tweet_id=?", (tid,)).fetchone()
            if row is None or not isinstance(present, bool):
                out["skipped"].append(tid)
                continue
            if present:
                out["restored" if row["status"] == "deleted" else "still_active"].append(tid)
                conn.execute("UPDATE ca_receipts SET status='active', deleted_detected_at=NULL, last_verified_at=? "
                             "WHERE tweet_id=?", (checked_at, tid))
            else:
                if row["status"] == "active":
                    out["newly_deleted"].append(tid)
                conn.execute("UPDATE ca_receipts SET status='deleted', deleted_detected_at=COALESCE(deleted_detected_at, ?), "
                             "last_verified_at=? WHERE tweet_id=?", (checked_at, checked_at, tid))
        conn.commit()
        return out
    finally:
        if own:
            conn.close()


# ------------------------------------------------------------------ grading
def _num(x):
    try:
        return float(x) if x is not None else None
    except (TypeError, ValueError):
        return None


def fetch_dexscreener(ca, session=None, timeout=15):
    s = session or requests
    r = s.get(DEX_URL.format(ca=ca), headers=UA, timeout=timeout)
    if r.status_code == 429:
        raise RuntimeError("dexscreener rate limited")
    r.raise_for_status()
    d = r.json()
    pairs = d.get("pairs") if isinstance(d, dict) else None
    return pairs or []


def fetch_rugcheck(ca, session=None, timeout=15):
    s = session or requests
    r = s.get(RUGCHECK_URL.format(ca=ca), headers=UA, timeout=timeout)
    if r.status_code in (400, 404):
        return None
    r.raise_for_status()
    return r.json()


RUG_WORDS = re.compile(r"(?i)\brug|liquidity (removed|drained)")


def grade_token(ca, chain_hint=None, dex_pairs=None, rug=None, dex_error=None, rug_error=None):
    """Turn DexScreener pairs + RugCheck summary into a snapshot dict with a verdict."""
    is_evm = ca.lower().startswith("0x")
    pairs = dex_pairs or []
    matching = [p for p in pairs if ca.lower() in (
        str(((p.get("baseToken") or {}).get("address")) or "").lower(),
        str(p.get("pairAddress") or "").lower())]
    use = matching or pairs
    best = max(use, key=lambda p: _num((p.get("liquidity") or {}).get("usd")) or 0.0) if use else None
    chain = (best or {}).get("chainId") or chain_hint or ("evm" if is_evm else "solana")
    symbol = name = None
    mcap = liq = None
    if best:
        tok = best.get("baseToken") or {}
        symbol, name = tok.get("symbol"), tok.get("name")
        mcap = _num(best.get("marketCap")) or _num(best.get("fdv"))
        liq = sum(_num((p.get("liquidity") or {}).get("usd")) or 0.0 for p in use)
    rc_score = None
    rc_risks = []
    lp_locked = None
    if isinstance(rug, dict):
        rc_score = _num(rug.get("score_normalised"))
        if rc_score is None:
            rc_score = _num(rug.get("score"))
        rc_risks = [x for x in (rug.get("risks") or []) if isinstance(x, dict)]
        lp_locked = _num(rug.get("lpLockedPct"))
    danger = [x for x in rc_risks if str(x.get("level", "")).lower() == "danger"]
    rugged_flag = any(RUG_WORDS.search(str(x.get("name", "")) + " " + str(x.get("value", ""))) for x in rc_risks)

    if dex_error and not best:
        verdict, why = "unknown", "DexScreener lookup failed"
    elif not best:
        if rugged_flag:
            verdict, why = "rugged", "RugCheck flags a rug and DexScreener shows no pool"
        elif rug_error or (not is_evm and rug is None):
            verdict, why = "unknown", "Not found on DexScreener" + (" or RugCheck" if not is_evm else "")
        else:
            verdict, why = "dead", "No trading pool found on DexScreener"
    elif rugged_flag or ((liq or 0) < 1000 and (mcap or 0) < 10000):
        verdict, why = "rugged", "Liquidity is gone" + (" / RugCheck rug flag" if rugged_flag else "")
    elif (liq or 0) < 5000 or (mcap is not None and mcap < 20000):
        verdict, why = "dead", "Very low liquidity or market cap"
    elif danger:
        verdict, why = "alive", "Trading, but RugCheck lists danger risks"
    else:
        verdict, why = "alive", "Trading with liquidity on DexScreener"
    return {
        "ca": ca, "chain": chain, "symbol": symbol, "name": name, "latest_mcap": mcap, "liquidity_usd": liq,
        "rugcheck_score": rc_score, "verdict": verdict,
        "details": {"why": why, "pairs": len(use), "lp_locked_pct": lp_locked,
                    "risks": [x.get("name") for x in rc_risks][:8],
                    "dex_error": dex_error, "rugcheck_error": rug_error},
    }


def _age_seconds(iso):
    try:
        t = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return (dt.datetime.now(dt.timezone.utc) - t).total_seconds()
    except Exception:
        return 1e12


def _snap_dict(row):
    d = dict(row)
    try:
        d["details"] = json.loads(d.get("details") or "{}")
    except Exception:
        d["details"] = {}
    return d


def snapshot_token(ca, chain_hint=None, conn=None, db_path=None, session=None, live=True, max_age=SNAPSHOT_TTL_SECONDS):
    own = conn is None
    conn = conn or connect(db_path)
    try:
        row = conn.execute("SELECT * FROM token_snapshots WHERE ca=?", (ca,)).fetchone()
        if row is not None and (not live or _age_seconds(row["updated_at"]) < max_age):
            return _snap_dict(row)
        if not live:
            return None
        dex_pairs, rug, dex_error, rug_error = None, None, None, None
        try:
            dex_pairs = fetch_dexscreener(ca, session)
        except Exception as e:  # network errors -> unknown, never crash a scan
            dex_error = type(e).__name__ + ": " + str(e)[:200]
        if not ca.lower().startswith("0x"):
            try:
                rug = fetch_rugcheck(ca, session)
            except Exception as e:
                rug_error = type(e).__name__ + ": " + str(e)[:200]
        if dex_error and row is not None:
            return _snap_dict(row)   # keep last good snapshot instead of overwriting with an error
        snap = grade_token(ca, chain_hint, dex_pairs, rug, dex_error, rug_error)
        prev_peak = row["peak_mcap"] if row is not None else None
        peaks = [x for x in (prev_peak, snap["latest_mcap"]) if x is not None]
        snap["peak_mcap"] = max(peaks) if peaks else None
        conn.execute(
            "INSERT INTO token_snapshots(ca, chain, symbol, name, peak_mcap, latest_mcap, liquidity_usd, rugcheck_score, "
            "verdict, details, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(ca) DO UPDATE SET "
            "chain=excluded.chain, symbol=excluded.symbol, name=excluded.name, peak_mcap=excluded.peak_mcap, "
            "latest_mcap=excluded.latest_mcap, liquidity_usd=excluded.liquidity_usd, rugcheck_score=excluded.rugcheck_score, "
            "verdict=excluded.verdict, details=excluded.details, updated_at=excluded.updated_at",
            (ca, snap["chain"], snap["symbol"], snap["name"], snap["peak_mcap"], snap["latest_mcap"], snap["liquidity_usd"],
             snap["rugcheck_score"], snap["verdict"], json.dumps(snap["details"]), now_iso()))
        conn.commit()
        return snap
    finally:
        if own:
            conn.close()


# ------------------------------------------------------------------ live X timeline (best effort)
def fetch_live_timeline(handle, timeout=20):
    """Best-effort public timeline read via the X embed syndication endpoint.
    Returns (tweets, complete). tweets is None when unavailable (e.g. HTTP 429).
    The syndication timeline is partial, so complete is always False."""
    h = normalize_handle(handle)
    if not h:
        return None, False
    try:
        r = requests.get("https://syndication.twitter.com/srv/timeline-profile/screen-name/" + h,
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=timeout)
        if r.status_code != 200:
            return None, False
        m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)<\/script>', r.text, re.S)
        if not m:
            return None, False
        data = json.loads(m.group(1))
        entries = (((data.get("props") or {}).get("pageProps") or {}).get("timeline") or {}).get("entries") or []
        out = []
        for e in entries:
            t = ((e or {}).get("content") or {}).get("tweet") or {}
            if not t.get("id_str"):
                continue
            u = t.get("user") or {}
            out.append({"id": t["id_str"], "text": t.get("full_text") or t.get("text") or "",
                        "created_at": t.get("created_at"), "username": u.get("screen_name") or h,
                        "author_id": u.get("id_str"), "display_name": u.get("name"),
                        "entities": t.get("entities") or {}})
        return out, False
    except Exception:
        return None, False


# ------------------------------------------------------------------ history / report
def account_history(handle, conn=None, db_path=None, live_grade=True, session=None, max_tokens=25):
    own = conn is None
    conn = conn or connect(db_path)
    try:
        h = normalize_handle(handle)
        ids, rows = _receipts_for(conn, handle)
        rows = sorted(rows, key=lambda r: (r["tweet_created_at"] or r["first_archived_at"] or ""), reverse=True)
        acct = conn.execute("SELECT * FROM accounts WHERE user_id=?", (ids[0],)).fetchone() if ids else None
        receipts, tokens = [], {}
        for r in rows:
            cas = json.loads(r["extracted_cas"] or "[]")
            receipts.append({
                "tweet_id": r["tweet_id"], "username_at_time": r["username_at_time"],
                "tweet_created_at": r["tweet_created_at"], "status": r["status"],
                "deleted_detected_at": r["deleted_detected_at"], "first_archived_at": r["first_archived_at"],
                "text": r["tweet_text"], "cas": cas,
                "url": "https://x.com/" + (r["username_at_time"] or h or "i") + "/status/" + r["tweet_id"],
            })
            for c in cas:
                tokens.setdefault(c["ca"], c.get("chain"))
        graded = []
        for i, (ca, chain) in enumerate(tokens.items()):
            snap = snapshot_token(ca, chain, conn=conn, session=session, live=live_grade and i < max_tokens)
            graded.append(snap or {"ca": ca, "chain": chain, "verdict": "unknown"})
        hist = username_history(conn, ids)
        distinct = []
        for x in hist:
            if x["username"].lower() not in [d.lower() for d in distinct]:
                distinct.append(x["username"])
        counts = {"alive": 0, "dead": 0, "rugged": 0, "unknown": 0}
        for g in graded:
            v = g.get("verdict") or "unknown"
            counts[v] = counts.get(v, 0) + 1
        deleted = [r for r in receipts if r["status"] == "deleted"]
        last_check = conn.execute("SELECT MAX(checked_at) AS t FROM timeline_checks WHERE username=? COLLATE NOCASE",
                                  (h or "",)).fetchone()
        return {
            "handle": h,
            "known": bool(rows or acct),
            "user_id": ids[0] if ids else None,
            "current_username": acct["username"] if acct else None,
            "display_name": acct["display_name"] if acct else None,
            "receipts": receipts,
            "active_count": len(receipts) - len(deleted),
            "deleted_count": len(deleted),
            "deleted_receipts": deleted,
            "tokens": graded,
            "token_counts": counts,
            "username_history": hist,
            "username_changes": max(0, len(distinct) - 1),
            "last_timeline_check": last_check["t"] if last_check else None,
        }
    finally:
        if own:
            conn.close()


def serial_promoter_summary(hist):
    """Holder-tier risk summary. Neutral wording, never an accusation."""
    tc = hist["token_counts"]
    total = sum(tc.values())
    bad = tc.get("dead", 0) + tc.get("rugged", 0)
    score = 0
    reasons = []
    if total:
        ratio = bad / total
        if ratio >= 0.6 and total >= 3:
            score += 2
            reasons.append(str(bad) + " of " + str(total) + " promoted tokens are dead or rugged")
        elif ratio >= 0.3:
            score += 1
            reasons.append(str(bad) + " of " + str(total) + " promoted tokens are dead or rugged")
    if hist["deleted_count"] >= 3:
        score += 2
        reasons.append(str(hist["deleted_count"]) + " archived CA posts were later deleted")
    elif hist["deleted_count"] >= 1:
        score += 1
        reasons.append(str(hist["deleted_count"]) + " archived CA post(s) were later deleted")
    if hist["username_changes"] >= 2:
        score += 2
        reasons.append(str(hist["username_changes"]) + " username changes")
    elif hist["username_changes"] == 1:
        score += 1
        reasons.append("1 username change")
    level = "low" if score <= 1 else ("medium" if score <= 3 else "high")
    if not hist["known"]:
        level = "unknown"
        reasons.append("No archived CA posts for this account yet")
    return {"level": level, "score": score, "reasons": reasons or ["No warning patterns in the archived receipts"]}


def _usd(x):
    if x is None:
        return "?"
    x = float(x)
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(x) >= div:
            return "$%.1f%s" % (x / div, suf)
    return "$%.0f" % x


VERDICT_ICON = {"alive": "\U0001F7E2", "dead": "\u26AB", "rugged": "\U0001F534", "unknown": "\u26AA"}


def format_telegram(hist, tier="free", live_note=None, max_tokens=8):
    h = hist["handle"]
    lines = ["\U0001F9FE X CA History for @" + str(h)]
    if live_note:
        lines.append(live_note)
    if not hist["known"]:
        lines += ["", "No CA posts from this account are archived in the Receipt Vault yet.",
                  "The vault grows every time our scans or checks see this account post a contract address."]
    else:
        tc = hist["token_counts"]
        lines += ["", "Archived CA posts: %d \u00B7 Tokens promoted: %d" % (len(hist["receipts"]), len(hist["tokens"])),
                  "Outcomes: \U0001F7E2 alive %d \u00B7 \u26AB dead %d \u00B7 \U0001F534 rugged %d \u00B7 \u26AA unknown %d"
                  % (tc.get("alive", 0), tc.get("dead", 0), tc.get("rugged", 0), tc.get("unknown", 0))]
        shown = hist["tokens"][:max_tokens]
        if shown:
            lines.append("")
            for g in shown:
                v = g.get("verdict") or "unknown"
                label = g.get("symbol") or (g["ca"][:6] + "\u2026" + g["ca"][-4:])
                mc = " \u00B7 mcap " + _usd(g.get("latest_mcap")) if g.get("latest_mcap") is not None else ""
                extra = " \u00B7 liq " + _usd(g.get("liquidity_usd")) if g.get("liquidity_usd") is not None else ""
                lines.append("%s %s (%s) \u2014 %s%s%s" % (VERDICT_ICON.get(v, "\u26AA"), label, g.get("chain") or "?",
                                                         v, mc, extra))
            if len(hist["tokens"]) > max_tokens:
                lines.append("\u2026and %d more" % (len(hist["tokens"]) - max_tokens))
    lines.append("")
    if tier == "holder":
        lines.append("\U0001F5D1\uFE0F Deleted CA receipts: %d" % hist["deleted_count"])
        for r in hist["deleted_receipts"][:5]:
            cas = ", ".join(c["ca"][:6] + "\u2026" for c in r["cas"]) or "?"
            lines.append("   \u2022 tweet %s (%s) CAs: %s" % (r["tweet_id"], (r["tweet_created_at"] or "?")[:10], cas))
        names = []
        for x in hist["username_history"]:
            if not names or names[-1].lower() != x["username"].lower():
                names.append(x["username"])
        lines.append("\U0001F501 Username history: " + (" \u2192 ".join("@" + n for n in names) if names else "none recorded"))
        sp = serial_promoter_summary(hist)
        lines.append("\u26A0\uFE0F Serial-promoter risk: %s (%s)" % (sp["level"], "; ".join(sp["reasons"])))
    else:
        lines.append("\U0001F512 Holders unlock the Deleted-Receipt Vault (CA posts this account archived, then deleted) "
                     "and its username-change history.")
    lines += ["", "Deleted posts can only be caught if they were archived before deletion. "
              "Research aid only, not an accusation. NFA \u00B7 DYOR. Not affiliated with Costco Wholesale."]
    return "\n".join(lines)


def export_json(conn=None, db_path=None, live_grade=False):
    own = conn is None
    conn = conn or connect(db_path)
    try:
        handles = set()
        for r in conn.execute("SELECT username FROM accounts WHERE username IS NOT NULL"):
            handles.add(r["username"].lower())
        for r in conn.execute("SELECT username FROM username_history"):
            handles.add(r["username"].lower())
        out = {"generated_at": now_iso(), "accounts": {}}
        for h in sorted(handles):
            hist = account_history(h, conn=conn, live_grade=live_grade)
            free_receipts = []
            for r in hist["receipts"]:
                rr = dict(r)
                if rr["status"] == "deleted":
                    rr["status"] = "archived"     # free export does not reveal deletions
                rr.pop("deleted_detected_at", None)
                free_receipts.append(rr)
            out["accounts"][h] = {
                "free": {"handle": hist["handle"], "known": hist["known"], "current_username": hist["current_username"],
                         "receipts": free_receipts, "tokens": hist["tokens"], "token_counts": hist["token_counts"]},
                "holder": {"deleted_count": hist["deleted_count"], "deleted_receipts": hist["deleted_receipts"],
                           "username_history": hist["username_history"], "username_changes": hist["username_changes"],
                           "serial_promoter": serial_promoter_summary(hist)},
            }
        return out
    finally:
        if own:
            conn.close()


def stats(conn=None, db_path=None):
    own = conn is None
    conn = conn or connect(db_path)
    try:
        def q(s):
            return conn.execute(s).fetchone()[0]
        return {"accounts": q("SELECT COUNT(*) FROM accounts"),
                "receipts": q("SELECT COUNT(*) FROM ca_receipts"),
                "deleted": q("SELECT COUNT(*) FROM ca_receipts WHERE status='deleted'"),
                "tokens": q("SELECT COUNT(*) FROM token_snapshots"),
                "username_changes": q("SELECT COUNT(*) FROM (SELECT user_id FROM username_history GROUP BY user_id "
                                      "HAVING COUNT(DISTINCT lower(username)) > 1)")}
    finally:
        if own:
            conn.close()


# ------------------------------------------------------------------ CLI
def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Costco Cat X CA Receipt Vault")
    ap.add_argument("--db", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init")
    p = sub.add_parser("ingest")
    p.add_argument("file")
    p.add_argument("--source", default="manual")
    p = sub.add_parser("check")
    p.add_argument("handle")
    p.add_argument("--live", action="store_true")
    p.add_argument("--no-grade", action="store_true")
    p.add_argument("--json", action="store_true")
    p.add_argument("--tier", choices=["free", "holder"], default="free")
    p = sub.add_parser("timeline")
    p.add_argument("handle")
    p.add_argument("file")
    p.add_argument("--complete", action="store_true")
    p = sub.add_parser("verify")
    p.add_argument("file")
    p = sub.add_parser("extract")
    p.add_argument("text")
    sub.add_parser("stats")
    p = sub.add_parser("export")
    p.add_argument("--out")
    a = ap.parse_args(argv)
    conn = connect(a.db)
    try:
        if a.cmd == "init":
            print(json.dumps({"ok": True, "db": a.db or DEFAULT_DB}))
        elif a.cmd == "ingest":
            print(json.dumps(ingest_x_payload(_load(a.file), source=a.source, conn=conn)))
        elif a.cmd == "check":
            note = None
            if a.live:
                tweets, complete = fetch_live_timeline(a.handle)
                if tweets is None:
                    note = "Live X timeline unavailable right now; showing archived receipts."
                else:
                    apply_timeline(a.handle, tweets, complete=complete, conn=conn)
                    note = "Live X timeline read: %d recent posts (partial timeline)." % len(tweets)
            hist = account_history(a.handle, conn=conn, live_grade=not a.no_grade)
            if a.json:
                hist["serial_promoter"] = serial_promoter_summary(hist)
                print(json.dumps(hist, indent=1, ensure_ascii=False))
            else:
                print(format_telegram(hist, tier=a.tier, live_note=note))
        elif a.cmd == "timeline":
            print(json.dumps(apply_timeline(a.handle, _load(a.file), complete=a.complete, conn=conn)))
        elif a.cmd == "verify":
            print(json.dumps(apply_id_lookup(_load(a.file), conn=conn)))
        elif a.cmd == "extract":
            print(json.dumps(extract_cas(a.text), indent=1))
        elif a.cmd == "stats":
            print(json.dumps(stats(conn=conn)))
        elif a.cmd == "export":
            data = export_json(conn=conn)
            s = json.dumps(data, indent=1, ensure_ascii=False)
            if a.out:
                with open(a.out, "w", encoding="utf-8") as f:
                    f.write(s)
                print(json.dumps({"ok": True, "out": a.out, "accounts": len(data["accounts"])}))
            else:
                print(s)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
