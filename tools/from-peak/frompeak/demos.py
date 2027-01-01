"""Offline demo reports for From-the-Peak Check (made-up data, no network lookup)."""
from . import scan

DEMO_ORDER = ["near-peak", "below", "collapsed", "dead", "spike-ignored", "too-new"]
DEMO_BLURB = {
    "near-peak": "a coin still within 30% of its highest price",
    "below": "a coin down 30% to 80% from its peak",
    "collapsed": "a coin down more than 80% from its peak, still trading",
    "dead": "a coin down more than 80% and trading is almost dead",
    "spike-ignored": "a fake one-candle spike is ignored when finding the peak",
    "too-new": "a coin with only a couple of candles so far",
}
MINT = "DemoCoinMint1111111111111111111111111111111"
POOL = "DemoPoolAddr1111111111111111111111111111111"
NOW = 1798300800  # Dec 26 2026, 9:00 AM PT
HOUR = 3600


def _series(prices, end_ts, step=HOUR, vols=None):
    """prices: list of (high, close) oldest first."""
    n = len(prices)
    rows = []
    for i, (h, c) in enumerate(prices):
        ts = end_ts - (n - 1 - i) * step
        v = vols[i] if vols else 5000.0
        rows.append([ts, c, h, min(h, c) * 0.9, c, v])
    return rows


def _ramp(n, start, end):
    if n <= 1:
        return [(end, end)]
    return [(start + (end - start) * i / (n - 1), start + (end - start) * i / (n - 1)) for i in range(n)]


def demo_report(demo_id):
    hourly, minute, daily = [], [], []
    created = None
    ds_price = None
    vol24, liq = 50000.0, 40000.0
    chg24 = None
    if demo_id == "near-peak":
        hourly = _series(_ramp(200, 0.0010, 0.0018) + _ramp(40, 0.0018, 0.00165), NOW)
        ds_price = 0.00165
        chg24 = 4.2
    elif demo_id == "below":
        hourly = _series(_ramp(150, 0.0008, 0.0040) + _ramp(120, 0.0040, 0.0019), NOW)
        ds_price = 0.0019
        chg24 = 12.0
    elif demo_id == "collapsed":
        hourly = _series(_ramp(100, 0.0005, 0.0060) + _ramp(300, 0.0060, 0.00042), NOW)
        ds_price = 0.00042
        vol24, liq = 18000.0, 9000.0
        chg24 = -8.0
    elif demo_id == "dead":
        hourly = _series(_ramp(80, 0.0004, 0.0030) + _ramp(250, 0.0030, 0.00003), NOW - 3 * 86400,
                         vols=[3000.0] * 330)
        ds_price = 0.00003
        vol24, liq = 120.0, 650.0
        chg24 = 35.0
    elif demo_id == "spike-ignored":
        pts = _ramp(120, 0.0010, 0.0025) + _ramp(100, 0.0025, 0.0012)
        pts[150] = (0.0500, 0.0019)   # one candle spikes 20x above both neighbours
        hourly = _series(pts, NOW)
        ds_price = 0.0012
    elif demo_id == "too-new":
        created = NOW - 1800
        hourly = _series([(0.00002, 0.000018), (0.000025, 0.000021)], NOW)
        minute = _series([(0.00002, 0.000021)], NOW, step=300)
        ds_price = 0.000021
        vol24, liq = 9000.0, 5000.0
    else:
        raise KeyError(demo_id)
    first = min([r[0] for r in hourly + minute] or [NOW])
    if created is None:
        created = first - 600
    hist = scan.analyse_history(hourly, minute, daily, NOW, created, ds_price)
    rep = {
        "mint": MINT, "input": MINT, "pasted_pair": None, "ticker": None, "now_ts": NOW,
        "name": "Demo Coin", "symbol": "DEMO", "cached": False,
        "pool": {"address": POOL, "dex": "PumpSwap", "quote_symbol": "SOL", "coin_is_base": True,
                 "source": "DexScreener", "curve": False},
        "hist": hist, "ohlcv_ok": True, "vol24": vol24, "vol_src": "DexScreener", "liq_usd": liq,
        "liq_src": "DexScreener", "txns24": None, "chg24": chg24, "chg6": None, "mcap": None, "pool_count": 1,
        "sources": {"dexscreener": True, "rugcheck": True, "jupiter": True, "geckoterminal": True},
    }
    return scan.decide(rep)
