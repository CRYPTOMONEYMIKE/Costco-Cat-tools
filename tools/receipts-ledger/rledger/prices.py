"""Free public price sources for score-due: DexScreener (pool + current) and GeckoTerminal (historical OHLCV).
Read-only GETs, no keys. GeckoTerminal free tier is ~30 calls/min, so callers should pace with PACE_S."""
import time
from urllib.parse import urlsplit

import requests

from . import db as D
from . import ingest as I
from . import scoring as S

UA = {"User-Agent": "CostcoCatReceiptsLedger/1.0 (+https://www.costcocat.com)", "Accept": "application/json"}
DS_TOKENS = "https://api.dexscreener.com/latest/dex/tokens/%s"
GT_OHLCV = "https://api.geckoterminal.com/api/v2/networks/solana/pools/%s/ohlcv/%s"
PACE_S = 2.2
TIMEOUT = 20


RETRY_STATUS = {429, 500, 502, 503, 504}
ATTEMPTS = 4
HOST_MAX_FAILS = 5          # after this many failed lookups in one run, stop calling that host until the next run
_host_fails = {}


def _host(url):
    return urlsplit(url).hostname or ""


def host_down(url):
    return _host_fails.get(_host(url), 0) >= HOST_MAX_FAILS


def _fail(url):
    h = _host(url)
    _host_fails[h] = _host_fails.get(h, 0) + 1
    return None


def _get(url, params=None):
    """GET JSON with retries. Network errors (SSL EOF, timeouts, connection resets) and HTTP 429/5xx are retried
    with backoff; after the last attempt it returns None so one bad lookup skips that mint instead of crashing
    the whole hourly run. Other non-200 responses return None immediately."""
    if host_down(url):
        return None   # host failed HOST_MAX_FAILS times this run: skip it (the other source is tried instead)
    for attempt in range(ATTEMPTS):
        last = attempt == ATTEMPTS - 1
        try:
            r = requests.get(url, params=params, headers=UA, timeout=TIMEOUT)
        except requests.RequestException:
            if last:
                return _fail(url)
            time.sleep(min(20, 2 ** attempt * 2))
            continue
        if r.status_code in RETRY_STATUS:
            if last:
                return _fail(url)
            wait = 15 * (attempt + 1) if r.status_code == 429 else min(20, 2 ** attempt * 2)
            try:
                wait = min(60.0, max(wait, float(r.headers.get("Retry-After") or 0)))
            except (TypeError, ValueError):
                pass
            time.sleep(wait)
            continue
        if r.status_code != 200:
            return None
        _host_fails[_host(url)] = 0   # a good answer resets the count
        try:
            return r.json()
        except ValueError:
            return None
    return None


GT_MINT_POOLS_URL = "https://api.geckoterminal.com/api/v2/networks/solana/tokens/%s/pools"


def _num(x):
    try:
        return float(x) if x not in (None, "") else None
    except (TypeError, ValueError):
        return None


def geckoterminal_token(mint):
    """Fallback for dexscreener(): same dict shape, from GeckoTerminal's token pools (most liquidity first)."""
    j = _get(GT_MINT_POOLS_URL % mint, {"page": 1})
    if not isinstance(j, dict):
        return None
    pools = [p for p in (j.get("data") or []) if isinstance(p, dict) and isinstance(p.get("attributes"), dict)]
    if not pools:
        return None
    p = max(pools, key=lambda x: _num(x["attributes"].get("reserve_in_usd")) or 0)
    a = p["attributes"]
    pool = a.get("address")
    if not pool:
        return None
    base = (((p.get("relationships") or {}).get("base_token") or {}).get("data") or {}).get("id") or ""
    price = a.get("base_token_price_usd") if (not base or base.endswith(mint)) else a.get("quote_token_price_usd")
    return {"pool": pool, "price": _num(price), "fdv": _num(a.get("fdv_usd")), "liq": _num(a.get("reserve_in_usd")),
            "created": D.parse_ts(a.get("pool_created_at"))}


def dexscreener(mint):
    """-> {pool, price, fdv, liq, created} for the most liquid Solana pair, or None.
    Falls back to GeckoTerminal when DexScreener is unreachable or lists no Solana pair for the mint."""
    if not I.valid_mint(mint):
        return None
    j = _get(DS_TOKENS % mint)
    if not isinstance(j, dict):
        return geckoterminal_token(mint)
    pairs = [p for p in (j.get("pairs") or []) if isinstance(p, dict) and p.get("chainId") == "solana"
             and ((p.get("baseToken") or {}).get("address") == mint)]
    if not pairs:
        return geckoterminal_token(mint)
    p = max(pairs, key=lambda x: ((x.get("liquidity") or {}).get("usd") or 0))
    try:
        price = float(p.get("priceUsd")) if p.get("priceUsd") else None
    except ValueError:
        price = None
    return {"pool": p.get("pairAddress"), "price": price, "fdv": p.get("fdv"), "liq": (p.get("liquidity") or {}).get("usd"),
            "created": D.parse_ts(p.get("pairCreatedAt"))}


def gt_ohlcv(pool, tf, before_ts, limit=1000):
    """tf 'minute' | 'hour' -> sorted [(ts,o,h,l,c,v)] ending at before_ts."""
    if not pool or not I.SOL_MINT_RE.match(pool):
        return None
    j = _get(GT_OHLCV % (pool, tf), {"aggregate": 1, "before_timestamp": int(before_ts), "limit": int(limit), "currency": "usd"})
    if j is None:
        return None
    return I.parse_candles(j)


def score_due(conn, now_ts=None, max_mints=40, pace=PACE_S, fetch=True, log=print):
    """Fill missing 1h/24h/7d snapshots. Uses saved candles first, then fetches GeckoTerminal candles per mint
    (1 minute series + 1 hourly series covers every due horizon for that mint). Near-live horizons fall back to
    DexScreener's current price."""
    now_ts = now_ts or D.utcnow().timestamp()
    wrote = S.score_from_candles(conn, now_ts)
    if not fetch:
        conn.commit()
        return {"snapshots": wrote, "mints_fetched": 0}
    have = {(r[0], r[1]) for r in conn.execute("SELECT call_id, horizon FROM outcome_snapshots")}
    due = {}
    for cid, mint, pts in conn.execute("SELECT id, mint, posted_ts FROM calls WHERE posted_ts IS NOT NULL"):
        for hz, secs in D.HORIZONS.items():
            if pts + secs <= now_ts and (cid, hz) not in have:
                due.setdefault(mint, []).append((cid, hz, pts, pts + secs))
    misses = {r[0]: (r[1], D.parse_ts(r[2])) for r in conn.execute("SELECT mint, tries, last_try FROM score_misses")}
    order = sorted(due, key=lambda m: -len(due[m]))
    fetched = 0
    for mint in order:
        if fetched >= max_mints:
            break
        tries, last = misses.get(mint, (0, None))
        if tries >= 3 and last and now_ts - last < 86400:
            continue
        fetched += 1
        tok = conn.execute("SELECT pool FROM tokens WHERE mint = ?", (mint,)).fetchone()
        pool = tok[0] if tok and tok[0] else None
        ds = None
        if not pool:
            ds = dexscreener(mint)
            time.sleep(0.3)
            pool = (ds or {}).get("pool")
            if pool:
                I.upsert_token(conn, mint, pool=pool, last_mc=ds.get("fdv"), last_liq=ds.get("liq"), last_checked=D.iso(now_ts))
        if not pool:
            _miss(conn, mint, now_ts, "no pool")
            continue
        items = due[mint]
        ok = False
        need_1m = [x for x in items if x[1] == "1h"]
        if need_1m:
            tmax = max(x[3] for x in need_1m) + 120
            rows = gt_ohlcv(pool, "minute", min(tmax, now_ts))
            time.sleep(pace)
            if rows:
                I.store_candles(conn, mint, "1m", rows, "geckoterminal")
                prev = D.get_meta(conn, "cov:1m:%s" % mint)
                D.set_meta(conn, "cov:1m:%s" % mint, max(float(prev or 0), min(tmax, now_ts)))
                ok = True
        need_1h = [x for x in items if x[1] in ("24h", "7d")] or ([] if ok else items)
        if need_1h:
            tmax = max(x[3] for x in need_1h) + 3600
            rows = gt_ohlcv(pool, "hour", min(tmax, now_ts))
            time.sleep(pace)
            if rows:
                I.store_candles(conn, mint, "1h", rows, "geckoterminal")
                prev = D.get_meta(conn, "cov:1h:%s" % mint)
                D.set_meta(conn, "cov:1h:%s" % mint, max(float(prev or 0), min(tmax, now_ts)))
                ok = True
        n = S.score_from_candles(conn, now_ts, mints=[mint])
        wrote += n
        if n == 0:
            # near-live fallback: horizon passed in the last 3h -> DexScreener current price vs call price / MC
            ds = ds or dexscreener(mint)
            for cid, hz, _pts, tgt in items:
                if now_ts - tgt > 3 * 3600 or not ds:
                    continue
                c = conn.execute("SELECT price_at_call, mc_at_call FROM calls WHERE id = ?", (cid,)).fetchone()
                ret = S.return_pct(c[0], ds.get("price")) if c[0] else S.return_pct(c[1], ds.get("fdv"))
                if ret is None:
                    continue
                I.put_snapshot(conn, cid, hz, D.iso(now_ts), price=ds.get("price"), mc=ds.get("fdv"), liq=ds.get("liq"),
                               return_pct=ret, is_rug=S.is_rug(ret, ds.get("liq")), source="dexscreener_live")
                wrote += 1
                n += 1
        if n == 0 and not ok:
            _miss(conn, mint, now_ts, "no candles")
        elif n:
            conn.execute("DELETE FROM score_misses WHERE mint = ?", (mint,))
        conn.commit()
    conn.commit()
    return {"snapshots": wrote, "mints_fetched": fetched, "mints_due": len(due)}


def _miss(conn, mint, now_ts, reason):
    conn.execute("INSERT INTO score_misses(mint, tries, last_try, reason) VALUES (?, 1, ?, ?) "
                 "ON CONFLICT(mint) DO UPDATE SET tries = tries + 1, last_try = excluded.last_try, reason = excluded.reason",
                 (mint, D.iso(now_ts), reason))
