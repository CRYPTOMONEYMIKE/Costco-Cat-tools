"""Fee math ported from the approved Fee Meter web v2 src/lib/fees.ts (Kepler #2 APPROVED, Dec 23 2026)."""
import math

from .jsnum import finite_non_negative

BASE_NETWORK_FEE_SOL = 0.000005
DAYS_PER_YEAR = 365
WEEKS_PER_YEAR = 52
MONTHS_PER_YEAR = 12

VENUES = [
    {"id": "jupiter", "name": "Jupiter Direct", "shortName": "Jupiter", "platformFeePct": 0,
     "usesBotJitoTip": False, "usesCustomFees": False},
    {"id": "phantom", "name": "Phantom In-Wallet Swap", "shortName": "Phantom", "platformFeePct": 0.85,
     "usesBotJitoTip": False, "usesCustomFees": False},
    {"id": "metamask", "name": "MetaMask / Wallet Swap", "shortName": "MetaMask", "platformFeePct": 0.875,
     "usesBotJitoTip": False, "usesCustomFees": False},
    {"id": "bots", "name": "Solana Trading Bots (Axiom / Photon / BullX / Trojan)", "shortName": "Trading bots",
     "platformFeePct": 1, "usesBotJitoTip": True, "usesCustomFees": False},
    {"id": "custom", "name": "Custom Venue", "shortName": "Custom", "platformFeePct": 0,
     "usesBotJitoTip": False, "usesCustomFees": True},
]
VENUE_IDS = tuple(v["id"] for v in VENUES)


def trades_per_year(frequency_mode, trades_per_period):
    count = finite_non_negative(trades_per_period)
    return count * WEEKS_PER_YEAR if frequency_mode == "week" else count * DAYS_PER_YEAR


def one_way_fee_usd(trade_size_usd, platform_fee_pct, priority_fee_sol, jito_tip_sol, slippage_pct, sol_price_usd):
    trade_size_usd = finite_non_negative(trade_size_usd)
    platform_fee_pct = finite_non_negative(platform_fee_pct)
    priority_fee_sol = finite_non_negative(priority_fee_sol)
    jito_tip_sol = finite_non_negative(jito_tip_sol)
    slippage_pct = finite_non_negative(slippage_pct)
    sol_price_usd = finite_non_negative(sol_price_usd)
    platform_usd = trade_size_usd * (platform_fee_pct / 100)
    slippage_usd = trade_size_usd * (slippage_pct / 100)
    network_usd = (BASE_NETWORK_FEE_SOL + priority_fee_sol + jito_tip_sol) * sol_price_usd
    return platform_usd + slippage_usd + network_usd


def round_trip_fee_usd(one_way_usd):
    return finite_non_negative(one_way_usd) * 2


def round_trip_fee_rate(round_trip_usd, trade_size_usd):
    size = finite_non_negative(trade_size_usd)
    cost = finite_non_negative(round_trip_usd)
    if size == 0:
        return 0
    rate = cost / size
    return rate if math.isfinite(rate) else 0


def break_even_gain_rate(round_trip_rate):
    rate = finite_non_negative(round_trip_rate)
    if rate == 0:
        return 0
    if rate >= 1:
        return 0
    gain = rate / (1 - rate)
    return gain if math.isfinite(gain) else 0


def annual_burn_usd(one_way_usd, yearly_trades):
    burn = finite_non_negative(one_way_usd) * finite_non_negative(yearly_trades)
    return burn if math.isfinite(burn) else 0


def monthly_burn_usd(annual_usd):
    monthly = finite_non_negative(annual_usd) / MONTHS_PER_YEAR
    return monthly if math.isfinite(monthly) else 0


def savings_vs_cheapest_annual_usd(venue_annual_usd, cheapest_annual_usd):
    savings = finite_non_negative(venue_annual_usd) - finite_non_negative(cheapest_annual_usd)
    if not math.isfinite(savings) or savings < 0:
        return 0
    return savings


def _fees_for_venue(venue, inputs):
    if venue["usesCustomFees"]:
        c = inputs["custom"]
        return {"platformFeePct": finite_non_negative(c["platformFeePct"]),
                "priorityFeeSol": finite_non_negative(c["priorityFeeSol"]),
                "jitoTipSol": finite_non_negative(c["jitoTipSol"]),
                "slippagePct": finite_non_negative(c["slippagePct"])}
    return {"platformFeePct": venue["platformFeePct"],
            "priorityFeeSol": finite_non_negative(inputs["priorityFeeSol"]),
            "jitoTipSol": finite_non_negative(inputs["jitoTipSol"]) if venue["usesBotJitoTip"] else 0,
            "slippagePct": finite_non_negative(inputs["slippagePct"])}


def _rank_key(v):
    # v2 tie-break: annual burn, then one-way cost, then name.localeCompare (ASCII names: code-point order matches).
    return (v["annualBurnUsd"], v["oneWayUsd"], v["name"])


def compare_venues(inputs):
    yearly_trades = trades_per_year(inputs["frequencyMode"], inputs["tradesPerPeriod"])
    trade_size_usd = finite_non_negative(inputs["tradeSizeUsd"])
    sol_price_usd = finite_non_negative(inputs["solPriceUsd"])
    unsorted = []
    for venue in VENUES:
        fees = _fees_for_venue(venue, inputs)
        one_way = one_way_fee_usd(trade_size_usd, fees["platformFeePct"], fees["priorityFeeSol"], fees["jitoTipSol"],
                                  fees["slippagePct"], sol_price_usd)
        rt = round_trip_fee_usd(one_way)
        rate = round_trip_fee_rate(rt, trade_size_usd)
        annual = annual_burn_usd(one_way, yearly_trades)
        row = {"id": venue["id"], "name": venue["name"], "shortName": venue["shortName"]}
        row.update(fees)
        row.update({"oneWayUsd": one_way, "roundTripUsd": rt, "roundTripRate": rate,
                    "breakEvenGainRate": break_even_gain_rate(rate), "monthlyBurnUsd": monthly_burn_usd(annual),
                    "annualBurnUsd": annual, "savingsVsCheapestAnnualUsd": 0, "rank": 0})
        unsorted.append(row)
    ranked = sorted(unsorted, key=_rank_key)
    cheapest_annual = ranked[0]["annualBurnUsd"] if ranked else 0
    venues = []
    for i, v in enumerate(ranked):
        v = dict(v)
        v["rank"] = i + 1
        v["savingsVsCheapestAnnualUsd"] = savings_vs_cheapest_annual_usd(v["annualBurnUsd"], cheapest_annual)
        venues.append(v)
    if not venues:
        raise RuntimeError("Venue comparison produced no results")
    return {"tradesPerYear": yearly_trades, "venues": venues, "cheapest": venues[0], "mostExpensive": venues[-1]}


def venue_by_id(comparison, vid):
    for v in comparison["venues"]:
        if v["id"] == vid:
            return v
    raise RuntimeError("Unknown venue: %s" % vid)


def recommended_switch_venue(comparison, current_id):
    """v2: Custom is only a recommended route when Custom is the selected venue."""
    pool = comparison["venues"] if current_id == "custom" else [v for v in comparison["venues"] if v["id"] != "custom"]
    ranked = sorted(pool, key=_rank_key)
    if not ranked:
        raise RuntimeError("No recommended switch venue")
    return ranked[0]
