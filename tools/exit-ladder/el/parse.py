"""Parse /exitladder arguments into TradeInputs (offline; no network).

Forms (order-free after the numbers):
  /exitladder                                   -> how to use + the 3 example scenarios
  /exitladder micro | swing | fomo              -> the approved example scenarios
  /exitladder <bankroll> <risk%> [stop] [ladder] [options]
  /exitladder <bankroll> $<max loss> [stop] [ladder] [options]
    stop   = rug (default: assume the stop may never fill) or stop=<pct> / <pct>% stop
    ladder = initial (default) | scalper | degen | custom rungs like 2x:50 5x:25 10x:15
    options: fee=<pct> slip=<pct> pri=<SOL> sol=<USD> mcap=<USD> price=<USD>
"""
import copy
import re
import unicodedata

from . import guard
from .scenarios import LADDER_PRESETS, clone_rungs, default_inputs, scenario_by_id

MAX_INPUT_CHARS = 400
MAX_RUNGS = 8
SCENARIO_ALIASES = {"micro": "micro", "launch": "micro", "swing": "swing", "fomo": "fomo"}
LADDER_ALIASES = {"initial": "initialOut", "initialout": "initialOut", "moonbag": "initialOut", "io": "initialOut",
                  "scalper": "scalper", "scalp": "scalper", "conservative": "scalper",
                  "degen": "degen", "hunter": "degen", "10x": "degen"}
RUNG_RE = re.compile(r"^(\d+(?:\.\d+)?)x[:/](\d+(?:\.\d+)?)%?$", re.I)
NUM_RE = re.compile(r"^\$?(\d+(?:\.\d+)?)([kmb])?$", re.I)
OPT_RE = re.compile(r"^(fee|botfee|slip|slippage|pri|priority|sol|solprice|mcap|price|risk|loss|stop)=(.+)$", re.I)
SUFFIX = {"k": 1e3, "m": 1e6, "b": 1e9}


class InputError(Exception):
    pass


def _num(text):
    m = NUM_RE.match(text.replace(",", "").replace("_", ""))
    if not m:
        return None
    v = float(m.group(1))
    if m.group(2):
        v *= SUFFIX[m.group(2).lower()]
    return v


def _pct(text):
    t = text.strip().rstrip("%")
    if not re.fullmatch(r"\d+(?:\.\d+)?", t):
        return None
    return float(t)


def parse(raw):
    """Return {"kind": "usage"} | {"kind": "plan", "inputs":..., "title":...} | {"kind": "error", "message":...}
    | {"kind": "secret", "message":...}."""
    text = unicodedata.normalize("NFKC", str(raw or "")).replace("\u00a0", " ").strip()
    if text and guard.looks_like_secret(text):
        return {"kind": "secret", "message": guard.REFUSAL_TEXT}
    if not text or text.lower() in ("help", "?", "how"):
        return {"kind": "usage"}
    if len(text) > MAX_INPUT_CHARS:
        return {"kind": "error", "message": "That is too long for a plan. Use short numbers, e.g. /exitladder 2000 3 rug."}
    tokens = text.replace("$ ", "$").split()
    low = [t.lower() for t in tokens]
    if len(tokens) == 1 and low[0] in SCENARIO_ALIASES:
        s = scenario_by_id(SCENARIO_ALIASES[low[0]])
        return {"kind": "plan", "inputs": s["inputs"], "title": s["name"], "scenario": s["id"]}
    try:
        return _parse_custom(tokens, low)
    except InputError as e:
        return {"kind": "error", "message": str(e)}


def _parse_custom(tokens, low):
    inputs = default_inputs()
    inputs["tokenSymbol"] = "PLAN"
    inputs["entryPriceUsd"] = None
    inputs["entryMcapUsd"] = None
    positional = []
    rungs = []
    ladder = None
    stop_pct = None
    rug = False
    risk_dollar = None
    risk_pct = None
    opts = {}
    i = 0
    while i < len(tokens):
        t, lt = tokens[i], low[i]
        i += 1
        if lt in SCENARIO_ALIASES:
            raise InputError("Example names (micro, swing, fomo) work on their own, e.g. /exitladder micro.")
        if lt in ("rug", "rugzero", "rug-zero"):
            rug = True
            continue
        if lt in LADDER_ALIASES:
            if ladder is not None:
                raise InputError("Pick one ladder: initial, scalper, degen, or your own rungs like 2x:50.")
            ladder = LADDER_ALIASES[lt]
            continue
        m = RUNG_RE.match(lt)
        if m:
            rungs.append((float(m.group(1)), float(m.group(2))))
            continue
        m = OPT_RE.match(lt)
        if m:
            key, val = m.group(1), m.group(2)
            key = {"botfee": "fee", "slippage": "slip", "priority": "pri", "solprice": "sol"}.get(key, key)
            if key in opts:
                raise InputError("%s was given twice." % key)
            if key == "risk":
                risk_pct = _pct(val)
                if risk_pct is None:
                    raise InputError("risk= needs a percent, e.g. risk=3.")
            elif key == "loss":
                risk_dollar = _num(val)
                if risk_dollar is None:
                    raise InputError("loss= needs a dollar amount, e.g. loss=60.")
            elif key == "stop":
                if val in ("rug", "rugzero"):
                    rug = True
                else:
                    stop_pct = _pct(val)
                    if stop_pct is None:
                        raise InputError("stop= needs a percent or rug, e.g. stop=25.")
            else:
                v = _num(val)
                if v is None:
                    raise InputError("%s= needs a number." % key)
                opts[key] = v
            continue
        if lt in ("stop", "stop-loss", "stoploss") and i < len(tokens):
            nxt = low[i]
            i += 1
            if nxt in ("rug", "rugzero"):
                rug = True
            else:
                stop_pct = _pct(nxt)
                if stop_pct is None:
                    raise InputError("stop needs a percent, e.g. stop 25.")
            continue
        if lt.endswith("%") and lt[:-1] and _pct(lt) is not None:
            # "25%" = stop-loss percent
            if stop_pct is not None:
                raise InputError("The stop-loss was given twice.")
            stop_pct = _pct(lt)
            continue
        if lt == "stop":
            rug = False
            stop_pct = None
            raise InputError("stop needs a percent, e.g. stop 25.")
        positional.append(t)
    if len(positional) > 2:
        raise InputError("Too many numbers. Use: /exitladder <bankroll> <risk%> [stop] [ladder].")
    if not positional:
        raise InputError("Start with your bankroll and risk, e.g. /exitladder 2000 3 rug.")
    bankroll = _num(positional[0])
    if bankroll is None or positional[0].startswith("$") is False and not re.match(r"^[\d.,_]", positional[0]):
        raise InputError("I couldn't read the bankroll. Start with a dollar amount, e.g. /exitladder 2000 3 rug.")
    if len(positional) == 2:
        p = positional[1]
        if p.startswith("$"):
            if risk_dollar is not None or risk_pct is not None:
                raise InputError("Risk was given twice.")
            risk_dollar = _num(p)
        else:
            if risk_pct is not None or risk_dollar is not None:
                raise InputError("Risk was given twice.")
            risk_pct = _pct(p)
        if (risk_dollar if p.startswith("$") else risk_pct) is None:
            raise InputError("I couldn't read the risk. Use a percent like 3, or a dollar max loss like $60.")
    if risk_pct is None and risk_dollar is None:
        risk_pct = 3.0 if len(positional) == 1 else None
    if bankroll is None or bankroll <= 0:
        raise InputError("Bankroll must be more than $0.")
    if bankroll > 1e12:
        raise InputError("That bankroll is too large to plan.")
    inputs["bankrollUsd"] = bankroll
    if risk_dollar is not None:
        if risk_dollar < 0:
            raise InputError("Max loss must be $0 or more.")
        inputs["riskMode"] = "maxLoss"
        inputs["maxLossUsd"] = risk_dollar
    else:
        if risk_pct is None or risk_pct < 0 or risk_pct > 100:
            raise InputError("Risk % must be between 0 and 100.")
        inputs["riskMode"] = "percent"
        inputs["riskPct"] = risk_pct
    if rug and stop_pct is not None:
        raise InputError("Pick rug OR a stop-loss percent, not both.")
    if stop_pct is not None:
        if stop_pct <= 0 or stop_pct > 100:
            raise InputError("Stop-loss % must be above 0 and at most 100.")
        inputs["stopMode"] = "percent"
        inputs["stopLossPct"] = stop_pct
    else:
        inputs["stopMode"] = "rugZero"
        inputs["stopLossPct"] = 100
    if rungs and ladder is not None:
        raise InputError("Use a ladder name (initial, scalper, degen) OR your own rungs like 2x:50, not both.")
    if rungs:
        if len(rungs) > MAX_RUNGS:
            raise InputError("Use at most %d rungs." % MAX_RUNGS)
        built = []
        for n, (mult, sell) in enumerate(rungs, 1):
            if mult <= 0:
                raise InputError("Rung %d needs a multiplier above 0." % n)
            if sell < 0 or sell > 100:
                raise InputError("Rung %d sell percent must be between 0 and 100." % n)
            built.append({"id": "rung-%d" % n, "label": "Rung %d" % n, "targetMode": "multiplier",
                          "multiplier": mult, "targetMcap": 0, "sellPct": sell})
        inputs["rungs"] = built
        inputs["ladderPreset"] = "custom"
    else:
        ladder = ladder or "initialOut"
        inputs["rungs"] = clone_rungs(LADDER_PRESETS[ladder]["rungs"])
        inputs["ladderPreset"] = ladder
    fees = inputs["fees"]
    for key, field, hi in (("fee", "botFeePct", 100), ("slip", "slippagePct", 100)):
        if key in opts:
            if opts[key] < 0 or opts[key] > hi:
                raise InputError("%s= must be between 0 and %d." % (key, hi))
            fees[field] = opts[key]
    if "pri" in opts:
        if opts["pri"] < 0 or opts["pri"] > 10:
            raise InputError("pri= is the priority fee in SOL (e.g. pri=0.001).")
        fees["priorityFeeSol"] = opts["pri"]
    if "sol" in opts:
        if opts["sol"] <= 0 or opts["sol"] > 1e6:
            raise InputError("sol= is the SOL price in USD (e.g. sol=150).")
        fees["solPriceUsd"] = opts["sol"]
    if "mcap" in opts:
        if opts["mcap"] <= 0:
            raise InputError("mcap= must be above 0.")
        inputs["entryMcapUsd"] = opts["mcap"]
    if "price" in opts:
        if opts["price"] <= 0:
            raise InputError("price= must be above 0.")
        inputs["entryPriceUsd"] = opts["price"]
    return {"kind": "plan", "inputs": copy.deepcopy(inputs), "title": "Your plan", "scenario": None}
