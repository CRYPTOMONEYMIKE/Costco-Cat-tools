#!/usr/bin/env python3
"""Worth a Second Look paper evaluator (second-look-eval-v1).

PRIVATE, PAPER-ONLY, draft-only. Never posts to Telegram or anywhere public.
Ingests Second Look picks, matched random controls, an all-launch random sample,
and repeat-caller-blocked coins. Logs outcomes at 1h / 6h / 24h / 7d and
evaluates the pre-registered launch gate.

Rules are locked in:
  observations/SECOND_LOOK_LAUNCH_GATE_PREREGISTERED_2026-11-10.md
Do not move those numbers after outcomes accrue.
Policy (Mike, Nov 16 2026 9:00 PM Pacific): stays draft-only / not a buy idea until the data shows an edge.
"""
from __future__ import annotations

import argparse, hashlib, json, math, os, random, sqlite3, sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import observe
import research

VERSION = "second-look-eval-v1"
PREREGISTERED_AT = "2026-11-10T20:45:00-07:00"
PREREG_PATH = HERE / "observations" / "SECOND_LOOK_LAUNCH_GATE_PREREGISTERED_2026-11-10.md"
POSTING_ENABLED = False  # hard lock: this module never publishes

COST_IN = 0.03
COST_OUT = 0.03
COST_STRESS = 0.10
# Original pre-registration (2026-11-10T20:45:00-07:00) used 50. Amendment A2 (2026-11-10T22:15:00-07:00, Mike approved, written before any official forward 24h outcomes existed) raised the live-launch minimum to 90. The original 50 is left in the locked body of the prereg file; this constant follows the addendum.
MIN_PICKS_24H = 90
MIN_MATCHED_24H = 90
ALL_RANDOM_FRAC = 0.02
ALL_RANDOM_FLOOR = 400
ALL_RANDOM_CAP = 800
MATCHED_PER_PICK = 3
HORIZONS_H = (1, 6, 24, 168)
DEAD_LIQ_USD = 1000.0
BOOTSTRAP_N = 10000
BOOTSTRAP_SEED_HEX = hashlib.sha256(b"second_look_launch_gate_v1").hexdigest()
DAY_LOCK_MINUTES = 10  # 00:10 PT the next day
PT = timezone(timedelta(hours=-7))

DEFAULT_ROOT = HERE / "observations" / "second_look_eval"
CLASSIFICATIONS = HERE / "observations" / "classifications.jsonl"
POOLS_DB = HERE / "prepump_system" / "data" / "state.db"
OBS_ROOT = HERE / "observations"

LEDGER_NAMES = (
    "picks",
    "matched_random",
    "all_random",
    "blocked_repeat_caller",
    "outcomes",
    "daily_universe",
)

BLOCK_MARKERS = (
    "private mooner block",
    "automatic possible mooner block",
    "privately blocked",
    "private possible mooner block",
    "private mooner",
)

# ---------------------------------------------------------------------------
# Path / time helpers (injectable for tests)
# ---------------------------------------------------------------------------
_PATHS = {
    "root": DEFAULT_ROOT,
    "classifications": CLASSIFICATIONS,
    "pools_db": POOLS_DB,
    "obs_root": OBS_ROOT,
}

def set_paths(root=None, classifications=None, pools_db=None, obs_root=None):
    if root is not None:
        _PATHS["root"] = Path(root)
    if classifications is not None:
        _PATHS["classifications"] = Path(classifications)
    if pools_db is not None:
        _PATHS["pools_db"] = Path(pools_db)
    if obs_root is not None:
        _PATHS["obs_root"] = Path(obs_root)
    return dict(_PATHS)

def root():
    p = Path(_PATHS["root"]); p.mkdir(parents=True, exist_ok=True); return p

def pt_now(now=None):
    if now is None:
        return datetime.now(PT)
    if isinstance(now, (int, float)):
        return datetime.fromtimestamp(now, PT)
    if isinstance(now, datetime):
        if now.tzinfo is None:
            raise ValueError("Timezone required")
        return now.astimezone(PT)
    return _parse(now)

def _parse(s):
    d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    if d.tzinfo is None:
        raise ValueError("Timezone required")
    return d

def prereg_dt():
    return _parse(PREREGISTERED_AT)

def iso(dt=None):
    d = pt_now(dt)
    return d.isoformat(timespec="seconds")

def pt_day(dt=None):
    return pt_now(dt).strftime("%Y-%m-%d")

def seed_int(*parts):
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()
    return int(h, 16)

# ---------------------------------------------------------------------------
# Append-only JSONL (id is unique; never overwrite)
# ---------------------------------------------------------------------------
def ledger_path(name):
    if name not in LEDGER_NAMES:
        raise ValueError(name)
    return root() / f"{name}.jsonl"

# Nov 15 2026: read cache. follow_up_due() checks ids("outcomes") once per job x horizon; re-parsing the whole
# (growing, multi-MB) ledger every time made each collector tick take tens of minutes, which starved the
# collector's discovery loop. The cache is keyed on (path, size, mtime) and only reads lines appended since the
# last read, so results are identical to a fresh read. Ledgers stay append-only; nothing is rewritten.
_CACHE = {}

def _load_lines(name):
    p = ledger_path(name)
    if not p.exists():
        _CACHE.pop(str(p), None)
        return []
    st = p.stat()
    key = str(p)
    c = _CACHE.get(key)
    if c and c["size"] == st.st_size and c["mtime"] == st.st_mtime_ns:
        return list(c["rows"])
    if c and st.st_size > c["size"]:
        with open(p, "rb") as f:
            f.seek(c["size"])
            tail = f.read()
        if tail.endswith(b"\n"):   # only whole lines; otherwise fall through to a full re-read
            try:
                new_rows = [json.loads(l) for l in tail.decode().splitlines() if l.strip()]
            except ValueError:      # Dec 6 2026 fix: file was rewritten/appended mid-line by another process; the cached offset is stale -> full re-read below
                new_rows = None
            if new_rows is not None:
                rows_ = c["rows"] + new_rows
                ids_ = c["ids"] | {r["id"] for r in new_rows}
                _CACHE[key] = {"size": st.st_size, "mtime": st.st_mtime_ns, "rows": rows_, "ids": ids_}
                return list(rows_)
    rows_ = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
    _CACHE[key] = {"size": st.st_size, "mtime": st.st_mtime_ns, "rows": rows_, "ids": {r["id"] for r in rows_}}
    return list(rows_)

def ids(name):
    _load_lines(name)
    c = _CACHE.get(str(ledger_path(name)))
    return set(c["ids"]) if c else set()

def _has_id(name, rec_id):
    _load_lines(name)
    c = _CACHE.get(str(ledger_path(name)))
    return bool(c) and rec_id in c["ids"]

def append_once(name, rec_id, typ, data, ts=None):
    """Append a row if id is new. Returns the row or None if it already existed."""
    if _has_id(name, rec_id):
        return None
    row = {
        "id": rec_id,
        "ts": iso(ts),
        "version": VERSION,
        "type": typ,
        "data": data,
    }
    p = ledger_path(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a") as f:
        f.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
    return row

def rows(name, typ=None):
    out = _load_lines(name)
    if typ is not None:
        out = [r for r in out if r.get("type") == typ]
    return out

# ---------------------------------------------------------------------------
# Returns / stats
# ---------------------------------------------------------------------------
def net_from_gross(gross, cin=COST_IN, cout=COST_OUT):
    """gross is a fraction (e.g. -0.5 for -50%). net after each-way costs."""
    if gross is None:
        return None
    return (1.0 + gross) * (1.0 - cout) / (1.0 + cin) - 1.0

def net_from_gross_pct(gross_pct, cin=COST_IN, cout=COST_OUT):
    if gross_pct is None:
        return None
    return net_from_gross(gross_pct / 100.0, cin, cout)

def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None

def median(xs):
    xs = sorted(x for x in xs if x is not None)
    n = len(xs)
    if not n:
        return None
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2

def bootstrap_diff_ci(a, b, stat_fn, n_boot=BOOTSTRAP_N, seed_hex=BOOTSTRAP_SEED_HEX, alpha=0.05):
    """Unpaired bootstrap CI for stat(a) - stat(b). Returns (lo, hi, point) or None if too small."""
    a = [x for x in a if x is not None]
    b = [x for x in b if x is not None]
    if len(a) < 2 or len(b) < 2:
        return None
    point = stat_fn(a) - stat_fn(b)
    rng = random.Random(int(seed_hex, 16))
    diffs = []
    na, nb = len(a), len(b)
    for _ in range(n_boot):
        sa = [a[rng.randrange(na)] for _ in range(na)]
        sb = [b[rng.randrange(nb)] for _ in range(nb)]
        diffs.append(stat_fn(sa) - stat_fn(sb))
    diffs.sort()
    lo_i = int(math.floor(alpha / 2 * n_boot))
    hi_i = int(math.ceil((1 - alpha / 2) * n_boot)) - 1
    lo_i = max(0, min(n_boot - 1, lo_i))
    hi_i = max(0, min(n_boot - 1, hi_i))
    return (diffs[lo_i], diffs[hi_i], point)

def n_per_arm_mean(sd, delta, z_a=1.96, z_b=0.84):
    if not delta:
        return None
    return math.ceil(2 * (z_a + z_b) ** 2 * (sd / delta) ** 2)

# ---------------------------------------------------------------------------
# Classifications / blocked-coin detector
# ---------------------------------------------------------------------------
def load_classifications(path=None):
    p = Path(path or _PATHS["classifications"])
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]

def is_repeat_caller_block(rec):
    """True when a coin was kept off Second Look / Possible Mooners by the repeat-caller rule.

    Second Look and Possible Mooner rows are never tagged blocked, even if the
    note mentions repeat callers (those coins were admitted, not blocked).
    """
    if rec.get("section") in ("second_look", "possible_mooner"):
        return False
    parts = [rec.get("private_note") or "", " ".join(rec.get("reasons") or [])]
    flags = rec.get("flags") or []
    if flags:
        parts.append(json.dumps(flags))
    text = " ".join(parts).lower()
    if any(m in text for m in BLOCK_MARKERS):
        return True
    if ("repeat caller" in text or "repeat-caller" in text) and any(
        x in text for x in ("private", "block", "promoted mainly by", "promoted only by", "single listed")
    ):
        return True
    return False

def _symbol(rec):
    return rec.get("symbol") or rec.get("ticker") or ""

def is_promotion_only_pick(rec):
    """A Second Look row whose only evidence is promotion (flagged, or why_interesting cites only promotion)."""
    if rec.get("promotion_only_evidence") is True:
        return True
    entry = rec.get("entry") or {}
    basis = entry.get("evidence_basis")
    if basis:
        b = {str(x).lower() for x in (basis if isinstance(basis, (list, tuple, set)) else [basis])}
        if b and b <= research.PROMO_BASIS:
            return True
    return research.promotion_only_text(entry.get("why_interesting"))

def ingest_picks(now=None):
    """First Second Look classification per mint becomes the pick. Append-only."""
    added = []
    seen_in_file = {r["data"]["mint"] for r in rows("picks")}
    # also don't re-add if we somehow have the mint under a different id scheme
    for rec in load_classifications():
        if rec.get("section") != "second_look":
            continue
        mint = rec.get("mint")
        if not mint or mint in seen_in_file:
            continue
        if is_promotion_only_pick(rec):
            # Nov 15 2026 (Mike approved): promotion-only Second Look rows are ignored, never scored as picks.
            continue
        decided = rec.get("decided_at") or rec.get("ts")
        if not decided:
            continue
        t0 = _parse(decided)
        cohort = "forward" if t0 > prereg_dt() else "pre_gate"
        rec_id = f"pick|{mint}"
        data = {
            "mint": mint,
            "symbol": _symbol(rec),
            "batch": rec.get("batch"),
            "t0": iso(t0),
            "cohort": cohort,
            "section": "second_look",
            "chain": rec.get("chain") or "solana",
            "entry": rec.get("entry") or {},
            "draft_only": True,
        }
        row = append_once("picks", rec_id, "pick", data, ts=now)
        if row:
            added.append(row)
            seen_in_file.add(mint)
    return added

def ingest_blocked(now=None):
    added = []
    seen = {r["data"]["mint"] for r in rows("blocked_repeat_caller")}
    for rec in load_classifications():
        if not is_repeat_caller_block(rec):
            continue
        mint = rec.get("mint")
        if not mint or mint in seen:
            continue
        decided = rec.get("decided_at") or rec.get("ts")
        if not decided:
            continue
        t0 = _parse(decided)
        cohort = "forward" if t0 > prereg_dt() else "pre_gate"
        rec_id = f"blocked|{mint}"
        data = {
            "mint": mint,
            "symbol": _symbol(rec),
            "batch": rec.get("batch"),
            "t0": iso(t0),
            "cohort": cohort,
            "section": rec.get("section"),
            "chain": rec.get("chain") or "solana",
            "block_reason": rec.get("private_note") or "; ".join(rec.get("reasons") or []),
            "draft_only": True,
        }
        row = append_once("blocked_repeat_caller", rec_id, "blocked", data, ts=now)
        if row:
            added.append(row)
            seen.add(mint)
    return added

# ---------------------------------------------------------------------------
# Launch universe from the already-running collector DB (read-only)
# ---------------------------------------------------------------------------
def _open_pools(db_path=None):
    p = Path(db_path or _PATHS["pools_db"])
    if not p.exists():
        return None
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con

def discovered_on_day(day, db_path=None):
    """Unique mints discovered on a PT calendar day, with first pool row."""
    con = _open_pools(db_path)
    if con is None:
        return []
    start = datetime.fromisoformat(f"{day}T00:00:00-07:00").timestamp()
    end = start + 86400
    # first discovery per mint that day
    q = """
        SELECT mint, pool, created_ts, discovered_ts, status, dex, name, d0
        FROM pools
        WHERE discovered_ts >= ? AND discovered_ts < ?
        ORDER BY discovered_ts, mint, pool
    """
    first = {}
    for r in con.execute(q, (start, end)):
        m = r["mint"]
        if m and m not in first:
            first[m] = dict(r)
    con.close()
    return [first[m] for m in sorted(first)]

def launch_volume_snapshot(day, db_path=None):
    rows_ = discovered_on_day(day, db_path)
    n_mints = len(rows_)
    n_pools = None
    con = _open_pools(db_path)
    if con is not None:
        start = datetime.fromisoformat(f"{day}T00:00:00-07:00").timestamp()
        end = start + 86400
        n_pools = con.execute(
            "SELECT COUNT(*) FROM pools WHERE discovered_ts >= ? AND discovered_ts < ?",
            (start, end),
        ).fetchone()[0]
        con.close()
    return {"day": day, "unique_mints": n_mints, "pools": n_pools if n_pools is not None else n_mints}

def day_is_closed(day, now=None):
    """True once 00:10 PT the following day has passed."""
    nxt = datetime.fromisoformat(f"{day}T00:00:00-07:00") + timedelta(days=1, minutes=DAY_LOCK_MINUTES)
    return pt_now(now) >= nxt

def planned_all_random_n(universe_n):
    if universe_n <= 0:
        return 0
    n = max(ALL_RANDOM_FLOOR, int(math.floor(ALL_RANDOM_FRAC * universe_n)))
    n = min(ALL_RANDOM_CAP, n)
    return min(n, universe_n)

def sample_all_random(day, universe=None, now=None, db_path=None):
    """Lock the official all-launch sample for a closed PT day. Idempotent."""
    rec_id = f"all_random|{day}"
    if rec_id in ids("all_random"):
        return None, False
    if not day_is_closed(day, now):
        # still record a running universe snapshot (append once per hour at most via daily_universe)
        return None, False
    if day < pt_day(prereg_dt()):
        # no official retrospective sample for days that closed before the gate
        return None, False
    uni = universe if universe is not None else discovered_on_day(day, db_path)
    mints = [u["mint"] if isinstance(u, dict) else u for u in uni]
    mints = sorted(set(mints))  # lexicographic; sample must not depend on discovery order
    n_plan = planned_all_random_n(len(mints))
    rng = random.Random(seed_int("second_look_all_random", day))
    shuffled = list(mints)
    rng.shuffle(shuffled)
    chosen = shuffled[:n_plan]
    data = {
        "day": day,
        "arm": "all_launch_random",
        "universe_n": len(mints),
        "sampled_n": len(chosen),
        "pct_of_universe": (len(chosen) / len(mints) * 100.0) if mints else 0.0,
        "frac_target": ALL_RANDOM_FRAC,
        "floor": ALL_RANDOM_FLOOR,
        "cap": ALL_RANDOM_CAP,
        "seed_parts": ["second_look_all_random", day],
        "mints": chosen,
        "official": True,
        "draft_only": True,
        "scope_label": "Seeded unfiltered random sample of unique mints discovered that PT day by the GeckoTerminal new_pools collector; NOT a safety-filtered or age-matched set",
    }
    row = append_once("all_random", rec_id, "daily_sample", data, ts=now)
    # also store universe size
    append_once(
        "daily_universe",
        f"universe|{day}",
        "universe",
        {"day": day, "unique_mints": len(mints), "sampled_n": len(chosen),
         "pct": data["pct_of_universe"], "official_sample": True, "mints": mints},
        ts=now,
    )
    return row, bool(row)

def record_running_universe(day, now=None, db_path=None):
    """Hourly (id includes YYYY-MM-DD HH) running count; never locks the official sample."""
    d = pt_now(now)
    hour_id = f"running|{day}|{d.strftime('%H')}"
    snap = launch_volume_snapshot(day, db_path)
    snap.update({"running": True, "official_sample": False, "at": iso(d)})
    return append_once("daily_universe", hour_id, "running", snap, ts=now)

# ---------------------------------------------------------------------------
# Matched random for a pick
# ---------------------------------------------------------------------------
def _d0_metrics(d0):
    if not d0:
        return {}
    if isinstance(d0, str):
        try:
            d0 = json.loads(d0)
        except Exception:
            return {}
    return d0 if isinstance(d0, dict) else {}

def match_key_from_metrics(pair_age_hours, fdv_usd, liquidity_usd):
    market = {
        "state": "observed",
        "pair_age_hours": pair_age_hours,
        "fdv_usd": fdv_usd,
        "liquidity_usd": liquidity_usd,
    }
    return observe.match_key(market)

def _snapshot_at_or_before(con, mint, t0_ts):
    """Best stored snapshot for matching, at or before t0."""
    row = con.execute(
        """SELECT s.price, s.fdv, s.liq, s.ts, s.age_min, p.created_ts, p.status
           FROM pools p LEFT JOIN snapshots s ON s.pool = p.pool
           WHERE p.mint = ? AND (s.ts IS NULL OR s.ts <= ?)
           ORDER BY COALESCE(s.ts, p.discovered_ts) DESC LIMIT 1""",
        (mint, t0_ts),
    ).fetchone()
    return dict(row) if row else None

def _hard_block_ok(rec):
    """Objective safety floor: same watchlist_score eligible flag when a research record is provided.
    For collector-only rows without a rug report, we cannot claim the floor was passed;
    those rows are ineligible for the matched arm (they can still enter all-launch random).
    """
    if not rec:
        return False
    if "safety" in rec and isinstance(rec["safety"], dict) and "eligible_floor" in rec["safety"]:
        return bool(rec["safety"]["eligible_floor"])
    try:
        s = research.watchlist_score(rec)
        return bool(s.get("eligible"))
    except Exception:
        return False

def sample_matched_for_pick(pick, universe_records, now=None):
    """universe_records: list of dicts with mint, market and optional safety/research record.
    Idempotent per pick. Returns the row or None if already written.
    """
    mint = pick["mint"] if "mint" in pick else pick.get("data", {}).get("mint")
    data = pick["data"] if "data" in pick and "mint" in pick["data"] else pick
    mint = data["mint"]
    rec_id = f"matched|{mint}"
    if rec_id in ids("matched_random"):
        return None
    def _as_key(k):
        return tuple(k) if k is not None else None
    pick_key = _as_key(data.get("match_key"))
    excluded = {mint}
    excluded.update(r["data"]["mint"] for r in rows("picks"))
    excluded.update(r["data"]["mint"] for r in rows("blocked_repeat_caller"))
    # already used matched mints
    for r in rows("matched_random"):
        excluded.update(r["data"].get("controls") or [])

    elig = []
    for rec in universe_records:
        m = rec.get("mint")
        if not m or m in excluded:
            continue
        if not _hard_block_ok(rec):
            continue
        k = rec.get("match_key")
        if k is None and rec.get("market"):
            k = observe.match_key(rec["market"])
        k = _as_key(k)
        if pick_key is not None and k != pick_key:
            continue
        if pick_key is None:
            continue
        elig.append(m)
    elig = sorted(set(elig))
    rng = random.Random(seed_int("second_look_matched", mint))
    rng.shuffle(elig)
    chosen = elig[:MATCHED_PER_PICK]
    state = "matched" if len(chosen) >= MATCHED_PER_PICK else ("partial" if chosen else "no_match")
    payload = {
        "pick_mint": mint,
        "pick_t0": data.get("t0"),
        "cohort": data.get("cohort"),
        "match_key": list(pick_key) if pick_key is not None else None,
        "controls": chosen,
        "eligible_available": len(elig),
        "state": state,
        "per_pick": MATCHED_PER_PICK,
        "method": "sorted eligible mints, Random(sha256('second_look_matched|'+mint)), no reuse, bands never relaxed",
        "draft_only": True,
    }
    return append_once("matched_random", rec_id, "matched", payload, ts=now)

# ---------------------------------------------------------------------------
# Outcomes
# ---------------------------------------------------------------------------
def outcome_id(arm, mint, horizon_h, t0):
    return f"outcome|{arm}|{mint}|{horizon_h}h|{t0}"

def score_return(entry_price, exit_price, exit_liq, vanished=False):
    if vanished or (exit_liq is not None and exit_liq < DEAD_LIQ_USD):
        gross = -1.0
        state = "dead"
    elif entry_price is None or exit_price is None or entry_price <= 0:
        return None
    else:
        gross = exit_price / entry_price - 1.0
        state = "same_pool_observed"
    net = net_from_gross(gross)
    net10 = net_from_gross(gross, COST_STRESS, COST_STRESS)
    return {
        "state": state,
        "gross": gross,
        "gross_pct": gross * 100.0,
        "net": net,
        "net_pct": net * 100.0,
        "net10": net10,
        "net10_pct": net10 * 100.0,
        "entry_price": entry_price,
        "exit_price": exit_price,
        "exit_liq": exit_liq,
    }

def record_outcome(arm, mint, t0, horizon_h, scored, now=None, source="stored"):
    if scored is None:
        scored = {
            "state": "unavailable",
            "gross": -1.0,
            "gross_pct": -100.0,
            "net": net_from_gross(-1.0),
            "net_pct": net_from_gross(-1.0) * 100.0,
            "net10": net_from_gross(-1.0, COST_STRESS, COST_STRESS),
            "net10_pct": net_from_gross(-1.0, COST_STRESS, COST_STRESS) * 100.0,
            "entry_price": None,
            "exit_price": None,
            "exit_liq": None,
            "unavailable_treated_as": -1.0,
        }
    t0s = t0 if isinstance(t0, str) else iso(t0)
    rec_id = outcome_id(arm, mint, horizon_h, t0s)
    data = {
        "arm": arm,
        "mint": mint,
        "t0": t0s,
        "horizon_h": horizon_h,
        "source": source,
        "draft_only": True,
        **scored,
    }
    return append_once("outcomes", rec_id, "outcome", data, ts=now)

def backfill_from_observe_followups(now=None):
    """Copy already-stored 24h/7d observation followups for pre-gate descriptive picks/blocked.
    Never invents prices. Does not count as a new official sample.
    """
    added = []
    pick_by_mint = {r["data"]["mint"]: r["data"] for r in rows("picks")}
    blocked_by_mint = {r["data"]["mint"]: r["data"] for r in rows("blocked_repeat_caller")}
    obs = Path(_PATHS["obs_root"])
    for rec in load_classifications():
        mint = rec.get("mint")
        batch = rec.get("batch")
        if not mint or not batch:
            continue
        if rec.get("section") == "second_look" and mint in pick_by_mint:
            arm, meta = "second_look", pick_by_mint[mint]
        elif is_repeat_caller_block(rec) and mint in blocked_by_mint:
            arm, meta = "blocked_repeat_caller", blocked_by_mint[mint]
        else:
            continue
        t0 = meta["t0"]
        # baseline entry price
        base_p = obs / batch / "baseline.json"
        entry = None
        if base_p.exists():
            base = json.loads(base_p.read_text())
            for r in base.get("records") or []:
                if r.get("mint") == mint:
                    entry = (r.get("market") or {}).get("price_usd") or (r.get("market") or {}).get("price")
                    break
        for hours, fname in ((24, "followup_24h.json"), (168, "followup_168h.json")):
            fp = obs / batch / fname
            if not fp.exists():
                continue
            if _has_id("outcomes", outcome_id(arm, mint, hours, t0)):
                continue
            fu = json.loads(fp.read_text())
            meas = next((m for m in (fu.get("measurements") or []) if m.get("mint") == mint), None)
            if not meas:
                continue
            state = meas.get("state")
            pct = meas.get("price_change_pct")
            liq_pct = meas.get("liquidity_change_pct")
            vanished = state not in (None, "same_pool_observed") and pct is None
            if pct is None and not vanished:
                scored = None  # unavailable -> worst case when we record? only if we want official
                # For backfill, if not observed and not clearly dead, skip rather than force -100
                # unless state clearly says pool absent.
                if state in ("pool_absent", "unavailable", "source_failure", "baseline_unknown"):
                    scored = None  # record_outcome None path = unavailable as -100, but mark source
                    row = record_outcome(arm, mint, t0, hours, None, now=now, source="observe_followup")
                    if row:
                        added.append(row)
                continue
            if pct is not None:
                gross = pct / 100.0
                exit_price = (entry * (1 + gross)) if entry else None
                scored = {
                    "state": "same_pool_observed" if state == "same_pool_observed" else (state or "observed"),
                    "gross": gross,
                    "gross_pct": pct,
                    "net": net_from_gross(gross),
                    "net_pct": net_from_gross(gross) * 100.0,
                    "net10": net_from_gross(gross, COST_STRESS, COST_STRESS),
                    "net10_pct": net_from_gross(gross, COST_STRESS, COST_STRESS) * 100.0,
                    "entry_price": entry,
                    "exit_price": exit_price,
                    "exit_liq": None,
                    "liquidity_change_pct": liq_pct,
                }
                if (liq_pct is not None and liq_pct <= -90) or (False):
                    pass
                row = record_outcome(arm, mint, t0, hours, scored, now=now, source="observe_followup")
                if row:
                    added.append(row)
    # also backfill legacy promo-feed raw random 24h as a labelled descriptive series
    controls_root = Path(_PATHS["obs_root"]) / "controls"
    if controls_root.exists():
        for d in sorted(controls_root.iterdir()):
            sel_p, fu_p, uni_p = d / "selection.json", d / "followup_24h.json", d / "universe.json"
            if not (sel_p.exists() and fu_p.exists() and uni_p.exists()):
                continue
            sel = json.loads(sel_p.read_text())
            fu = json.loads(fu_p.read_text())
            uni = json.loads(uni_p.read_text())
            t0 = uni.get("captured_at")
            entry_px = {r["mint"]: (r.get("market") or {}).get("price_usd") or (r.get("market") or {}).get("price")
                        for r in uni.get("records") or []}
            meas = {m["mint"]: m for m in fu.get("measurements") or []}
            raw = sel.get("raw_unfiltered_baseline", {}).get("mints") or []
            for mint in raw:
                if _has_id("outcomes", outcome_id("legacy_promo_raw", mint, 24, t0)):
                    continue
                m = meas.get(mint)
                if not m or m.get("price_change_pct") is None:
                    continue
                gross = m["price_change_pct"] / 100.0
                entry = entry_px.get(mint)
                scored = {
                    "state": m.get("state") or "same_pool_observed",
                    "gross": gross,
                    "gross_pct": m["price_change_pct"],
                    "net": net_from_gross(gross),
                    "net_pct": net_from_gross(gross) * 100.0,
                    "net10": net_from_gross(gross, COST_STRESS, COST_STRESS),
                    "net10_pct": net_from_gross(gross, COST_STRESS, COST_STRESS) * 100.0,
                    "entry_price": entry,
                    "exit_price": (entry * (1 + gross)) if entry else None,
                    "exit_liq": None,
                    "batch": d.name,
                    "legacy": True,
                }
                row = record_outcome("legacy_promo_raw", mint, t0, 24, scored, now=now, source="observe_followup")
                if row:
                    added.append(row)
    return added

def _price_from_db(mint, target_ts, window_s=3600, db_path=None):
    """Closest stored price/snapshot at or after target, within window; else last before within window."""
    con = _open_pools(db_path)
    if con is None:
        return None
    # prices table first
    row = con.execute(
        """SELECT ts, price, liq FROM prices
           WHERE mint = ? AND ts >= ? AND ts <= ?
           ORDER BY ts LIMIT 1""",
        (mint, target_ts, target_ts + window_s),
    ).fetchone()
    if not row:
        row = con.execute(
            """SELECT ts, price, liq FROM prices
               WHERE mint = ? AND ts <= ? AND ts >= ?
               ORDER BY ts DESC LIMIT 1""",
            (mint, target_ts, target_ts - window_s),
        ).fetchone()
    if not row:
        row = con.execute(
            """SELECT s.ts as ts, s.price as price, s.liq as liq
               FROM snapshots s JOIN pools p ON p.pool = s.pool
               WHERE p.mint = ? AND s.missed = 0 AND s.price IS NOT NULL
                 AND s.ts >= ? AND s.ts <= ?
               ORDER BY s.ts LIMIT 1""",
            (mint, target_ts, target_ts + window_s),
        ).fetchone()
    out = dict(row) if row else None
    # dead?
    st = con.execute(
        "SELECT status, created_ts FROM pools WHERE mint = ? ORDER BY discovered_ts LIMIT 1",
        (mint,),
    ).fetchone()
    con.close()
    if out is None and st and st["status"] in ("dead", "lost", "unseen") and (st["created_ts"] or 0) + 3600 <= target_ts:
        return {"ts": target_ts, "price": 0.0, "liq": 0.0, "inferred_dead": True}
    return out

def _entry_price(mint, t0_ts, db_path=None):
    got = _price_from_db(mint, t0_ts, window_s=1800, db_path=db_path)
    if got and got.get("price"):
        return got["price"], got.get("liq")
    return None, None

def follow_up_due(now=None, db_path=None, allow_network=False, budget=0):
    """Record due 1h/6h/24h/7d outcomes from stored prices. Network fetches are opt-in and budgeted.
    This function never posts. Unavailable official-gate rows are not written until the horizon
    is due; when due and no price is found, official arms record worst-case unavailable.
    """
    added = []
    tnow = pt_now(now).timestamp()
    jobs = []
    for r in rows("picks"):
        jobs.append(("second_look", r["data"]["mint"], r["data"]["t0"], r["data"].get("cohort")))
    for r in rows("blocked_repeat_caller"):
        jobs.append(("blocked_repeat_caller", r["data"]["mint"], r["data"]["t0"], r["data"].get("cohort")))
    for r in rows("matched_random"):
        t0 = r["data"].get("pick_t0")
        cohort = r["data"].get("cohort")
        for m in r["data"].get("controls") or []:
            jobs.append(("matched_random", m, t0, cohort))
    for r in rows("all_random"):
        day = r["data"]["day"]
        # t0 for a daily sample = start of the next day 00:00 PT (end of the launch day)
        t0 = f"{day}T00:00:00-07:00"
        # actually entries should be discovered time; use day start + 12h as a mid-day mark? No.
        # Pre-register: each sampled mint's t0 is its discovered_ts when available, else day 00:00.
        # We stored only mints. Use end-of-day as a common horizon anchor so 24h = next day EOD.
        t0 = (datetime.fromisoformat(f"{day}T00:00:00-07:00") + timedelta(days=1)).isoformat()
        for m in r["data"].get("mints") or []:
            jobs.append(("all_launch_random", m, t0, "forward"))

    for arm, mint, t0, cohort in jobs:
        if not t0:
            continue
        t0_ts = _parse(t0).timestamp()
        for h in HORIZONS_H:
            if tnow < t0_ts + h * 3600:
                continue
            if _has_id("outcomes", outcome_id(arm, mint, h, t0 if isinstance(t0, str) else iso(_parse(t0)))):
                continue
            t0s = t0 if isinstance(t0, str) else iso(_parse(t0))
            # Pre-gate 1h/6h were not collected at the time; never invent -100% for those.
            # Pre-gate 24h/7d may be filled from stored prices or observe backfill, but
            # we do not force unavailable worst-case on the descriptive cohort.
            if cohort == "pre_gate" and h in (1, 6):
                continue
            # window grows with horizon (1h: 30 min, 6h: 90 min, 24h: 4h, 7d: 12h)
            window = {1: 1800, 6: 5400, 24: 4 * 3600, 168: 12 * 3600}[h]
            entry, _ = _entry_price(mint, t0_ts, db_path=db_path)
            got = _price_from_db(mint, t0_ts + h * 3600, window_s=window, db_path=db_path)
            if got and got.get("inferred_dead"):
                scored = score_return(entry or 1.0, 0.0, 0.0, vanished=True)
                row = record_outcome(arm, mint, t0s, h, scored, now=now, source="stored_inferred_dead")
                if row:
                    added.append(row)
                continue
            if got and entry:
                scored = score_return(entry, got.get("price"), got.get("liq"), vanished=False)
                if scored:
                    row = record_outcome(arm, mint, t0s, h, scored, now=now, source="stored")
                    if row:
                        added.append(row)
                    continue
            # due, but no stored price: for official arms, record unavailable as -100 only after
            # a grace window (already in `window`). allow_network is reserved; default off so
            # tests and budget-safe ticks never hit the network from this module.
            if not allow_network:
                # leave pending unless the grace window has also passed by a full extra window
                if cohort == "pre_gate":
                    continue
                if tnow >= t0_ts + h * 3600 + window:
                    row = record_outcome(arm, mint, t0s, h, None, now=now, source="stored_unavailable")
                    if row:
                        added.append(row)
    return added

# ---------------------------------------------------------------------------
# Launch gate
# ---------------------------------------------------------------------------
def _outcomes(arm, horizon_h, cohort=None, pick_t0_by_mint=None):
    out = []
    for r in rows("outcomes"):
        d = r["data"]
        if d.get("arm") != arm or d.get("horizon_h") != horizon_h:
            continue
        if cohort and pick_t0_by_mint is not None:
            # filter by the pick/blocked mint's cohort when arm is those; for controls, use stored cohort via join later
            pass
        out.append(d)
    return out

def _pick_cohort_map():
    return {r["data"]["mint"]: r["data"]["cohort"] for r in rows("picks")}

def _blocked_cohort_map():
    return {r["data"]["mint"]: r["data"]["cohort"] for r in rows("blocked_repeat_caller")}

def _matched_cohort_map():
    m = {}
    for r in rows("matched_random"):
        c = r["data"].get("cohort")
        for mint in r["data"].get("controls") or []:
            m[mint] = c
    return m

def arm_nets(arm, horizon_h=24, cohort="forward", include_unavailable=True):
    if arm == "second_look":
        cmap = _pick_cohort_map()
    elif arm == "blocked_repeat_caller":
        cmap = _blocked_cohort_map()
    elif arm == "matched_random":
        cmap = _matched_cohort_map()
    else:
        cmap = None
    nets = []
    for d in _outcomes(arm, horizon_h):
        if cmap is not None:
            coh = cmap.get(d["mint"])
            if cohort and coh != cohort:
                continue
        elif cohort and arm == "all_launch_random" and cohort != "forward":
            continue
        if not include_unavailable and d.get("state") in ("unavailable",):
            continue
        if d.get("net") is not None:
            nets.append(d["net"])
    return nets

def gate_status(horizon_h=24, now=None):
    """Evaluate the pre-registered launch gate. Never sets live. POSTING_ENABLED stays False."""
    picks_n_all = len(rows("picks"))
    forward_picks = [r for r in rows("picks") if r["data"].get("cohort") == "forward"]
    sl = arm_nets("second_look", horizon_h, "forward", include_unavailable=True)
    mt = arm_nets("matched_random", horizon_h, "forward", include_unavailable=True)
    n_sl, n_mt = len(sl), len(mt)
    status = {
        "version": VERSION,
        "preregistered_at": PREREGISTERED_AT,
        "horizon_h": horizon_h,
        "posting_enabled": POSTING_ENABLED,
        "draft_only": True,
        "live": False,
        "n_picks_logged": picks_n_all,
        "n_forward_picks_logged": len(forward_picks),
        "n_forward_sl_24h_or_horizon": n_sl,
        "n_forward_matched": n_mt,
        "min_picks": MIN_PICKS_24H,
        "min_matched": MIN_MATCHED_24H,
        "sl_mean_net": mean(sl),
        "sl_median_net": median(sl),
        "matched_mean_net": mean(mt),
        "matched_median_net": median(mt),
        "mean_diff_ci": None,
        "median_diff_ci": None,
        "beats": False,
        "code": "draft_only_insufficient_n",
        "reason": "",
        "mike_approval_still_required": True,
    }
    if n_sl < MIN_PICKS_24H or n_mt < MIN_MATCHED_24H:
        status["reason"] = (
            f"INSUFFICIENT DATA: {n_sl} forward Second Look  {horizon_h}h outcomes "
            f"(need {MIN_PICKS_24H}) and {n_mt} matched-random (need {MIN_MATCHED_24H}). "
            "Descriptive only; no CI; section stays draft-only."
        )
        status["code"] = "draft_only_insufficient_n"
        return status
    mean_ci = bootstrap_diff_ci(sl, mt, mean)
    med_ci = bootstrap_diff_ci(sl, mt, median)
    status["mean_diff_ci"] = mean_ci
    status["median_diff_ci"] = med_ci
    point_ok = (
        status["sl_mean_net"] is not None
        and status["matched_mean_net"] is not None
        and status["sl_median_net"] is not None
        and status["matched_median_net"] is not None
        and status["sl_mean_net"] > status["matched_mean_net"]
        and status["sl_median_net"] > status["matched_median_net"]
    )
    ci_ok = (
        mean_ci is not None and med_ci is not None
        and mean_ci[0] > 0 and med_ci[0] > 0
    )
    if point_ok and ci_ok:
        status["beats"] = True
        status["code"] = "draft_only_beats_awaiting_mike_approval"
        status["reason"] = (
            f"Forward sample meets the pre-registered  {horizon_h}h gate (n_sl={n_sl}, n_matched={n_mt}): "
            "mean and median after-cost differences have bootstrap 95% CI lower bounds > 0, "
            "and both point estimates favor Second Look. Still DRAFT-ONLY until Mike approves posting."
        )
    else:
        status["beats"] = False
        status["code"] = "draft_only_does_not_beat"
        status["reason"] = (
            f"Forward sample is large enough to read (n_sl={n_sl}, n_matched={n_mt}) but does not "
            "meet the pre-registered 'beats matched random after costs' rule. Section stays draft-only."
        )
    return status

# ---------------------------------------------------------------------------
# Scorecard section (Nov 14 and daily)
# ---------------------------------------------------------------------------
def _pct(x, d=1):
    if x is None:
        return "n/a"
    return f"{x * 100:.{d}f}%"

def _ci_txt(ci):
    if not ci:
        return "n/a (n below gate or <2)"
    lo, hi, pt = ci
    return f"point {_pct(pt)}  (95% CI {_pct(lo)} to {_pct(hi)})"

def _arm_line(label, nets):
    if not nets:
        return f"{label}: n=0"
    pos = sum(1 for x in nets if x > 0)
    deadish = sum(1 for x in nets if x <= -0.99)
    return (
        f"{label}: n={len(nets)}, median {_pct(median(nets))}, mean {_pct(mean(nets))}, "
        f"share positive {pos}/{len(nets)}, share ~-100% {deadish}/{len(nets)}"
    )

def md_section(date=None):
    date = date or pt_now().strftime("%Y-%m-%d")
    g24 = gate_status(24)
    g7 = gate_status(168)
    s = "## 19. Worth a Second Look (draft-only) vs matched random vs all-launch random\n"
    s += (
        "PRIVATE, PAPER-ONLY. Topic 2793 exists but **nothing has been posted** and nothing is auto-published. "
        f"Launch gate pre-registered at {PREREGISTERED_AT} in "
        "`observations/SECOND_LOOK_LAUNCH_GATE_PREREGISTERED_2026-11-10.md`. "
        "Go live only if Mike approves **and** the forward sample beats matched random after 3% each-way costs "
        f"on at least {MIN_PICKS_24H} unique picks at 24h, with bootstrap 95% CI lower bounds > 0 on both the mean and the median difference. "
        "That cutoff will not be moved.\n\n"
    )
    s += f"**Gate status (24h, official forward cohort):** `{g24['code']}` — {g24['reason']}\n\n"
    s += (
        f"- Forward picks logged: {g24['n_forward_picks_logged']}; with scored 24h outcomes: {g24['n_forward_sl_24h_or_horizon']} "
        f"(need {MIN_PICKS_24H}). Matched-random 24h outcomes: {g24['n_forward_matched']} (need {MIN_MATCHED_24H}).\n"
        f"- 7d confirmatory: {g7['n_forward_sl_24h_or_horizon']} forward pick outcomes, code `{g7['code']}`.\n"
        f"- Posting enabled by this module: **{POSTING_ENABLED}**. Live: **{g24['live']}**.\n\n"
    )

    # Daily volume and sample %
    s += "### Daily launches and all-launch random sample size\n"
    vol_rows = rows("daily_universe")
    official = [r for r in vol_rows if r["type"] == "universe"]
    running = [r for r in vol_rows if r["type"] == "running"]
    samples = rows("all_random")
    if official or samples or running:
        s += "| Day (PT) | Unique mints captured | Official random n | % of that day's launches | Status |\n|---|---:|---:|---:|---|\n"
        days = sorted(set([r["data"]["day"] for r in official + running + samples]))
        for day in days:
            off = next((r["data"] for r in official if r["data"]["day"] == day), None)
            samp = next((r["data"] for r in samples if r["data"]["day"] == day), None)
            run = [r["data"] for r in running if r["data"]["day"] == day]
            run_last = run[-1] if run else None
            if samp:
                s += f"| {day} | {samp.get('universe_n')} | {samp.get('sampled_n')} | {samp.get('pct_of_universe', 0):.2f}% | official sample locked |\n"
            elif off:
                s += f"| {day} | {off.get('unique_mints')} | {off.get('sampled_n', '—')} | {off.get('pct', 0):.2f}% | universe locked |\n"
            elif run_last:
                s += (
                    f"| {day} | {run_last.get('unique_mints')} | — | — "
                    f"| running (day not closed; official sample locks at 00:10 PT the next day) |\n"
                )
    else:
        s += "_No daily universe rows yet. Official all-launch samples lock at 00:10 PT the day after each PT calendar day, starting with 2026-11-10._\n"
    s += (
        f"\nTarget sample: {ALL_RANDOM_FRAC:.0%} of the day's unique discovered mints, floor {ALL_RANDOM_FLOOR}, cap {ALL_RANDOM_CAP}. "
        "Old DexScreener promotion-feed raw sample was about 0.3% of captured launches and was not a random draw of launches.\n\n"
    )

    s += "### After-cost returns (3% each way; dead/unavailable = -100% gross)\n"
    for h, label in ((1, "1h"), (6, "6h"), (24, "24h (gate)"), (168, "7d")):
        s += f"**{label}**\n"
        s += "- " + _arm_line("Second Look forward", arm_nets("second_look", h, "forward")) + "\n"
        s += "- " + _arm_line("Matched random forward", arm_nets("matched_random", h, "forward")) + "\n"
        s += "- " + _arm_line("All-launch random", arm_nets("all_launch_random", h, "forward")) + "\n"
        s += "- " + _arm_line("Repeat-caller-blocked (separate, not in the gate)", arm_nets("blocked_repeat_caller", h, "forward")) + "\n"
        if h in (24, 168):
            # pre-gate descriptive
            s += "- " + _arm_line("Second Look pre-gate (descriptive only, not in the gate)", arm_nets("second_look", h, "pre_gate")) + "\n"
            s += "- " + _arm_line("Legacy promo-feed raw random 24h (descriptive, old universe)", arm_nets("legacy_promo_raw", 24, None) if h == 24 else []) + "\n"
        s += "\n"
        if h == 24 and g24["n_forward_sl_24h_or_horizon"] >= MIN_PICKS_24H:
            s += f"- Mean difference (SL − matched) { _ci_txt(g24['mean_diff_ci']) }\n"
            s += f"- Median difference (SL − matched) { _ci_txt(g24['median_diff_ci']) }\n\n"

    s += (
        "Nothing in this section is a recommendation to buy or sell. Repeat-caller-blocked coins are tracked so we can see "
        "whether the block avoids losers or also misses winners; that arm is not a verdict that any caller is a scammer.\n"
    )
    return s, g24

# ---------------------------------------------------------------------------
# Tick (collector hook) — never posts, never touches frozen configs
# ---------------------------------------------------------------------------
def tick(now=None, allow_network=False, db_path=None):
    if POSTING_ENABLED:
        raise RuntimeError("POSTING_ENABLED must stay False")
    out = {
        "version": VERSION,
        "posted": False,
        "picks_added": 0,
        "blocked_added": 0,
        "all_random_locked": 0,
        "outcomes_added": 0,
        "universe_running": 0,
        "matched_added": 0,
    }
    added_p = ingest_picks(now=now)
    added_b = ingest_blocked(now=now)
    out["picks_added"] = len(added_p)
    out["blocked_added"] = len(added_b)
    day = pt_day(now)
    if record_running_universe(day, now=now, db_path=db_path):
        out["universe_running"] = 1
    # lock official samples for any recently closed days from prereg day forward
    start = prereg_dt().date()
    cur = pt_now(now).date()
    d = start
    locked = 0
    while d <= cur:
        ds = d.isoformat()
        row, _ = sample_all_random(ds, now=now, db_path=db_path)
        if row:
            locked += 1
        d += timedelta(days=1)
    out["all_random_locked"] = locked
    # backfill from already-stored observation followups, then stored-price follow-ups
    bf = backfill_from_observe_followups(now=now)
    fu = follow_up_due(now=now, db_path=db_path, allow_network=allow_network)
    out["outcomes_added"] = len(bf) + len(fu)
    out["gate"] = gate_status(24, now=now)["code"]
    _touch_hook(out)
    return out

def _touch_hook(out):
    """Record last-run in the pre-pump meta table, only when writing to the real ledgers (never in tests)."""
    if Path(_PATHS["root"]).resolve() != DEFAULT_ROOT.resolve():
        return
    try:
        sys.path.insert(0, str(HERE / "prepump_system"))
        import common
        if Path(common.P.root).resolve() != (HERE / "prepump_system").resolve():
            return
        common.meta_set("second_look_eval_last_run", common.now())
        common.meta_set("second_look_eval_last_result", json.dumps({k: out[k] for k in out if k != "gate"}, default=str))
    except Exception:
        pass

def never_publish(*_a, **_k):
    """Explicit refuse-to-post hook. Always raises / returns a refusal."""
    raise RuntimeError("Worth a Second Look is draft-only. This module never publishes.")

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("cmd", choices=["tick", "status", "scorecard", "gate"])
    ap.add_argument("--day", help="PT day YYYY-MM-DD for volume (status)")
    x = ap.parse_args()
    if x.cmd == "tick":
        print(json.dumps(tick(), indent=2, default=str))
        return
    if x.cmd in ("status", "gate"):
        g = gate_status(24)
        day = x.day or pt_day()
        vol = launch_volume_snapshot(day)
        planned = planned_all_random_n(vol["unique_mints"])
        print(json.dumps({
            "gate": g,
            "today_volume": vol,
            "planned_all_random_n": planned,
            "planned_pct": (planned / vol["unique_mints"] * 100.0) if vol["unique_mints"] else None,
            "posting_enabled": POSTING_ENABLED,
            "preregistered_at": PREREGISTERED_AT,
        }, indent=2, default=str))
        return
    md, g = md_section()
    print(md)
    print(json.dumps(g, indent=2, default=str))

if __name__ == "__main__":
    main()
