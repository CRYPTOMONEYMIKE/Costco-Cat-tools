#!/usr/bin/env python3
"""Dead-pool / price-glitch tagging (PAPER-ONLY helper, added Dec 12 2026 from RETEST_LIVE_2026-12-10.md, upgrade 3).

Problem: pools with ~zero liquidity print absurd prices (>50x "peaks"). Counting those as winners inflated the Dec 9 review
(84 of 108 forward "winners" and 388 of 881 all-time were glitch prints). A pool is only a trustworthy winner when the price
that made the peak was printed while the pool had real liquidity, and a pool that was already empty at entry is neither a
winner nor a -100% "rug" - it was never tradeable.

Pure functions, no I/O, no network, no ledger writes. Used by variant_t10exit_v2.py and prepump_research/system_features.py.
Tags (primary, first match wins):
  glitch_zero_liq : entry liquidity < MIN_LIQ. Never tradeable. Excluded from winner counts and from dead/-100% counts.
  unknown_liq     : entry liquidity missing. Cannot be verified. Excluded from winner counts (not called a glitch).
  dead_real       : entry liquidity was real, then the pair vanished (GONE) or liquidity fell below MIN_LIQ later. Counts as dead.
  glitch_peak     : tradeable at entry, still live, but its >=2x (or >50x) peak only exists on low-liquidity prints.
  live            : none of the above.
Flags (independent of the primary tag): dead (bool), glitch_peak (bool).
"""
MIN_LIQ = 1000.0          # same dead-liquidity floor as exit_v1 / t10exit (dead_liq_usd)
WIN_X = 2.0               # peak multiple that counts as a winner
ARTIFACT_X = 50.0         # a peak above this on low-liquidity prints is a bad-price artifact
EXCLUDED_FROM_WINS = ("glitch_zero_liq", "unknown_liq")


def _liq_ok(liq, pair="", min_liq=MIN_LIQ):
    """True = liquidity at/above floor, False = below floor, None = unknown (treated as usable, like exit_v1.is_dead_obs for 'gt')."""
    if (pair or "") == "gt": return None
    if liq is None: return None
    return bool(liq >= min_liq)


def tag_path(entry_price, entry_liq, pts, min_liq=MIN_LIQ, win_x=WIN_X, artifact_x=ARTIFACT_X, t0=None, dead_until=None):
    """pts: iterable of dicts {ts, price, liq, pair} after entry (any order). Returns a dict:
    tag, dead, glitch_peak, peak_x_raw, peak_x_valid, win_raw, win_valid.
    peak_x_valid only uses prints with usable liquidity (>= min_liq or unknown) and a live (non-GONE) pair.
    dead_until: only a GONE pair / liquidity collapse at ts <= dead_until counts as 'dead' (the trade window); peaks use all pts."""
    out = {"tag": "live", "dead": False, "glitch_peak": False, "peak_x_raw": None, "peak_x_valid": None,
           "win_raw": None, "win_valid": None, "min_liq": min_liq}
    if not entry_price or entry_price <= 0:
        out["tag"] = "unknown_liq"; return out
    pts = sorted(pts or [], key=lambda o: o.get("ts") or 0)
    if t0 is not None: pts = [o for o in pts if (o.get("ts") or 0) > t0]
    raw, valid = [], []
    dead = False
    for o in pts:
        pair = o.get("pair") or ""
        in_win = dead_until is None or (o.get("ts") or 0) <= dead_until
        if pair == "GONE":
            if in_win: dead = True
            continue
        px = o.get("price")
        lok = _liq_ok(o.get("liq"), pair, min_liq)
        if lok is False and in_win: dead = True
        if px is None or px <= 0: continue
        raw.append(px / entry_price)
        if lok is not False: valid.append(px / entry_price)
    pk_raw = max(raw) if raw else None
    pk_valid = max(valid) if valid else None
    out.update({"peak_x_raw": pk_raw, "peak_x_valid": pk_valid, "dead": dead})
    out["win_raw"] = None if pk_raw is None else bool(pk_raw >= win_x)
    elq = _liq_ok(entry_liq, "", min_liq) if entry_liq is not None else None
    if entry_liq is not None and elq is False:
        out.update({"tag": "glitch_zero_liq", "dead": False, "peak_x_valid": None, "win_valid": None}); return out
    if entry_liq is None:
        out.update({"tag": "unknown_liq", "win_valid": None}); return out
    out["win_valid"] = None if pk_valid is None else bool(pk_valid >= win_x)
    gp = False
    if pk_raw is not None:
        if pk_raw >= win_x and (pk_valid is None or pk_valid < win_x): gp = True
        if pk_raw > artifact_x and (pk_valid is None or pk_valid <= artifact_x): gp = True
    out["glitch_peak"] = gp
    out["tag"] = "dead_real" if dead else ("glitch_peak" if gp else "live")
    return out


def summarize(tags):
    """Counts by primary tag for a list of tag dicts (reporting helper)."""
    c = {}
    for t in tags: c[t["tag"]] = c.get(t["tag"], 0) + 1
    return c
