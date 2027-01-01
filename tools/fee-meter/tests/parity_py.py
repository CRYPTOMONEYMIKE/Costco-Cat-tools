"""Run the Python port on the parity cases (same shape as parity_ref.mjs output)."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fmeter import fees as FE, format as FO, headline as H, presets as P, solprice as S  # noqa: E402


def special(v):
    """JSON numbers are IEEE doubles in JavaScript, so ints become floats too."""
    if isinstance(v, str):
        return {"NaN": math.nan, "Infinity": math.inf, "-Infinity": -math.inf}.get(v, v)
    if isinstance(v, int) and not isinstance(v, bool):
        return float(v)
    return v


def run(cases):
    out = {"compare": [], "format": [], "sol": [], "presets": []}
    for c in cases["compare"]:
        inputs = {k: (special(v) if not isinstance(v, dict) else {kk: special(vv) for kk, vv in v.items()})
                  for k, v in c["inputs"].items()}
        cmp = FE.compare_venues(inputs)
        current = FE.venue_by_id(cmp, c["venueId"])
        target = FE.recommended_switch_venue(cmp, c["venueId"])
        sav = FE.savings_vs_cheapest_annual_usd(current["annualBurnUsd"], target["annualBurnUsd"])
        hc = dict(current)
        hc["savingsVsCheapestAnnualUsd"] = sav
        headline = H.build_headline(inputs["tradeSizeUsd"], inputs["frequencyMode"], inputs["tradesPerPeriod"], hc, target)
        labels = {v["id"]: FO.format_break_even_label(v["roundTripRate"], v["breakEvenGainRate"]) for v in cmp["venues"]}
        out["compare"].append({"comparison": cmp, "current": current, "target": target, "sav": sav,
                               "headline": headline, "labels": labels,
                               "currentLabel": FO.format_break_even_label(current["roundTripRate"],
                                                                          current["breakEvenGainRate"])})
    for f in cases["format"]:
        v = special(f["v"])
        out["format"].append({"usd": FO.format_usd(v), "usd3": FO.format_usd(v, 3), "pct": FO.format_pct(v),
                              "pct1": FO.format_pct(v, 1), "pctPts": FO.format_pct_points(v), "sol": FO.format_sol(v),
                              "draft": FO.format_input_draft(v), "be": FO.format_break_even_label(v, FE.break_even_gain_rate(v))})
    for s in cases["sol"]:
        out["sol"].append(S.pick_sol_price_usd(s))
    for p in P.PRESETS:
        out["presets"].append({"preset": p, "inputs": P.inputs_from_preset(p, 59.06)})
    out["defaultCustom"] = P.DEFAULT_CUSTOM
    return out
