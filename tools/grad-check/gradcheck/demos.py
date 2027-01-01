"""Offline demos for Graduation Health Check (made-up coins, no network)."""

DEMO_ORDER = ["curve", "just-graduated", "holding", "dumped", "not-launchpad"]
DEMO_BLURB = {
    "curve": "a made-up pump.fun coin that is still on the bonding curve, 37% of the way.",
    "just-graduated": "a made-up coin that graduated 12 minutes ago and is holding near its graduation price.",
    "holding": "a made-up coin that graduated 2 days ago and is still above its graduation price.",
    "dumped": "a made-up coin whose curve filled in 40 seconds (bundle-style) and then crashed 93%.",
    "not-launchpad": "a made-up coin that was not launched on a launchpad, so graduation does not apply.",
}
NOW = 1798200000  # fixed demo clock (Dec 25 2026)


def _addr(tag):
    t = tag.replace("0", "Z").replace("O", "Q").replace("I", "J").replace("l", "k")
    return ((t * 44)[:36]) + "demo"


def _base(demo_id, symbol):
    return {
        "mint": _addr(demo_id.replace("-", "")), "input": _addr(demo_id.replace("-", "")), "symbol": symbol,
        "launchpad": "pump.fun", "graduated": True, "completed_at": None, "migrated": None, "created": None,
        "curve_pct": None, "main": None, "curve_pair": None, "price_now": None, "mcap": None,
        "liquidity_usd": None, "holders": None, "dev_pct": None, "lp_locked_pct": None, "price_change": {},
        "sources": {"geckoterminal": True, "dexscreener": True, "jupiter": True, "rugcheck": True},
        "gecko_completed": None, "bundle_style": False, "fill_s": None, "since_grad_s": None,
        "change_pct": None, "peak_change_pct": None, "change_30m_pct": None, "old": False, "reasons": [],
        "grad_ohlcv": None, "now": NOW, "elapsed_s": 0.0, "other_pools": 0, "cached": False, "demo": demo_id,
    }


def demo_report(demo_id):
    if demo_id == "curve":
        r = _base(demo_id, "CLIMB")
        r.update({"verdict": "curve", "graduated": False, "curve_pct": 37.0, "created": NOW - 5400,
                  "age_s": 5400, "mcap": 14200.0, "holders": 84, "dev_pct": 2.1, "price_now": 0.0000142})
        return r
    if demo_id == "just-graduated":
        r = _base(demo_id, "FRESH")
        g = NOW - 720
        r.update({"verdict": "just_graduated", "created": g - 1500, "completed_at": g, "fill_s": 1500,
                  "since_grad_s": 720, "price_now": 0.0000410, "mcap": 41000.0, "liquidity_usd": 18500.0,
                  "holders": 310, "dev_pct": 0.0, "lp_locked_pct": 100.0, "change_pct": -6.8,
                  "peak_change_pct": 22.0, "migrated": _addr("freshpool"),
                  "grad_ohlcv": {"covered": True, "timeframe": "minute", "grad_price": 0.0000440}})
        return r
    if demo_id == "holding":
        r = _base(demo_id, "STEADY")
        g = NOW - 2 * 86400
        r.update({"verdict": "holding", "created": g - 5400, "completed_at": g, "fill_s": 5400,
                  "since_grad_s": 2 * 86400, "price_now": 0.000190, "mcap": 190000.0, "liquidity_usd": 62000.0,
                  "holders": 2400, "dev_pct": 0.0, "lp_locked_pct": 100.0, "change_pct": 145.0,
                  "peak_change_pct": 310.0, "migrated": _addr("steadypool"),
                  "grad_ohlcv": {"covered": True, "timeframe": "hour", "grad_price": 0.0000776}})
        return r
    if demo_id == "dumped":
        r = _base(demo_id, "ZOOM")
        g = NOW - 5 * 3600
        r.update({"verdict": "dumped", "reasons": ["price", "bundle"], "created": g - 40, "completed_at": g,
                  "fill_s": 40, "bundle_style": True, "since_grad_s": 5 * 3600, "price_now": 0.0000031,
                  "mcap": 3100.0, "liquidity_usd": 2700.0, "holders": 260, "dev_pct": 0.0,
                  "lp_locked_pct": 100.0, "change_pct": -93.0, "peak_change_pct": 35.0,
                  "change_30m_pct": -61.0, "migrated": _addr("zoompool"),
                  "grad_ohlcv": {"covered": True, "timeframe": "minute", "grad_price": 0.0000443}})
        return r
    r = _base("not-launchpad", "PLAIN")
    r.update({"verdict": "not_launchpad", "launchpad": None, "graduated": None, "mcap": 5200000.0,
              "liquidity_usd": 410000.0, "holders": 9800})
    return r
