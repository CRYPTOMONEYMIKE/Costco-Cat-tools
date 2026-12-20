#!/usr/bin/env python3
"""Second price-history source for post-crash checks (added Nov 18, 2026).

Mike approved "Do suggestions" at 8:39 AM Pacific the same day. The 8 AM Red
Flags run could not run the post-crash check on 7 of 10 shortlisted tokens
because GeckoTerminal returned no USD candles for the DexScreener pair
address when the pool was quoted in TTWO.

A working free fallback is still GeckoTerminal OHLCV, looked up by mint:
list the token's other pools (often a SOL-quoted pool, or the same quote
under a different pool address than DexScreener) and use those candles.
If only quote-token candles exist, convert to USD via the quote token's
USD price (a number, or a quote-token OHLCV series).

From Nov 18, 2026 8:58 PM Pacific (Mike approved "Do all suggestions"):
build_fdv_series accepts aggregate= (1 for the official public bar,
5 still the default for backward compatibility). When every pool still
has no candles (typical of some TTWO/DJT-quoted pools), a second fallback
tries GeckoTerminal's token-level OHLCV. A DexScreener snapshot series
accumulated by quote_pair_watch may also be passed in (DexScreener and
Birdeye have no free public candle endpoint; Birdeye returns 401
without a key). Source labels include the candle size (1-min / 5-min).

Pure helpers have no network. fetch_* and build_fdv_series call the public
GeckoTerminal API unless a getter is injected. No Telegram, no ledger
writes. Source labels shorten pool addresses (first 6 + "…" + last 4) so
a crash note never carries a full contract address. Times are Pacific /
Vancouver (America/Dawson_Creek).
"""
from __future__ import annotations

import json
import time
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

import fake_mcap_check as FMC
import promo_pattern_flags as PPF

PT = ZoneInfo("America/Dawson_Creek")
TZ_LABEL = "Vancouver time"
DEFAULT_SLEEP = 2.2
USER_AGENT = "Mozilla/5.0 research"
GT_OHLCV_URL = (
    "https://api.geckoterminal.com/api/v2/networks/solana/pools/"
    "{pool}/ohlcv/minute?aggregate={aggregate}&limit={limit}&currency={currency}"
)
GT_TOKEN_POOLS_URL = (
    "https://api.geckoterminal.com/api/v2/networks/solana/tokens/{mint}/pools?page=1"
)
GT_TOKEN_OHLCV_URL = (
    "https://api.geckoterminal.com/api/v2/networks/solana/tokens/"
    "{mint}/ohlcv/minute?aggregate={aggregate}&limit={limit}&currency={currency}"
)
# Quotes that GeckoTerminal typically already prices in USD.
USD_LIKE_QUOTES = frozenset({
    "SOL", "WSOL", "USDC", "USDT", "USD", "DAI", "PYUSD", "USD1",
})
FALLBACK_POOL_LIMIT = 8


def now_pt(now=None):
    return FMC.now_pt(now)


def short_addr(addr):
    """Public-safe pool/mint abbreviation (same 6…4 style as short_ca)."""
    s = str(addr or "")
    if len(s) < 12:
        return s
    return f"{s[:6]}…{s[-4:]}"


def quote_symbol_from_pool_name(name):
    if not name or " / " not in name:
        return None
    return name.rsplit(" / ", 1)[-1].strip().upper() or None


def is_usd_like_quote(symbol_or_name):
    if not symbol_or_name:
        return False
    sym = str(symbol_or_name).strip().upper()
    if " / " in sym:
        sym = quote_symbol_from_pool_name(sym) or sym
    return sym in USD_LIKE_QUOTES


def extract_ohlcv_list(payload):
    if not isinstance(payload, dict):
        return []
    data = payload.get("data")
    if isinstance(data, dict):
        lst = (data.get("attributes") or {}).get("ohlcv_list")
        return list(lst) if lst else []
    return []


def parse_gt_token_pools(payload):
    rows = []
    if not isinstance(payload, dict):
        return rows
    for item in payload.get("data") or []:
        if not isinstance(item, dict):
            continue
        attrs = item.get("attributes") or {}
        addr = attrs.get("address")
        if not addr:
            continue
        rows.append({
            "address": addr,
            "name": attrs.get("name") or attrs.get("pool_name"),
            "created_at": attrs.get("pool_created_at"),
            "fdv_usd": FMC._num(attrs.get("fdv_usd")),
            "reserve_in_usd": FMC._num(attrs.get("reserve_in_usd")),
            "quote_token_price_usd": FMC._num(attrs.get("quote_token_price_usd")),
            "base_token_price_usd": FMC._num(attrs.get("base_token_price_usd")),
            "quote_symbol": quote_symbol_from_pool_name(attrs.get("name") or ""),
        })
    return rows


def choose_fallback_pools(pools, primary_pool=None, *, limit=FALLBACK_POOL_LIMIT):
    """Order alternate GT pools to try when the primary address has no candles.

    Prefer USD-like quotes (SOL/USDC/…), then earlier-created pools (more
    history), then higher reported reserve. The primary address is skipped
    because it was already tried. Pools with zero current reserve are kept:
    they can still have earlier candles (seen on today's TTWO pools).
    """
    primary = (primary_pool or "").strip()
    ranked = []
    for p in pools or []:
        addr = (p.get("address") if isinstance(p, dict) else None) or ""
        if not addr or addr == primary:
            continue
        usd_like = 0 if is_usd_like_quote(p.get("quote_symbol") or p.get("name")) else 1
        created = p.get("created_at") or "9999"
        reserve = -(FMC._num(p.get("reserve_in_usd")) or 0)
        ranked.append((usd_like, created, reserve, addr, p))
    ranked.sort(key=lambda row: (row[0], row[1], row[2], row[3]))
    return [row[4] for row in ranked[:limit]]


def _as_quote_points(quote_usd):
    if quote_usd is None or isinstance(quote_usd, (int, float)):
        return None
    points = []
    if isinstance(quote_usd, dict) and not any(k in quote_usd for k in ("ts", "t", "price", "close")):
        # {timestamp: price}
        for k, v in quote_usd.items():
            try:
                ts = float(k)
            except (TypeError, ValueError):
                continue
            price = FMC._num(v)
            if price is not None:
                points.append((ts, price))
    else:
        for row in quote_usd:
            if isinstance(row, dict):
                ts = row.get("ts") or row.get("t") or row.get("timestamp")
                price = FMC._num(row.get("price") or row.get("close") or row.get("fdv_close_usd") or row.get("value"))
            elif isinstance(row, (list, tuple)) and len(row) >= 5:
                ts, price = row[0], FMC._num(row[4])
            elif isinstance(row, (list, tuple)) and len(row) >= 2:
                ts, price = row[0], FMC._num(row[1])
            else:
                continue
            try:
                ts = float(ts)
            except (TypeError, ValueError):
                continue
            if price is not None:
                points.append((ts, price))
    points.sort()
    return points


def quote_price_at(ts, quote_usd):
    """USD price of the quote token at ts. Scalar, or last point at or before ts."""
    scalar = FMC._num(quote_usd) if not isinstance(quote_usd, (list, tuple, dict)) else None
    if scalar is not None and not isinstance(quote_usd, (list, tuple, dict)):
        return scalar
    # A dict of {ts: price} is a series, not a scalar.
    if isinstance(quote_usd, (int, float)):
        return float(quote_usd) if FMC._num(quote_usd) else None
    points = _as_quote_points(quote_usd)
    if not points:
        return FMC._num(quote_usd)
    try:
        ts = float(ts)
    except (TypeError, ValueError):
        return points[-1][1]
    last = None
    for t, price in points:
        if t > ts:
            break
        last = price
    return last if last is not None else points[0][1]


def scale_ohlcv_to_usd(ohlcv_list, quote_usd):
    """Turn quote-token (or native) OHLC candles into USD candles.

    quote_usd may be a single USD price (stable enough for a tokenized
    stock such as TTWO over a few hours) or a timestamped series.
    Volume is scaled the same way when present. Returns a new list;
    candles with no usable quote price are dropped.
    """
    out = []
    for row in ohlcv_list or []:
        if not isinstance(row, (list, tuple)) or len(row) < 5:
            continue
        try:
            ts = float(row[0])
        except (TypeError, ValueError):
            continue
        px = quote_price_at(ts, quote_usd)
        if px is None or px <= 0:
            continue
        scaled = [ts]
        for i, val in enumerate(row[1:], start=1):
            n = FMC._num(val)
            if i <= 4:
                scaled.append((n * px) if n is not None else None)
            else:
                # volume in quote-token units -> USD
                scaled.append((n * px) if n is not None else n)
        # pad to original length if needed
        if len(row) > len(scaled):
            scaled.extend(row[len(scaled):])
        out.append(scaled)
    return out


def candle_size_label(aggregate=5):
    try:
        n = int(aggregate)
    except (TypeError, ValueError):
        n = 5
    return "1-min" if n == 1 else f"{n}-min"


def source_label(kind, pool=None, *, converted=False, aggregate=5):
    addr = f", pool {short_addr(pool)}" if pool else ""
    size = candle_size_label(aggregate)
    if kind == "token":
        return f"GeckoTerminal {size} token-level OHLCV x observed supply"
    if kind == "snapshots":
        return "DexScreener USD snapshots x observed supply"
    if converted:
        return f"GeckoTerminal {size} OHLCV in quote token × quote USD x observed supply{addr}"
    if kind == "primary":
        return f"GeckoTerminal {size} OHLCV x observed supply{addr}"
    return f"GeckoTerminal {size} OHLCV x observed supply (fallback{addr})"


def default_get_json(url, timeout=30):
    req = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _pause(sleep):
    if sleep is None:
        time.sleep(DEFAULT_SLEEP)
    elif callable(sleep):
        sleep()
    elif sleep:
        time.sleep(float(sleep))


def fetch_gt_ohlcv(pool, *, aggregate=5, limit=300, currency="usd",
                   get_json=None, sleep=False):
    url = GT_OHLCV_URL.format(
        pool=pool, aggregate=aggregate, limit=limit, currency=currency,
    )
    getter = get_json or default_get_json
    payload = getter(url)
    if sleep is not False:
        _pause(sleep)
    return extract_ohlcv_list(payload)


def fetch_gt_token_pools(mint, *, get_json=None, sleep=False):
    url = GT_TOKEN_POOLS_URL.format(mint=mint)
    getter = get_json or default_get_json
    payload = getter(url)
    if sleep is not False:
        _pause(sleep)
    return parse_gt_token_pools(payload)


def default_ohlcv_limit(aggregate=5):
    """1-minute bars need more rows to cover a similar window than 5-minute bars."""
    try:
        n = int(aggregate)
    except (TypeError, ValueError):
        n = 5
    return 1000 if n <= 1 else 300


def _try_pool_candles(pool, *, get_json=None, sleep=False, quote_usd=None,
                      pool_quote_usd=None, aggregate=5, limit=None):
    """Return (candles_usd, currency_used, quote_used)."""
    limit = default_ohlcv_limit(aggregate) if limit is None else limit
    usd = fetch_gt_ohlcv(
        pool, aggregate=aggregate, limit=limit, currency="usd",
        get_json=get_json, sleep=sleep,
    )
    if usd:
        return usd, "usd", None
    native = fetch_gt_ohlcv(
        pool, aggregate=aggregate, limit=limit, currency="token",
        get_json=get_json, sleep=sleep,
    )
    if not native:
        return [], None, None
    px = quote_usd if quote_usd is not None else pool_quote_usd
    if px is None:
        return [], "token_unconverted", None
    return scale_ohlcv_to_usd(native, px), "token_x_quote_usd", px


def fetch_gt_token_ohlcv(mint, *, aggregate=5, limit=None, currency="usd",
                         get_json=None, sleep=False):
    """Token-level GeckoTerminal OHLCV (used when every pool address is empty)."""
    limit = default_ohlcv_limit(aggregate) if limit is None else limit
    url = GT_TOKEN_OHLCV_URL.format(
        mint=mint, aggregate=aggregate, limit=limit, currency=currency,
    )
    getter = get_json or default_get_json
    payload = getter(url)
    if sleep is not False:
        _pause(sleep)
    return extract_ohlcv_list(payload)


def snapshots_to_ohlcv(snapshots):
    """Turn DexScreener-style USD price snapshots into [ts, o, h, l, c, v] rows.

    Each snapshot is a one-tick candle at its timestamp. A single snapshot
    is not enough for a post-crash check (no prior high). Used as a last
    resort when every GeckoTerminal candle source is empty.
    """
    rows = []
    for item in snapshots or []:
        if not isinstance(item, dict):
            continue
        raw_ts = item.get("ts") or item.get("t") or item.get("timestamp") or item.get("observed_at")
        try:
            if isinstance(raw_ts, str):
                ts = now_pt(raw_ts).timestamp()
            else:
                ts = float(raw_ts)
        except (TypeError, ValueError, OSError):
            continue
        price = FMC._num(item.get("price_usd") or item.get("price") or item.get("close"))
        if price is None or price <= 0:
            continue
        vol = FMC._num(item.get("volume_usd") or item.get("volume") or 0) or 0
        rows.append([ts, price, price, price, price, vol])
    rows.sort(key=lambda r: r[0])
    return rows


def build_fdv_series(mint, primary_pool, supply, *, get_json=None, sleep=None,
                     quote_usd=None, checked_at=None, aggregate=5, limit=None,
                     snapshot_series=None, quote_symbol=None):
    """Build an FDV series for the post-crash check.

    Tries the primary (usually DexScreener) pool first. If it has no USD
    candles, looks up other GeckoTerminal pools for the mint and uses
    those. Quote-token candles are converted when a quote USD price is
    available. If every pool is still empty, tries GeckoTerminal
    token-level OHLCV, then an optional DexScreener snapshot series.
    Pass aggregate=1 for the official public-bar series. Returns a dict
    with a normalize_series-ready `series` list plus diagnostics. Does
    not write files.
    """
    checked_at = now_pt(checked_at)
    limit = default_ohlcv_limit(aggregate) if limit is None else limit
    tried = []
    parts = []

    def record(pool, currency, n, role):
        tried.append({
            "pool": pool,
            "pool_short": short_addr(pool) if pool else None,
            "currency": currency,
            "n_candles": n,
            "role": role,
        })

    def add_part(candles, pool, role, converted=False, part_quote=None):
        if not candles:
            return
        parts.append({
            "ohlcv_list": candles,
            "supply": supply,
            "source": source_label(role, pool, converted=converted, aggregate=aggregate),
            "pool": pool,
            "converted": converted,
            "quote_symbol": part_quote or quote_symbol,
        })

    if primary_pool:
        candles, currency, _ = _try_pool_candles(
            primary_pool, get_json=get_json, sleep=sleep, quote_usd=quote_usd,
            aggregate=aggregate, limit=limit,
        )
        record(primary_pool, currency or "usd", len(candles), "primary")
        add_part(candles, primary_pool, "primary", converted=(currency == "token_x_quote_usd"))

    used = "primary" if parts else "missing"
    if not parts and mint:
        pools = fetch_gt_token_pools(mint, get_json=get_json, sleep=sleep)
        for meta in choose_fallback_pools(pools, primary_pool):
            addr = meta["address"]
            candles, currency, _ = _try_pool_candles(
                addr, get_json=get_json, sleep=sleep, quote_usd=quote_usd,
                pool_quote_usd=meta.get("quote_token_price_usd"),
                aggregate=aggregate, limit=limit,
            )
            record(addr, currency or "usd", len(candles), "fallback")
            add_part(
                candles, addr, "fallback",
                converted=(currency == "token_x_quote_usd"),
                part_quote=meta.get("quote_symbol") or quote_symbol,
            )
        if parts:
            used = "fallback"

    if not parts and mint:
        token_usd = fetch_gt_token_ohlcv(
            mint, aggregate=aggregate, limit=limit, currency="usd",
            get_json=get_json, sleep=sleep,
        )
        record(mint, "usd", len(token_usd), "token")
        add_part(token_usd, None, "token")
        if parts:
            used = "token"

    if not parts and snapshot_series:
        snap_ohlcv = snapshots_to_ohlcv(snapshot_series)
        record(primary_pool, "usd", len(snap_ohlcv), "snapshots")
        add_part(snap_ohlcv, primary_pool, "snapshots")
        if parts:
            used = "snapshots"

    # Dec 1 rule O: drop single-candle spikes on STONK / non-SOL-USD quotes
    # (and on quote-token candles converted to USD) before building the series.
    spike_note = None
    n_spikes = 0
    try:
        import candle_spike as CSP
        for part in parts:
            q = part.get("quote_symbol") or quote_symbol
            filt = CSP.filter_ohlcv(
                part["ohlcv_list"], q, converted=bool(part.get("converted")),
            )
            part["ohlcv_list"] = filt["ohlcv_list"]
            if filt.get("note"):
                part["spike_note"] = filt["note"]
                part["n_spikes_ignored"] = filt["n_ignored"]
                spike_note = filt["note"]
                n_spikes += filt["n_ignored"] or 0
    except Exception:
        pass
    series = PPF.normalize_series(parts, supply=supply, quote_symbol=quote_symbol)
    n_candles = sum(len(p["ohlcv_list"]) for p in parts)
    if series:
        note = (
            f"Pool FDV series from {used} "
            f"{'DexScreener snapshots' if used == 'snapshots' else 'GeckoTerminal ' + candle_size_label(aggregate) + ' OHLCV'} "
            f"({n_candles} candle{'s' if n_candles != 1 else ''} across "
            f"{len(parts)} source{'s' if len(parts) != 1 else ''}). "
            f"Checked {PPF._fmt_when(checked_at)} {TZ_LABEL}."
        )
        if spike_note:
            note = note.rstrip(".") + f". {spike_note}."
        status = "ok"
    else:
        note = (
            "No GeckoTerminal OHLCV on the primary pool, fallback pools, or "
            "token-level endpoint; check not applied."
        )
        status = "incomplete"
    return {
        "series": series,
        "parts": parts,
        "status": status,
        "used": used,
        "tried": tried,
        "n_candles": n_candles,
        "n_pools_used": len(parts),
        "mint": mint,
        "primary_pool": primary_pool,
        "supply": supply,
        "aggregate": aggregate,
        "checked_at": checked_at.isoformat(timespec="seconds"),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
        "note": note,
        "spike_note": spike_note,
        "n_spikes_ignored": n_spikes,
        "quote_symbol": quote_symbol,
    }


if __name__ == "__main__":
    import argparse, sys
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mint")
    ap.add_argument("--pool", help="Primary (DexScreener) pool address")
    ap.add_argument("--supply", type=float)
    ap.add_argument("--quote-usd", type=float, help="Quote token USD price for conversion fallback")
    ap.add_argument("--aggregate", type=int, default=5, help="Candle size in minutes (1 for official public bar)")
    args = ap.parse_args()
    if not args.mint or not args.pool:
        sys.exit("Need --mint and --pool")
    result = build_fdv_series(
        args.mint, args.pool, args.supply, quote_usd=args.quote_usd,
        aggregate=args.aggregate,
    )
    # Do not print full pool addresses in a default CLI dump of `tried`
    public = dict(result)
    public["series_n"] = len(result["series"])
    public.pop("series", None)
    public.pop("parts", None)
    print(json.dumps(public, indent=2, default=str))
