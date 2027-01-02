"""Backfill + ingestion from saved Red Flags research files (read-only on the sources).

Sources (all verified/saved by earlier Red Flags scans):
  /workspace/redflags/candidates_*/<token>/   onchain_verify.json, dexscreener.json, rugcheck.json, 1m OHLCV files,
                                              x_posts.json, x_caller_posts.json, x_scan/posts.json
  /workspace/telegram/research_work/repeat_callers.json          verified "x up on my call" claims vs pool
  /workspace/telegram/research_work/after_crash_claim_counts.json verified claims posted after a crash
  /workspace/telegram/research_work/redflags_posted.json         Red Flags posted to the group (token flag only)
"""
import glob
import json
import os
import re

from . import db as D

REDFLAGS_ROOT = os.environ.get("RL_REDFLAGS_ROOT") or "/workspace/redflags"
RESEARCH_WORK = os.environ.get("RL_RESEARCH_WORK") or "/workspace/telegram/research_work"

HANDLE_RE = re.compile(r"^[A-Za-z0-9_]{1,15}$")
SOL_MINT_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
MINT_IN_TEXT = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])([1-9A-HJ-NP-Za-km-z]{32,44})(?![1-9A-HJ-NP-Za-km-z])")
STATUS_RE = re.compile(r"(?i)(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/status/(\d+)")
CLAIM_RE = re.compile(r"(?i)(\d+(?:\.\d+)?)\s?x\b[^\n]{0,40}?\b(call|up|pump|gain|profit|from|on)\b"
                      r"|\b(?:my|our)\s+call\b")
MULT_RE = re.compile(r"(?i)(\d+(?:\.\d+)?)\s?x\b")
TWEPOCH_MS = 1288834974657


def snowflake_ts(post_id):
    """X post id -> epoch seconds (X ids embed their creation time)."""
    try:
        return ((int(post_id) >> 22) + TWEPOCH_MS) / 1000.0
    except (TypeError, ValueError):
        return None


def valid_handle(h):
    return bool(h) and bool(HANDLE_RE.match(str(h).lstrip("@")))


def valid_mint(m):
    return bool(m) and bool(SOL_MINT_RE.match(str(m)))


def jload(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def claim_info(text):
    """-> (claim_kind, claimed_multiple). claim = 'Nx up on my call' style; promo = anything else."""
    t = text or ""
    if CLAIM_RE.search(t):
        mults = [float(x) for x in MULT_RE.findall(t)]
        mults = [m for m in mults if 1.0 < m < 100000]
        return "claim", (max(mults) if mults else None)
    return "promo", None


# ---------------------------------------------------------------- candles

def parse_candles(obj):
    """Any saved 1m OHLCV shape -> sorted [(ts, o, h, l, c, v)]."""
    rows = []
    if isinstance(obj, dict):
        lst = (((obj.get("data") or {}).get("attributes") or {}).get("ohlcv_list")) if isinstance(obj.get("data"), dict) else None
        if lst is None:
            lst = obj.get("items") or obj.get("ohlcv_list") or ((obj.get("data") or {}).get("items") if isinstance(obj.get("data"), dict) else None)
        obj = lst or []
    for r in obj or []:
        try:
            if isinstance(r, (list, tuple)) and len(r) >= 5:
                rows.append((int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5]) if len(r) > 5 and r[5] is not None else None))
            elif isinstance(r, dict) and "unixTime" in r:
                rows.append((int(r["unixTime"]), float(r["o"]), float(r["h"]), float(r["l"]), float(r["c"]), float(r.get("vUsd") or r.get("v") or 0)))
        except (TypeError, ValueError, KeyError):
            continue
    rows = sorted({r[0]: r for r in rows if r[4] > 0}.values())
    return rows


def store_candles(conn, mint, tf, rows, src):
    conn.executemany("INSERT OR REPLACE INTO candles(mint, tf, ts, o, h, l, c, v, src) VALUES (?,?,?,?,?,?,?,?,?)",
                     [(mint, tf, r[0], r[1], r[2], r[3], r[4], r[5], src) for r in rows])


def detect_crash(rows, min_drop=80.0):
    """First minute whose low is >= min_drop% under the running peak close -> (crash_ts, drop_pct, peak_close, peak_ts)."""
    peak, peak_ts = 0.0, None
    for ts, _o, _h, low, c, _v in rows:
        if c > peak:
            peak, peak_ts = c, ts
        if peak > 0 and low > 0:
            drop = (1 - low / peak) * 100
            if drop >= min_drop:
                return ts, round(drop, 2), peak, peak_ts
    return None, None, (peak or None), peak_ts


# ---------------------------------------------------------------- upserts

def upsert_token(conn, mint, **kw):
    if not valid_mint(mint):
        return
    conn.execute("INSERT OR IGNORE INTO tokens(mint) VALUES (?)", (mint,))
    conn.execute(MINT_ROW_UPDATE_SQL, [kw.get(k) for k in MINT_ROW_COLS] + [mint])


MINT_ROW_COLS = ("ticker", "pool", "launched_at", "peak_mc", "peak_at", "crash_at", "crash_drop_pct", "redflag_posted_at",
              "redflag_batch", "last_mc", "last_liq", "last_checked", "supply", "source")
MINT_ROW_UPDATE_SQL = """UPDATE tokens SET ticker = COALESCE(?, ticker), pool = COALESCE(?, pool), launched_at = COALESCE(?, launched_at),
  peak_mc = COALESCE(?, peak_mc), peak_at = COALESCE(?, peak_at), crash_at = COALESCE(?, crash_at),
  crash_drop_pct = COALESCE(?, crash_drop_pct), redflag_posted_at = COALESCE(?, redflag_posted_at),
  redflag_batch = COALESCE(?, redflag_batch), last_mc = COALESCE(?, last_mc), last_liq = COALESCE(?, last_liq),
  last_checked = COALESCE(?, last_checked), supply = COALESCE(?, supply), source = COALESCE(?, source) WHERE mint = ?"""


def note_down(conn, mint, pct):
    """Remember the deepest drop (%) any saved check has seen for a token (DexScreener 6h/24h change at check time)."""
    if not valid_mint(mint) or pct is None:
        return
    conn.execute("INSERT OR IGNORE INTO tokens(mint) VALUES (?)", (mint,))
    conn.execute("UPDATE tokens SET seen_down_pct = MIN(COALESCE(seen_down_pct, 0), ?) WHERE mint = ?", (float(pct), mint))


def upsert_call(conn, *, handle, mint, ticker=None, post_id=None, post_url=None, text=None, posted_ts=None,
                claim_kind=None, claimed_multiple=None, mc_at_call=None, price_at_call=None, liq_at_call=None,
                source_batch=None, source_file=None, raw=None, platform="x"):
    """Insert a call (dedupe on platform+post_id+mint); fill blanks on repeat. Returns call id or None."""
    handle = str(handle or "").lstrip("@")
    if not valid_caller(handle, platform) or not valid_mint(mint):
        return None
    if not post_id and post_url:
        m = STATUS_RE.search(post_url)
        post_id = m.group(2) if m else None
    if not post_id:
        return None
    post_id = str(post_id)
    if not post_url and platform == "x":
        post_url = "https://x.com/%s/status/%s" % (handle, post_id)
    if posted_ts is None:
        posted_ts = snowflake_ts(post_id)
    if claim_kind is None:
        claim_kind, cm = claim_info(text)
        claimed_multiple = claimed_multiple if claimed_multiple is not None else cm
    raw_json = json.dumps(raw, ensure_ascii=False, default=str)[:20000] if raw is not None else None
    now = D.iso(D.utcnow().timestamp())
    conn.execute(
        """INSERT INTO calls(caller_handle, platform, mint, ticker, post_id, post_url, post_text, posted_at, posted_ts,
                             claim_kind, claimed_multiple, mc_at_call, price_at_call, liq_at_call, source_batch, source_file,
                             raw_json, ingested_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(platform, post_id, mint) DO UPDATE SET
             ticker = COALESCE(calls.ticker, excluded.ticker),
             post_text = COALESCE(calls.post_text, excluded.post_text),
             claim_kind = CASE WHEN excluded.claim_kind = 'post_crash_claim' OR calls.claim_kind IS NULL
                               OR (calls.claim_kind = 'promo' AND excluded.claim_kind = 'claim')
                               THEN excluded.claim_kind ELSE calls.claim_kind END,
             claimed_multiple = COALESCE(calls.claimed_multiple, excluded.claimed_multiple),
             mc_at_call = COALESCE(calls.mc_at_call, excluded.mc_at_call),
             price_at_call = COALESCE(calls.price_at_call, excluded.price_at_call),
             liq_at_call = COALESCE(calls.liq_at_call, excluded.liq_at_call),
             raw_json = COALESCE(calls.raw_json, excluded.raw_json)""",
        (handle, platform, mint, (ticker or "").lstrip("$").strip() or None, post_id, post_url, text, D.iso(posted_ts), posted_ts,
         claim_kind, claimed_multiple, mc_at_call, price_at_call, liq_at_call, source_batch, source_file, raw_json, now))
    r = conn.execute("SELECT id FROM calls WHERE platform = ? AND post_id = ? AND mint = ?", (platform, post_id, mint)).fetchone()
    return r[0] if r else None


def put_snapshot(conn, call_id, horizon, checked_at, price=None, mc=None, liq=None, return_pct=None, is_rug=None, source=None,
                 replace=False):
    if is_rug is None:
        is_rug = 1 if (return_pct is not None and return_pct <= -90) else 0
    verb = "INSERT OR REPLACE" if replace else "INSERT OR IGNORE"
    conn.execute(verb + " INTO outcome_snapshots(call_id, horizon, checked_at, price, mc, liq, return_pct, is_rug, source)"
                 " VALUES (?,?,?,?,?,?,?,?,?)", (call_id, horizon, checked_at, price, mc, liq, return_pct, int(bool(is_rug)), source))


# ---------------------------------------------------------------- token folders

def _token_identity(d):
    ov = jload(os.path.join(d, "onchain_verify.json"), {}) or {}
    rc = jload(os.path.join(d, "rugcheck.json"), {}) or {}
    ds = jload(os.path.join(d, "dexscreener.json"), {}) or {}
    pairs = [p for p in (ds.get("pairs") or []) if isinstance(p, dict)] if isinstance(ds, dict) else []
    mint = ov.get("mint") or rc.get("mint") or (((pairs[0].get("baseToken") or {}).get("address")) if pairs else None)
    ticker = ov.get("symbol") or ((rc.get("tokenMeta") or {}).get("symbol")) or (((pairs[0].get("baseToken") or {}).get("symbol")) if pairs else None)
    supply = ov.get("supply")
    tok = rc.get("token") or {}
    if supply is None and tok.get("supply") and tok.get("decimals") is not None:
        try:
            supply = float(tok["supply"]) / (10 ** int(tok["decimals"]))
        except (TypeError, ValueError):
            supply = None
    best = max(pairs, key=lambda p: ((p.get("liquidity") or {}).get("usd") or 0)) if pairs else {}
    info = {"ticker": ticker, "supply": supply,
            "pool": ov.get("pumpswap_pool") or best.get("pairAddress"),
            "launched_at": ov.get("launched_utc") or (D.iso(D.parse_ts(best.get("pairCreatedAt"))) if best.get("pairCreatedAt") else None),
            "peak_mc": ov.get("peak_mc_est"), "peak_at": ov.get("peak_time_utc"),
            "crash_at": ov.get("crash_minute_utc"), "crash_drop_pct": ov.get("drop_1m_pct"),
            "last_mc": best.get("fdv"), "last_liq": (best.get("liquidity") or {}).get("usd"),
            "last_checked": ov.get("verified_at_utc"), "source": os.path.relpath(d, REDFLAGS_ROOT) if d.startswith(REDFLAGS_ROOT) else d}
    return mint, info


def _price_at(rows, ts):
    """Close of the last candle at or before ts (None if ts is before the first candle)."""
    best = None
    for r in rows:
        if r[0] <= ts:
            best = r
        else:
            break
    return best[4] if best else None


OHLCV_FILES = ("be_ohlcv_1m.json", "ohlcv_1m.json", "gt_ohlcv_1m.json", "gecko_1m.json", "gecko_ohlcv_1m.json",
               "geckoterminal_ohlcv_1m_usd.json")


def ingest_token_dir(conn, d, batch):
    mint, info = _token_identity(d)
    if not valid_mint(mint):
        return {"calls": 0, "skipped": "no mint"}
    rows = []
    fetched_at = 0.0
    for fn in OHLCV_FILES:
        p = os.path.join(d, fn)
        if os.path.exists(p):
            got = parse_candles(jload(p))
            if got:
                rows.extend(got)
                fetched_at = max(fetched_at, os.path.getmtime(p))
    rows = sorted({r[0]: r for r in rows}.values())
    if rows:
        store_candles(conn, mint, "1m", rows, "redflags_saved")
        last = rows[-1][0]
        # the series is complete up to when it was saved, unless it was clearly a fixed past window
        upto = fetched_at if (fetched_at - last) < 6 * 3600 else last + 60
        prev = D.get_meta(conn, "cov:1m:%s" % mint)
        D.set_meta(conn, "cov:1m:%s" % mint, max(float(prev or 0), upto))
        if not info.get("crash_at"):
            cts, drop, _pk, _pts = detect_crash(rows)
            if cts:
                info["crash_at"], info["crash_drop_pct"] = D.iso(cts), -drop
    upsert_token(conn, mint, **info)
    if info.get("crash_drop_pct") is not None:
        try:
            note_down(conn, mint, -abs(float(info["crash_drop_pct"])))
        except (TypeError, ValueError):
            pass
    ticker = info.get("ticker")
    tick_re = re.compile(r"(?i)\$" + re.escape(ticker.strip()) + r"\b") if ticker and ticker.strip() else None
    posts = []
    for fn in ("x_caller_posts.json", "x_posts.json"):
        data = jload(os.path.join(d, fn), [])
        if isinstance(data, dict):
            data = data.get("posts") or data.get("data") or []
        for p in data or []:
            if isinstance(p, dict):
                posts.append((fn, p))
    xs = jload(os.path.join(d, "x_scan", "posts.json"), [])
    for p in xs if isinstance(xs, list) else []:
        if isinstance(p, dict):
            posts.append(("x_scan/posts.json", p))
    n = 0
    for fn, p in posts:
        text = p.get("text") or ""
        mints = [m for m in (p.get("mints") or []) if valid_mint(m)] or [m for m in MINT_IN_TEXT.findall(text) if valid_mint(m)]
        if fn != "x_scan/posts.json":
            if mint in text or (tick_re and tick_re.search(text)):
                mints = [mint]
            else:
                continue
        for m in dict.fromkeys(mints):
            ts = D.parse_ts(p.get("created_at") or p.get("created_at_utc")) or snowflake_ts(p.get("id"))
            price = _price_at(rows, ts) if (rows and m == mint and ts) else None
            mc = price * info["supply"] if (price and info.get("supply")) else None
            cid = upsert_call(conn, handle=p.get("username"), mint=m, ticker=(ticker if m == mint else (p.get("tickers") or [None])[0]),
                              post_id=p.get("id"), post_url=p.get("url"), text=text, posted_ts=ts, price_at_call=price,
                              mc_at_call=mc, source_batch=batch, source_file=os.path.join(d, fn),
                              raw={k: p.get(k) for k in ("id", "username", "created_at", "created_at_utc", "author_followers", "public_metrics", "url")})
            if cid:
                n += 1
    return {"calls": n, "mint": mint}


def ingest_redflags(conn, root=None):
    root = root or REDFLAGS_ROOT
    out = {"folders": 0, "calls": 0}
    for batch_dir in sorted(glob.glob(os.path.join(root, "candidates_*"))):
        batch = os.path.basename(batch_dir)
        for d in sorted(glob.glob(os.path.join(batch_dir, "*"))):
            if not os.path.isdir(d):
                continue
            has_any = any(os.path.exists(os.path.join(d, f)) for f in ("onchain_verify.json", "rugcheck.json", "dexscreener.json", "x_posts.json", "x_caller_posts.json")) \
                or os.path.exists(os.path.join(d, "x_scan", "posts.json"))
            if not has_any:
                continue
            r = ingest_token_dir(conn, d, batch)
            out["folders"] += 1
            out["calls"] += r.get("calls", 0)
    return out


# ---------------------------------------------------------------- research_work files

def ingest_repeat_callers(conn, path=None):
    path = path or os.path.join(RESEARCH_WORK, "repeat_callers.json")
    data = jload(path, {}) or {}
    n = 0
    for acct, claims in data.items():
        if not isinstance(claims, list):
            continue
        for c in claims:
            if not isinstance(c, dict):
                continue
            below = c.get("pct_below_pool_high_at_post")
            kind = "post_crash_claim" if (below is not None and below <= -80) else "claim"
            mults = [m for m in (c.get("claim_multiples") or []) if isinstance(m, (int, float))]
            cid = upsert_call(conn, handle=c.get("acct") or acct, mint=c.get("mint"), ticker=c.get("sym"),
                              post_url=c.get("claim_url"), text=c.get("claim_quote"),
                              posted_ts=D.parse_ts(c.get("claim_created_at_utc")), claim_kind=kind,
                              claimed_multiple=max(mults) if mults else None, mc_at_call=c.get("fdv_at_post"),
                              source_batch="repeat_callers", source_file=path, raw=c)
            if not cid:
                continue
            n += 1
            downs = [float(c[k]) for k in ("pct_change_6h", "pct_change_24h", "dex_h6_pct_at_check", "pct_since_post")
                     if isinstance(c.get(k), (int, float))]
            if downs and min(downs) <= -90:
                note_down(conn, c.get("mint"), min(downs))
            if c.get("fdv_now") is not None and c.get("pct_since_post") is not None:
                chk = c.get("checked_at") or ""
                m = re.match(r"(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})", chk)
                checked = (m.group(1) + "T" + m.group(2) + ":00-07:00") if m else chk
                ts = D.parse_ts(checked)
                put_snapshot(conn, cid, "latest", D.iso(ts) if ts else chk, mc=c.get("fdv_now"),
                             return_pct=round(float(c["pct_since_post"]), 2), source="repeat_callers")
    return {"calls": n}


def ingest_after_crash_claims(conn, path=None):
    path = path or os.path.join(RESEARCH_WORK, "after_crash_claim_counts.json")
    data = (jload(path, {}) or {}).get("accounts") or {}
    n = 0
    for acct, rec in data.items():
        for c in (rec or {}).get("claims") or []:
            if not isinstance(c, dict):
                continue
            cid = upsert_call(conn, handle=acct, mint=c.get("mint"), post_url=c.get("url"), text=c.get("text"),
                              claim_kind="post_crash_claim", source_batch="after_crash_claims", source_file=path, raw=c)
            if cid:
                n += 1
                cm = claim_info(c.get("text"))[1]
                if cm:
                    conn.execute("UPDATE calls SET claimed_multiple = COALESCE(claimed_multiple, ?) WHERE id = ?", (cm, cid))
    return {"calls": n}


def ingest_redflags_posted(conn, path=None):
    path = path or os.path.join(RESEARCH_WORK, "redflags_posted.json")
    data = jload(path, {}) or {}
    n = 0
    for mint, rec in data.items():
        if not valid_mint(mint) or not isinstance(rec, dict):
            continue
        upsert_token(conn, mint, ticker=(rec.get("symbol") or "").strip() or None,
                     redflag_posted_at=D.iso(rec.get("ts")) if rec.get("ts") else None, redflag_batch=rec.get("batch"))
        n += 1
    return {"tokens": n}


def fill_tickers(conn):
    """Calls without a ticker take the token's ticker; tokens without one take the most common call ticker."""
    conn.execute("UPDATE calls SET ticker = (SELECT ticker FROM tokens t WHERE t.mint = calls.mint) "
                 "WHERE ticker IS NULL AND EXISTS (SELECT 1 FROM tokens t WHERE t.mint = calls.mint AND t.ticker IS NOT NULL)")
    conn.execute("INSERT OR IGNORE INTO tokens(mint, source) SELECT DISTINCT mint, 'calls' FROM calls")
    conn.execute("UPDATE tokens SET ticker = (SELECT ticker FROM calls c WHERE c.mint = tokens.mint AND c.ticker IS NOT NULL "
                 "GROUP BY ticker ORDER BY COUNT(*) DESC LIMIT 1) WHERE ticker IS NULL")


def ingest_all(conn, redflags_root=None, research_work=None):
    rw = research_work or RESEARCH_WORK
    out = {}
    out["redflags_posted"] = ingest_redflags_posted(conn, os.path.join(rw, "redflags_posted.json"))
    out["redflags_dirs"] = ingest_redflags(conn, redflags_root)
    out["repeat_callers"] = ingest_repeat_callers(conn, os.path.join(rw, "repeat_callers.json"))
    out["after_crash_claims"] = ingest_after_crash_claims(conn, os.path.join(rw, "after_crash_claim_counts.json"))
    fill_tickers(conn)
    D.set_meta(conn, "last_ingest", D.iso(D.utcnow().timestamp()))
    conn.commit()
    return out


def ingest_posts_file(conn, path, mint=None, ticker=None, batch=None):
    """Feed one saved X search JSON (list of posts, or {"posts": [...]}) - used by future scans and copycat watches."""
    data = jload(path, [])
    if isinstance(data, dict):
        data = data.get("posts") or data.get("data") or []
    n = 0
    for p in data or []:
        if not isinstance(p, dict):
            continue
        text = p.get("text") or ""
        mints = [mint] if (mint and (mint in text or (ticker and re.search(r"(?i)\$" + re.escape(ticker) + r"\b", text)))) else \
            [m for m in (p.get("mints") or MINT_IN_TEXT.findall(text)) if valid_mint(m)]
        for m in dict.fromkeys(mints):
            if upsert_call(conn, handle=p.get("username"), mint=m, ticker=ticker if m == mint else None, post_id=p.get("id"),
                           post_url=p.get("url"), text=text, posted_ts=D.parse_ts(p.get("created_at") or p.get("created_at_utc")),
                           source_batch=batch or os.path.basename(os.path.dirname(path)), source_file=path,
                           raw={k: p.get(k) for k in ("id", "username", "created_at", "url")}):
                n += 1
    fill_tickers(conn)
    conn.commit()
    return {"calls": n}


# ---------------------------------------------------------------- Phase 1.5: Telegram lead logs

TG_HANDLE_RE = re.compile(r"^[A-Za-z0-9_]{4,32}$")
SKIP_CALLER_LABELS = {
    "forward", "watch", "late_party", "rugwarn", "dumprisk", "alerts", "early_buys",
    "db", "x", "dump", "carryover", "unknown", "none", "null",
}
QUOTE_MINTS = {
    "So11111111111111111111111111111111111111112",  # wrapped SOL
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
}
X_CALLER_KEYS = ("x_users", "x_authors", "x_callers")
TG_CALLER_KEYS = ("channel", "telegram_channel", "tg_channel", "caller_channel", "tg_caller", "channel_username")


def valid_caller(h, platform="x"):
    h = str(h or "").lstrip("@")
    if platform == "telegram":
        return bool(TG_HANDLE_RE.match(h))
    return valid_handle(h)


def _lead_records(data):
    """Normalize the several tg_leads_screened shapes into a list of dicts."""
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if not isinstance(data, dict):
        return []
    out = []
    for key in ("leads", "pairs", "hot", "calls", "items", "records"):
        val = data.get(key)
        if isinstance(val, list):
            out.extend(x for x in val if isinstance(x, dict))
    if out:
        return out
    # mint -> record, or mint -> list of source names (window files have no caller)
    for k, v in data.items():
        if valid_mint(k) and isinstance(v, dict):
            rec = dict(v)
            rec.setdefault("mint", k)
            out.append(rec)
    return out


def _load_lead_file(path):
    if path.endswith(".jsonl"):
        rows = []
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(obj, dict):
                        rows.append(obj)
                    elif isinstance(obj, list):
                        rows.extend(x for x in obj if isinstance(x, dict))
        except OSError:
            return [], {}
        return rows, {}
    data = jload(path, None)
    meta = data if isinstance(data, dict) else {}
    return _lead_records(data), meta


def discover_tg_lead_files(research_work=None, redflags_root=None):
    """Lead logs named by Phase 1.5, plus the screened copies saved under Red Flags candidate folders.

    /workspace/telegram/research_work/tg_leads_screened.json is the requested path. As of Dec 24 2026 the
    screened logs live in /workspace/redflags/candidates_*/tg_leads_screened.json instead.
    """
    rw = research_work or RESEARCH_WORK
    rf = redflags_root or REDFLAGS_ROOT
    found = []
    patterns = [
        os.path.join(rw, "tg_leads_screened.json"),
        os.path.join(rw, "tg_leads*.json"),
        os.path.join(rw, "tg_leads*.jsonl"),
        os.path.join(rw, "*call_channel*.json"),
        os.path.join(rw, "*call_channel*.jsonl"),
        os.path.join(rw, "*tg*lead*.json"),
        os.path.join(rw, "*tg*lead*.jsonl"),
        os.path.join(rf, "candidates_*", "tg_leads_screened.json"),
        os.path.join(rf, "candidates_*", "tg_leads*.json"),
        os.path.join(rf, "candidates_*", "tg_leads*.jsonl"),
    ]
    for pat in patterns:
        for p in glob.glob(pat):
            base = os.path.basename(p)
            if ".bak" in base or base.endswith("~"):
                continue
            if os.path.isfile(p):
                found.append(os.path.abspath(p))
    # stable unique order
    return sorted(dict.fromkeys(found))


def _mint_of(rec):
    for key in ("mint", "ca", "contract", "token_mint", "address"):
        m = rec.get(key)
        if valid_mint(m) and m not in QUOTE_MINTS:
            return m
    bt = rec.get("baseToken")
    if isinstance(bt, dict) and valid_mint(bt.get("address")) and bt.get("address") not in QUOTE_MINTS:
        return bt.get("address")
    return None


def _ticker_of(rec):
    for key in ("symbol", "sym", "ticker"):
        t = rec.get(key)
        if isinstance(t, str) and t.strip():
            return t.strip().lstrip("$")[:32]
    bt = rec.get("baseToken")
    if isinstance(bt, dict) and isinstance(bt.get("symbol"), str):
        return bt.get("symbol").strip().lstrip("$")[:32] or None
    return None


def _as_handles(val):
    if val is None:
        return []
    if isinstance(val, str):
        return [val]
    if isinstance(val, dict):
        for k in ("username", "handle", "channel", "name"):
            if isinstance(val.get(k), str):
                return [val.get(k)]
        return []
    if isinstance(val, list):
        out = []
        for x in val:
            out.extend(_as_handles(x))
        return out
    return []


def _clean_handle(h):
    h = str(h or "").strip().lstrip("@")
    if not h or ":" in h or "/" in h or " " in h:
        return None
    if h.lower() in SKIP_CALLER_LABELS:
        return None
    return h


def callers_of(rec):
    """-> list of (handle, platform). X account lists stay platform x; named Telegram channels are telegram."""
    found = []
    for key in X_CALLER_KEYS:
        for h in _as_handles(rec.get(key)):
            h = _clean_handle(h)
            if h and valid_caller(h, "x"):
                found.append((h, "x"))
    for key in TG_CALLER_KEYS:
        for h in _as_handles(rec.get(key)):
            h = _clean_handle(h)
            if h and valid_caller(h, "telegram"):
                found.append((h, "telegram"))
    # "callers" is sometimes a source label (forward, late_party:...) and sometimes a handle.
    for h in _as_handles(rec.get("callers")):
        h = _clean_handle(h)
        if not h:
            continue
        plat = "telegram" if str(rec.get("platform") or "").lower() in ("telegram", "tg") else "x"
        if valid_caller(h, plat):
            found.append((h, plat))
    # explicit single caller fields
    for key, plat in (("caller", "x"), ("username", "x"), ("handle", "x")):
        h = _clean_handle(rec.get(key) if isinstance(rec.get(key), str) else None)
        if h and valid_caller(h, plat):
            found.append((h, plat))
    # de-dupe, keep order
    seen, out = set(), []
    for h, plat in found:
        k = (h.lower(), plat)
        if k not in seen:
            seen.add(k)
            out.append((h, plat))
    return out


def _file_ts(path, meta):
    for key in ("saved_at", "ts", "generated_at", "updated_at"):
        ts = D.parse_ts(meta.get(key)) if isinstance(meta, dict) else None
        if ts:
            return ts
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


def _record_ts(rec, fallback):
    for key in ("posted_at", "called_at", "call_ts", "created_at", "created_utc", "ts", "date"):
        ts = D.parse_ts(rec.get(key))
        if ts:
            return ts
    return fallback


def _already_called(conn, handle, mint):
    return conn.execute(
        "SELECT id FROM calls WHERE caller_handle = ? AND mint = ? LIMIT 1", (handle, mint)
    ).fetchone() is not None


def ingest_tg_leads(conn, research_work=None, redflags_root=None, paths=None):
    """Load Telegram lead-log calls into the ledger without duplicating an existing caller+mint call.

    Token-only leads (no caller) update token facts and are not turned into fake callers.
    Source files are read-only.
    """
    files = list(paths) if paths is not None else discover_tg_lead_files(research_work, redflags_root)
    stats = {"files": 0, "records": 0, "inserted": 0, "duplicates": 0, "leads_without_caller": 0, "skipped": 0}
    for path in files:
        records, meta = _load_lead_file(path)
        if not records and not os.path.exists(path):
            continue
        stats["files"] += 1
        fallback_ts = _file_ts(path, meta)
        batch = os.path.basename(os.path.dirname(path)) or "tg_leads"
        for rec in records:
            stats["records"] += 1
            mint = _mint_of(rec)
            if not mint:
                stats["skipped"] += 1
                continue
            ticker = _ticker_of(rec)
            mc = rec.get("fdv") if isinstance(rec.get("fdv"), (int, float)) else rec.get("mc")
            if not isinstance(mc, (int, float)):
                mc = rec.get("marketCap") if isinstance(rec.get("marketCap"), (int, float)) else None
            liq = rec.get("liq") if isinstance(rec.get("liq"), (int, float)) else rec.get("liquidity_usd")
            upsert_token(conn, mint, ticker=ticker, last_mc=mc if isinstance(mc, (int, float)) else None,
                         last_liq=liq if isinstance(liq, (int, float)) else None, source="tg_leads")
            downs = []
            for key in ("h24", "h6", "ch24h", "pc24h", "pc_h24", "chg24", "chg24h", "priceChange_h24"):
                v = rec.get(key)
                if isinstance(v, (int, float)):
                    downs.append(float(v))
            if downs and min(downs) <= -90:
                note_down(conn, mint, min(downs))
            callers = callers_of(rec)
            if not callers:
                stats["leads_without_caller"] += 1
                continue
            posted_ts = _record_ts(rec, fallback_ts)
            msg_id = rec.get("message_id") or rec.get("post_id") or rec.get("msg_id")
            for handle, platform in callers:
                if _already_called(conn, handle, mint):
                    stats["duplicates"] += 1
                    continue
                post_id = ("tg:%s:%s" % (msg_id, mint)) if msg_id else ("tglead:%s:%s" % (handle.lower(), mint))
                before = conn.execute("SELECT COUNT(*) FROM calls").fetchone()[0]
                cid = upsert_call(
                    conn, handle=handle, mint=mint, ticker=ticker, post_id=post_id,
                    post_url=None, text=None, posted_ts=posted_ts,
                    mc_at_call=mc if isinstance(mc, (int, float)) else None,
                    liq_at_call=liq if isinstance(liq, (int, float)) else None,
                    source_batch="tg_leads:" + batch, source_file=path,
                    raw={k: rec.get(k) for k in ("mint", "symbol", "sym", "sources", "x_users", "x_authors", "x_callers", "callers") if k in rec},
                    platform=platform,
                )
                after = conn.execute("SELECT COUNT(*) FROM calls").fetchone()[0]
                if cid and after > before:
                    stats["inserted"] += 1
                elif cid:
                    stats["duplicates"] += 1
                else:
                    stats["skipped"] += 1
    fill_tickers(conn)
    conn.commit()
    return stats
