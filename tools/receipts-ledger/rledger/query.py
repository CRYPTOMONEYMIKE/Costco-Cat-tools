"""Read-side queries shared by the CLI, the Telegram bot and later Phase 2/3 readers. Plain dicts, no formatting."""
import json

from . import db as D
from . import ingest as I
from . import scoring as S


def norm_handle(s):
    s = str(s or "").strip()
    m = I.STATUS_RE.search(s) or None
    if m:
        s = m.group(1)
    else:
        for pre in ("https://x.com/", "https://twitter.com/", "x.com/", "twitter.com/"):
            if s.lower().startswith(pre):
                s = s[len(pre):].split("/")[0].split("?")[0]
    s = s.lstrip("@").strip()
    return s if I.valid_handle(s) else None


def caller(conn, handle, receipts=5):
    h = norm_handle(handle)
    if not h:
        return None
    row = conn.execute("SELECT * FROM callers WHERE handle = ?", (h,)).fetchone()
    if not row:
        return {"handle": h, "found": False}
    d = dict(row)
    d["found"] = True
    d["risk_label"] = S.risk_label(d.get("risk_score"))
    d["clusters"] = [dict(r) for r in conn.execute(
        "SELECT cluster_id, mint, ticker, window_start, window_end, caller_count, notes FROM clusters "
        "WHERE EXISTS (SELECT 1 FROM json_each(clusters.caller_handles_json) j WHERE lower(j.value) = lower(?)) "
        "ORDER BY window_start DESC LIMIT 5", (d["handle"],))]
    crashed = S.crashed_mints_for(conn, d["handle"])
    rows = conn.execute(
        """SELECT c.id, c.mint, COALESCE(c.ticker, t.ticker) AS ticker, c.posted_at, c.posted_ts, c.claim_kind, c.claimed_multiple,
                  c.mc_at_call, c.post_url, t.crash_at, t.redflag_posted_at,
                  (SELECT return_pct FROM outcome_snapshots s WHERE s.call_id = c.id AND s.horizon = '24h') AS r24,
                  (SELECT return_pct FROM outcome_snapshots s WHERE s.call_id = c.id AND s.horizon = '1h') AS r1,
                  (SELECT return_pct FROM outcome_snapshots s WHERE s.call_id = c.id AND s.horizon = '7d') AS r7,
                  (SELECT return_pct FROM outcome_snapshots s WHERE s.call_id = c.id AND s.horizon = 'latest') AS rl
           FROM calls c LEFT JOIN tokens t ON t.mint = c.mint WHERE c.caller_handle = ? ORDER BY c.posted_ts DESC""", (d["handle"],)).fetchall()
    seen, notable = set(), []
    # most telling first: post-crash claims, then crashed calls, then everything else (newest first)
    rank = sorted(rows, key=lambda r: (0 if r["claim_kind"] == "post_crash_claim" else 1 if r["mint"] in crashed else 2, -(r["posted_ts"] or 0)))
    for r in rank:
        if r["mint"] in seen:
            continue
        seen.add(r["mint"])
        x = dict(r)
        x["crashed"] = r["mint"] in crashed
        notable.append(x)
        if len(notable) >= receipts:
            break
    d["receipts"] = notable
    return d


def resolve_token(conn, q):
    """mint (full), short CA prefix (>= 6 chars), or $TICKER -> list of mints (most-called first)."""
    q = str(q or "").strip().lstrip("$")
    if not q:
        return []
    if I.valid_mint(q):
        return [q] if conn.execute("SELECT 1 FROM calls WHERE mint = ? UNION SELECT 1 FROM tokens WHERE mint = ?", (q, q)).fetchone() else []
    if len(q) > 20:
        return []
    rows = conn.execute("SELECT mint, COUNT(*) n FROM calls WHERE ticker = ? COLLATE NOCASE GROUP BY mint ORDER BY n DESC", (q,)).fetchall()
    if not rows:
        rows = conn.execute("SELECT t.mint, (SELECT COUNT(*) FROM calls c WHERE c.mint = t.mint) n FROM tokens t "
                            "WHERE t.ticker = ? COLLATE NOCASE ORDER BY n DESC", (q,)).fetchall()
    if not rows and len(q) >= 6 and I.SOL_MINT_RE.match(q + "1" * max(0, 32 - len(q))):
        rows = conn.execute("SELECT mint, COUNT(*) n FROM calls WHERE mint LIKE ? GROUP BY mint ORDER BY n DESC LIMIT 5",
                            (q.replace("%", "").replace("_", "") + "%",)).fetchall()
    return [r[0] for r in rows]


def receipts(conn, q, max_calls=8):
    mints = resolve_token(conn, q)
    if not mints:
        return {"query": q, "found": False}
    mint = mints[0]
    tok = conn.execute("SELECT * FROM tokens WHERE mint = ?", (mint,)).fetchone()
    tok = dict(tok) if tok else {"mint": mint}
    calls = [dict(r) for r in conn.execute(
        """SELECT c.id, c.caller_handle, c.posted_at, c.posted_ts, c.claim_kind, c.claimed_multiple, c.mc_at_call, c.post_url,
                  (SELECT return_pct FROM outcome_snapshots s WHERE s.call_id = c.id AND s.horizon = '1h') AS r1,
                  (SELECT return_pct FROM outcome_snapshots s WHERE s.call_id = c.id AND s.horizon = '24h') AS r24,
                  (SELECT return_pct FROM outcome_snapshots s WHERE s.call_id = c.id AND s.horizon = '7d') AS r7
           FROM calls c WHERE c.mint = ? ORDER BY c.posted_ts""", (mint,))]
    by_caller = {}
    for c in calls:
        by_caller.setdefault(c["caller_handle"].lower(), c)
    clusters = [dict(r) for r in conn.execute("SELECT * FROM clusters WHERE mint = ? ORDER BY window_start", (mint,))]
    for c in clusters:
        c["caller_handles"] = json.loads(c.pop("caller_handles_json"))
    ticker = tok.get("ticker") or next((c.get("ticker") for c in calls if c.get("ticker")), None)
    return {"query": q, "found": True, "mint": mint, "other_matches": len(mints) - 1, "ticker": ticker, "token": tok,
            "total_posts": len(calls), "callers": len(by_caller),
            "post_crash_claims": sum(1 for c in calls if c["claim_kind"] == "post_crash_claim"),
            "first_calls": list(by_caller.values())[:max_calls], "clusters": clusters}


_LB = ("SELECT handle, total_calls, total_posts, rug_count, post_crash_claims, coordinated_cluster_count, avg_1h_return, "
       "avg_24h_return, avg_7d_return, risk_score FROM callers WHERE total_calls >= ? ORDER BY ")
LEADERBOARD_SQL = {
    "risk": _LB + "risk_score DESC, rug_count DESC LIMIT ?",
    "crashes": _LB + "rug_count DESC, risk_score DESC LIMIT ?",
    "postcrash": _LB + "post_crash_claims DESC, risk_score DESC LIMIT ?",
    "active": _LB + "total_calls DESC LIMIT ?",
}


def leaderboard(conn, kind="risk", limit=10, min_calls=2):
    sql = LEADERBOARD_SQL.get(kind, LEADERBOARD_SQL["risk"])
    return [dict(r) for r in conn.execute(sql, (int(min_calls), int(limit)))]


def stats(conn):
    one = lambda q: conn.execute(q).fetchone()[0]  # noqa: E731
    return {"callers": one("SELECT COUNT(*) FROM callers"), "calls": one("SELECT COUNT(*) FROM calls"),
            "tokens": one("SELECT COUNT(DISTINCT mint) FROM calls"), "clusters": one("SELECT COUNT(*) FROM clusters"),
            "snapshots": one("SELECT COUNT(*) FROM outcome_snapshots"),
            "snapshots_by_horizon": {r[0]: r[1] for r in conn.execute("SELECT horizon, COUNT(*) FROM outcome_snapshots GROUP BY horizon")},
            "post_crash_claims": one("SELECT COUNT(*) FROM calls WHERE claim_kind = 'post_crash_claim'"),
            "redflag_tokens": one("SELECT COUNT(*) FROM tokens WHERE redflag_posted_at IS NOT NULL"),
            "last_ingest": D.get_meta(conn, "last_ingest"), "last_recompute": D.get_meta(conn, "last_recompute")}


def export_json(conn):
    """Full export for Phase 2 (costcocat.com pages / Ask Costco Cat) and Phase 3 (Agent Shield). Public-safe fields only."""
    out = {"generated_at": D.iso(D.utcnow().timestamp()), "schema_version": D.SCHEMA_VERSION, "stats": stats(conn),
           "callers": [dict(r) for r in conn.execute("SELECT * FROM callers ORDER BY risk_score DESC")],
           "tokens": [dict(r) for r in conn.execute("SELECT mint, ticker, launched_at, peak_mc, crash_at, crash_drop_pct, redflag_posted_at FROM tokens")],
           "calls": [dict(r) for r in conn.execute("SELECT id, caller_handle, platform, mint, ticker, post_url, posted_at, claim_kind, "
                                                   "claimed_multiple, mc_at_call, peak_mc_after, source_batch FROM calls")],
           "outcomes": [dict(r) for r in conn.execute("SELECT call_id, horizon, checked_at, mc, return_pct, is_rug FROM outcome_snapshots")],
           "clusters": [dict(r) for r in conn.execute("SELECT * FROM clusters")]}
    return out


def get_caller_summary(conn, handle, receipts=5):
    """Read-only caller scorecard for Ask Costco Cat and SEO pages. Same data as caller()."""
    return caller(conn, handle, receipts=receipts)


def get_token_receipts(conn, query, max_calls=8):
    """Read-only token receipts for Ask Costco Cat and SEO pages. Same data as receipts()."""
    return receipts(conn, query, max_calls=max_calls)


def get_top_risk_callers(conn, limit=10, min_calls=2):
    """Read-only highest-risk callers (risk score, then crash count)."""
    return leaderboard(conn, "risk", limit, min_calls)


def receipts_of_day(conn, now_ts=None, limit=5):
    """Daily summary inputs: repeat callers, worst 24h/7d crash rates, biggest coordinated pushes.

    Prefers calls posted in the last 24 hours when that window has data; otherwise uses the full ledger
    and marks window='all'.
    """
    now_ts = float(now_ts if now_ts is not None else D.utcnow().timestamp())
    since = now_ts - 86400
    recent_n = conn.execute("SELECT COUNT(*) FROM calls WHERE posted_ts IS NOT NULL AND posted_ts >= ? AND posted_ts <= ?",
                            (since, now_ts)).fetchone()[0]
    window = "24h" if recent_n else "all"

    repeat = []
    if window == "24h":
        repeat = [dict(r) for r in conn.execute(
            """SELECT c.caller_handle AS handle, COUNT(DISTINCT c.mint) AS tokens, COUNT(*) AS posts,
                      COALESCE(k.rug_count, 0) AS rug_count, COALESCE(k.total_calls, 0) AS total_calls,
                      k.risk_score, k.avg_24h_return, k.avg_7d_return
               FROM calls c LEFT JOIN callers k ON k.handle = c.caller_handle
               WHERE c.posted_ts >= ? AND c.posted_ts <= ?
               GROUP BY c.caller_handle COLLATE NOCASE
               HAVING COUNT(DISTINCT c.mint) >= 2
               ORDER BY tokens DESC, COALESCE(k.risk_score, 0) DESC LIMIT ?""", (since, now_ts, int(limit)))]
    if not repeat:
        repeat = [dict(r) for r in conn.execute(
            """SELECT handle, total_calls AS tokens, total_posts AS posts, rug_count, total_calls,
                      risk_score, avg_24h_return, avg_7d_return
               FROM callers WHERE total_calls >= 2
               ORDER BY total_calls DESC, risk_score DESC LIMIT ?""", (int(limit),))]
        repeat_scope = "all"
    else:
        repeat_scope = window

    worst = [dict(r) for r in conn.execute(
        """SELECT handle, total_calls, rug_count, scored_calls, avg_24h_return, avg_7d_return, risk_score,
                  CASE WHEN total_calls > 0 THEN 100.0 * rug_count / total_calls ELSE 0 END AS crash_rate
           FROM callers
           WHERE total_calls >= 2 AND (rug_count > 0 OR avg_24h_return IS NOT NULL OR avg_7d_return IS NOT NULL)
           ORDER BY crash_rate DESC,
                    COALESCE(avg_24h_return, 0) ASC,
                    COALESCE(avg_7d_return, 0) ASC,
                    rug_count DESC
           LIMIT ?""", (int(limit),))]

    if window == "24h":
        clusters = [dict(r) for r in conn.execute(
            """SELECT cluster_id, mint, ticker, window_start, window_end, caller_count, notes
               FROM clusters
               WHERE window_start IS NOT NULL AND window_start >= ?
               ORDER BY caller_count DESC, window_start DESC LIMIT ?""",
            (D.iso(since), int(limit)))]
        if not clusters:
            clusters = [dict(r) for r in conn.execute(
                """SELECT cluster_id, mint, ticker, window_start, window_end, caller_count, notes
                   FROM clusters ORDER BY caller_count DESC, window_start DESC LIMIT ?""", (int(limit),))]
    else:
        clusters = [dict(r) for r in conn.execute(
            """SELECT cluster_id, mint, ticker, window_start, window_end, caller_count, notes
               FROM clusters ORDER BY caller_count DESC, window_start DESC LIMIT ?""", (int(limit),))]

    return {
        "generated_at": D.iso(now_ts),
        "window": window,
        "repeat_scope": repeat_scope,
        "recent_calls": recent_n,
        "repeat_callers": repeat,
        "worst_crash_rates": worst,
        "clusters": clusters,
        "stats": stats(conn),
    }


def seo_callers(conn, limit=25, min_calls=2):
    return [dict(r) for r in conn.execute(
        """SELECT handle, platform, first_seen, total_calls, total_posts, rug_count, scored_calls,
                  post_crash_claims, avg_1h_return, avg_24h_return, avg_7d_return,
                  coordinated_cluster_count, risk_score, last_updated
           FROM callers WHERE total_calls >= ?
           ORDER BY risk_score DESC, rug_count DESC, total_calls DESC LIMIT ?""",
        (int(min_calls), int(limit)))]


def seo_redflag_tokens(conn, limit=40):
    rows = conn.execute(
        """SELECT t.mint, t.ticker, t.launched_at, t.peak_mc, t.crash_at, t.crash_drop_pct,
                  t.redflag_posted_at, t.redflag_batch,
                  (SELECT COUNT(*) FROM calls c WHERE c.mint = t.mint) AS total_posts,
                  (SELECT COUNT(DISTINCT c.caller_handle) FROM calls c WHERE c.mint = t.mint) AS callers
           FROM tokens t
           WHERE t.redflag_posted_at IS NOT NULL
           ORDER BY t.redflag_posted_at DESC LIMIT ?""", (int(limit),)).fetchall()
    return [dict(r) for r in rows]
