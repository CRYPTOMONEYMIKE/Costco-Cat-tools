"""Telegram text for Fee Meter. Plain text, label-safe (no @ mentions, no links)."""
from .fees import compare_venues, recommended_switch_venue, savings_vs_cheapest_annual_usd, venue_by_id
from .format import format_break_even_label, format_pct, format_pct_points, format_sol, format_usd
from .headline import build_headline, cadence_phrase
from .jsnum import js_string
from .presets import PRESETS

ICON = "\U0001F4B8"
NFA = ("Estimates only. Not financial advice. Costco Cat is not affiliated with Costco Wholesale, Jupiter, Phantom, "
       "MetaMask, Axiom, Photon, BullX, or Trojan. Always check live fees before you trade.")
WEB_URL = "https://fee-meter.apps.grok.bot"
VENUE_LABEL = {"jupiter": "Jupiter Direct", "phantom": "Phantom", "metamask": "MetaMask", "bots": "Trading bots",
               "custom": "Custom venue"}


def _clean(s):
    return str(s).replace("@", "").replace("http://", "").replace("https://", "")


def usage():
    lines = [ICON + " Fee Meter \u2014 what your Solana swaps really cost", "",
             "See how platform fees, priority fees, Jito tips and slippage quietly eat a trading bankroll. "
             "Compares Jupiter Direct, Phantom, MetaMask, trading bots and a custom venue.", "",
             "Try an example trader:"]
    for p in PRESETS:
        lines.append("/feemeter %s \u2014 %s" % (p["id"], p["blurb"]))
    lines += ["", "Or use your own numbers:",
              "/feemeter <trade size $> <trades per day> [venue]",
              "Example: /feemeter 25 5 bots",
              "Example: /feemeter 250 4/week phantom",
              "Venues: jupiter \u00B7 phantom \u00B7 metamask \u00B7 bots \u00B7 custom",
              "Options: pri=<SOL priority fee> \u00B7 tip=<SOL Jito tip for bots> \u00B7 slip=<slippage %> \u00B7 sol=<SOL price $>",
              "Custom venue fees: cfee=<%> \u00B7 cpri=<SOL> \u00B7 ctip=<SOL> \u00B7 cslip=<%>",
              "Example: /feemeter 100 3 custom cfee=0.5", "",
              "Each trade is one swap. Round trip = a buy plus a matching sell.",
              "No wallet needed. Never paste your seed phrase or private key.", "",
              NFA]
    return "\n".join(lines)


def error_text(message):
    return ICON + " " + _clean(message) + "\n\nType /feemeter to see how to use it.\n\n" + NFA


def refusal_text(message):
    return "\U0001F6D1 STOP. " + message


def _bar(value, max_value, width=10):
    if max_value <= 0:
        n = 0
    else:
        n = int(round(width * value / max_value))
    n = max(0, min(width, n))
    if value > 0 and n == 0:
        n = 1
    return "\u2588" * n + "\u2591" * (width - n)


def render_result(parsed, sol_price, sol_source):
    inputs = dict(parsed["inputs"])
    inputs["custom"] = dict(inputs["custom"])
    inputs["solPriceUsd"] = sol_price
    venue_id = parsed["venueId"]
    comparison = compare_venues(inputs)
    current = venue_by_id(comparison, venue_id)
    switch_target = recommended_switch_venue(comparison, venue_id)
    switch_savings = savings_vs_cheapest_annual_usd(current["annualBurnUsd"], switch_target["annualBurnUsd"])
    headline_current = dict(current)
    headline_current["savingsVsCheapestAnnualUsd"] = switch_savings
    headline = build_headline(inputs["tradeSizeUsd"], inputs["frequencyMode"], inputs["tradesPerPeriod"],
                              headline_current, switch_target)

    mode = inputs["frequencyMode"]
    lines = [ICON + " Fee Meter" + (" \u2014 " + parsed["title"] if parsed.get("title") else ""), "",
             _clean(headline), "",
             "Your pattern: %s per swap, %s, on %s" % (
                 format_usd(inputs["tradeSizeUsd"]),
                 cadence_phrase(inputs["tradesPerPeriod"], mode),
                 VENUE_LABEL[venue_id]),
             "Fees used: priority %s \u00B7 bot Jito tip %s \u00B7 slippage %s" % (
                 format_sol(inputs["priorityFeeSol"]), format_sol(inputs["jitoTipSol"]),
                 format_pct_points(inputs["slippagePct"])),
             "SOL price: %s (%s)" % (format_usd(sol_price), sol_source), ""]
    if venue_id == "custom":
        c = inputs["custom"]
        lines.insert(-1, "Custom venue: platform %s \u00B7 priority %s \u00B7 Jito tip %s \u00B7 slippage %s" % (
            format_pct_points(c["platformFeePct"]), format_sol(c["priorityFeeSol"]), format_sol(c["jitoTipSol"]),
            format_pct_points(c["slippagePct"])))
    lines += ["Where you swap today: " + current["name"],
              "\u2022 Round-trip cost: %s \u00B7 %s" % (format_usd(current["roundTripUsd"]),
                                                    format_pct(current["roundTripRate"])),
              "\u2022 Break-even gain needed: " + format_break_even_label(current["roundTripRate"],
                                                                       current["breakEvenGainRate"]),
              "\u2022 Monthly burn: " + format_usd(current["monthlyBurnUsd"]),
              "\u2022 Annual burn: " + format_usd(current["annualBurnUsd"]),
              "\u2022 Savings vs recommended route: %s / year" % format_usd(switch_savings),
              "  (recommended: %s)" % switch_target["name"], ""]
    lines.append("Side-by-side (cheapest first):")
    max_annual = max([v["annualBurnUsd"] for v in comparison["venues"]] + [0.0001])
    for v in comparison["venues"]:
        mark = " \u2B05\uFE0F you" if v["id"] == venue_id else ""
        lines.append("#%d %s%s" % (v["rank"], v["name"], mark))
        lines.append("   %s  %s/year \u00B7 %s/month" % (_bar(v["annualBurnUsd"], max_annual),
                                                     format_usd(v["annualBurnUsd"]), format_usd(v["monthlyBurnUsd"])))
        lines.append("   platform %s \u00B7 round trip %s \u00B7 %s \u00B7 break-even %s \u00B7 saves vs cheapest %s/yr" % (
            format_pct_points(v["platformFeePct"]), format_usd(v["roundTripUsd"]), format_pct(v["roundTripRate"]),
            format_break_even_label(v["roundTripRate"], v["breakEvenGainRate"]),
            format_usd(v["savingsVsCheapestAnnualUsd"])))
    lines += ["",
              "Round trip = a buy plus a sell of the same size. Break-even = round-trip fee \u00F7 (1 \u2212 round-trip fee). "
              "Jupiter Direct 0% platform fee, Phantom 0.85%, MetaMask 0.875%, bots 1% + your Jito tip. Every swap also "
              "pays a tiny base network fee (0.000005 SOL) plus your priority fee.",
              "Trades per year counted: " + js_string(comparison["tradesPerYear"]), "",
              NFA]
    return "\n".join(lines), {"comparison": comparison, "current": current, "switchTarget": switch_target,
                             "switchSavingsAnnualUsd": switch_savings, "headline": headline}
