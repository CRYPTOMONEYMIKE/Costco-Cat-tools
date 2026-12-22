#!/usr/bin/env python3
"""Private TTWO / DJT quote-pool tracker (added Nov 18, 2026 8:58 PM Pacific).

Mike approved "Do all suggestions" the same evening. Coins that trade in a
pool quoted in TTWO or DJT are recorded as an append-only private data
series. Nothing here is posted, queued, or attached to a public Red Flag.

Each research run (or later private tick) can append one snapshot per
mint+pool: price, FDV, liquidity, volume, and the quote identity. Existing
rows are never rewritten or deleted. Times are Pacific / Vancouver
(America/Dawson_Creek).
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import fake_mcap_check as FMC
import pool_price_history as PPH

PT = ZoneInfo("America/Dawson_Creek")
TZ_LABEL = "Vancouver time"
HERE = Path(__file__).resolve().parent
DEFAULT_PATH = HERE / "observations" / "quote_pair_watch" / "events.jsonl"

# Private identifiers of the quote tokens we track. Full addresses stay in
# this private ledger only; any public-facing text should use short_addr.
WATCHED_QUOTE_MINTS = {
    "TTWofwAge91oFhZs7kpQdyrVRkmevgM88xijGvQFbKo": "TTWO",
    "DJTu7vi8norVzdVAffgvb39VP7wjKeTsgaMBJrzfxvoF": "DJT",
}
WATCHED_QUOTE_SYMBOLS = frozenset({"TTWO", "DJT"})


def now_pt(now=None) -> datetime:
    return FMC.now_pt(now)


def short_addr(addr):
    return PPH.short_addr(addr)


def is_watched_quote(quote_mint=None, quote_symbol=None) -> bool:
    mint = (quote_mint or "").strip()
    if mint and mint in WATCHED_QUOTE_MINTS:
        return True
    sym = (quote_symbol or "").strip().upper()
    return bool(sym) and sym in WATCHED_QUOTE_SYMBOLS


def quote_from_dex_pair(pair):
    """Pull quote mint/symbol from a DexScreener pair dict (or already-flat row)."""
    if not isinstance(pair, dict):
        return None, None
    q = pair.get("quoteToken") if isinstance(pair.get("quoteToken"), dict) else None
    mint = (q or {}).get("address") or pair.get("quote_mint") or pair.get("quoteMint")
    symbol = (q or {}).get("symbol") or pair.get("quote_symbol") or pair.get("quoteSymbol")
    if not symbol and mint and mint in WATCHED_QUOTE_MINTS:
        symbol = WATCHED_QUOTE_MINTS[mint]
    return mint, symbol


def snapshot_from_dex_pair(pair, *, checked_at=None, source=None, run_id=None):
    """Build a private snapshot row from a DexScreener pair (or similar) dict.

    Returns None when the pair is not TTWO/DJT-quoted or is missing a mint.
    """
    if not isinstance(pair, dict):
        return None
    quote_mint, quote_symbol = quote_from_dex_pair(pair)
    if not is_watched_quote(quote_mint, quote_symbol):
        return None
    base = pair.get("baseToken") if isinstance(pair.get("baseToken"), dict) else {}
    mint = base.get("address") or pair.get("mint")
    if not mint:
        return None
    liq = pair.get("liquidity")
    liq_usd = liq.get("usd") if isinstance(liq, dict) else pair.get("liquidity_usd") or pair.get("liq")
    vol = pair.get("volume")
    vol_h24 = vol.get("h24") if isinstance(vol, dict) else pair.get("volume_h24") or pair.get("vol_h24")
    checked_at = now_pt(checked_at)
    return {
        "mint": mint,
        "symbol": base.get("symbol") or pair.get("symbol"),
        "name": base.get("name") or pair.get("name"),
        "pool": pair.get("pairAddress") or pair.get("pool") or pair.get("pair"),
        "quote_mint": quote_mint,
        "quote_symbol": (quote_symbol or "").upper() or WATCHED_QUOTE_MINTS.get(quote_mint),
        "price_usd": FMC._num(pair.get("priceUsd") or pair.get("price_usd") or pair.get("price")),
        "fdv_usd": FMC._num(pair.get("fdv") or pair.get("fdv_usd") or pair.get("marketCap")),
        "liquidity_usd": FMC._num(liq_usd),
        "volume_h24_usd": FMC._num(vol_h24),
        "dex": pair.get("dexId") or pair.get("dex"),
        "pair_created_at": pair.get("pairCreatedAt") or pair.get("pair_created_at"),
        "source": source or "dexscreener",
        "run_id": run_id,
        "checked_at": checked_at.isoformat(timespec="seconds"),
        "timezone": "America/Dawson_Creek",
        "timezone_label": TZ_LABEL,
        "private": True,
        "do_not_post": True,
    }


def _lock(path: Path):
    class _Lock:
        def __enter__(self):
            import fcntl
            path.parent.mkdir(parents=True, exist_ok=True)
            self.f = open(str(path) + ".lock", "a")
            fcntl.flock(self.f.fileno(), fcntl.LOCK_EX)
            return self

        def __exit__(self, *a):
            import fcntl
            try:
                fcntl.flock(self.f.fileno(), fcntl.LOCK_UN)
            finally:
                self.f.close()

    return _Lock()


def _dedup_key(row):
    return (
        row.get("mint"),
        row.get("pool"),
        row.get("run_id"),
        row.get("checked_at"),
    )


def load_rows(path=None):
    path = Path(path or DEFAULT_PATH)
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def record_snapshots(pairs, *, source="dexscreener", run_id=None, checked_at=None,
                     path=None):
    """Append new watched-quote snapshots. Existing rows are never edited.

    Dedup is (mint, pool, run_id, checked_at). Returns the rows that were
    actually written. Never posts.
    """
    path = Path(path or DEFAULT_PATH)
    checked_at = now_pt(checked_at)
    incoming = []
    for pair in pairs or []:
        row = snapshot_from_dex_pair(
            pair, checked_at=checked_at, source=source, run_id=run_id,
        )
        if row:
            incoming.append(row)
    if not incoming:
        return []
    written = []
    with _lock(path):
        existing = {_dedup_key(r) for r in load_rows(path)}
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a") as f:
            for row in incoming:
                if _dedup_key(row) in existing:
                    continue
                f.write(json.dumps(row, default=str) + "\n")
                existing.add(_dedup_key(row))
                written.append(row)
            f.flush()
            os.fsync(f.fileno())
    return written


def snapshots_for_mint(mint, path=None):
    """DexScreener snapshots for one mint, ready for build_fdv_series(snapshot_series=)."""
    out = []
    for row in load_rows(path):
        if row.get("mint") != mint:
            continue
        if row.get("price_usd") is None and row.get("fdv_usd") is None:
            continue
        item = {
            "ts": row.get("checked_at"),
            "price_usd": row.get("price_usd"),
            "fdv_usd": row.get("fdv_usd"),
            "volume_usd": row.get("volume_h24_usd"),
            "source": "DexScreener USD snapshots",
        }
        out.append(item)
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args()
    rows = load_rows()
    by_quote = {}
    mints = set()
    for r in rows:
        q = r.get("quote_symbol") or "?"
        by_quote[q] = by_quote.get(q, 0) + 1
        if r.get("mint"):
            mints.add(r["mint"])
    print(json.dumps({
        "rows": len(rows),
        "unique_mints": len(mints),
        "by_quote": by_quote,
        "path": str(DEFAULT_PATH),
        "private": True,
        "do_not_post": True,
    }, indent=2))
