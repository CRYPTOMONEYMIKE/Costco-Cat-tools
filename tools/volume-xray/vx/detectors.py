"""Wash-trade detectors (port of volume-xray web v2 src/lib/detectors.ts, Kepler #2 APPROVED Dec 23 2026).

Keeps the v2 fixes: top-wallet VOLUME share ranked independently of trade count (v1 should-fix 4), histogram spike
threshold ROBOTIC_SPIKE_COUNT = 40 (v1 should-fix 6).
Optional v2 polish applied: the single-bin (all trades identical size) histogram branch only marks a spike when the
tape has at least ROBOTIC_SPIKE_COUNT trades, instead of unconditionally.
"""
import math

PING_PONG_WINDOW_MS = 5 * 60 * 1000
PING_PONG_AMOUNT_TOLERANCE = 0.15
IDENTICAL_SIZE_TOLERANCE = 0.01
IDENTICAL_SIZE_FLAG_COUNT = 40
MIN_TRADES_FOR_VERDICT = 8
LIMITED_TAPE_TRADES = 25
THIN_TAPE_TRADES = 20
DEEP_LIQUIDITY_USD = 1_000_000
ROBOTIC_SPIKE_COUNT = 40


def clamp(value, lo=0, hi=100):
    if value is None or not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        return lo
    return min(hi, max(lo, value))


def unique_wallets(trades):
    out = []
    for t in trades:
        if t["wallet"] and t["wallet"] not in out:
            out.append(t["wallet"])
    return out


def detect_unique_traders(trades):
    trade_count = len(trades)
    unique = len(unique_wallets(trades))
    unique_ratio = 0 if trade_count == 0 else unique / trade_count
    if trade_count == 0:
        organic = 50
    elif unique_ratio >= 0.55:
        organic = 100
    elif unique_ratio >= 0.35:
        organic = 70 + ((unique_ratio - 0.35) / 0.2) * 30
    elif unique_ratio >= 0.18:
        organic = 40 + ((unique_ratio - 0.18) / 0.17) * 30
    elif unique_ratio >= 0.08:
        organic = 15 + ((unique_ratio - 0.08) / 0.1) * 25
    else:
        organic = (unique_ratio / 0.08) * 15
    if trade_count >= 80 and unique <= 8:
        organic = min(organic, 12)
    if trade_count >= 40 and unique <= 4:
        organic = min(organic, 8)
    return {"uniqueWallets": unique, "tradeCount": trade_count, "uniqueRatio": unique_ratio,
            "organicScore": clamp(organic)}


def _volume_by_wallet(trades):
    m = {}
    for t in trades:
        row = m.setdefault(t["wallet"], {"trades": 0, "volumeUsd": 0.0, "buys": 0, "sells": 0})
        row["trades"] += 1
        row["volumeUsd"] += t["volumeUsd"]
        if t["side"] == "buy":
            row["buys"] += 1
        else:
            row["sells"] += 1
    return m


def detect_concentration(trades):
    trade_count = len(trades)
    total_volume = sum(t["volumeUsd"] for t in trades)
    wallets = list(_volume_by_wallet(trades).items())
    ranked_trades = sorted(wallets, key=lambda kv: (-kv[1]["trades"], -kv[1]["volumeUsd"]))
    ranked_volume = sorted(wallets, key=lambda kv: (-kv[1]["volumeUsd"], -kv[1]["trades"]))
    top = ranked_trades[0] if ranked_trades else None
    top3 = ranked_trades[:3]
    top_by_vol = ranked_volume[0] if ranked_volume else None
    top3_by_vol = ranked_volume[:3]
    top_trade_share = top[1]["trades"] / trade_count if trade_count and top else 0
    top_vol_share = top_by_vol[1]["volumeUsd"] / total_volume if total_volume and top_by_vol else 0
    top3_trade_share = sum(r[1]["trades"] for r in top3) / trade_count if trade_count else 0
    top3_vol_share = sum(r[1]["volumeUsd"] for r in top3_by_vol) / total_volume if total_volume else 0
    worst = max(top_trade_share, top_vol_share, top3_trade_share * 0.85, top3_vol_share * 0.85)
    if worst >= 0.8:
        organic = 4
    elif worst >= 0.6:
        organic = 4 + ((0.8 - worst) / 0.2) * 18
    elif worst >= 0.4:
        organic = 22 + ((0.6 - worst) / 0.2) * 28
    elif worst >= 0.22:
        organic = 50 + ((0.4 - worst) / 0.18) * 30
    else:
        organic = 80 + ((0.22 - worst) / 0.22) * 20
    unique = len(wallets)
    if trade_count >= 80 and 0 < unique <= 10:
        organic = min(organic, 18)
    return {"topWallet": top[0] if top else None, "topWalletTrades": top[1]["trades"] if top else 0,
            "topWalletTradeShare": top_trade_share, "topWalletVolumeShare": top_vol_share,
            "top3TradeShare": top3_trade_share, "top3VolumeShare": top3_vol_share, "organicScore": clamp(organic)}


def amounts_similar(a, b, tolerance):
    denom = max(a, b, 1e-9)
    return abs(a - b) / denom <= tolerance


def detect_ping_pong(trades):
    by_wallet = {}
    for index, t in enumerate(trades):
        by_wallet.setdefault(t["wallet"], []).append({"trade": t, "index": index})
    pairs = []
    used = set()
    pp_wallets = []
    for wallet, rows in by_wallet.items():
        srt = sorted(rows, key=lambda r: r["trade"]["timestamp"])
        for i, left in enumerate(srt):
            if left["index"] in used:
                continue
            best_j, best_gap = -1, math.inf
            for j in range(i + 1, len(srt)):
                right = srt[j]
                gap = right["trade"]["timestamp"] - left["trade"]["timestamp"]
                if gap > PING_PONG_WINDOW_MS:
                    break
                if right["index"] in used:
                    continue
                if right["trade"]["side"] == left["trade"]["side"]:
                    continue
                if not amounts_similar(left["trade"]["volumeUsd"], right["trade"]["volumeUsd"],
                                       PING_PONG_AMOUNT_TOLERANCE):
                    continue
                if gap < best_gap:
                    best_gap, best_j = gap, j
            if best_j >= 0:
                right = srt[best_j]
                used.add(left["index"])
                used.add(right["index"])
                if wallet not in pp_wallets:
                    pp_wallets.append(wallet)
                buy = left if left["trade"]["side"] == "buy" else right
                sell = left if left["trade"]["side"] == "sell" else right
                pairs.append({"wallet": wallet, "buyIndex": buy["index"], "sellIndex": sell["index"],
                              "buyUsd": buy["trade"]["volumeUsd"], "sellUsd": sell["trade"]["volumeUsd"],
                              "gapMs": best_gap})
    trade_count = len(trades)
    pp_trades = len(used)
    share = pp_trades / trade_count if trade_count else 0
    if share >= 0.7:
        organic = 4
    elif share >= 0.45:
        organic = 4 + ((0.7 - share) / 0.25) * 18
    elif share >= 0.22:
        organic = 22 + ((0.45 - share) / 0.23) * 30
    elif share >= 0.08:
        organic = 52 + ((0.22 - share) / 0.14) * 28
    else:
        organic = 80 + ((0.08 - share) / 0.08) * 20
    return {"pairs": pairs, "pairCount": len(pairs), "pingPongTrades": pp_trades, "pingPongTradeShare": share,
            "pingPongWallets": pp_wallets, "organicScore": clamp(organic)}


def cluster_trade_sizes(trades, tolerance=IDENTICAL_SIZE_TOLERANCE):
    amounts = sorted(t["volumeUsd"] for t in trades if math.isfinite(t["volumeUsd"]) and t["volumeUsd"] > 0)
    if not amounts:
        return {"count": 0, "share": 0, "usd": None}
    best_count, best_usd = 1, amounts[0]
    i = 0
    while i < len(amounts):
        j = i + 1
        start = amounts[i]
        while j < len(amounts) and amounts_similar(start, amounts[j], tolerance):
            j += 1
        count = j - i
        if count > best_count:
            best_count = count
            sl = amounts[i:j]
            best_usd = sl[len(sl) // 2]
        i += 1
    return {"count": best_count, "share": best_count / len(trades), "usd": best_usd}


def detect_identical_sizes(trades):
    c = cluster_trade_sizes(trades)
    if c["count"] >= IDENTICAL_SIZE_FLAG_COUNT and c["share"] >= 0.45:
        organic = 4
    elif c["count"] >= IDENTICAL_SIZE_FLAG_COUNT:
        organic = 12
    elif c["share"] >= 0.35:
        organic = 18
    elif c["share"] >= 0.2:
        organic = 40
    elif c["share"] >= 0.1:
        organic = 65
    else:
        organic = 90
    if len(trades) < 12:
        organic = max(organic, 55)
    return {"clusterCount": c["count"], "clusterShare": c["share"], "clusterUsd": c["usd"],
            "organicScore": clamp(organic)}


def detect_cadence(trades):
    buys = sum(1 for t in trades if t["side"] == "buy")
    sells = len(trades) - buys
    buy_share = buys / len(trades) if trades else 0.5
    by_wallet = {}
    for t in trades:
        by_wallet.setdefault(t["wallet"], []).append(t)
    flips = steps = 0
    for lst in by_wallet.values():
        srt = sorted(lst, key=lambda t: t["timestamp"])
        for i in range(1, len(srt)):
            steps += 1
            if srt[i]["side"] != srt[i - 1]["side"]:
                flips += 1
    alternation = flips / steps if steps else 0
    unique_ratio = len(unique_wallets(trades)) / len(trades) if trades else 1
    identical = detect_identical_sizes(trades)
    robotic = (len(trades) >= 40 and abs(buy_share - 0.5) <= 0.05 and unique_ratio < 0.15
               and (identical["clusterShare"] >= 0.35 or alternation >= 0.75))
    honeypot = len(trades) >= 20 and (buy_share >= 0.95 or buy_share <= 0.05)
    if honeypot:
        organic = 12
    elif robotic:
        organic = 10
    elif abs(buy_share - 0.5) <= 0.04 and unique_ratio < 0.2 and len(trades) >= 40:
        organic = 38
    elif buy_share >= 0.85 or buy_share <= 0.15:
        organic = 42
    elif buy_share >= 0.75 or buy_share <= 0.25:
        organic = 62
    else:
        organic = 90
    return {"buys": buys, "sells": sells, "buyShare": buy_share, "alternationRate": alternation,
            "roboticFiftyFifty": robotic, "honeypotTape": honeypot, "organicScore": clamp(organic)}


def detect_vol_liq(market, unique_ratio, trade_count):
    volume24h = (market or {}).get("volume", {}).get("h24", 0) if market else 0
    liq = (market or {}).get("liquidityUsd", 0) if market else 0
    if not market:
        return {"volume24h": volume24h, "liquidityUsd": liq, "ratio": None, "organicScore": 55}
    if liq <= 0:
        return {"volume24h": volume24h, "liquidityUsd": liq, "ratio": math.inf if volume24h > 0 else None,
                "organicScore": 8 if volume24h > 0 else 30}
    ratio = volume24h / liq
    if ratio >= 50 and unique_ratio < 0.25:
        organic = 4
    elif ratio >= 20 and unique_ratio < 0.25:
        organic = 12
    elif ratio >= 50:
        organic = 28
    elif ratio >= 20:
        organic = 42
    elif ratio >= 10:
        organic = 62
    elif ratio >= 5:
        organic = 78
    else:
        organic = 94
    if trade_count >= 80 and unique_ratio < 0.08 and ratio >= 8:
        organic = min(organic, 10)
    return {"volume24h": volume24h, "liquidityUsd": liq, "ratio": ratio, "organicScore": clamp(organic)}


def build_trader_rows(trades, pp_wallets):
    total = sum(t["volumeUsd"] for t in trades)
    rows = []
    for wallet, st in _volume_by_wallet(trades).items():
        rows.append({"wallet": wallet, "buys": st["buys"], "sells": st["sells"], "trades": st["trades"],
                     "volumeUsd": st["volumeUsd"], "tradeShare": st["trades"] / len(trades) if trades else 0,
                     "volumeShare": st["volumeUsd"] / total if total else 0, "pingPong": wallet in pp_wallets})
    rows.sort(key=lambda r: (-r["trades"], -r["volumeUsd"]))
    return rows


def _js_fixed(v, digits):
    return "%.*f" % (digits, v)


def build_histogram(trades, spike_usd):
    amounts = [t["volumeUsd"] for t in trades if math.isfinite(t["volumeUsd"]) and t["volumeUsd"] >= 0]
    if not amounts:
        return []
    lo_v, hi_v = min(amounts), max(amounts)
    bin_count = min(12, max(6, math.ceil(math.sqrt(len(amounts)))))
    if hi_v == lo_v:
        # v2 optional polish: only a real robotic cluster (>= 40 identical prints) is marked as a spike.
        return [{"label": "$" + _js_fixed(lo_v, 2), "min": lo_v, "max": hi_v, "count": len(amounts),
                 "volumeUsd": sum(amounts), "spike": len(amounts) >= ROBOTIC_SPIKE_COUNT}]
    use_log = hi_v / max(lo_v, 0.01) > 25
    edges = []
    for i in range(bin_count + 1):
        if use_log:
            lo = math.log10(max(lo_v, 0.01))
            hi = math.log10(max(hi_v, 0.02))
            edges.append(10 ** (lo + ((hi - lo) * i) / bin_count))
        else:
            edges.append(lo_v + ((hi_v - lo_v) * i) / bin_count)
    bins = []
    for i in range(bin_count):
        lo, hi = edges[i], edges[i + 1]
        if i == bin_count - 1:
            in_bin = [v for v in amounts if lo <= v <= hi]
        else:
            in_bin = [v for v in amounts if lo <= v < hi]
        spike = (spike_usd is not None and len(in_bin) > 0
                 and sum(1 for v in in_bin if amounts_similar(v, spike_usd, IDENTICAL_SIZE_TOLERANCE))
                 >= ROBOTIC_SPIKE_COUNT)
        bins.append({"label": "$%s-$%s" % (_js_fixed(lo, 2) if lo < 10 else _js_fixed(lo, 0),
                                          _js_fixed(hi, 2) if hi < 10 else _js_fixed(hi, 0)),
                     "min": lo, "max": hi, "count": len(in_bin), "volumeUsd": sum(in_bin), "spike": spike})
    return bins
