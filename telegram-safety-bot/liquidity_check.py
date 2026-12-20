#!/usr/bin/env python3
"""Liquidity sanity check for the Red Flags / research pipeline (added Nov 10, 2026).

Why: DexScreener sometimes prices a pool off a thin or unusual quote token or a single outlier trade, so it can show
$1.6B / $8.6M "liquidity" for a pool RugCheck sees as ~$5.4k / ~$3.2k (h1t, shiken on Nov 10). This module compares
the two and always hands back the LOWER, conservative number.

Statuses (exactly one per token):
  liquidity_display_mismatch : DexScreener and RugCheck differ by more than 5x, OR DexScreener > $1M while RugCheck
                               < $50k, OR the pair's quote token is non-standard and RugCheck reports a live mint or
                               freeze authority on it.  effective liquidity = lower of the two.
  liquidity_unverified       : RugCheck liquidity is unavailable (fail-safe), or the quote token is non-standard and its
                               authorities could not be checked.  effective liquidity = None: NEVER counted as passing.
  ok                         : both sources agree well enough; effective liquidity = lower of the two.

Pure functions, no network, no file writes. The CLI reads saved JSON only.
Never changes pre-pump frozen thresholds; these constants belong to the Red Flags pipeline.
"""
from __future__ import annotations

import argparse
import json
import math
import sys

MISMATCH = "liquidity_display_mismatch"
UNVERIFIED = "liquidity_unverified"
OK = "ok"

RATIO_LIMIT = 5.0               # differ by more than 5x (either direction) -> mismatch
DEX_HIGH_USD = 1_000_000.0      # DexScreener above this ...
RC_LOW_USD = 50_000.0           # ... while RugCheck is below this -> mismatch

STANDARD_QUOTES = {
    "So11111111111111111111111111111111111111112": "SOL",
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": "USDC",
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": "USDT",
    "USD1ttGY1N17NEEHLmELoaybftRBUSErhqYiQzvEmuB": "USD1",
    "2b1kV6DkPAnxd5ixfnxCpjxmKwqjjaYmCZfHsFu24GXo": "PYUSD",
}


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        try:
            v = float(v)
        except Exception:
            return None
    return float(v) if math.isfinite(v) and v >= 0 else None


def _usd(x):
    x = x or 0
    for div, s in ((1e9, "B"), (1e6, "M"), (1e3, "k")):
        if x >= div:
            return f"${x / div:.1f}{s}"
    return f"${x:,.0f}"


def _lower_source_phrase(dx, rc):
    """Name the source that actually provided the lower liquidity figure (wording only)."""
    if dx is None:
        return "The RugCheck figure is used here"
    if dx < rc:
        return "The lower DexScreener figure is used here"
    if rc < dx:
        return "The lower RugCheck figure is used here"
    return "Both sources report the same figure, which is used here"


def rugcheck_liquidity(rc):
    """RugCheck total market liquidity (USD) or None if the report/field is missing or unusable."""
    if not isinstance(rc, dict):
        return None
    return _num(rc.get("totalMarketLiquidity"))


def dex_liquidity_from_pairs(pairs, base_mint=None):
    """Sum DexScreener liquidity.usd over Solana pairs (optionally only those whose base token is base_mint)."""
    tot, seen = 0.0, False
    for p in pairs or []:
        if not isinstance(p, dict) or p.get("chainId", "solana") != "solana":
            continue
        if base_mint and (p.get("baseToken") or {}).get("address") != base_mint:
            continue
        v = _num((p.get("liquidity") or {}).get("usd"))
        if v is not None:
            tot += v
            seen = True
    return tot if seen else None


def top_pair(pairs, base_mint=None):
    """DexScreener pair with the highest 24h volume (the one redflags.py treats as main)."""
    best, bv = None, -1
    for p in pairs or []:
        if not isinstance(p, dict) or p.get("chainId", "solana") != "solana":
            continue
        if base_mint and (p.get("baseToken") or {}).get("address") != base_mint:
            continue
        v = _num((p.get("volume") or {}).get("h24")) or 0
        if v > bv:
            best, bv = p, v
    return best


def quote_authorities(rc, quote_mint, pair_address=None):
    """-> (found, {'mintAuthority': x, 'freezeAuthority': y}) for the quote token, from RugCheck markets[]."""
    if not isinstance(rc, dict) or not quote_mint:
        return False, {}
    markets = [m for m in (rc.get("markets") or []) if isinstance(m, dict)]
    ordered = [m for m in markets if pair_address and m.get("pubkey") == pair_address] + \
              [m for m in markets if not (pair_address and m.get("pubkey") == pair_address)]
    for m in ordered:
        for side in ("A", "B"):
            if m.get("mint" + side) == quote_mint and isinstance(m.get("mint" + side + "Account"), dict):
                acct = m["mint" + side + "Account"]
                return True, {"mintAuthority": acct.get("mintAuthority"), "freezeAuthority": acct.get("freezeAuthority")}
    return False, {}


def assess(dx_liquidity_usd, rc_report, quote_mint=None, pair_address=None, quote_symbol=None):
    """Compare DexScreener vs RugCheck liquidity. See module docstring. Never raises on bad input."""
    dx = _num(dx_liquidity_usd)
    rc = rugcheck_liquidity(rc_report)
    out = {"status": OK, "dexscreener_liquidity_usd": dx, "rugcheck_liquidity_usd": rc,
           "effective_liquidity_usd": None, "reasons": [], "quote_mint": quote_mint, "quote_symbol": quote_symbol,
           "quote_is_standard": None, "quote_authorities": None, "note": None}
    # 1. fail-safe: no RugCheck number -> unverified, and liquidity is NOT passing
    if rc is None:
        out["status"] = UNVERIFIED
        out["reasons"].append("RugCheck liquidity unavailable")
        out["note"] = ("Liquidity could not be verified with a second source (RugCheck unavailable); "
                       "it is not counted as adequate.")
        return out
    reasons = []
    if dx is not None:
        if dx > 0 and rc > 0:
            r = max(dx, rc) / min(dx, rc)
            if r > RATIO_LIMIT:
                reasons.append(f"DexScreener {_usd(dx)} vs RugCheck {_usd(rc)} differ by {r:,.0f}x")
        elif (dx > 0) != (rc > 0):
            reasons.append(f"DexScreener {_usd(dx)} vs RugCheck {_usd(rc)}: one source shows zero")
        if dx > DEX_HIGH_USD and rc < RC_LOW_USD:
            reasons.append(f"DexScreener above {_usd(DEX_HIGH_USD)} while RugCheck below {_usd(RC_LOW_USD)}")
    # 2. non-standard quote token with live authorities
    unchecked_quote = False
    if quote_mint:
        std = quote_mint in STANDARD_QUOTES
        out["quote_is_standard"] = std
        if not std:
            found, auth = quote_authorities(rc_report, quote_mint, pair_address)
            out["quote_authorities"] = auth if found else None
            if not found:
                unchecked_quote = True
            else:
                live = [k for k, v in auth.items() if v]
                if live:
                    reasons.append("non-standard quote token %s has live %s per RugCheck"
                                   % (quote_symbol or quote_mint[:6] + "…", " and ".join(live)))
    out["reasons"] = reasons
    lows = [v for v in (dx, rc) if v is not None]
    low = min(lows)
    if reasons:
        out["status"] = MISMATCH
        out["effective_liquidity_usd"] = low
        out["note"] = (f"Liquidity display mismatch: DexScreener shows {_usd(dx) if dx is not None else 'n/a'} "
                       f"but RugCheck reports {_usd(rc)} across the pools. {_lower_source_phrase(dx, rc)}; "
                       f"the displayed figure may be a pricing artifact.")
    elif unchecked_quote:
        out["status"] = UNVERIFIED
        out["effective_liquidity_usd"] = None
        out["reasons"] = ["non-standard quote token; its mint/freeze authorities could not be checked"]
        out["note"] = ("The pool is quoted in a non-standard token whose controls could not be checked, "
                       "so liquidity is not counted as adequate.")
    else:
        out["effective_liquidity_usd"] = low
    return out


def assess_pairs(dex_pairs, rc_report, base_mint=None):
    """Convenience: derive DexScreener liquidity, top pair, and quote token from raw tokens/v1 pairs."""
    tp = top_pair(dex_pairs, base_mint)
    q = ((tp or {}).get("quoteToken") or {})
    return assess(dex_liquidity_from_pairs(dex_pairs, base_mint), rc_report, q.get("address"),
                  (tp or {}).get("pairAddress"), q.get("symbol"))


def cluster_claim_is_reconciled(network, topholders_pcts_ex_pools, supply, max_size=50):
    """Same sanity rule redflags.py uses: a cluster of n wallets cannot hold more than the n largest non-pool
    holders combined (plus the 20th holder's % per extra wallet). False => RugCheck's network figure is unreconciled
    with its own holder list (pool/exchange mixed in or stale) and must not be posted as 'currently holds X%'."""
    size = int(network.get("activeAccounts") or network.get("size") or 0)
    pct = 100.0 * (_num(network.get("currentHolding")) or 0) / supply if supply else 0.0
    lst = sorted(topholders_pcts_ex_pools, reverse=True)[:20]
    bound = sum(lst[:size]) + max(0, size - len(lst)) * (lst[-1] if lst else 0)
    return not (size > max_size or (lst and pct > bound + 0.5))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compare saved DexScreener pairs vs a saved RugCheck report (no network).")
    ap.add_argument("--dx", required=True, help="DexScreener tokens/v1 JSON (list of pairs) or a single pair object")
    ap.add_argument("--rc", help="RugCheck report JSON (omit to test the fail-safe)")
    ap.add_argument("--mint", help="base token mint to select pairs")
    a = ap.parse_args(argv)
    dx = json.load(open(a.dx))
    dx = dx if isinstance(dx, list) else [dx]
    rc = json.load(open(a.rc)) if a.rc else None
    print(json.dumps(assess_pairs(dx, rc, a.mint), indent=1))


if __name__ == "__main__":
    main()
