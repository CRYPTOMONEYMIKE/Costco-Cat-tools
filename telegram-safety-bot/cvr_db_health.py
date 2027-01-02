#!/usr/bin/env python3
"""cvr_db_health.py - fast corruption / stall alert for caller_vs_random (Dec 20 2026).

Why: samples.db went malformed at Dec 18 11:09 PM Pacific and every tick failed for ~36 h before the
nightly review caught it, because nothing checked SQLite integrity or recent tick errors between nightlies.

Read-only. Checks, in a few seconds:
  1. samples.db and outcomes.jsonl.idx.db answer a schema read and a bounded PRAGMA quick_check(20);
  2. run.log tail: tick errors in the last 30 min, and minutes since the last successful "tick {...}" line;
  3. forward snapshots: age of the newest captured (missed=0) pre-pump S60 snapshot in state.db.
Writes observations/caller_vs_random/db_health.json (latest result) and appends ATTENTION lines to
observations/caller_vs_random/db_health.log. Never starts, stops, swaps or deletes anything; takes no
locks used by the daemons (kernel flock locks untouched).
Prints one line: "cvr-db-health: OK ..." (exit 0) or "cvr-db-health: ATTENTION ..." (exit 1).
Usage: cvr_db_health.py [--quiet-ok]   (--quiet-ok prints nothing when healthy)
"""
import json, os, re, sqlite3, sys, time
from datetime import datetime
from pathlib import Path

CVR = Path(os.environ.get("CVR_ROOT") or "/workspace/telegram/observations/caller_vs_random")
STATE = Path(os.environ.get("PREPUMP_STATE_DB") or "/workspace/telegram/prepump_system/data/state.db")
TICK_STALE_MIN = 30
S60_STALE_H = 3
ERR_WINDOW_MIN = 30
LINE_TS = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) PT (.*)$")

def tail_lines(path, nbytes=200_000):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2); size = f.tell(); f.seek(max(0, size - nbytes))
            return f.read().decode(errors="replace").splitlines()
    except FileNotFoundError:
        return []

def check_db(path):
    if not path.exists():
        return f"{path.name} missing"
    try:
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=20)
        try:
            c.execute("SELECT count(*) FROM sqlite_master").fetchone()
            rows = [r[0] for r in c.execute("PRAGMA quick_check(20)")]
        finally:
            c.close()
    except sqlite3.DatabaseError as e:
        return f"{path.name} unreadable: {type(e).__name__}: {e}"
    except Exception as e:
        return f"{path.name} check error: {type(e).__name__}: {e}"
    if rows != ["ok"]:
        first = (rows[0] if rows else "no result").replace("\n", "; ")
        return f"{path.name} quick_check failed: {first[:220]}"
    # samples table itself must be readable (the Dec 18 corruption hit the samples tree)
    if path.name == "samples.db":
        try:
            c = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=20)
            try:
                c.execute("SELECT max(ts) FROM samples").fetchone()
            finally:
                c.close()
        except sqlite3.DatabaseError as e:
            return f"samples.db samples table unreadable: {type(e).__name__}: {e}"
    return None

def _tail_written_at(path, nbytes=400_000):
    """Newest written_at (ISO) in the tail of an append-only ledger."""
    best = None
    for ln in tail_lines(path, nbytes):
        m = re.search(r'"written_at"\s*:\s*"([^"]+)"', ln)
        if m and (best is None or m.group(1) > best):
            best = m.group(1)
    return best


def _event_mints():
    out = set()
    p = CVR / "events.jsonl"
    if not p.exists():
        return out
    with open(p, "r", errors="replace") as f:
        for ln in f:
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            i = d.get("id") if isinstance(d, dict) else None
            if isinstance(i, str) and i.startswith("call|"):
                out.add(i[5:])
    return out


def _uningested_calls(cvr, last_ev_ts):
    """Listed repeat-caller mints found in the X-scan source files that have no call|<mint> row in events.jsonl.
    Only posts at least 2 h old count (ingest runs every watchdog pass, so newer posts may simply be pending)."""
    have = _event_mints()
    ev, _n = cvr.collect_call_events()
    cutoff = time.time() - 2 * 3600
    return sorted(m for m, e in ev.items() if m not in have and e.get("t0") is not None and e["t0"] <= cutoff)


def check_call_ingest(now):
    """Dec 20 2026 safeguard: caller_vs_random stopped ingesting calls after Dec 11 8:28 PM Pacific because
    ingest-calls only read research_drafts/*/*/x_scan, while Red Flags scans moved to /workspace/redflags. Nothing
    alerted for 9 days. Compare the newest call event with the newest readable X-scan source file."""
    info = {}
    import sys as _s
    tg = str(Path(__file__).resolve().parent)
    if tg not in _s.path:
        _s.path.insert(0, tg)
    import caller_vs_random as cvr
    files = cvr.call_source_files()
    newest_src = max((f.stat().st_mtime for f in files), default=None)
    last_ev = _tail_written_at(CVR / "events.jsonl")
    last_ev_ts = None
    if last_ev:
        try:
            last_ev_ts = datetime.fromisoformat(last_ev.replace("Z", "+00:00")).timestamp()
        except (ValueError, TypeError):
            info["last_call_event_written_at_unparseable"] = last_ev[:40]
    info["call_source_files"] = len(files)
    info["newest_call_source_age_h"] = round((now - newest_src) / 3600, 1) if newest_src else None
    info["last_call_event_age_h"] = round((now - last_ev_ts) / 3600, 1) if last_ev_ts else None
    probs = []
    if newest_src and (last_ev_ts is None or newest_src - last_ev_ts > 12 * 3600):
        # Dec 20 2026 (Kepler #2 review, low note): a quiet stretch with X scans but no NEW repeat-caller mints also
        # makes the newest source newer than the last call event. Only flag a stall if a listed repeat caller's mint
        # in the source files is actually missing from events.jsonl (read-only check). If that check itself fails,
        # fall back to the plain time-gap alert.
        missing = None
        try:
            missing = _uningested_calls(cvr, last_ev_ts)
        except Exception as e:
            info["uningested_call_check_error"] = f"{type(e).__name__}: {e}"
        info["uningested_repeat_caller_mints"] = len(missing) if missing is not None else None
        if last_ev_ts is None:
            gap = "events.jsonl has no readable call event"
        else:
            gap = "newest X-scan source file is newer than the last ingested call event by %.1f h" % ((newest_src - last_ev_ts) / 3600)
        if missing is None or missing:
            extra = f"; {len(missing)} listed repeat-caller mint(s) in the source files are not in events.jsonl" if missing else ""
            probs.append("caller_vs_random call ingest stalled: " + gap + extra)
    if newest_src is None or now - newest_src > 36 * 3600:
        probs.append("no readable Red Flags X-scan post file (posts.json / x_posts_raw.json / x_posts_window.json) in the last 36 h; called-arm input missing")
    return probs, info


def check_prepump_sampling(now):
    """Dec 20 2026 safeguard: prepump_watch 6h/24h outcomes failed coverage_ok because flags/controls were only
    price-sampled about hourly. Checks (a) prepump_outcome_poll.py ran in the last 20 min and (b) prepump
    flags/controls within 25 h of entry have a price row in the last 30 min."""
    info = {}; probs = []
    c = sqlite3.connect(f"file:{STATE}?mode=ro", uri=True, timeout=20)
    try:
        r = c.execute("SELECT v FROM meta WHERE k='prepump_outcome_poll_last_run'").fetchone()
        age = None
        if r and r[0] is not None:
            try:
                age = (now - float(r[0])) / 60
            except (TypeError, ValueError):
                info["prepump_outcome_poll_last_run_unparseable"] = str(r[0])[:40]
        info["prepump_outcome_poll_age_min"] = round(age, 1) if age is not None else None
        if age is None:
            probs.append("prepump_outcome_poll last run is not recorded (meta prepump_outcome_poll_last_run missing or unreadable; limit 20 min); watchdog.sh job missing or failing")
        elif age > 20:
            probs.append(f"prepump_outcome_poll has not run for {info['prepump_outcome_poll_age_min']} min (limit 20); watchdog.sh job missing or failing")
        # one GROUP BY query; DISTINCT guards against duplicate watch rows
        rows = c.execute(
            "SELECT w.mint, MAX(p.ts) FROM (SELECT DISTINCT mint FROM watch WHERE source IN ('prepump_watch','research_universe') "
            "AND added_ts >= ?) w LEFT JOIN prices p ON p.mint = w.mint GROUP BY w.mint",
            (now - 25 * 3600,)).fetchall()
        stale = sum(1 for _m, last in rows if last is None or now - last > 30 * 60)
        info["prepump_recent_coins"] = len(rows)
        info["prepump_recent_coins_unsampled_30min"] = stale
        if rows and stale > max(2, 0.25 * len(rows)):
            probs.append(f"prepump price sampling sparse: {stale}/{len(rows)} flags/controls from the last 25 h have no price row in 30 min")
    finally:
        c.close()
    return probs, info


def main():
    quiet_ok = "--quiet-ok" in sys.argv
    now = time.time(); problems = []; info = {}
    for name in ("samples.db", "outcomes.jsonl.idx.db"):
        p = check_db(CVR / name)
        if p: problems.append(p)
    errs = 0; last_ok = None; last_err = None; err_times = []
    for ln in tail_lines(CVR / "run.log"):
        m = LINE_TS.match(ln)
        if not m: continue
        try:
            ts = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").timestamp()
        except ValueError:
            continue
        msg = m.group(2)
        if msg.startswith("tick {"):
            last_ok = ts
        elif msg.startswith("tick error"):
            last_err = msg[11:120]
            if now - ts <= ERR_WINDOW_MIN * 60:
                errs += 1; err_times.append(ts)
    info["tick_errors_last_%dmin" % ERR_WINDOW_MIN] = errs
    info["last_good_tick_age_min"] = round((now - last_ok) / 60, 1) if last_ok else None
    if last_ok is None or now - last_ok > TICK_STALE_MIN * 60:
        problems.append("no successful caller_vs_random tick for %s min (limit %d)%s" % (
            info["last_good_tick_age_min"] if last_ok else "?", TICK_STALE_MIN, f"; last error: {last_err}" if last_err else ""))
    # errors from before the latest good tick are history (e.g. right after a repair), not a current failure
    errs_since_ok = sum(1 for t in err_times if last_ok is None or t > last_ok)
    info["tick_errors_since_last_good_tick"] = errs_since_ok
    if errs_since_ok >= 3:
        problems.append(f"{errs_since_ok} tick errors in the last {ERR_WINDOW_MIN} min; last error: {last_err}")
    try:
        c = sqlite3.connect(f"file:{STATE}?mode=ro", uri=True, timeout=20)
        try:
            r = c.execute("SELECT max(ts) FROM snapshots WHERE stage='S60' AND missed=0").fetchone()
        finally:
            c.close()
        age_h = (now - r[0]) / 3600 if r and r[0] else None
        info["last_captured_S60_age_h"] = round(age_h, 2) if age_h is not None else None
        if age_h is None or age_h > S60_STALE_H:
            problems.append(f"forward S60 snapshots stalled: newest captured S60 is {info['last_captured_S60_age_h']} h old (limit {S60_STALE_H} h)")
    except Exception as e:
        # Dec 20 2026 (Kepler #2 review): a failed check is a problem, never a silent OK.
        info["s60_check_error"] = f"{type(e).__name__}: {e}"
        problems.append(f"s60_check failed: {type(e).__name__}: {e}")
    for fn in (check_call_ingest, check_prepump_sampling):
        try:
            pr, inf = fn(now); problems.extend(pr); info.update(inf)
        except Exception as e:
            info[fn.__name__ + "_error"] = f"{type(e).__name__}: {e}"
            problems.append(f"{fn.__name__} failed: {type(e).__name__}: {e}")
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    status = "ATTENTION" if problems else "OK"
    line = f"cvr-db-health: {status}" + (" " + " | ".join(problems) if problems else "") + " | " + json.dumps(info, sort_keys=True)
    try:
        tmp = CVR / "db_health.json.tmp"
        tmp.write_text(json.dumps({"checked_at": stamp, "status": status, "problems": problems, **info}, indent=1))
        os.replace(tmp, CVR / "db_health.json")
        if problems:
            with open(CVR / "db_health.log", "a") as f:
                f.write(f"{stamp} {line}\n")
    except Exception:
        pass
    if problems or not quiet_ok:
        print(line)
    return 1 if problems else 0

if __name__ == "__main__":
    sys.exit(main())
