"""Schema + connection helpers for receipts_ledger.db."""
import datetime
import os
import sqlite3

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.environ.get("RECEIPTS_LEDGER_DB") or os.path.join(HERE, "data", "receipts_ledger.db")
HORIZONS = {"1h": 3600, "24h": 86400, "7d": 7 * 86400}
SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS callers (
  handle TEXT PRIMARY KEY COLLATE NOCASE,
  platform TEXT NOT NULL DEFAULT 'x',
  first_seen TEXT,
  total_calls INTEGER NOT NULL DEFAULT 0,
  total_posts INTEGER NOT NULL DEFAULT 0,
  rug_count INTEGER NOT NULL DEFAULT 0,
  scored_calls INTEGER NOT NULL DEFAULT 0,
  post_crash_claims INTEGER NOT NULL DEFAULT 0,
  avg_1h_return REAL,
  avg_24h_return REAL,
  avg_7d_return REAL,
  coordinated_cluster_count INTEGER NOT NULL DEFAULT 0,
  risk_score REAL,
  last_updated TEXT
);
CREATE TABLE IF NOT EXISTS tokens (
  mint TEXT PRIMARY KEY,
  ticker TEXT,
  chain TEXT NOT NULL DEFAULT 'solana',
  pool TEXT,
  launched_at TEXT,
  peak_mc REAL,
  peak_at TEXT,
  crash_at TEXT,
  crash_drop_pct REAL,
  redflag_posted_at TEXT,
  redflag_batch TEXT,
  last_mc REAL,
  last_liq REAL,
  last_checked TEXT,
  supply REAL,
  seen_down_pct REAL,
  source TEXT
);
CREATE TABLE IF NOT EXISTS candles (
  mint TEXT NOT NULL,
  tf TEXT NOT NULL,
  ts INTEGER NOT NULL,
  o REAL, h REAL, l REAL, c REAL, v REAL,
  src TEXT,
  PRIMARY KEY (mint, tf, ts)
);
CREATE TABLE IF NOT EXISTS calls (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  caller_handle TEXT NOT NULL COLLATE NOCASE,
  platform TEXT NOT NULL DEFAULT 'x',
  mint TEXT NOT NULL,
  ticker TEXT,
  post_id TEXT,
  post_url TEXT,
  post_text TEXT,
  posted_at TEXT,
  posted_ts REAL,
  claim_kind TEXT,
  claimed_multiple REAL,
  mc_at_call REAL,
  price_at_call REAL,
  peak_mc_after REAL,
  liq_at_call REAL,
  source_batch TEXT,
  source_file TEXT,
  raw_json TEXT,
  ingested_at TEXT,
  UNIQUE(platform, post_id, mint)
);
CREATE INDEX IF NOT EXISTS ix_calls_caller ON calls(caller_handle);
CREATE INDEX IF NOT EXISTS ix_calls_mint ON calls(mint);
CREATE INDEX IF NOT EXISTS ix_calls_ticker ON calls(ticker COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS outcome_snapshots (
  call_id INTEGER NOT NULL REFERENCES calls(id) ON DELETE CASCADE,
  horizon TEXT NOT NULL,
  checked_at TEXT NOT NULL,
  price REAL,
  mc REAL,
  liq REAL,
  return_pct REAL,
  is_rug INTEGER NOT NULL DEFAULT 0,
  source TEXT,
  PRIMARY KEY (call_id, horizon)
);
CREATE TABLE IF NOT EXISTS clusters (
  cluster_id TEXT PRIMARY KEY,
  mint TEXT NOT NULL,
  ticker TEXT,
  window_start TEXT,
  window_end TEXT,
  caller_count INTEGER NOT NULL,
  caller_handles_json TEXT NOT NULL,
  notes TEXT
);
CREATE INDEX IF NOT EXISTS ix_clusters_mint ON clusters(mint);
CREATE TABLE IF NOT EXISTS score_misses (
  mint TEXT PRIMARY KEY,
  tries INTEGER NOT NULL DEFAULT 0,
  last_try TEXT,
  reason TEXT
);
"""


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc)


def iso(ts):
    if ts is None:
        return None
    return datetime.datetime.fromtimestamp(float(ts), datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ts(s):
    """ISO-8601 (Z, +offset or naive UTC), epoch seconds or epoch ms -> epoch seconds (float) or None."""
    if s is None or s == "":
        return None
    if isinstance(s, (int, float)):
        v = float(s)
        return v / 1000.0 if v > 1e11 else v
    s = str(s).strip()
    if s.replace(".", "", 1).isdigit():
        return parse_ts(float(s))
    try:
        t = s.replace("Z", "+00:00")
        d = datetime.datetime.fromisoformat(t)
        if d.tzinfo is None:
            d = d.replace(tzinfo=datetime.timezone.utc)
        return d.timestamp()
    except ValueError:
        return None


def connect(path=None, readonly=False):
    path = path or DEFAULT_DB
    if readonly:
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=10)
    else:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(path, timeout=30)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        init(conn)
    conn.row_factory = sqlite3.Row
    return conn


def init(conn):
    conn.executescript(SCHEMA)
    conn.execute("INSERT OR REPLACE INTO meta(k, v) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))
    conn.commit()


def set_meta(conn, k, v):
    conn.execute("INSERT OR REPLACE INTO meta(k, v) VALUES (?, ?)", (k, str(v)))


def get_meta(conn, k, default=None):
    r = conn.execute("SELECT v FROM meta WHERE k = ?", (k,)).fetchone()
    return r[0] if r else default
