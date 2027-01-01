"""Faithful port of the Copy-Trader Wallet Audit web app src/lib/detectors.ts."""
import math


def detect_sold_without_buy(trades):
    return [t for t in trades if t["basisKnown"] and (t["transferredIn"] or not t["bought"])]


def detect_unmatched_sells(trades):
    return [t for t in trades if not t["basisKnown"]]


def detect_ultra_short_holds(trades):
    return [t for t in trades if t["bought"] and (t["holdBlocks"] <= 2 or t["holdSeconds"] <= 8)]


def detect_microcap_exits(trades):
    out = []
    for t in trades:
        mc = t.get("marketCapUsd")
        lq = t.get("liquidityUsd")
        micro_cap = (math.inf if mc is None else mc) < 1_000_000
        thin_book = (math.inf if lq is None else lq) < 80_000
        size_vs_liq = (t["proceedsUsd"] / lq >= 0.02) if (lq is not None and lq > 0) else False
        if t["bought"] and (micro_cap or thin_book or size_vs_liq):
            out.append(t)
    return out


def _plural(n):
    return "" if n == 1 else "s"


def collect_trap_flags(trades):
    flags = []
    unbought = detect_sold_without_buy(trades)
    if len(unbought) > 0:
        n = len(unbought)
        flags.append({
            "id": "sold_without_buy",
            "title": "Sold tokens it never bought",
            "detail": "%d exit%s used inventory that arrived by transfer, so the headline profit can be fake." % (n, _plural(n)),
            "count": n,
            "severity": "high",
        })
    unmatched = detect_unmatched_sells(trades)
    if len(unmatched) > 0:
        n = len(unmatched)
        flags.append({
            "id": "unmatched_sell",
            "title": "No matching buy in this recent window",
            "detail": "%d sell%s had no buy in the scanned history. The buy may be older than this partial window, so those exits are not counted as profit." % (n, _plural(n)),
            "count": n,
            "severity": "medium",
        })
    snipes = detect_ultra_short_holds(trades)
    if len(snipes) > 0:
        n = len(snipes)
        flags.append({
            "id": "ultra_short_hold",
            "title": "First-block / ultra-short holds",
            "detail": "%d trade%s closed in about 1\u20132 blocks. Copiers who arrive late often buy the exit." % (n, _plural(n)),
            "count": n,
            "severity": "high",
        })
    micros = detect_microcap_exits(trades)
    if len(micros) > 0:
        n = len(micros)
        flags.append({
            "id": "microcap_exit",
            "title": "High-slippage microcap exits",
            "detail": "%d exit%s hit thin or tiny markets, where a copy order can move the price against you." % (n, _plural(n)),
            "count": n,
            "severity": "medium",
        })
    return flags
