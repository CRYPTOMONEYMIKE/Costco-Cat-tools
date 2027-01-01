"""Shared plumbing for the PRIVATE, PAPER-ONLY pre-pump system.
No posting, no trading, no keys, GET-only free public data. Nothing here talks to Telegram/X."""
import os, json, time, sqlite3, hashlib, fcntl, datetime, threading, re, math, random, logging
from pathlib import Path
import requests

CODE = Path(__file__).resolve().parent
TZ = datetime.timezone(datetime.timedelta(hours=-7))   # Mike / group "PT" = UTC-7 (America/Dawson_Creek)
TZ_LABEL = "PT (UTC-7)"
MINT_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")

DEFAULT_CONFIG = {
    "config_version": "prepump-v1", "frozen_at": "2026-11-09T16:30:00-07:00",
    "note": "Thresholds frozen BEFORE data. Do not tune on results; bump config_version and start a new evaluation instead.",
    "discovery": {"pages": [1, 2, 3], "interval_s": 60},
    "stages_min": {"E3": 3, "S15": 15, "S30": 30, "S60": 60, "S6h": 360, "S24h": 1440},
    "stage_tolerance_min": {"E3": 10, "S15": 12, "S30": 15, "S60": 20, "S6h": 90, "S24h": 240},
    "hot_buys_for_early_trades": 8, "max_early_trade_pulls_per_tick": 6,
    "alive": {"vol_h1_min": 1000, "buys_h1_min": 20},
    "eligible": {"liq_min": 5000, "tx_h1_min": 50, "vol_h1_min": 3000},
    "prepump_watch": {"ret60_min": 0.50, "up_frac_min": 0.75, "min_candles": 3, "organic_share_min": 0.5,
                      "organic_vol_h1_min": 2000, "ctrl_per_flag": 3, "ctrl_window_h": 3, "ctrl_draw_after_h": 4,
                      "liq_buckets": [10000, 30000]},
    "outcome": {"hit_x": 2.0, "horizons_h": [6, 24], "min_coverage": 0.6},
    "poller": {"interval_min_fast": 5, "interval_min_slow": 15, "fast_hours": 6, "track_hours": 50,
               "max_active_tierB": 600, "manual_track_days": 7},
    "enrich_refresh_min": {"A": 30, "B": 120},
    "dump": {"liq_drop_pct": 40, "liq_pulled_pct": 80, "liq_ref_min": 60, "min_ref_liq": 3000,
             "holders_drop_pct": 10, "holders_drop_abs": 50, "top10_drop_rel_pct": 20, "dev_drop_rel_pct": 25,
             "wallet_drop_rel_pct": 50, "vol_spike_x": 3.0, "vol_spike_min_usd": 1500, "vol_fade_ratio": 0.25,
             "vol_fade_min_age_min": 30, "cooldown_h": 6, "dump_pct": 50, "dump_pct_soft": 30,
             "cex_max_rpc_calls_per_tick": 25},
    "takeprofit": {"multiples": [2, 3, 5], "min_liq_usd": 1000, "confirm_polls": 2},
    "late": {"min_gain_pct": 100, "late_caller_min_posts": 2, "late_caller_late_share": 0.6},
    "bots": {"first_seconds": 15, "min_pools_fast": 3, "min_pools_60s": 8, "max_rpc_checks_per_tick": 3},
    "caller": {"early_min_pct": 25, "late_max_pct": -50, "near_high_pct": 15, "min_posts_listed": 2},
    "helius": {"enabled": True, "free_monthly_credits": 1000000, "monthly_stop": 900000, "daily_soft": 22000, "daily_hard": 30000,
              "note": "1 credit per standard RPC call; DAS=10, Enhanced Tx=100 (never used). Low-priority calls stop at daily_soft, all at daily_hard/monthly_stop."},
    "birdeye": {"enabled": True, "monthly_cu_cap": 24000, "daily_cu_cap": 1500, "cu_token_overview": 30,
                "note": "Free tier ~30k CU/month, 1 req/s. Used ONLY for flagged/manual-watchlist coins (holder count cross-check). Stops at cap."},
    "retention_days": 14, "api_budget_per_min": {"gt": 27},
}
_cfg_cache = {}
def load_config():
    p = CODE / "config.json"
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if p.exists():
        user = json.loads(p.read_text())
        def merge(a, b):
            for k, v in b.items():
                if isinstance(v, dict) and isinstance(a.get(k), dict): merge(a[k], v)
                else: a[k] = v
        merge(cfg, user)
    return cfg

def load_env_file():
    """Keys come from the process env; if missing, fall back to the chmod-600 .env next to the code (sourced by the watchdog too). Never printed."""
    p = CODE / ".env"
    if p.exists():
        for line in p.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1); k = k.replace("export ", "").strip()
                if k and not os.environ.get(k): os.environ[k] = v.strip().strip("'\"")
load_env_file()
def key(name): return os.environ.get(name) or None

class Paths:
    def __init__(self, root): self.set(root)
    def set(self, root):
        self.root = Path(root); self.data = self.root / "data"; self.ledgers = self.root / "ledgers"
        self.reports = self.root / "reports"; self.logs = self.root / "logs"; self.exports = self.root / "exports"
        for d in (self.data, self.ledgers, self.reports, self.logs, self.exports): d.mkdir(parents=True, exist_ok=True)
P = Paths(os.environ.get("PREPUMP_ROOT", CODE))
def set_root(root): close_db(); P.set(root)

# ---------- time ----------
def now(): return time.time()
def iso(ts=None, tz=TZ):
    return datetime.datetime.fromtimestamp(ts if ts is not None else time.time(), tz).isoformat(timespec="seconds")
def iso_utc(ts=None): return iso(ts, datetime.timezone.utc)
def pt(ts): return datetime.datetime.fromtimestamp(ts, TZ).strftime("%b %d %H:%M") + " PT"
def parse_iso(s):
    if not s: return None
    try: return datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except Exception: return None
def fnum(x, default=None):
    try:
        if x is None or x == "": return default
        v = float(x)
        return v if math.isfinite(v) else default
    except Exception: return default

# ---------- logging ----------
def get_logger(name="prepump"):
    lg = logging.getLogger(name)
    if not lg.handlers:
        lg.setLevel(logging.INFO)
        from logging.handlers import RotatingFileHandler
        h = RotatingFileHandler(P.logs / f"{name}.log", maxBytes=3_000_000, backupCount=3)
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s")); lg.addHandler(h)
    return lg

# ---------- HTTP with per-host limiter ----------
HOST_INTERVAL = {"gt": 2.2, "dx": 0.25, "rc": 1.6, "rpc": 0.45, "hel": 0.12, "be": 1.3}
_last = {}; _cool = {}; _lock = threading.Lock()
STATS = {"calls": {}, "errors": {}, "r429": {}}
def _stat(k, key): STATS[k][key] = STATS[k].get(key, 0) + 1
def _wait(host):
    with _lock:
        t = now(); start = max(t, _last.get(host, 0) + HOST_INTERVAL.get(host, 1.0), _cool.get(host, 0))
        _last[host] = start
    if start > t: time.sleep(start - t)
def http_json(url, host, headers=None, params=None, tries=3, timeout=25, method="GET", body=None):
    """Returns parsed JSON or None. Backs off on 429/5xx; honours Retry-After; never raises."""
    hdr = {"User-Agent": "prepump-research/1.0 (private paper study)"}
    if headers: hdr.update(headers)
    for t in range(tries):
        _wait(host); _stat("calls", host)
        try:
            r = requests.request(method, url, headers=hdr, params=params, timeout=timeout, json=body, allow_redirects=False)
            if r.status_code == 200: return r.json()
            if r.status_code == 429:
                _stat("r429", host); ra = fnum(r.headers.get("Retry-After"), 20 + 10 * t)
                with _lock: _cool[host] = now() + min(ra, 120)
                continue
            if r.status_code == 404: return {"_http": 404}
            if r.status_code >= 500: time.sleep(2 + 2 * t); continue
            _stat("errors", host); return {"_http": r.status_code}
        except Exception:
            _stat("errors", host); time.sleep(1 + t)
    return None

# ---------- immutable append-only ledger (hash chained jsonl) ----------

# Dec 30 2026: a disk-full write at 11:56 AM PT left a truncated final line in late_party.jsonl, and every later
# read/append failed on it for ~10 hours. Safeguard: under the ledger's own exclusive lock, a damaged TAIL (bytes
# after the last newline that are not a complete JSON row, or a final newline-terminated line that is not valid
# JSON) is copied to ledgers/quarantine/ and removed from the end of the file, so appending continues.
# A tail that IS a complete JSON row but only lacks its newline gets the newline added (no data lost).
# Damaged lines anywhere before the tail are never touched or skipped: they still fail loudly as before.
_LEDGER_HELD = threading.local()

def _ledger_held():
    d = getattr(_LEDGER_HELD, "paths", None)
    if d is None: d = _LEDGER_HELD.paths = {}
    return d

class _LedgerLock:
    """Exclusive flock on the ledger lock file, re-entrant within the same thread (append -> has -> rows)."""
    def __init__(self, lockp): self.key = str(lockp); self.lockp = lockp
    def __enter__(self):
        held = _ledger_held()
        if self.key in held:
            held[self.key][1] += 1; return self
        lk = open(self.lockp, "a"); fcntl.flock(lk, fcntl.LOCK_EX)
        held[self.key] = [lk, 1]; return self
    def __exit__(self, *exc):
        held = _ledger_held(); ent = held.get(self.key)
        if ent is None: return False
        ent[1] -= 1
        if ent[1] == 0:
            del held[self.key]
            try: fcntl.flock(ent[0], fcntl.LOCK_UN)
            finally: ent[0].close()
        return False

def _row_ok(b):
    try: r = json.loads(b)
    except Exception: return False
    return isinstance(r, dict) and "seq" in r and "hash" in r

class Ledger:
    """One file per component. Rows are only ever appended; each row carries sha256(prev_hash + canonical body),
    so any later edit/deletion breaks verify(). Outcomes are NEW rows referencing the original id."""
    def __init__(self, name):
        self.name = name; self.path = P.ledgers / f"{name}.jsonl"; self.lockp = P.ledgers / f".{name}.lock"
        self._idx = None; self._idx_size = -1
    @staticmethod
    def _h(prev, body): return hashlib.sha256((prev + json.dumps(body, sort_keys=True, separators=(",", ":"))).encode()).hexdigest()
    def _tail(self):
        if not self.path.exists() or self.path.stat().st_size == 0: return 0, "0" * 64
        with open(self.path, "rb") as f:
            f.seek(0, 2); size = f.tell(); f.seek(max(0, size - 65536)); lines = f.read().splitlines()
        last = json.loads(lines[-1]); return last["seq"], last["hash"]
    def _lock(self): return _LedgerLock(self.lockp)
    def _quarantine(self, frag, why):
        qdir = self.path.parent / "quarantine"; qdir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now(TZ).strftime("%Y%m%dT%H%M%S")
        qp = qdir / f"{self.name}.damaged_tail.{stamp}.{os.getpid()}.{hashlib.sha256(frag).hexdigest()[:12]}.fragment"
        with open(qp, "xb") as q:
            q.write(frag); q.flush(); os.fsync(q.fileno())
        logging.getLogger("prepump.ledger").error("ledger %s: isolated damaged tail (%s, %d bytes) to %s", self.name, why, len(frag), qp)
        return qp
    def _repair_tail_locked(self):
        """Caller holds the exclusive ledger lock. Only the tail is ever changed."""
        if not self.path.exists(): return None
        size = self.path.stat().st_size
        if size == 0: return None
        with open(self.path, "rb") as f:
            f.seek(size - 1); ends_nl = f.read(1) == b"\n"
            if ends_nl:
                back = min(size - 1, 1 << 20); f.seek(size - 1 - back); chunk = f.read(back)
                k = chunk.rfind(b"\n")
                if k == -1 and back < size - 1: return None   # unusually huge line; leave as is
                start = (size - 1 - back) + k + 1 if k != -1 else 0
                line = chunk[k + 1:] if k != -1 else chunk
                if not line.strip() or _row_ok(line): return None
                frag = line + b"\n"; cut = start; why = "final line is not a valid ledger row"
            else:
                back = min(size, 1 << 20); f.seek(size - back); chunk = f.read(back)
                k = chunk.rfind(b"\n")
                if k == -1 and back < size: return None
                start = (size - back) + k + 1 if k != -1 else 0
                frag = chunk[k + 1:] if k != -1 else chunk
                if _row_ok(frag):
                    with open(self.path, "ab") as a:
                        a.write(b"\n"); a.flush(); os.fsync(a.fileno())
                    return "newline_added"
                cut = start; why = "truncated final write (no newline)"
        with open(self.path, "rb") as f:
            f.seek(cut); still_same = f.read() == frag and self.path.stat().st_size == size
        if not still_same: return None   # tail changed since it was read; never truncate blindly
        self._quarantine(frag, why)
        with open(self.path, "rb+") as f:
            f.truncate(cut); f.flush(); os.fsync(f.fileno())
        self._idx = None
        return "isolated"
    def repair_tail(self):
        with self._lock(): return self._repair_tail_locked()
    def rows(self, typ=None):
        if not self.path.exists(): return []
        with self._lock():
            self._repair_tail_locked()
            return self._rows_unlocked(typ)
    def _rows_unlocked(self, typ=None):
        if not self.path.exists(): return []
        out = []
        with open(self.path) as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    if typ is None or r["type"] == typ: out.append(r)
        return out
    def _index(self):
        sz = self.path.stat().st_size if self.path.exists() else 0
        if self._idx is None or sz != self._idx_size:
            self._idx = {(r["type"], r["id"]) for r in self.rows()}; self._idx_size = sz
        return self._idx
    def has(self, typ, id_): return (typ, id_) in self._index()
    def append(self, typ, id_, data, ts=None, once=True):
        with self._lock():
            self._repair_tail_locked()
            if once and self.has(typ, id_): return None
            seq, prev = self._tail()
            body = {"seq": seq + 1, "ts": iso(ts), "ts_unix": round(ts if ts is not None else time.time(), 3),
                    "component": self.name, "type": typ, "id": id_, "config_version": load_config()["config_version"], "data": data}
            row = dict(body); row["prev_hash"] = prev; row["hash"] = self._h(prev, body)
            with open(self.path, "a") as f:
                f.write(json.dumps(row, sort_keys=True) + "\n"); f.flush(); os.fsync(f.fileno())
            self._idx = None
            return row
    def verify(self):
        with self._lock():
            self._repair_tail_locked()
            return self._verify_unlocked()
    def _verify_unlocked(self):
        prev = "0" * 64; n = 0
        if not self.path.exists(): return True, 0, prev, None
        with open(self.path) as f:
            for i, line in enumerate(f, 1):
                if not line.strip(): continue
                r = json.loads(line); h = r.pop("hash"); pv = r.pop("prev_hash")
                if pv != prev or self._h(pv, r) != h or r["seq"] != i: return False, n, prev, f"chain broken at line {i}"
                prev = h; n += 1
        return True, n, prev, None

# ---------- sqlite operational state ----------
SCHEMA = """
CREATE TABLE IF NOT EXISTS pools(pool TEXT PRIMARY KEY, mint TEXT, name TEXT, dex TEXT, quote TEXT, created_ts REAL,
  discovered_ts REAL, status TEXT DEFAULT 'new', hot INTEGER DEFAULT 0, d0 TEXT);
CREATE INDEX IF NOT EXISTS pools_created ON pools(created_ts);
CREATE INDEX IF NOT EXISTS pools_mint ON pools(mint);
CREATE TABLE IF NOT EXISTS snapshots(pool TEXT, stage TEXT, ts REAL, age_min REAL, missed INTEGER DEFAULT 0, price REAL, fdv REAL, liq REAL,
  vol_m5 REAL, vol_h1 REAL, vol_h6 REAL, vol_h24 REAL, buys_m5 INTEGER, sells_m5 INTEGER, buys_h1 INTEGER, sells_h1 INTEGER,
  buyers_h1 INTEGER, sellers_h1 INTEGER, pc_m5 REAL, pc_h1 REAL, pc_h6 REAL, pc_h24 REAL, dx_pair TEXT, dx_dex TEXT, dx_price REAL,
  dx_liq REAL, migrated INTEGER DEFAULT 0, extra TEXT, PRIMARY KEY(pool, stage));
CREATE TABLE IF NOT EXISTS enrich(pool TEXT, stage TEXT, ts REAL, holders INTEGER, top1_pct REAL, top10_pct REAL, top10_ex_pool REAL,
  lp_locked_pct REAL, mint_auth TEXT, freeze_auth TEXT, creator TEXT, creator_bal REAL, rugged INTEGER, n_risks INTEGER, risks TEXT,
  toph TEXT, PRIMARY KEY(pool, stage));
CREATE TABLE IF NOT EXISTS trades_sum(pool TEXT, stage TEXT, ts REAL, n INTEGER, cov_min REAL, total_usd REAL, bot_usd REAL,
  organic_share REAL, buys INTEGER, sells INTEGER, uniq_buyers INTEGER, bot_buyers INTEGER, PRIMARY KEY(pool, stage));
CREATE TABLE IF NOT EXISTS early_buys(wallet TEXT, pool TEXT, mint TEXT, tx TEXT, delay_s REAL, usd REAL, ts REAL, PRIMARY KEY(wallet, pool, tx));
CREATE INDEX IF NOT EXISTS eb_wallet ON early_buys(wallet);
CREATE TABLE IF NOT EXISTS candles(pool TEXT, stage TEXT, ts REAL, data TEXT, PRIMARY KEY(pool, stage));
CREATE TABLE IF NOT EXISTS prices(mint TEXT, ts REAL, price REAL, liq REAL, vol_m5 REAL, vol_h1 REAL, buys_m5 INTEGER, sells_m5 INTEGER,
  pc_h1 REAL, pair TEXT, PRIMARY KEY(mint, ts));
CREATE TABLE IF NOT EXISTS watch(mint TEXT PRIMARY KEY, symbol TEXT, pool TEXT, added_ts REAL, source TEXT, tier TEXT, first_price REAL,
  first_ts REAL, active INTEGER DEFAULT 1, until_ts REAL, next_poll REAL DEFAULT 0, note TEXT, last_enrich REAL DEFAULT 0, created_ts REAL);
CREATE TABLE IF NOT EXISTS evals(pool TEXT PRIMARY KEY, mint TEXT, ts REAL, created_ts REAL, liq REAL, liq_bucket INTEGER, flagged INTEGER,
  rule TEXT, features TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS dump_state(mint TEXT, ttype TEXT, last_ts REAL, PRIMARY KEY(mint, ttype));
CREATE TABLE IF NOT EXISTS holder_hist(mint TEXT, ts REAL, holders INTEGER, top10_ex_pool REAL, creator TEXT, creator_bal REAL, toph TEXT, PRIMARY KEY(mint, ts));
CREATE TABLE IF NOT EXISTS cex_seen(mint TEXT, sig TEXT, PRIMARY KEY(mint, sig));
CREATE TABLE IF NOT EXISTS ingest_seen(k TEXT PRIMARY KEY, ts REAL);
"""
# Thread-local connections: a keepalive/discover thread can write without sharing the
# collector thread's Connection object (sqlite connections are not safely shared).
_db_local = threading.local()
def db(path=None):
    p = str(path or (P.data / "state.db"))
    cache = getattr(_db_local, "conns", None)
    if cache is None:
        _db_local.conns = {}; cache = _db_local.conns
    c = cache.get(p)
    if c is None:
        c = sqlite3.connect(p, timeout=30, isolation_level=None, check_same_thread=False)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA synchronous=NORMAL")
        c.execute("PRAGMA busy_timeout=30000")
        c.executescript(SCHEMA)
        for col, typ in (("insiders_n", "INTEGER"), ("insider_pct", "REAL")):      # v1.2 migration: RugCheck insider-network capture (forward only)
            try: c.execute(f"ALTER TABLE enrich ADD COLUMN {col} {typ}")
            except sqlite3.OperationalError: pass
        cache[p] = c
    return c
def close_db():
    cache = getattr(_db_local, "conns", None)
    if cache:
        for c in cache.values():
            try: c.close()
            except Exception: pass
        cache.clear()
def meta_get(k, default=None):
    r = db().execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone(); return r["v"] if r else default
def meta_set(k, v): db().execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, str(v)))
def ins(table, row, mode="OR IGNORE"):
    cols = ",".join(row); q = ",".join("?" * len(row))
    cur = db().execute(f"INSERT {mode} INTO {table}({cols}) VALUES({q})", list(row.values()))
    return cur.rowcount

# ---------- stats helpers ----------
def wilson(k, n, z=1.96):
    if n == 0: return (None, None)
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - m) / d, (c + m) / d)
def median(xs):
    xs = sorted(x for x in xs if x is not None); n = len(xs)
    if not n: return None
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2
def n_per_arm(p1, p2, z_a=1.96, z_b=0.84):
    if p1 == p2: return None
    return math.ceil((z_a + z_b) ** 2 * (p1 * (1 - p1) + p2 * (1 - p2)) / (p1 - p2) ** 2)
