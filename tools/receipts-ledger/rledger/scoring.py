"""Outcome scoring (1h / 24h / 7d), coordinated-push clusters and caller scorecards. Pure math + SQLite."""
import json
import statistics

from . import db as D

RUG_RETURN_PCT = -90.0        # a call is "crashed" when price is >= 90% under the call price at that horizon
CRASH_MIN_DROP = 80.0         # token-level verified crash (Red Flags) counts when >= 80% off peak
CLUSTER_WINDOW_S = 3600       # >= CLUSTER_MIN_CALLERS distinct accounts posting one token inside 60 minutes
CLUSTER_MIN_CALLERS = 3


def return_pct(p_call, p_h):
    if not p_call or p_h is None or p_call <= 0:
        return None
    return round((float(p_h) / float(p_call) - 1.0) * 100.0, 2)


def is_rug(ret, liq=None):
    if ret is None:
        return False
    if ret <= RUG_RETURN_PCT:
        return True
    return liq is not None and liq < 1000 and ret <= -70


def price_at(rows, ts):
    """rows sorted [(ts, c)] -> close of the last candle at/before ts."""
    best = None
    for t, c in rows:
        if t <= ts:
            best = c
        else:
            break
    return best


def candle_rows(conn, mint, tf):
    return [(r[0], r[1]) for r in conn.execute("SELECT ts, c FROM candles WHERE mint = ? AND tf = ? ORDER BY ts", (mint, tf))]


def covered(conn, mint, tf, ts):
    """True when saved candles for mint/tf start at/before ts and the series was fetched past ts (marker row in meta)."""
    r = conn.execute("SELECT MIN(ts) FROM candles WHERE mint = ? AND tf = ?", (mint, tf)).fetchone()
    if not r or r[0] is None or r[0] > ts:
        return False
    upto = D.get_meta(conn, "cov:%s:%s" % (tf, mint))
    return upto is not None and float(upto) >= ts


def score_from_candles(conn, now_ts=None, mints=None):
    """Write 1h/24h/7d snapshots for due calls whose mint has candle coverage. Returns count written."""
    now_ts = now_ts or D.utcnow().timestamp()
    q = "SELECT id, mint, posted_ts, price_at_call, mc_at_call FROM calls WHERE posted_ts IS NOT NULL"
    args = []
    if mints:
        q += " AND mint IN (%s)" % ",".join("?" * len(mints))  # nosec B608 - placeholders only
        args = list(mints)
    calls = conn.execute(q, args).fetchall()
    have = {(r[0], r[1]) for r in conn.execute("SELECT call_id, horizon FROM outcome_snapshots")}
    cache = {}
    tokens = {r[0]: r[1] for r in conn.execute("SELECT mint, supply FROM tokens")}
    n = 0
    for cid, mint, pts, p_call, mc_call in calls:
        for hz, secs in D.HORIZONS.items():
            tgt = pts + secs
            if tgt > now_ts or (cid, hz) in have:
                continue
            for tf in ("1m", "1h"):
                if not covered(conn, mint, tf, tgt):
                    continue
                key = (mint, tf)
                if key not in cache:
                    cache[key] = candle_rows(conn, mint, tf)
                rows = cache[key]
                pc = p_call
                if tf == "1h" or pc is None:
                    pc = price_at(rows, pts) if pc is None else pc
                if pc is None:
                    pc = price_at(rows, pts)
                ph = price_at(rows, tgt)
                ret = return_pct(pc, ph)
                if ret is None:
                    continue
                if p_call is None and pc:
                    conn.execute("UPDATE calls SET price_at_call = ? WHERE id = ?", (pc, cid))
                    p_call = pc
                sup = tokens.get(mint)
                mc = ph * sup if sup else (mc_call * (1 + ret / 100.0) if mc_call else None)
                if mc_call is None and sup and pc:
                    conn.execute("UPDATE calls SET mc_at_call = ? WHERE id = ?", (pc * sup, cid))
                    mc_call = pc * sup
                conn.execute("INSERT OR IGNORE INTO outcome_snapshots(call_id, horizon, checked_at, price, mc, liq, return_pct, is_rug, source)"
                             " VALUES (?,?,?,?,?,?,?,?,?)", (cid, hz, D.iso(now_ts), ph, mc, None, ret, int(is_rug(ret)), "candles_" + tf))
                have.add((cid, hz))
                n += 1
                break
    _fill_peaks(conn)
    return n


def _fill_peaks(conn):
    """peak_mc_after = highest 1m close in the 24h after the call, scaled from the call MC."""
    rows = conn.execute("SELECT id, mint, posted_ts, price_at_call, mc_at_call FROM calls WHERE peak_mc_after IS NULL "
                        "AND posted_ts IS NOT NULL AND price_at_call IS NOT NULL AND mc_at_call IS NOT NULL").fetchall()
    for cid, mint, pts, pc, mc in rows:
        r = conn.execute("SELECT MAX(h) FROM candles WHERE mint = ? AND ts BETWEEN ? AND ?", (mint, int(pts), int(pts + 86400))).fetchone()
        if r and r[0] and pc > 0:
            conn.execute("UPDATE calls SET peak_mc_after = ? WHERE id = ?", (round(mc * max(r[0], pc) / pc, 2), cid))


def mark_post_crash_claims(conn):
    """A gain claim posted after the token's verified crash is a 'post_crash_claim' (backwards / replayed receipt)."""
    rows = conn.execute("SELECT c.id, c.posted_ts, t.crash_at FROM calls c JOIN tokens t ON t.mint = c.mint "
                        "WHERE c.claim_kind = 'claim' AND t.crash_at IS NOT NULL AND c.posted_ts IS NOT NULL").fetchall()
    n = 0
    for cid, pts, crash_at in rows:
        cts = D.parse_ts(crash_at)
        if cts and pts > cts:
            conn.execute("UPDATE calls SET claim_kind = 'post_crash_claim' WHERE id = ?", (cid,))
            n += 1
    return n


# ---------------------------------------------------------------- clusters

def find_clusters(calls, window_s=CLUSTER_WINDOW_S, min_callers=CLUSTER_MIN_CALLERS):
    """calls: [(handle, posted_ts, text)] for ONE mint -> [(start, end, sorted_handles, identical_text_count)].

    Groups posts into windows: a post joins the current window while it is within window_s of the window start.
    A window is a cluster when it holds >= min_callers distinct accounts."""
    pts = sorted((t, h.lower(), (x or "")) for h, t, x in calls if t is not None and h)
    out = []
    i = 0
    while i < len(pts):
        start = pts[i][0]
        j = i
        while j < len(pts) and pts[j][0] - start <= window_s:
            j += 1
        grp = pts[i:j]
        handles = sorted({g[1] for g in grp})
        if len(handles) >= min_callers:
            norm = {}
            for g in grp:
                k = " ".join(w for w in g[2].lower().split() if not w.startswith(("http", "@", "#")))
                if k:
                    norm.setdefault(k, set()).add(g[1])
            ident = max((len(v) for v in norm.values()), default=0)
            out.append((start, grp[-1][0], handles, ident if ident >= 2 else 0))
            i = j
        else:
            i += 1
    return out


def rebuild_clusters(conn):
    conn.execute("DELETE FROM clusters")
    mints = [r[0] for r in conn.execute("SELECT mint FROM calls GROUP BY mint HAVING COUNT(DISTINCT caller_handle) >= ?", (CLUSTER_MIN_CALLERS,))]
    n = 0
    for m in mints:
        rows = conn.execute("SELECT caller_handle, posted_ts, post_text FROM calls WHERE mint = ?", (m,)).fetchall()
        tk = conn.execute("SELECT ticker FROM tokens WHERE mint = ?", (m,)).fetchone()
        for start, end, handles, ident in find_clusters([tuple(r) for r in rows]):
            note = "%d accounts posted inside %d min" % (len(handles), max(1, round((end - start) / 60)))
            if ident:
                note += "; %d used the same copy-paste text" % ident
            conn.execute("INSERT OR REPLACE INTO clusters VALUES (?,?,?,?,?,?,?,?)",
                         ("%s-%d" % (m[:8], int(start)), m, tk[0] if tk else None, D.iso(start), D.iso(end), len(handles),
                          json.dumps(handles), note))
            n += 1
    return n


# ---------------------------------------------------------------- callers

def risk_score(total_calls, rug_count, post_crash_claims, cluster_count, avg_24h):
    if not total_calls:
        return None
    crash_rate = rug_count / float(total_calls)
    neg = 0.0
    if avg_24h is not None:
        neg = 1.0 if avg_24h <= -50 else (0.5 if avg_24h < 0 else 0.0)
    s = 45 * crash_rate + 25 * min(1.0, post_crash_claims / 3.0) + 15 * min(1.0, cluster_count / 3.0) + 15 * neg
    return round(min(100.0, max(0.0, s)), 1)


def risk_label(score):
    if score is None:
        return "not enough data"
    if score >= 75:
        return "very high"
    if score >= 50:
        return "high"
    if score >= 25:
        return "caution"
    return "low"


def crashed_mints_for(conn, handle):
    """Distinct mints this caller posted that crashed: a 1h/24h/7d snapshot <= -90%, a verified token crash (>= 80%) after
    their first post, or a saved check that saw the token down >= 90%."""
    out = set()
    for r in conn.execute("SELECT DISTINCT c.mint FROM calls c JOIN outcome_snapshots s ON s.call_id = c.id "
                          "WHERE c.caller_handle = ? AND s.is_rug = 1 AND c.claim_kind != 'post_crash_claim'", (handle,)):
        out.add(r[0])
    for mint, pts, crash_at, drop in conn.execute(
            "SELECT c.mint, MIN(c.posted_ts), t.crash_at, t.crash_drop_pct FROM calls c JOIN tokens t ON t.mint = c.mint "
            "WHERE c.caller_handle = ? AND t.crash_at IS NOT NULL AND c.claim_kind != 'post_crash_claim' GROUP BY c.mint", (handle,)):
        cts = D.parse_ts(crash_at)
        if cts and pts and pts < cts and (drop is None or abs(float(drop)) >= CRASH_MIN_DROP):
            out.add(mint)
    for (mint,) in conn.execute("SELECT DISTINCT c.mint FROM calls c JOIN tokens t ON t.mint = c.mint "
                                "WHERE c.caller_handle = ? AND t.seen_down_pct <= ?", (handle, RUG_RETURN_PCT)):
        out.add(mint)
    return out


def first_call_returns(conn, handle, horizon):
    """Return % at horizon for the caller's FIRST post on each mint (one data point per token)."""
    rows = conn.execute(
        "SELECT s.return_pct FROM outcome_snapshots s JOIN calls c ON c.id = s.call_id WHERE c.caller_handle = ? AND s.horizon = ? "
        "AND c.id IN (SELECT id FROM calls c2 WHERE c2.caller_handle = ? AND c2.posted_ts = "
        "(SELECT MIN(posted_ts) FROM calls c3 WHERE c3.caller_handle = ? AND c3.mint = c2.mint))", (handle, horizon, handle, handle)).fetchall()
    return [r[0] for r in rows if r[0] is not None]


def rebuild_callers(conn):
    conn.execute("DELETE FROM callers")
    clus = {}
    for (hj,) in conn.execute("SELECT caller_handles_json FROM clusters"):
        for h in json.loads(hj):
            clus[h.lower()] = clus.get(h.lower(), 0) + 1
    now = D.iso(D.utcnow().timestamp())
    handles = conn.execute("SELECT caller_handle, platform, MIN(posted_ts), COUNT(DISTINCT mint), COUNT(*), "
                           "SUM(CASE WHEN claim_kind = 'post_crash_claim' THEN 1 ELSE 0 END) FROM calls GROUP BY caller_handle COLLATE NOCASE").fetchall()
    for h, plat, first, nmints, nposts, pcc in handles:
        rugs = len(crashed_mints_for(conn, h))
        avgs = {}
        for hz in D.HORIZONS:
            v = first_call_returns(conn, h, hz)
            avgs[hz] = round(statistics.mean(v), 2) if v else None
        scored = conn.execute("SELECT COUNT(DISTINCT c.mint) FROM calls c JOIN outcome_snapshots s ON s.call_id = c.id WHERE c.caller_handle = ?", (h,)).fetchone()[0]
        cc = clus.get(h.lower(), 0)
        rs = risk_score(nmints, rugs, pcc or 0, cc, avgs["24h"])
        conn.execute("INSERT OR REPLACE INTO callers(handle, platform, first_seen, total_calls, total_posts, rug_count, scored_calls, "
                     "post_crash_claims, avg_1h_return, avg_24h_return, avg_7d_return, coordinated_cluster_count, risk_score, last_updated) "
                     "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (h, plat, D.iso(first), nmints, nposts, rugs, scored, pcc or 0, avgs["1h"], avgs["24h"], avgs["7d"], cc, rs, now))
    return len(handles)


def recompute(conn, now_ts=None):
    out = {"post_crash_marked": mark_post_crash_claims(conn),
           "snapshots_from_candles": score_from_candles(conn, now_ts),
           "clusters": rebuild_clusters(conn)}
    out["callers"] = rebuild_callers(conn)
    D.set_meta(conn, "last_recompute", D.iso(D.utcnow().timestamp()))
    conn.commit()
    return out
