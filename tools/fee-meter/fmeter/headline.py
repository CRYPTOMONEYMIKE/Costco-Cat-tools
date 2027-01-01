"""Headline ported from the approved Fee Meter web v2 src/lib/headline.ts."""
import math

from .format import format_usd
from .jsnum import js_string, to_fixed


def _finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def build_headline(trade_size_usd, frequency_mode, trades_per_period, current, cheapest):
    size = trade_size_usd if _finite(trade_size_usd) else 0
    count = trades_per_period if _finite(trades_per_period) else 0
    cadence = cadence_phrase(count, frequency_mode)
    venue_bit = describe_venue(current)
    monthly = format_usd(current["monthlyBurnUsd"])
    lead = "Trading %s per swap %s on %s quietly costs you %s/month" % (format_usd(size), cadence, venue_bit, monthly)
    if current["id"] == cheapest["id"] or current["savingsVsCheapestAnnualUsd"] <= 0:
        return lead + ". That is already the cheapest route in this comparison."
    monthly_save = current["monthlyBurnUsd"] - cheapest["monthlyBurnUsd"]
    switch_name = "Jupiter direct" if cheapest["id"] == "jupiter" else cheapest["shortName"]
    return "%s \u2014 you'd save %s/month switching to %s." % (lead, format_usd(max(0, monthly_save)), switch_name)


def describe_venue(venue):
    if venue["id"] == "bots":
        tip = " + %s SOL Jito tip" % js_string(venue["jitoTipSol"]) if venue["jitoTipSol"] > 0 else ""
        return "a %s%% bot%s" % (js_string(venue["platformFeePct"]), tip)
    if venue["id"] == "jupiter":
        return "Jupiter direct (0% platform fee)"
    if venue["platformFeePct"] > 0:
        return "%s (%s%% platform fee)" % (venue["shortName"], js_string(venue["platformFeePct"]))
    return venue["shortName"]


def cadence_phrase(count, mode):
    unit = "week" if mode == "week" else "day"
    if count == 1:
        return "1 time a " + unit
    return "%s times a %s" % (trim_count(count), unit)


def trim_count(count):
    if float(count).is_integer():
        return js_string(count)
    return to_fixed(count, 1)
