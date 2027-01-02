#!/usr/bin/env python3
"""Repeat-caller calls vs LARGE random launch controls (cvr-v1). PRIVATE, PAPER-ONLY, never posts.

Mike (Nov 15 2026, 9:41 PM Pacific): instead of auto-blocking tokens pushed by the private repeat-caller list,
track every token those accounts call and compare against random tokens. The random set must be big enough
to reflect the daily launch volume, not a small subset.

Arms (all append-only; outcomes are new rows, never edits):
  called   - first post by an account on research_work/repeat_callers.json that names an exact Solana mint
             (from each Red Flags run's x_scan/posts.json). t0 = that post's time (the moment the public sees it).
  matched  - 3 seeded controls per called token: same PT launch hour (collector first-discovery hour), same
             observe.BANDS FDV + liquidity band measured at detection; no reuse; bands never relaxed.
  census   - EVERY unique mint the GeckoTerminal new_pools collector (prepump_system) discovered in each closed
             PT hour. Outcomes at 1h/6h/24h/7d after launch. This is the "large random" denominator: the whole
             captured universe, not a sample.
  panel    - stratified seeded random draw per launch hour (graduated/AMM-pool vs bonding-curve stratum) with
             dense 30-minute price paths for 24h, then 6-hourly to 7d, so max gain / max drawdown are measured.
             Inclusion probabilities are logged so results reweight to the hourly universe.

Measures per horizon (baseline, 1h, 6h, 24h, 7d): price and FDV vs t0, gross return, max gain, max drawdown,
liquidity, dead (pair gone or liquidity < $1,000), liquidity-pull (liquidity -80% from its high with price -80%).
Called and matched use the SAME method (GeckoTerminal OHLCV 15-minute candles + DexScreener liquidity), so that
comparison is like-for-like. Census/panel use DexScreener samples (free, 30 mints per call).

Sources: prepump_system/data/state.db (read-only), DexScreener /tokens/v1 (30 mints/call), GeckoTerminal OHLCV
(budgeted, paced; the collector already uses GeckoTerminal). No keys, no wallets, no trading, no posting.
"""
from __future__ import annotations

import argparse, gzip, hashlib, json, math, os, random, signal, sqlite3, subprocess, sys, tempfile, threading, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREPUMP = HERE / "prepump_system"
for p in (str(HERE), str(PREPUMP)):
    if p not in sys.path:
        sys.path.insert(0, p)

VERSION = "cvr-v1"
REGISTERED_AT = "2026-11-15T22:00:00-07:00"   # design + sample sizes fixed (~9:55 PM Pacific) before any outcome existed; first drawn hour = 10-11 PM Pacific
PT = timezone(timedelta(hours=-7))
CCAT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
HORIZONS_H = (1, 6, 24, 168)
WINDOW_S = {1: 900, 6: 2700, 24: 3 * 3600, 168: 12 * 3600}   # how far a sample may sit from the horizon
DEAD_LIQ = 1000.0
PULL_FRAC = 0.80
MATCHED_PER_CALL = 3
# Panel quota per closed PT launch hour (pre-registered). Typical collector hours hold 300-1,500 unique mints.
PANEL_QUOTA = {"amm": 100, "bonding": 150}      # up to 6,000/day with dense paths (all AMM launches most hours)
# Dec 28 2026 (Mike approved morning routine suggestion #1, "Do all suggestions for mike", 10:34 AM PT):
# disk cap on the dense-path panel. New hourly draws use this smaller quota (up to ~3,000 panel mints/day
# instead of ~6,000). The census arm (EVERY captured mint, the large random denominator) is unchanged, and
# panel rows already drawn keep their schedule and logged inclusion weights. Each draw row records the quota used.
PANEL_QUOTA_CAPPED = {"amm": 50, "bonding": 75}
PANEL_DENSE_S = 1800                             # 30-minute path for the first 24h
PANEL_SPARSE_S = 6 * 3600                        # then 6-hourly to 7 days
BONDING_DEXES = {"pump-fun", "meteora-dbc", "raydium-launchlab", "bags-fm", "stonkfun", "moonshot",
                 "boop-fun", "heaven", "launchlab", "believe"}
DX_CALLS_PER_TICK = 240                          # 30 mints each -> up to 7,200 mints per 5-min tick
GT_CALLS_PER_TICK = 12
GT_PACE_S = 6.0                                  # <= 10/min on top of the collector's ~11/min; free limit 30/min
MATCH_CANDIDATE_CAP = 900                        # 30 DexScreener calls per called token at most
# Caps so one tick / ensure-started run finishes in a few minutes and does not
# hold the whole outcomes ledger (2M+ rows, ~1.6GB on disk) in RAM.
OUTCOMES_PER_TICK = 400
OUTCOMES_TIME_BUDGET_S = 90
TICK_TIME_BUDGET_S = 180
DRAW_HOURS_PER_TICK = 4
LEDGER_IDX_MIN_BYTES = 8 * 1024 * 1024           # use an on-disk id index past this size
LEDGER_REFRESH_CHUNK = 8 * 1024 * 1024

ROOT = Path(os.environ.get("CVR_ROOT") or (HERE / "observations" / "caller_vs_random"))
DB_PATH = ROOT / "samples.db"
POOLS_DB = PREPUMP / "data" / "state.db"
REPEAT_CALLERS = HERE / "research_work" / "repeat_callers.json"
DRAFTS = HERE / "research_drafts"
# Dec 20 2026 (Mike "Apply all"): from Dec 12 2026 the Red Flags X scans moved out of research_drafts/<date>/<time>/x_scan
# into /workspace/redflags/candidates_*/xrun*/x_scan/posts.json, and some later runs saved raw post dumps instead.
# ingest-calls only read research_drafts, so no call was ingested after Dec 11 8:28 PM Pacific while every run printed 0 new.
REDFLAGS_ROOT = Path(os.environ.get("CVR_REDFLAGS_ROOT") or (HERE.parent / "redflags"))
LATE_INGEST_MAX_LAG_H = 24   # a call first ingested more than 24 h after the post is a late backfill (not matched on current FDV)
PIDFILE = ROOT / "run.pid"
LOG = ROOT / "run.log"


def pt_now():
    return datetime.now(PT)

def iso(ts):
    return datetime.fromtimestamp(ts, PT).isoformat(timespec="seconds")

def pt_label(ts):
    return datetime.fromtimestamp(ts, PT).strftime("%b %d %-I:%M %p Pacific")

def seed_int(*parts):
    return int(hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:16], 16)

def log(msg):
    ROOT.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a") as f:
        f.write(f"{pt_now().strftime('%Y-%m-%d %H:%M:%S')} PT {msg}\n")

# ---------------------------------------------------------------- append-only hash-chained ledgers
# Nov 17 2026 fix (Mike approved 5:47 PM Pacific, "Do all suggestions"): the always-on collector (`run`) and the
# routine/watchdog `ingest-calls` both appended with stale in-memory last-hash/id sets and no lock, which forked the
# matched.jsonl hash chain (12 forks, first at line 78) and gave 223 calls a second matched row (78 of them with a
# different control list). Now every append takes an exclusive fcntl.flock on a sidecar <ledger>.jsonl.lock file and,
# inside the lock, re-reads the file tail to get the true last hash and id set before writing. has()/meta() also pick
# up rows other processes appended. A second matched row for an already-matched call is refused.
# Existing rows are NEVER deleted or rewritten. Forks/duplicates written before LEDGER_LOCK_FIX_AT are "historic"
# (reported, tolerated); any fork/duplicate written at or after it is "new" and makes verify() fail.
LEDGER_LOCK_FIX_AT = "2026-11-17T17:54:00-07:00"   # old unlocked collector (pid 83864) stopped 5:53:38 PM Pacific

# Dec 28 2026 outcomes rotation (Mike approved morning suggestion #1): rows of outcomes.jsonl older than 7 days
# are moved, byte-exact and in order, into outcomes.rotated-<stamp>.jsonl.gz archives listed in
# outcomes.rotation.json. Readers below see archives (oldest first) followed by the live file, so the
# hash chain, verify(), report() and row iteration are unchanged. See cvr_rotate_outcomes.py.
ROTATION_MANIFEST = "outcomes.rotation.json"
ROTATION_PENDING = "outcomes.rotation.pending.json"

def outcomes_archives(root=None):
    """Committed rotated outcomes archives, oldest first (paths). Includes a pending rotation whose
    live-file replace already happened but whose manifest update did not (crash window)."""
    root = Path(root) if root is not None else ROOT
    names = []
    try:
        mp = root / ROTATION_MANIFEST
        if mp.exists():
            names = [a["file"] for a in json.loads(mp.read_text()).get("archives", [])]
    except Exception:
        names = []
    try:
        pp = root / ROTATION_PENDING
        if pp.exists():
            pend = json.loads(pp.read_text())
            arc = pend["archive"]
            live = root / "outcomes.jsonl"
            if arc["file"] not in names and (root / arc["file"]).exists() and live.exists():
                replaced = live.stat().st_ino == pend.get("new_inode")
                if not replaced:
                    with open(live, "rb") as f:
                        for line in f:
                            if line.strip():
                                replaced = json.loads(line).get("prev_hash") == arc.get("last_hash")
                                break
                if replaced:
                    names.append(arc["file"])
    except Exception:
        pass
    return [root / n for n in names if (root / n).exists()]

class Ledger:
    def __init__(self, name):
        self.name = name
        self.path = ROOT / f"{name}.jsonl"
        self.lock_path = ROOT / f"{name}.jsonl.lock"
        self.idx_path = ROOT / f"{name}.jsonl.idx.db"
        self._ids = None
        self._idx_con = None
        self._disk = False
        self._off_start0 = False
        # Dec 22 2026 hardening: lock depth is per thread, so a second thread of the same process
        # cannot mistake another thread's held lock for its own and skip flock.
        self._lock_tls = threading.local()

    # -- index: built incrementally from the file (complete lines only), so other writers' rows are seen.
    # Ledgers at or above LEDGER_IDX_MIN_BYTES (the outcomes log grew past 1.6GB / 2M rows)
    # keep ids in a sidecar sqlite index so a 24h `run` does not hold ~2.6GB in RAM.
    # New lines are streamed in 8MB chunks; the whole file is never read() into one bytes object.
    def _reset(self):
        self._ids, self._last, self._meta, self._calls, self._off = set(), "0" * 64, {}, set(), 0
        self._disk = False
        self._off_start0 = False

    def close(self):
        con = getattr(self, "_idx_con", None)
        if con is not None:
            try:
                con.close()
            except Exception:
                pass
            self._idx_con = None

    def _drop_idx(self):
        self.close()
        path = getattr(self, "idx_path", None) or (self.path.parent / (self.path.name + ".idx.db"))
        self.idx_path = path
        for pth in (path, Path(str(path) + "-wal"), Path(str(path) + "-shm")):
            try:
                pth.unlink()
            except FileNotFoundError:
                pass

    def _open_idx(self):
        if getattr(self, "_idx_con", None) is None:
            self.idx_path = self.path.parent / (self.path.name + ".idx.db")
            self.idx_path.parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(str(self.idx_path), timeout=60)
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=NORMAL")
            con.execute("PRAGMA busy_timeout=60000")
            con.executescript("""
                CREATE TABLE IF NOT EXISTS ids(
                    id TEXT PRIMARY KEY,
                    written_at TEXT,
                    state TEXT,
                    call_mint TEXT
                );
                CREATE INDEX IF NOT EXISTS ids_call ON ids(call_mint);
                CREATE TABLE IF NOT EXISTS kvs(k TEXT PRIMARY KEY, v TEXT);
            """)
            self._idx_con = con
        return self._idx_con

    def _flush_idx(self, batch, force=False):
        if not batch and not force:
            return
        con = self._open_idx()
        con.executemany("INSERT OR IGNORE INTO ids(id, written_at, state, call_mint) VALUES(?,?,?,?)", batch)
        con.execute("INSERT OR REPLACE INTO kvs(k,v) VALUES('off',?)", (str(self._off),))
        con.execute("INSERT OR REPLACE INTO kvs(k,v) VALUES('last',?)", (self._last,))
        if self._off_start0:
            # every row from byte 0 through self._off is in this index
            con.execute("INSERT OR REPLACE INTO kvs(k,v) VALUES('complete_from_start','1')")
        con.commit()
        batch.clear()

    def _archives(self):
        return outcomes_archives(self.path.parent) if self.name == "outcomes" else []

    def _rotation_explains_shrink(self, size):
        """True when a smaller live file is the suffix left by a rotation (archives hold the prefix and the
        first live row links to the last archived row), so the id index must be KEPT, not rebuilt."""
        arcs = self._archives()
        if not arcs:
            return False
        try:
            with gzip.open(arcs[-1], "rt") as f:
                last = None
                for line in f:
                    if line.strip():
                        last = line
            last_hash = json.loads(last)["hash"] if last else None
            with open(self.path, "rb") as f:
                for line in f:
                    if line.strip():
                        return json.loads(line).get("prev_hash") == last_hash
            return True          # empty live file right after rotation
        except Exception:
            return False

    def _prepare_disk(self, size):
        """Adopt a persisted tail pointer ONLY if that index was built from byte 0 of this file
        (kvs complete_from_start=1) and matches this file; otherwise rebuild the index from byte 0.

        Dec 22 2026 fix: before this, a process that had loaded the ledger in memory while it was under
        LEDGER_IDX_MIN_BYTES switched to the sqlite index when the file crossed the bar, found no saved
        offset, kept its in-memory offset (near the end of the file) and indexed only the lines after it.
        It then cleared its in-memory ids, so every earlier id looked missing. On draws.jsonl this began
        Dec 21 2026 2:41 AM Pacific and re-drew old hours as duplicate draw ids from 2:49 AM Pacific.
        An index without the complete_from_start marker (every index written by the old code) is rebuilt once.
        """
        con = self._open_idx()
        kv = dict(con.execute("SELECT k, v FROM kvs"))
        try:
            off = int(kv["off"]) if "off" in kv else None
        except (ValueError, TypeError):
            off = None                # unreadable saved offset: treat as not adoptable and rebuild
        complete = kv.get("complete_from_start") == "1"
        if complete and off is not None and 0 <= off <= size and self._off <= off:
            self._off = off
            if kv.get("last"):
                self._last = kv["last"]
        elif complete and off is not None and off > size and self._rotation_explains_shrink(size):
            # Dec 28 2026 rotation: live file is the kept suffix; keep every indexed id (archived rows too)
            # and rescan the live file from byte 0 (INSERT OR IGNORE) to pick up rows appended since.
            self._off, self._last = 0, "0" * 64
        else:
            con.execute("DELETE FROM ids"); con.execute("DELETE FROM kvs"); con.commit()
            self._off, self._last = 0, "0" * 64
        self._disk = True
        # Dec 22 2026 hardening: drop the in-memory sets now, also when the caller returns early
        # because the adopted index is already at the end of the file.
        for s_ in (self._ids, getattr(self, "_meta", None), getattr(self, "_calls", None)):
            if s_:
                s_.clear()

    def _ingest(self, r, to_disk, batch):
        d = r.get("data") or {}
        self._last = r["hash"]
        if to_disk:
            batch.append((r["id"], r.get("written_at"), d.get("state"), d.get("call_mint")))
        else:
            self._ids.add(r["id"])
            self._meta.setdefault(r["id"], (r["written_at"], d.get("state")))
            if d.get("call_mint"):
                self._calls.add(d["call_mint"])

    def _idx_marked_complete(self):
        if not self._disk:
            return False
        try:
            row = self._open_idx().execute("SELECT v FROM kvs WHERE k='complete_from_start'").fetchone()
        except sqlite3.Error:
            return False
        return bool(row) and row[0] == "1"

    def index_status(self):
        """Read-only check: does the on-disk id index hold every id in the ledger file?

        Dec 22 2026 hardening: runs under the ledger lock (so it never sees a half-rebuilt index),
        streams the ledger into a temporary on-disk sqlite table instead of holding every id in two
        Python sets (safe for outcomes.jsonl, ~2 GB / 2M+ rows), and is ok only when the index is
        marked complete_from_start=1."""
        with self.locked():
            return self._index_status_locked()

    def _index_status_locked(self):
        out = {"ledger": self.name, "file_ids": 0, "file_rows": 0, "index": None}
        rows = 0; bad = 0
        with tempfile.TemporaryDirectory(prefix="cvr_index_status_") as td:
            tcon = sqlite3.connect(os.path.join(td, "file_ids.db"))
            try:
                tcon.execute("PRAGMA journal_mode=OFF")
                tcon.execute("PRAGMA synchronous=OFF")
                tcon.execute("PRAGMA temp_store=FILE")
                tcon.execute("CREATE TABLE file_ids(id TEXT PRIMARY KEY)")
                batch = []
                streams = []
                for ap in self._archives():
                    streams.append(gzip.open(ap, "rb"))
                if self.path.exists():
                    streams.append(open(self.path, "rb"))
                for f in streams:
                    with f:
                        for line in f:
                            if not line.strip():
                                continue
                            rows += 1
                            try:
                                rid = json.loads(line)["id"]
                            except Exception:
                                bad += 1
                                continue
                            if not isinstance(rid, str):
                                rid = str(rid)
                            batch.append((rid,))
                            if len(batch) >= 5000:
                                tcon.executemany("INSERT OR IGNORE INTO file_ids(id) VALUES(?)", batch)
                                batch.clear()
                if batch:
                    tcon.executemany("INSERT OR IGNORE INTO file_ids(id) VALUES(?)", batch)
                tcon.commit()
                n_ids = tcon.execute("SELECT COUNT(*) FROM file_ids").fetchone()[0]
                out.update(file_rows=rows, file_ids=n_ids, bad_lines=bad, duplicate_rows=rows - bad - n_ids)
                ip = self.path.parent / (self.path.name + ".idx.db")
                if ip.exists():
                    tcon.execute("ATTACH DATABASE ? AS ix", (f"file:{ip}?mode=ro",))
                    idx_n = tcon.execute("SELECT COUNT(*) FROM ix.ids").fetchone()[0]
                    kv = dict(tcon.execute("SELECT k, v FROM ix.kvs"))
                    missing = tcon.execute(
                        "SELECT COUNT(*) FROM file_ids WHERE id NOT IN (SELECT id FROM ix.ids)").fetchone()[0]
                    extra = tcon.execute(
                        "SELECT COUNT(*) FROM ix.ids WHERE id NOT IN (SELECT id FROM file_ids)").fetchone()[0]
                    out["index"] = {"ids": idx_n, "missing": missing, "extra": extra,
                                    "off": kv.get("off"), "complete_from_start": kv.get("complete_from_start"),
                                    "file_bytes": self.path.stat().st_size if self.path.exists() else 0}
                    out["ok"] = (missing == 0 and extra == 0 and bad == 0
                                 and kv.get("complete_from_start") == "1")
                else:
                    out["ok"] = bad == 0 and (not self.path.exists() or self.path.stat().st_size < LEDGER_IDX_MIN_BYTES)
            finally:
                tcon.close()
        return out

    def _has_id(self, rid):
        if self._disk:
            return self._open_idx().execute("SELECT 1 FROM ids WHERE id=? LIMIT 1", (rid,)).fetchone() is not None
        return rid in self._ids

    def _has_call_id(self, call_mint):
        if self._disk:
            return self._open_idx().execute(
                "SELECT 1 FROM ids WHERE call_mint=? LIMIT 1", (call_mint,)
            ).fetchone() is not None
        return call_mint in self._calls

    def _refresh(self):
        # Serialize index refreshes/rebuilds across processes with the ledger's own lock (re-entrant per instance,
        # because append() refreshes while already holding it). flock conflicts between two fds of one process too,
        # so the depth counter avoids self-deadlock.
        if self._lock_depth():
            return self._refresh_locked()
        with self.locked():
            return self._refresh_locked()

    def _refresh_locked(self):
        if self._ids is None:
            self._reset()
        try:
            size = self.path.stat().st_size
        except FileNotFoundError:
            return
        if size < self._off:          # never expected (append-only); rebuild rather than trust a stale index
            if self._disk and self._rotation_explains_shrink(size):
                # Dec 28 2026 rotation: keep the id index (it still holds archived ids, so they are never
                # re-appended); rescan the live suffix from byte 0.
                self._off = 0
            else:
                self._reset()
                self._drop_idx()
        if size == self._off:
            return
        want_disk = size >= LEDGER_IDX_MIN_BYTES
        if not want_disk and self._disk and self._archives():
            want_disk = True          # rotated outcomes: the live suffix may be small, the index still holds archived ids
        if want_disk:
            if not self._disk:
                # New process, or first time this file crossed the size bar: adopt the persisted index only
                # if it is marked complete from byte 0; otherwise _prepare_disk resets to byte 0 and the
                # scan below rebuilds the whole index (Dec 22 2026 fix).
                self._prepare_disk(size)
        if size == self._off:
            return
        batch = []
        pos = self._off
        self._off_start0 = (self._off == 0) or self._idx_marked_complete()
        if self._off == 0 and self._archives():
            # Dec 28 2026 rotation: a scan from byte 0 must also index the archived prefix rows.
            for ap in self._archives():
                with gzip.open(ap, "rb") as g:
                    for line in g:
                        if line.strip():
                            self._ingest(json.loads(line), want_disk, batch)
        buf = b""
        with open(self.path, "rb") as f:
            f.seek(self._off)
            while True:
                chunk = f.read(LEDGER_REFRESH_CHUNK)
                if not chunk:
                    break
                buf += chunk
                parts = buf.split(b"\n")
                buf = parts.pop()
                for line in parts:
                    pos += len(line) + 1
                    if not line.strip():
                        continue
                    self._ingest(json.loads(line), want_disk, batch)
                    if want_disk and len(batch) >= 5000:
                        self._off = pos
                        self._flush_idx(batch)
        self._off = pos
        if want_disk:
            self._flush_idx(batch, force=True)   # always persist off/last/marker, even if the last batch was flushed
            self._disk = True
            if self._ids:
                self._ids.clear(); self._meta.clear(); self._calls.clear()

    _load = _refresh                  # backwards-compatible name

    def _lock_depth(self):
        return getattr(self._lock_tls, "depth", 0)

    class _Lock:
        def __init__(self, ledger):
            self.ledger = ledger
            self.path = ledger.lock_path
        def __enter__(self):
            import fcntl
            lg = self.ledger
            if lg._lock_depth():
                lg._lock_tls.depth += 1
                return self
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.f = open(self.path, "a")
            try:
                fcntl.flock(self.f.fileno(), fcntl.LOCK_EX)
            except BaseException:
                self.f.close()        # do not leak the fd if flock is interrupted or fails
                raise
            lg._lock_tls.depth = 1
            return self
        def __exit__(self, *a):
            import fcntl
            lg = self.ledger
            lg._lock_tls.depth = lg._lock_depth() - 1
            if lg._lock_depth():
                return
            try:
                fcntl.flock(self.f.fileno(), fcntl.LOCK_UN)
            finally:
                self.f.close()

    def locked(self):
        return Ledger._Lock(self)

    # Dec 22 2026 hardening: refresh AND read inside one lock hold, so another process rebuilding the
    # sqlite index (which empties it first) can never make a read between the two return False/None/0.
    def has(self, rid):
        with self.locked():
            self._refresh(); return self._has_id(rid)

    def has_call(self, call_mint):
        with self.locked():
            self._refresh(); return self._has_call_id(call_mint)

    def append(self, rid, data):
        ROOT.mkdir(parents=True, exist_ok=True)
        with self.locked():
            self._refresh()           # true tail: last hash + ids as of this moment, under the lock
            if self._has_id(rid):
                return None
            if data.get("call_mint") and self._has_call_id(data["call_mint"]):
                return None           # refuse a second match for a call that is already matched
            body = {"id": rid, "version": VERSION, "written_at": pt_now().isoformat(timespec="seconds"),
                    "data": data, "prev_hash": self._last}
            body["hash"] = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
            with open(self.path, "a") as f:
                f.write(json.dumps(body, default=str) + "\n")
                f.flush(); os.fsync(f.fileno())
            self._refresh()
        return body

    def meta(self, rid):
        """(written_at, state) of the FIRST row with this id."""
        with self.locked():
            return self._meta_locked(rid)

    def _meta_locked(self, rid):
        self._refresh()
        if self._disk:
            row = self._open_idx().execute("SELECT written_at, state FROM ids WHERE id=?", (rid,)).fetchone()
            return (row[0], row[1]) if row else None
        return self._meta.get(rid)

    def iter_rows(self):
        """Yield each ledger row without loading the whole file into a list.
        outcomes: rotated archives (oldest first) first, then the live file (Dec 28 2026 rotation)."""
        for ap in self._archives():
            with gzip.open(ap, "rt") as g:
                for line in g:
                    if line.strip():
                        yield json.loads(line)
        if not self.path.exists():
            return
        with open(self.path, "r") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)

    def row_count(self):
        with self.locked():
            return self._row_count_locked()

    def _row_count_locked(self):
        self._refresh()
        if self._disk:
            return self._open_idx().execute("SELECT COUNT(*) FROM ids").fetchone()[0]
        n = 0
        for ap in self._archives():
            with gzip.open(ap, "rb") as g:
                for line in g:
                    if line.strip():
                        n += 1
        if not self.path.exists():
            return n
        with open(self.path, "rb") as f:
            for line in f:
                if line.strip():
                    n += 1
        return n

    def rows(self):
        return list(self.iter_rows() or [])

    def verify_detail(self, fix_at=None):
        """Hash chain check that separates historic forks (written before LEDGER_LOCK_FIX_AT) from new ones.
        bad_hash: a row whose own hash does not match its body (tampering/corruption) -> always fails.
        fork: prev_hash is not the previous line's hash. stale_parent=True means it points at an EARLIER row's hash
        (the concurrent-writer bug); False means an unknown parent (also fails). Duplicate ids are counted the same way."""
        cut = datetime.fromisoformat(fix_at or LEDGER_LOCK_FIX_AT)
        prev, seen_h, seen_id = "0" * 64, set(), set()
        out = {"rows": 0, "bad_hash": [], "historic_forks": [], "new_forks": [], "unknown_parent": [],
               "historic_duplicate_ids": 0, "new_duplicate_ids": 0, "fix_at": cut.isoformat()}
        for i, r in enumerate(self.iter_rows() or [], 1):
            out["rows"] += 1
            h = r.pop("hash")
            if hashlib.sha256(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest() != h:
                out["bad_hash"].append(i)
            new = datetime.fromisoformat(r["written_at"]) >= cut
            if r["prev_hash"] != prev:
                if r["prev_hash"] not in seen_h:
                    out["unknown_parent"].append(i)
                (out["new_forks"] if new else out["historic_forks"]).append(i)
            if r["id"] in seen_id:
                out["new_duplicate_ids" if new else "historic_duplicate_ids"] += 1
            seen_id.add(r["id"]); seen_h.add(h); prev = h
        out["ok_strict"] = not (out["bad_hash"] or out["historic_forks"] or out["new_forks"] or out["historic_duplicate_ids"] or out["new_duplicate_ids"])
        out["ok"] = not (out["bad_hash"] or out["new_forks"] or out["unknown_parent"] or out["new_duplicate_ids"])
        out["first_historic_fork_line"] = out["historic_forks"][0] if out["historic_forks"] else None
        out["n_historic_forks"] = len(out["historic_forks"]); out["n_new_forks"] = len(out["new_forks"])
        return out

    def verify(self):
        """True when every row hash is intact and there is no fork/duplicate written after the lock fix.
        Historic (pre-fix) forks are tolerated here; see verify_detail()["ok_strict"] for the strict view."""
        return self.verify_detail()["ok"]

L = {n: Ledger(n) for n in ("events", "draws", "matched", "outcomes")}

def set_paths(root=None, pools_db=None, repeat_callers=None, drafts=None):
    """Tests/dry runs: point every file at another place. Returns the old values."""
    global ROOT, DB_PATH, POOLS_DB, REPEAT_CALLERS, DRAFTS, PIDFILE, LOG
    old = dict(root=ROOT, pools_db=POOLS_DB, repeat_callers=REPEAT_CALLERS, drafts=DRAFTS)
    if root is not None:
        ROOT = Path(root); DB_PATH = ROOT / "samples.db"; PIDFILE = ROOT / "run.pid"; LOG = ROOT / "run.log"
        for n in list(L):
            try:
                L[n].close()
            except Exception:
                pass
            L[n] = Ledger(n)
    if pools_db is not None: POOLS_DB = Path(pools_db)
    if repeat_callers is not None: REPEAT_CALLERS = Path(repeat_callers)
    if drafts is not None: DRAFTS = Path(drafts)
    return old

# ---------------------------------------------------------------- sample store
# Nov 18 2026 8:58 PM Pacific (Mike approved "Do all suggestions"): retry when SQLite
# reports "database is locked" (the 2:16 PM ingest-calls crash left 9 call events
# without a match row; the always-on collector later filled them). Also reopen
# leftover unmatched events on a later ingest-calls run (append-once).
SQLITE_LOCK_RETRIES = 5
SQLITE_LOCK_BACKOFF_S = (0.5, 1.0, 2.0, 4.0, 8.0)
INGEST_MATCH_PENDING_LIMIT = 50   # catch up leftovers in one ingest; tick stays at 5


def is_lock_error(exc):
    if not isinstance(exc, sqlite3.OperationalError):
        return False
    msg = str(exc).lower()
    return "locked" in msg or "busy" in msg


def sqlite_retry(fn, *, retries=SQLITE_LOCK_RETRIES, backoff=SQLITE_LOCK_BACKOFF_S,
                 sleep=time.sleep):
    """Run fn(), backing off when SQLite says the database is locked or busy."""
    last = None
    n = max(0, int(retries))
    for i in range(n + 1):
        try:
            return fn()
        except sqlite3.OperationalError as e:
            last = e
            if not is_lock_error(e) or i >= n:
                raise
            delay = backoff[i] if i < len(backoff) else backoff[-1]
            log(f"database is locked; retry {i + 1}/{n} in {delay}s")
            if sleep:
                sleep(delay)
    raise last


def db():
    ROOT.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=60)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=60000")
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
    CREATE TABLE IF NOT EXISTS track(mint TEXT, arm TEXT, t0 REAL, stratum TEXT, weight REAL, pool TEXT,
        launch_ts REAL, next_due REAL, end_ts REAL, dense_until REAL, misses INTEGER DEFAULT 0,
        PRIMARY KEY(mint, arm, t0));
    CREATE INDEX IF NOT EXISTS track_due ON track(next_due);
    CREATE TABLE IF NOT EXISTS samples(mint TEXT, ts REAL, price REAL, fdv REAL, liq REAL, vol_h24 REAL,
        pair TEXT, dex TEXT, ok INTEGER, src TEXT);
    CREATE INDEX IF NOT EXISTS samples_m ON samples(mint, ts);
    CREATE TABLE IF NOT EXISTS candles(mint TEXT, pool TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL,
        PRIMARY KEY(mint, ts));
    CREATE TABLE IF NOT EXISTS ohlcv_fetch(mint TEXT, t0 REAL, horizon INTEGER, fetched_at REAL, n INTEGER,
        PRIMARY KEY(mint, t0, horizon));
    """)
    con.execute("""CREATE TABLE IF NOT EXISTS outcome_upto(
        mint TEXT, arm TEXT, t0 REAL, upto_h INTEGER,
        PRIMARY KEY(mint, arm, t0))""")
    return con

def pools_ro():
    if not POOLS_DB.exists():
        return None
    con = sqlite3.connect(f"file:{POOLS_DB}?mode=ro", uri=True, timeout=60)
    con.row_factory = sqlite3.Row
    return con

# ---------------------------------------------------------------- data sources (lazy import: tests stay offline)
def _src():
    import sources  # prepump_system/sources.py (per-host limiter, 429 backoff, never raises)
    return sources

def dx_fetch(mints, src="dx"):
    """{mint: normalised best pair} for <=30 mints; None on failure."""
    return _src().dx_tokens(list(mints))

def gt_candles(pool, aggregate=15, limit=1000):
    return _src().gt_ohlcv(pool, aggregate=aggregate, limit=limit)

# ---------------------------------------------------------------- census + panel draws
def stratum_for(dexes):
    return "amm" if any(d not in BONDING_DEXES for d in dexes if d) else "bonding"

def hour_universe(con, h_start):
    """Unique mints whose FIRST collector discovery is in [h_start, h_start+1h)."""
    q = """SELECT p.mint, p.pool, p.dex, p.discovered_ts, p.d0 FROM pools p
           WHERE p.discovered_ts >= ? AND p.discovered_ts < ? ORDER BY p.discovered_ts"""
    first = {}
    for r in con.execute(q, (h_start, h_start + 3600)):
        m = r["mint"]
        if not m or m == CCAT:
            continue
        first.setdefault(m, dict(r))
    if not first:
        return []
    # drop mints already discovered before this hour (re-listed pools)
    earlier = set()
    ms = list(first)
    for i in range(0, len(ms), 500):
        chunk = ms[i:i + 500]
        q2 = f"SELECT DISTINCT mint FROM pools WHERE discovered_ts < ? AND mint IN ({','.join('?' * len(chunk))})"
        earlier.update(r[0] for r in con.execute(q2, [h_start] + chunk))
    out = []
    for m, r in first.items():
        if m in earlier:
            continue
        dexes = [x[0] for x in con.execute("SELECT dex FROM pools WHERE mint = ?", (m,))]
        r["stratum"] = stratum_for(dexes)
        try:
            r["d0"] = json.loads(r["d0"]) if r.get("d0") else {}
        except Exception:
            r["d0"] = {}
        out.append(r)
    return sorted(out, key=lambda r: r["mint"])

def draw_hour(h_start, now_ts=None, pcon=None, con=None):
    """Lock census + panel for one closed PT hour. Idempotent (one ledger row per hour)."""
    rid = f"draw|{iso(h_start)}"
    if L["draws"].has(rid):
        return None
    pcon = pcon or pools_ro()
    if pcon is None:
        return None
    uni = hour_universe(pcon, h_start)
    con = con or db()
    strata = {"amm": [r for r in uni if r["stratum"] == "amm"], "bonding": [r for r in uni if r["stratum"] == "bonding"]}
    panel, incl = [], {}
    for s, rs in strata.items():
        ms = [r["mint"] for r in rs]
        rng = random.Random(seed_int(VERSION, "panel", iso(h_start), s))
        rng.shuffle(ms)
        k = min(PANEL_QUOTA_CAPPED[s], len(ms))
        panel += [(m, s) for m in ms[:k]]
        incl[s] = (k / len(ms)) if ms else None
    by = {r["mint"]: r for r in uni}
    for r in uni:
        t0 = r["discovered_ts"]
        con.execute("INSERT OR IGNORE INTO track VALUES(?,?,?,?,?,?,?,?,?,?,0)",
                    (r["mint"], "census", t0, r["stratum"], 1.0, r["pool"], t0, t0 + 3600, t0 + 168 * 3600, None))
        d0 = r["d0"] or {}
        if d0.get("price"):
            con.execute("INSERT INTO samples VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (r["mint"], t0, d0.get("price"), d0.get("fdv"), d0.get("liq"), None, r["pool"], r["dex"], 1, "collector_d0"))
    for m, s in panel:
        r = by[m]; t0 = r["discovered_ts"]
        w = 1.0 / incl[s] if incl[s] else None
        con.execute("INSERT OR IGNORE INTO track VALUES(?,?,?,?,?,?,?,?,?,?,0)",
                    (m, "panel", t0, s, w, r["pool"], t0, t0 + PANEL_DENSE_S, t0 + 168 * 3600, t0 + 24 * 3600))
    con.commit()
    data = {"hour_start_pt": iso(h_start), "universe_n": len(uni),
            "strata_n": {s: len(v) for s, v in strata.items()},
            "census_n": len(uni), "panel_n": len(panel), "panel_quota": PANEL_QUOTA_CAPPED,
            "panel_inclusion_prob": incl, "panel_mints": [m for m, _ in panel],
            "seed": [VERSION, "panel", iso(h_start)],
            "universe_label": "Unique mints first discovered that PT hour by the GeckoTerminal new_pools collector (captured universe; collector outages reduce it)"}
    return L["draws"].append(rid, data)

def draw_closed_hours(now_ts=None, max_hours=48):
    now_ts = now_ts or time.time()
    start = datetime.fromisoformat(REGISTERED_AT).timestamp()
    start = start - (start % 3600)                       # PT offset is whole hours
    pcon = pools_ro(); con = db(); out = []
    h = start
    while h + 3600 + 300 <= now_ts and len(out) < max_hours:
        row = draw_hour(h, now_ts, pcon, con)
        if row:
            out.append(row)
        h += 3600
    return out

# ---------------------------------------------------------------- sampling (census/panel via DexScreener)
def _next_due(arm, t0, ts_done, dense_until, end_ts):
    if arm == "census":
        for h in HORIZONS_H:
            if t0 + h * 3600 > ts_done + 60:
                return t0 + h * 3600
        return None
    step = PANEL_DENSE_S if (dense_until and ts_done < dense_until) else PANEL_SPARSE_S
    # next point on the t0-aligned grid strictly after this sample, so horizons land on samples
    k = math.floor((ts_done - t0) / step + 1e-9) + 1
    nxt = t0 + k * step
    return nxt if nxt <= end_ts + 1 else None

def sample_due(now_ts=None, budget=DX_CALLS_PER_TICK, fetch=None):
    now_ts = now_ts or time.time(); fetch = fetch or dx_fetch
    con = db()
    due = con.execute("""SELECT * FROM track WHERE arm IN ('census','panel') AND next_due IS NOT NULL
                         AND next_due <= ? ORDER BY next_due LIMIT ?""", (now_ts, budget * 30)).fetchall()
    mints = sorted({r["mint"] for r in due})
    got_all, calls = {}, 0
    for i in range(0, len(mints), 30):
        if calls >= budget:
            break
        chunk = mints[i:i + 30]
        res = fetch(chunk); calls += 1
        if res is None:
            continue
        ts = time.time() if fetch is dx_fetch else now_ts
        for m in chunk:
            p = res.get(m)
            if p:
                con.execute("INSERT INTO samples VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (m, ts, p.get("price"), p.get("fdv"), p.get("liq"), p.get("vol_h24"), p.get("pair"), p.get("dex"), 1, "dexscreener"))
            else:
                con.execute("INSERT INTO samples VALUES(?,?,?,?,?,?,?,?,?,?)", (m, ts, None, None, None, None, None, None, 0, "dexscreener_missing"))
            got_all[m] = p
    for r in due:
        if r["mint"] not in got_all:
            continue
        p = got_all[r["mint"]]
        misses = r["misses"] + (0 if (p and (p.get("liq") is None or p.get("liq") >= DEAD_LIQ)) else 1)
        dense_until = r["dense_until"]
        # dead for 3 samples after 6h -> horizons only (keeps the 24h/7d checks, saves budget)
        nd_arm = r["arm"]
        if r["arm"] == "panel" and misses >= 3 and now_ts > r["t0"] + 6 * 3600:
            nd_arm = "census"
        nxt = _next_due(nd_arm, r["t0"], now_ts, dense_until, r["end_ts"])
        con.execute("UPDATE track SET next_due=?, misses=? WHERE mint=? AND arm=? AND t0=?",
                    (nxt, misses, r["mint"], r["arm"], r["t0"]))
    con.commit()
    return {"due_rows": len(due), "mints": len(mints), "dx_calls": calls, "sampled": len(got_all)}

# ---------------------------------------------------------------- called events
def repeat_caller_set():
    if not REPEAT_CALLERS.exists():
        return set()
    return {k.lower() for k in json.loads(REPEAT_CALLERS.read_text())}

def _post_ts(x):
    """Post time as epoch seconds, or None when missing/unparseable (never raises).

    Dec 20 2026 (Kepler #2 review): accepts ISO-8601 ("...Z" or offsets) and X/Twitter v1.1 dates
    ("Sun Dec 20 23:00:00 +0000 2026"); anything else returns None so one bad timestamp only skips that post
    instead of aborting ingestion of every remaining source file. Naive ISO times are read as UTC."""
    s = x.get("created_at_utc") if isinstance(x, dict) else None
    if s is None or isinstance(s, bool):
        return None
    if isinstance(s, (int, float)):
        return float(s) if math.isfinite(s) else None
    if not isinstance(s, str) or not s.strip():
        return None
    s = s.strip()
    dt = None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        try:
            dt = datetime.strptime(s, "%a %b %d %H:%M:%S %z %Y")
        except (ValueError, TypeError):
            return None
    try:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except (ValueError, OverflowError, OSError):
        return None

def call_source_files():
    """All Red Flags X-scan post files the called arm reads (Dec 20 2026: both layouts)."""
    files = list(DRAFTS.glob("*/*/x_scan/posts.json"))
    if REDFLAGS_ROOT and Path(REDFLAGS_ROOT).exists():
        rf = Path(REDFLAGS_ROOT)
        files += list(rf.glob("candidates_*/xrun*/x_scan/posts.json"))
        files += list(rf.glob("candidates_*/x_posts_raw.json"))
        files += list(rf.glob("candidates_*/x_posts_window.json"))
    # Dec 20 2026 (Kepler #2 review): posts.json first. '_' sorts before 'r', so plain sorted() put
    # x_posts_raw.json / x_posts_window.json ahead of candidates_*/xrun*/x_scan/posts.json, and on a timestamp tie
    # the raw/window dump (kind, call_phrase, claim_multiples, tickers all None) won. posts.json carries that metadata.
    return sorted(set(files), key=lambda f: (0 if Path(f).name == "posts.json" else 1, str(f)))


def _urls_text(urls):
    """Join URL strings from an entities.urls / urls list; tolerates None, non-lists and non-dict entries."""
    if urls is None:
        return ""
    if isinstance(urls, str):
        return urls
    if isinstance(urls, dict):
        urls = [urls]
    if not isinstance(urls, (list, tuple)):
        return str(urls)
    out = []
    for u in urls:
        if isinstance(u, dict):
            out.append(str(u.get("expanded_url") or u.get("url") or ""))
        elif u is not None:
            out.append(str(u))
    return " ".join(out)


def _norm_posts(pp):
    """Yield posts in the posts.json shape from posts.json, x_posts_raw.json (X API fields) or x_posts_window.json (t/u/txt)."""
    try:
        data = json.loads(Path(pp).read_text())
    except Exception:
        return
    if isinstance(data, dict):
        data = data.get("posts") or data.get("data") or []
    if not isinstance(data, list):
        return
    for x in data:
        if not isinstance(x, dict):
            continue
        if "username" in x and "created_at_utc" in x:
            yield x
            continue
        if "username" in x and "created_at" in x:          # raw X API dump
            text = x.get("text") or ""
            if not isinstance(text, str):
                text = str(text)
            mints = x.get("mints")
            if mints is None:
                ents = x.get("entities")
                mints = _mints_in_text(text + " " + _urls_text(ents.get("urls") if isinstance(ents, dict) else None))
            yield {"username": x.get("username"), "created_at_utc": x.get("created_at"), "url": x.get("url"),
                   "kind": None, "call_phrase": None, "claim_multiples": None, "tickers": None,
                   "mints": mints, "mints_via_referenced": []}
            continue
        if "u" in x and "t" in x:                            # compact window dump
            mints = x.get("mints")
            if mints is None:
                t_ = x.get("txt") or ""
                mints = _mints_in_text((t_ if isinstance(t_, str) else str(t_)) + " " + _urls_text(x.get("urls")))
            yield {"username": x.get("u"), "created_at_utc": x.get("t"), "url": f"https://x.com/{x.get('u')}/status/{x.get('id')}",
                   "kind": None, "call_phrase": None, "claim_multiples": None, "tickers": None,
                   "mints": mints, "mints_via_referenced": []}


def _mints_in_text(text):
    import re
    out = []
    # Dec 20 2026 (Kepler #2 review): anchor on base58 boundaries so a longer base58 string (e.g. an 87-88 char
    # Solana transaction signature in a solscan.io/tx/... link) is never sliced into fake 32-44 char "mints".
    if not isinstance(text, str):
        text = "" if text is None else str(text)
    for m in re.findall(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])", text):
        if m not in out:
            out.append(m)
    return out


def collect_call_events(run_dirs=None):
    """Earliest post per mint by a listed repeat caller, across the given (or all) x_scan run dirs."""
    lst = repeat_caller_set()
    if run_dirs:
        files = []
        for d in run_dirs:
            d = Path(d)
            files.append(d if d.is_file() else (d / "posts.json" if d.name == "x_scan" else d / "x_scan" / "posts.json"))
    else:
        files = call_source_files()
    ev = {}
    for pp in files:
        pp = Path(pp)
        if not pp.exists():
            continue
        for x in _norm_posts(pp):
            u = x.get("username")
            if not isinstance(u, str) or u.lower() not in lst:
                continue
            ts = _post_ts(x)
            if ts is None:
                continue
            ms = x.get("mints") or []
            mr = x.get("mints_via_referenced") or []
            ms = [ms] if isinstance(ms, str) else (ms if isinstance(ms, (list, tuple)) else [])
            mr = [mr] if isinstance(mr, str) else (mr if isinstance(mr, (list, tuple)) else [])
            for m in list(ms) + list(mr):
                if not m or not isinstance(m, str) or m == CCAT:
                    continue
                cur = ev.get(m)
                richer_tie = (cur is not None and ts == cur["t0"] and cur.get("post_kind") is None
                              and x.get("kind") is not None)
                if cur is None or ts < cur["t0"] or richer_tie:
                    ev[m] = {"mint": m, "t0": ts, "post_url": x.get("url"), "post_kind": x.get("kind"),
                             "call_phrase": x.get("call_phrase"), "claim_multiples": x.get("claim_multiples"),
                             "tickers": x.get("tickers"), "source_file": str(pp)}
        # n accounts per mint (counts only; names stay private in the source files)
    return ev, len(lst)

def ingest_calls(run_dirs=None, now_ts=None, fetch=None, do_match=True, sleep=time.sleep):
    now_ts = now_ts or time.time(); fetch = fetch or dx_fetch
    ev, n_list = collect_call_events(run_dirs)
    reg = datetime.fromisoformat(REGISTERED_AT).timestamp()
    new = [e for m, e in sorted(ev.items()) if not L["events"].has(f"call|{m}")]
    snaps = {}
    ms = [e["mint"] for e in new]
    for i in range(0, len(ms), 30):
        r = fetch(ms[i:i + 30])
        if r:
            snaps.update(r)

    def _append_new():
        con = db(); pcon = pools_ro(); added = []
        try:
            for e in new:
                m = e["mint"]; p = snaps.get(m) or {}
                first = None
                if pcon is not None:
                    row = pcon.execute("SELECT MIN(discovered_ts) FROM pools WHERE mint = ?", (m,)).fetchone()
                    first = row[0] if row else None
                launch_ts = first or p.get("created_ts")
                # Dec 20 2026: a late backfill (post older than LATE_INGEST_MAX_LAG_H at ingest) must not be matched on
                # TODAY's FDV/liquidity, which would break the registered "same band at detection" rule. Store no
                # at_detection so match_call records state=no_match; the called arm is still scored from OHLCV at t0.
                late = (now_ts - e["t0"]) > LATE_INGEST_MAX_LAG_H * 3600
                data = dict(e, t0_pt=pt_label(e["t0"]), detected_at_pt=pt_label(now_ts),
                            detection_lag_min=round((now_ts - e["t0"]) / 60, 1),
                            cohort="forward" if e["t0"] >= reg else "pilot_pre_registration",
                            repeat_caller_list_size=n_list, launch_ts=launch_ts,
                            launch_source="collector_first_discovery" if first else ("dexscreener_pairCreatedAt" if p.get("created_ts") else None),
                            at_detection=({k: p.get(k) for k in ("pair", "dex", "price", "fdv", "liq", "vol_h24", "created_ts")} if p else None) if not late else None)
                if late:
                    data["late_ingest"] = True
                    data["late_ingest_note"] = f"ingested > {LATE_INGEST_MAX_LAG_H} h after the post (source-path gap fixed Dec 20 2026); not matched"
                row = L["events"].append(f"call|{m}", data)
                if not row:
                    continue
                added.append(row)
                con.execute("INSERT OR IGNORE INTO track VALUES(?,?,?,?,?,?,?,?,?,?,0)",
                            (m, "called", e["t0"], None, 1.0, p.get("pair"), launch_ts, e["t0"] + 3600, e["t0"] + 168 * 3600, None))
                if p:
                    con.execute("INSERT INTO samples VALUES(?,?,?,?,?,?,?,?,?,?)",
                                (m, now_ts, p.get("price"), p.get("fdv"), p.get("liq"), p.get("vol_h24"), p.get("pair"), p.get("dex"), 1, "dexscreener_detection"))
            con.commit()
            return added, con, pcon
        except Exception:
            try:
                con.close()
            except Exception:
                pass
            if pcon is not None:
                try:
                    pcon.close()
                except Exception:
                    pass
            raise

    added, con, pcon = sqlite_retry(_append_new, sleep=sleep)
    try:
        if do_match:
            # Also rematch leftover events from a prior locked crash (append-once).
            def _match_all():
                return match_pending(
                    limit=INGEST_MATCH_PENDING_LIMIT, fetch=fetch, now_ts=now_ts,
                    con=con, pcon=pcon,
                )
            sqlite_retry(_match_all, sleep=sleep)
        return added
    finally:
        try:
            con.close()
        except Exception:
            pass
        if pcon is not None:
            try:
                pcon.close()
            except Exception:
                pass

def _band(v, edges):
    if v is None:
        return None
    for i in range(len(edges) - 1):
        if edges[i] <= v < edges[i + 1]:
            return i
    return None

def match_key(fdv, liq):
    import observe
    b = observe.BANDS
    if fdv is None or liq is None or not (0 < fdv <= 10_000_000):
        return None
    return (_band(fdv, b["fdv_usd"]), _band(liq, b["liquidity_usd"]))

def match_call(ev, now_ts=None, fetch=None, con=None, pcon=None):
    m = ev["mint"]; rid = f"matched|{m}"
    if L["matched"].has(rid) or L["matched"].has_call(m):    # index re-reads rows other processes appended
        return None
    fetch = fetch or dx_fetch; con = con or db(); pcon = pcon or pools_ro()
    det = ev.get("at_detection") or {}
    key = match_key(det.get("fdv"), det.get("liq"))
    launch = ev.get("launch_ts")
    base = {"call_mint": m, "call_t0": iso(ev["t0"]), "match_key_fdv_liq_band": key, "per_call": MATCHED_PER_CALL,
            "method": "same PT launch hour (collector first discovery) + same observe.BANDS FDV and liquidity band at detection; "
                      "sorted eligible, Random(sha256(cvr-v1|matched|mint)), no reuse, bands never relaxed"}
    if key is None or launch is None or pcon is None:
        return L["matched"].append(rid, dict(base, state="no_match", reason="missing launch time or FDV/liquidity at detection", controls=[]))
    h0 = launch - (launch % 3600)   # PT is a whole-hour offset, so this is the PT launch hour
    uni = [r["mint"] for r in hour_universe(pcon, h0)]
    used = {m}
    for r in L["matched"].rows():                   # every control ever written (incl. historic duplicates) stays used
        used.update(r["data"].get("controls") or [])
    called = {r["data"]["mint"] for r in L["events"].rows()}
    cands = [x for x in uni if x not in used and x not in called]
    # Check collector-live mints first (a mint the collector already marked dead/lost cannot sit in a live band
    # unless the called token is also in the lowest band); seeded order inside each group; cap the DexScreener cost.
    st = {}
    for i in range(0, len(cands), 500):
        ch = cands[i:i + 500]
        for r in pcon.execute(f"SELECT mint, status FROM pools WHERE mint IN ({','.join('?' * len(ch))})", ch):
            if r[1] not in ("dead", "lost", "unseen"):
                st[r[0]] = "live"
    rng = random.Random(seed_int(VERSION, "cands", m)); rng.shuffle(cands)
    lowest = key == (0, 0)
    cands = sorted(cands, key=lambda x: 0 if (lowest or st.get(x) == "live") else 1)[:MATCH_CANDIDATE_CAP]
    cands = sorted(cands)
    elig = []
    for i in range(0, len(cands), 30):
        res = fetch(cands[i:i + 30]) or {}
        for c in cands[i:i + 30]:
            p = res.get(c)
            if p and match_key(p.get("fdv"), p.get("liq")) == key:
                elig.append((c, p))
    elig.sort(key=lambda x: x[0])
    rng = random.Random(seed_int(VERSION, "matched", m)); rng.shuffle(elig)
    chosen = elig[:MATCHED_PER_CALL]
    state = "matched" if len(chosen) == MATCHED_PER_CALL else ("partial" if chosen else "no_match")
    # Append first (locked, refuses a second match for this call); only the winning writer tracks its controls,
    # so a losing concurrent matcher can no longer add extra "matched" controls to samples.db.
    row = L["matched"].append(rid, dict(base, state=state, launch_hour_pt=iso(h0), hour_universe_n=len(uni),
                                        candidates_checked=len(cands), eligible=len(elig), controls=[c for c, _ in chosen]))
    if row is None:
        return None
    for c, p in chosen:
        con.execute("INSERT OR IGNORE INTO track VALUES(?,?,?,?,?,?,?,?,?,?,0)",
                    (c, "matched", ev["t0"], None, 1.0, p.get("pair"), launch, ev["t0"] + 3600, ev["t0"] + 168 * 3600, None))
    con.commit()
    return row

# ---------------------------------------------------------------- OHLCV for called + matched (same method)
def ohlcv_due(now_ts=None, budget=GT_CALLS_PER_TICK, fetch=None, sleep=time.sleep):
    now_ts = now_ts or time.time(); fetch = fetch or gt_candles
    con = db(); calls = 0; done = []
    rows = con.execute("SELECT * FROM track WHERE arm IN ('called','matched') ORDER BY t0").fetchall()
    for r in rows:
        for h in HORIZONS_H:
            if now_ts < r["t0"] + h * 3600 + 600:
                break
            if con.execute("SELECT 1 FROM ohlcv_fetch WHERE mint=? AND t0=? AND horizon=?", (r["mint"], r["t0"], h)).fetchone():
                continue
            # one fetch covers every horizon already elapsed
            if calls >= budget:
                con.commit(); return {"gt_calls": calls, "fetched": done}
            pool = r["pool"]
            if not pool:
                snap = dx_fetch([r["mint"]]) if fetch is gt_candles else None
                pool = (snap or {}).get(r["mint"], {}).get("pair") if snap else None
                if pool:
                    con.execute("UPDATE track SET pool=? WHERE mint=? AND arm=? AND t0=?", (pool, r["mint"], r["arm"], r["t0"]))
            cs = fetch(pool) if pool else None
            calls += 1
            if calls > 1 and fetch is gt_candles:
                sleep(GT_PACE_S)
            n = 0
            for c in cs or []:
                con.execute("INSERT OR IGNORE INTO candles VALUES(?,?,?,?,?,?,?,?)", (r["mint"], pool, int(c[0]), c[1], c[2], c[3], c[4], c[5]))
                n += 1
            # current liquidity for the horizon (DexScreener), same timing for called and matched
            if fetch is gt_candles:
                snap = dx_fetch([r["mint"]]) or {}
                p = snap.get(r["mint"])
                con.execute("INSERT INTO samples VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (r["mint"], time.time(), (p or {}).get("price"), (p or {}).get("fdv"), (p or {}).get("liq"),
                             (p or {}).get("vol_h24"), (p or {}).get("pair"), (p or {}).get("dex"), 1 if p else 0,
                             "dexscreener_horizon" if p else "dexscreener_missing"))
            for hh in HORIZONS_H:
                if now_ts >= r["t0"] + hh * 3600 + 600:
                    con.execute("INSERT OR IGNORE INTO ohlcv_fetch VALUES(?,?,?,?,?)", (r["mint"], r["t0"], hh, now_ts, n))
            done.append((r["mint"], r["arm"], n))
            break
    con.commit()
    return {"gt_calls": calls, "fetched": done}

# ---------------------------------------------------------------- outcomes
def _path(con, mint, t0, t1, use_candles):
    if use_candles:
        cs = con.execute("SELECT ts, o, h, l, c, v FROM candles WHERE mint=? AND ts>=? AND ts<=? ORDER BY ts",
                         (mint, int(t0) - 900, int(t1))).fetchall()
        return [dict(c) for c in cs]
    ss = con.execute("SELECT ts, price, fdv, liq, ok FROM samples WHERE mint=? AND ts>=? AND ts<=? ORDER BY ts",
                     (mint, t0 - 120, t1 + WINDOW_S[168])).fetchall()
    return [dict(s) for s in ss]

def compute_outcome(con, arm, mint, t0, h):
    t1 = t0 + h * 3600
    use_c = arm in ("called", "matched")
    out = {"arm": arm, "mint": mint, "t0": iso(t0), "horizon_h": h, "method": "gt_ohlcv_15m+dx_liq" if use_c else "dexscreener_samples"}
    if use_c:
        cs = _path(con, mint, t0, t1, True)
        before = [c for c in cs if c["ts"] + 900 <= t0 and c["ts"] + 900 > t0 - 1800]
        contain = [c for c in cs if c["ts"] <= t0 < c["ts"] + 900]
        if before:
            entry = before[-1]["c"]; entry_ts = before[-1]["ts"]
        elif contain:
            entry = contain[0]["o"]; entry_ts = contain[0]["ts"]
        else:
            return dict(out, state="unavailable", reason="no 15-min candle within 30 min of t0")
        span = [c for c in cs if entry_ts <= c["ts"] < t1]
        exit_c = [c for c in cs if c["ts"] <= t1 - 1 < c["ts"] + 900]
        liq_s = con.execute("SELECT liq, ok, ts, src FROM samples WHERE mint=? AND ts>=? AND src LIKE 'dexscreener%' ORDER BY ts LIMIT 1", (mint, t1 - 600)).fetchone()
        liq = liq_s["liq"] if liq_s else None
        out["liquidity_sample_pt"] = pt_label(liq_s["ts"]) if liq_s else None
        vanished = bool(liq_s) and not liq_s["ok"]
        if not exit_c:
            prior = [c for c in span if c["ts"] < t1]
            if not prior:
                return dict(out, state="unavailable", reason="no candle at horizon")
            exit_p = prior[-1]["c"]; quiet = True
        else:
            exit_p = exit_c[0]["c"]; quiet = False
        hi = max([c["h"] for c in span] or [entry]); lo = min([c["l"] for c in span] or [entry])
    else:
        ss = _path(con, mint, t0, t1, False)
        ok = [s for s in ss if s["ok"] and s["price"]]
        ent = [s for s in ok if abs(s["ts"] - t0) <= 900]
        if not ent:
            return dict(out, state="unavailable", reason="no baseline sample")
        entry = ent[0]["price"]
        win = WINDOW_S[h]
        near = sorted([s for s in ss if abs(s["ts"] - t1) <= win], key=lambda s: abs(s["ts"] - t1))
        if not near:
            return dict(out, state="unavailable", reason="no sample in horizon window")
        x = near[0]
        vanished = not x["ok"]
        exit_p = x["price"]; liq = x["liq"]; quiet = False
        span = [s for s in ok if t0 - 1 <= s["ts"] <= x["ts"]]
        hi = max([s["price"] for s in span] or [entry]); lo = min([s["price"] for s in span] or [entry])
        liqs = [s["liq"] for s in span if s["liq"] is not None]
        if liqs and liq is not None and max(liqs) > 0 and liq <= (1 - PULL_FRAC) * max(liqs) and exit_p and exit_p <= (1 - PULL_FRAC) * hi:
            out["liquidity_pull"] = True
    # dead = pair dropped by DexScreener (it delists inactive bonding-curve tokens) or pool liquidity < $1,000.
    # Bonding-curve pairs report no liquidity, so for them only "dropped" counts.
    dead = vanished or (liq is not None and liq < DEAD_LIQ)
    if dead and not exit_p:
        exit_p = 0.0
    price_ret = (exit_p / entry - 1.0) if (entry and exit_p is not None) else None
    gross = -1.0 if dead else price_ret   # same convention as second_look_eval.score_return (dead = -100%)
    return dict(out, state="dead" if dead else "observed", entry_price=entry, exit_price=exit_p,
                price_return_observed=price_ret, gross_return=gross, max_gain=(hi / entry - 1.0) if entry else None,
                max_drawdown=(lo / entry - 1.0) if entry else None, liquidity_usd=liq, dead=dead,
                no_trades_last_15m=quiet if use_c else None,
                liquidity_pull=out.get("liquidity_pull", False))

def _outcome_rid(arm, mint, t0, h):
    return f"outcome|{arm}|{mint}|{iso(t0)}|{h}h"

def outcomes_due(now_ts=None, limit=None, time_budget_s=None):
    """Write due outcome rows. limit / time_budget_s cap a single call (used by tick).

    Existing tests call this with no cap so a small fixture is fully scored.
    The always-on `run` loop passes OUTCOMES_PER_TICK and OUTCOMES_TIME_BUDGET_S
    so a tick cannot walk all 500k+ tracks or append unlimited fsyncs.
    Already-scored tracks are marked in outcome_upto and skipped later.
    """
    now_ts = now_ts or time.time()
    deadline = (time.time() + time_budget_s) if time_budget_s is not None else None
    con = db(); n = 0
    q = """SELECT t.mint, t.arm, t.t0, t.stratum, t.weight,
                  IFNULL(u.upto_h, 0) AS outcome_upto_h
           FROM track t
           LEFT JOIN outcome_upto u ON u.mint=t.mint AND u.arm=t.arm AND u.t0=t.t0
           WHERE t.t0 <= ? AND IFNULL(u.upto_h, 0) < 168
           ORDER BY t.t0"""
    for r in con.execute(q, (now_ts - 3600,)):
        if deadline is not None and time.time() >= deadline:
            break
        if limit is not None and n >= limit:
            break
        upto = r["outcome_upto_h"] or 0
        for h in HORIZONS_H:
            if deadline is not None and time.time() >= deadline:
                break
            if limit is not None and n >= limit:
                break
            if h <= upto:
                continue
            t1 = r["t0"] + h * 3600
            grace = WINDOW_S[h] + (900 if r["arm"] in ("called", "matched") else 0)
            if now_ts < t1 + (600 if r["arm"] in ("called", "matched") else 0):
                break
            rid = _outcome_rid(r["arm"], r["mint"], r["t0"], h)
            if r["arm"] in ("called", "matched"):
                f = con.execute("SELECT fetched_at FROM ohlcv_fetch WHERE mint=? AND t0=? AND horizon=?", (r["mint"], r["t0"], h)).fetchone()
                if not f:
                    continue          # never score called/matched before their candles are fetched
                if L["outcomes"].has(rid):
                    # v1 bug (Nov 15 ~10:02 PM Pacific): some rows were written before candles existed. They stay in
                    # the ledger; a revision row supersedes them once, and report() uses the latest revision.
                    base = L["outcomes"].meta(rid)
                    if not (base and base[1] == "unavailable" and base[0] < iso(f[0])
                            and not L["outcomes"].has(rid + "|rev1")):
                        upto = h
                        continue
                    o = compute_outcome(con, r["arm"], r["mint"], r["t0"], h)
                    o.update({"stratum": r["stratum"], "weight": r["weight"], "supersedes": rid,
                              "revision_reason": "first row was written before OHLCV candles were fetched"})
                    if L["outcomes"].append(rid + "|rev1", o):
                        n += 1
                    upto = h
                    continue
            if L["outcomes"].has(rid):
                upto = h
                continue
            o = compute_outcome(con, r["arm"], r["mint"], r["t0"], h)
            if o.get("state") == "unavailable" and now_ts < t1 + grace + 3600:
                continue  # still inside the grace window; try again next tick
            o.update({"stratum": r["stratum"], "weight": r["weight"]})
            if L["outcomes"].append(rid, o):
                n += 1
                upto = h
            elif L["outcomes"].has(rid):
                upto = h
        if upto != (r["outcome_upto_h"] or 0):
            con.execute(
                "INSERT INTO outcome_upto(mint, arm, t0, upto_h) VALUES(?,?,?,?) "
                "ON CONFLICT(mint, arm, t0) DO UPDATE SET upto_h=excluded.upto_h",
                (r["mint"], r["arm"], r["t0"], upto),
            )
    con.commit()
    return n

# ---------------------------------------------------------------- report (descriptive; no claims)
def _median(xs):
    xs = sorted(xs); n = len(xs)
    return None if not n else (xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2)

def _boot_median_diff(a, b, n=2000, seed=7):
    if len(a) < 5 or len(b) < 5:
        return None
    rng = random.Random(seed); d = []
    for _ in range(n):
        d.append(_median([rng.choice(a) for _ in a]) - _median([rng.choice(b) for _ in b]))
    d.sort(); return (d[int(0.025 * n)], d[int(0.975 * n)])

def _wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n; den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den; hw = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - hw), min(1.0, c + hw))

def first_matches():
    """FIRST (earliest) matched row per call is the only one counted. Later rows for the same call (the pre-fix
    concurrent-writer duplicates) are kept in the ledger but listed here as excluded duplicates."""
    first, dup_rows = {}, []
    for i, r in enumerate(L["matched"].iter_rows() or [], 1):
        k = r["data"].get("call_mint") or r["id"]
        if k in first:
            dup_rows.append({"line": i, "call_mint": k, "written_at": r["written_at"], "state": r["data"].get("state"),
                             "controls": r["data"].get("controls") or []})
        else:
            first[k] = dict(r["data"], _line=i, _written_at=r["written_at"])
    allowed = {(c, f.get("call_t0")) for f in first.values() for c in (f.get("controls") or [])}
    excl = []
    for d in dup_rows:
        f = first[d["call_mint"]]
        extra = [c for c in d["controls"] if c not in (f.get("controls") or [])]
        if extra:
            excl.append({"line": d["line"], "call_mint": d["call_mint"], "extra_controls": extra})
    states = {}
    for f in first.values():
        states[f.get("state")] = states.get(f.get("state"), 0) + 1
    return {"calls": len(first), "controls_counted": sum(len(f.get("controls") or []) for f in first.values()),
            "states": states, "allowed": allowed, "duplicate_rows": dup_rows,
            "calls_with_duplicate_rows": len({d["call_mint"] for d in dup_rows}),
            "calls_with_different_duplicate_controls": len({d["call_mint"] for d in dup_rows
                                                            if sorted(d["controls"]) != sorted(first[d["call_mint"]].get("controls") or [])}),
            "duplicate_row_controls": sum(len(d["controls"]) for d in dup_rows),
            "excluded_extra_controls": excl,
            "excluded_extra_control_mints": len({(e["call_mint"], c) for e in excl for c in e["extra_controls"]})}

def report():
    latest = {}
    for r in (L["outcomes"].iter_rows() or []):    # a |rev1 row supersedes its base row
        latest[r["data"].get("supersedes") or r["id"]] = r["data"]
    fm = first_matches()
    rows, excluded = [], []
    for d in latest.values():                       # matched arm: only controls from each call's FIRST match row
        if d.get("arm") == "matched" and (d.get("mint"), d.get("t0")) not in fm["allowed"]:
            excluded.append(d); continue
        rows.append(d)
    res = {"version": VERSION, "registered_at": REGISTERED_AT, "generated_pt": pt_now().strftime("%b %d %-I:%M %p Pacific"),
           "events": len(L["events"].rows()), "draw_hours": len(L["draws"].rows()),
           "census_universe_total": sum(r["data"]["universe_n"] for r in L["draws"].rows()),
           "panel_total": sum(r["data"]["panel_n"] for r in L["draws"].rows()), "arms": {},
           "matched_first_only": {"calls": fm["calls"], "controls_counted": fm["controls_counted"], "states": fm["states"],
               "excluded_duplicate_rows": len(fm["duplicate_rows"]), "calls_with_duplicate_rows": fm["calls_with_duplicate_rows"],
               "calls_with_different_duplicate_controls": fm["calls_with_different_duplicate_controls"],
               "duplicate_row_controls": fm["duplicate_row_controls"],
               "excluded_extra_control_mints": fm["excluded_extra_control_mints"],
               "excluded_matched_outcome_rows": len(excluded),
               "rule": "only the earliest matched row per call counts; later duplicate rows and their extra controls stay in the ledger but are excluded"}}
    for arm in ("called", "matched", "census", "panel"):
        for h in HORIZONS_H:
            xs = [r for r in rows if r["arm"] == arm and r["horizon_h"] == h]
            if not xs:
                continue
            g = [r["gross_return"] for r in xs if r.get("gross_return") is not None]
            k2 = sum(1 for r in xs if (r.get("max_gain") or -1) >= 1.0)
            kd = sum(1 for r in xs if r.get("dead"))
            k50 = sum(1 for g_ in g if g_ <= -0.5)
            res["arms"][f"{arm}_{h}h"] = {"n": len(xs), "n_unavailable": sum(1 for r in xs if r["state"] == "unavailable"),
                "median_return": _median(g), "share_maxgain_2x": (k2 / len(xs)), "ci_2x": _wilson(k2, len(xs)),
                "share_dead": kd / len(xs), "ci_dead": _wilson(kd, len(xs)),
                "share_down_50": (k50 / len(g)) if g else None}
    for h in HORIZONS_H:
        a = [r["gross_return"] for r in rows if r["arm"] == "called" and r["horizon_h"] == h and r.get("gross_return") is not None]
        b = [r["gross_return"] for r in rows if r["arm"] == "matched" and r["horizon_h"] == h and r.get("gross_return") is not None]
        res["arms"].setdefault(f"called_vs_matched_{h}h", {})["median_diff_ci95"] = _boot_median_diff(a, b)
        res["arms"][f"called_vs_matched_{h}h"]["inconclusive"] = min(len(a), len(b)) < 20
    return res

# ---------------------------------------------------------------- loop / status
def ensure_called_track(ev, con):
    """Re-insert a called-arm track row if a prior locked ingest committed the ledger but not SQLite."""
    det = ev.get("at_detection") or {}
    con.execute(
        "INSERT OR IGNORE INTO track VALUES(?,?,?,?,?,?,?,?,?,?,0)",
        (ev["mint"], "called", ev["t0"], None, 1.0, det.get("pair"), ev.get("launch_ts"),
         ev["t0"] + 3600, ev["t0"] + 168 * 3600, None),
    )


def match_pending(limit=5, fetch=None, now_ts=None, con=None, pcon=None):
    """Events whose matching was interrupted (or not yet done) get matched on later ticks. Append-once."""
    done = 0
    own_con = con is None
    con = con or db()
    own_pcon = pcon is None
    pcon = pcon if pcon is not None else pools_ro()
    try:
        for r in L["events"].rows():
            if limit is not None and done >= limit:
                break
            ev = r["data"]
            ensure_called_track(ev, con)
            if not L["matched"].has(f"matched|{ev['mint']}"):
                match_call(ev, now_ts=now_ts, fetch=fetch, con=con, pcon=pcon)
                done += 1
        if own_con:
            con.commit()
        return done
    finally:
        if own_con:
            try:
                con.close()
            except Exception:
                pass
        # do not close a caller-supplied pcon; leave pools_ro connections we opened alone
        # (read-only, short-lived; closing here is fine if we opened it)
        if own_pcon and pcon is not None:
            try:
                pcon.close()
            except Exception:
                pass

def tick():
    t = time.time()
    deadline = t + TICK_TIME_BUDGET_S
    mp = match_pending()
    d = draw_closed_hours(t, max_hours=DRAW_HOURS_PER_TICK) if time.time() < deadline else []
    s = sample_due(t) if time.time() < deadline else {"due_rows": 0, "mints": 0, "dx_calls": 0, "sampled": 0, "skipped": True}
    o = ohlcv_due(t) if time.time() < deadline else {"gt_calls": 0, "skipped": True}
    remain = max(1.0, deadline - time.time())
    n = outcomes_due(t, limit=OUTCOMES_PER_TICK, time_budget_s=min(OUTCOMES_TIME_BUDGET_S, remain)) if time.time() < deadline else 0
    rot = None
    try:                               # Dec 28 2026: daily outcomes rotation check (keep 7 days raw)
        import cvr_rotate_outcomes
        rot = cvr_rotate_outcomes.maybe_rotate(ROOT)
        if rot:
            log("outcomes rotation " + json.dumps(rot))
    except Exception as e:
        log(f"outcomes rotation error {type(e).__name__}: {e}")
    info = {"draw_hours": len(d), "census_added": sum(r["data"]["census_n"] for r in d),
            "panel_added": sum(r["data"]["panel_n"] for r in d), "sample": s, "ohlcv": {"gt_calls": o["gt_calls"]},
            "outcomes_written": n, "matched_pending_done": mp, "secs": round(time.time() - t, 1)}
    log("tick " + json.dumps(info))
    return info

RUN_LOCK = ROOT / "run.lock"      # Dec 17 2026 lock fix: single-instance kernel lock for the run loop
_RUN_LOCK_FH = None

def acquire_run_lock():
    """Take an exclusive non-blocking flock held for the life of the process. False if another run holds it.
    Unlike the pid file, a kernel lock cannot be stale, restored from a snapshot, or confused by pid reuse."""
    global _RUN_LOCK_FH
    import fcntl
    ROOT.mkdir(parents=True, exist_ok=True)
    fh = open(RUN_LOCK, "a")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return False
    _RUN_LOCK_FH = fh          # keep open: closing would release the lock
    return True

def run_lock_held():
    import fcntl
    if not RUN_LOCK.exists():
        return False
    try:
        with open(RUN_LOCK, "a") as fh:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return True
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:
        return False
    return False

def run_processes():
    """PIDs of live 'caller_vs_random.py run' processes (process scan, independent of the pid file)."""
    me = os.getpid(); out = []
    for d in Path("/proc").iterdir():
        if not d.name.isdigit() or int(d.name) == me:
            continue
        try:
            args = (d / "cmdline").read_bytes().split(b"\0")
        except Exception:
            continue
        args = [a.decode(errors="replace") for a in args if a]
        if len(args) >= 3 and "python" in Path(args[0]).name and Path(args[1]).name == "caller_vs_random.py" and args[2] == "run":
            out.append(int(d.name))
    return sorted(out)

def run_loop(interval=300):
    if not acquire_run_lock():
        log(f"run pid={os.getpid()} refused: another caller_vs_random run holds {RUN_LOCK.name}; exiting")
        print("caller_vs_random run already running (lock held); exiting")
        return
    others = run_processes()
    if others:
        # A run started before the lock fix holds no lock; never run beside it.
        log(f"run pid={os.getpid()} refused: existing caller_vs_random run process(es) {others}; exiting")
        print(f"caller_vs_random run already running (pid {others}); exiting")
        return
    PIDFILE.write_text(str(os.getpid()))
    stop = {"x": False}
    signal.signal(signal.SIGTERM, lambda *a: stop.__setitem__("x", True))
    while not stop["x"]:
        try:
            tick()
        except Exception as e:  # never die silently; next tick retries
            log(f"tick error {type(e).__name__}: {e}")
        for _ in range(interval):
            if stop["x"]:
                break
            time.sleep(1)

def running():
    try:
        pid = int(PIDFILE.read_text()); os.kill(pid, 0); return pid
    except Exception:
        return None

def _pid_is_cvr_run(pid):
    try:
        args = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except Exception:
        return False
    args = [a for a in args if a]
    return len(args) >= 3 and b"caller_vs_random.py" in args[1] and args[2] == b"run"

def ensure():
    # Dec 17 2026 lock fix: serialize concurrent ensure callers, and trust the kernel lock + process scan,
    # not only run.pid (a restored/stale run.pid made ensure start a second run on Dec 17).
    import fcntl
    ROOT.mkdir(parents=True, exist_ok=True)
    _efh = open(ROOT / "ensure.lock", "a")
    fcntl.flock(_efh.fileno(), fcntl.LOCK_EX)
    try:
        return _ensure_locked()
    finally:
        fcntl.flock(_efh.fileno(), fcntl.LOCK_UN); _efh.close()

def _ensure_locked():
    procs = run_processes()
    if len(procs) > 1:
        return f"running (pid {procs[0]}) DUPLICATE run processes {procs}"
    if procs:
        return f"running (pid {procs[0]})"
    if run_lock_held():
        return f"running (pid {running()})"
    pid = running()
    if pid and _pid_is_cvr_run(pid):
        return f"running (pid {pid})"
    p = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "run"], cwd=str(HERE),
                         stdout=open(ROOT / "run.out", "a"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         start_new_session=True)
    time.sleep(2)
    return f"started (pid {p.pid})"

def status():
    con = db()
    c = {r[0]: r[1] for r in con.execute("SELECT arm, COUNT(*) FROM track GROUP BY arm")}
    counts, verify, details = {}, {}, {}
    for k, v in L.items():
        counts[k] = v.row_count()
        d = v.verify_detail()          # one streamed pass; do not also call rows() / verify()
        verify[k] = d["ok"]
        details[k] = {x: y for x, y in d.items() if x not in ("historic_forks", "new_forks")}
    return {"running_pid": running(), "tracked": c,
            "samples": con.execute("SELECT COUNT(*) FROM samples").fetchone()[0],
            "candles": con.execute("SELECT COUNT(*) FROM candles").fetchone()[0],
            "ledger_rows": counts,
            "ledgers_verify": verify,
            "ledgers_verify_detail": details,
            "due_now": con.execute("SELECT COUNT(*) FROM track WHERE next_due<=?", (time.time(),)).fetchone()[0]}

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("ingest-calls"); i.add_argument("--run-dir", action="append")
    sub.add_parser("tick"); sub.add_parser("run"); sub.add_parser("ensure"); sub.add_parser("status"); sub.add_parser("report")
    a = ap.parse_args(argv)
    if a.cmd == "ingest-calls":
        rows = ingest_calls(a.run_dir)
        m = [r for r in L["matched"].rows() if r["data"]["call_mint"] in {x["data"]["mint"] for x in rows}]
        print(json.dumps({"new_call_events": len(rows), "matched_states": [r["data"]["state"] for r in m]}, indent=1))
    elif a.cmd == "tick":
        print(json.dumps(tick(), indent=1))
    elif a.cmd == "run":
        run_loop()
    elif a.cmd == "ensure":
        print(ensure())
    elif a.cmd == "status":
        print(json.dumps(status(), indent=1))
    elif a.cmd == "report":
        print(json.dumps(report(), indent=1, default=str))

if __name__ == "__main__":
    main()
