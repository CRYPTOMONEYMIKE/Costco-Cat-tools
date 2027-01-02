"""v13 shared helpers (PRIVATE, PAPER-ONLY). Config for the Nov 10 additions lives in v13_config.json (pre-registered, hash in frozen_hashes_v13.json)."""
from common import *
import hashlib

def v13cfg(): return json.loads((CODE / "v13_config.json").read_text())
def cfg_hash(): return hashlib.sha256((CODE / "v13_config.json").read_bytes()).hexdigest()

def pt_hour(ts=None): return datetime.datetime.fromtimestamp(ts if ts is not None else time.time(), TZ).hour
def in_quiet(ts=None, cfg=None):
    """No trading-style alerts 12-6 AM PT (UTC-7). Start inclusive, end exclusive."""
    a, b = (cfg or v13cfg())["alerts"]["quiet_hours_pt"]
    h = pt_hour(ts); return (a <= h < b) if a <= b else (h >= a or h < b)

def meta_add(k, n):
    """Atomic counter bump safe across processes (collector + stream watcher both count Helius credits)."""
    db().execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=CAST(CAST(v AS REAL)+? AS INTEGER)", (k, str(int(n)), int(n)))
def helius_count(n, tag=None):
    ym, ymd = datetime.datetime.now(TZ).strftime("%Y%m"), datetime.datetime.now(TZ).strftime("%Y%m%d")
    meta_add(f"helius_credits_{ym}", n); meta_add(f"helius_credits_{ymd}", n)
    if tag: meta_add(f"{tag}_{ymd}", n)
def ymd(): return datetime.datetime.now(TZ).strftime("%Y%m%d")
def wk_label(ts=None):
    d = datetime.datetime.fromtimestamp(ts or time.time(), TZ); y, w, _ = d.isocalendar(); return f"{y}-W{w:02d}"

def money(x, d=0):
    return "n/a" if x is None else f"${x:,.{d}f}"
def pctf(x, d=0): return "n/a" if x is None else f"{x:.{d}f}%"
