"""Parse /feemeter arguments into Fee Meter inputs (Telegram).

Forms (order-free):
  /feemeter                                          -> how to use + the 3 approved example traders
  /feemeter small-bag | casual | degen               -> the approved example traders (web v2 presets)
  /feemeter <trade size $> <trades per day> [venue] [options]
  /feemeter 250 4/week phantom                       -> trades per week
  /feemeter degen phantom slip=2                     -> start from an example, then change things
  venue   = jupiter | phantom | metamask | bots | custom   ("where you swap today", default: bots, as in web v2)
  options = pri=<SOL> tip=<SOL> slip=<%> sol=<USD>  cfee=<%> cpri=<SOL> ctip=<SOL> cslip=<%>  (custom venue fees)
"""
import re
import unicodedata

from . import guard
from .presets import inputs_from_preset, preset_by_id

MAX_INPUT_CHARS = 300
MAX_VALUE = 1e12

# Web v2 App.tsx initial state (the small-bag preset is selected on load).
WEB_DEFAULT_PRESET = "small-bag"

PRESET_ALIASES = {"small-bag": "small-bag", "smallbag": "small-bag", "small": "small-bag", "scalper": "small-bag",
                  "casual": "casual", "weekly": "casual", "degen": "degen", "trencher": "degen"}
VENUE_ALIASES = {"jupiter": "jupiter", "jup": "jupiter", "phantom": "phantom", "metamask": "metamask", "mm": "metamask",
                 "bots": "bots", "bot": "bots", "axiom": "bots", "photon": "bots", "bullx": "bots", "trojan": "bots",
                 "custom": "custom"}
DAY_WORDS = {"day", "daily", "perday", "/day", "a-day", "days"}
WEEK_WORDS = {"week", "weekly", "perweek", "/week", "a-week", "weeks"}
OPT_KEYS = {"pri": "priorityFeeSol", "priority": "priorityFeeSol", "tip": "jitoTipSol", "jito": "jitoTipSol",
            "slip": "slippagePct", "slippage": "slippagePct", "sol": "solPriceUsd", "solprice": "solPriceUsd",
            "cfee": "custom.platformFeePct", "cpri": "custom.priorityFeeSol", "ctip": "custom.jitoTipSol",
            "cjito": "custom.jitoTipSol", "cslip": "custom.slippagePct", "size": "tradeSizeUsd",
            "trades": "tradesPerPeriod"}
NUM_RE = re.compile(r"^\$?(\d+(?:\.\d+)?|\.\d+)([kmb])?$", re.I)
COUNT_RE = re.compile(r"^(\d+(?:\.\d+)?|\.\d+)(?:x|/(day|week)|per(day|week)|a(day|week)|(daily|weekly))$", re.I)
OPT_RE = re.compile(r"^([a-z]+)=(.+)$", re.I)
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


def parse(raw):
    """Return {"kind": "usage"} | {"kind": "calc", ...} | {"kind": "error", "message": ...} | {"kind": "secret", ...}."""
    text = unicodedata.normalize("NFKC", str(raw or "")).replace("\u00a0", " ").strip()
    if text and guard.looks_like_secret(text):
        return {"kind": "secret", "message": guard.REFUSAL_TEXT}
    if not text or text.lower() in ("help", "?", "how"):
        return {"kind": "usage"}
    if len(text) > MAX_INPUT_CHARS:
        return {"kind": "error", "message": "That is too long for Fee Meter. Use short numbers, e.g. /feemeter 25 5 bots."}
    text = text.replace("$ ", "$").replace("= ", "=")
    tokens = text.replace(",", " ").split() if not re.search(r"\d,\d{3}", text) else text.split()
    try:
        return _parse(tokens)
    except InputError as e:
        return {"kind": "error", "message": str(e)}


def _parse(tokens):
    low = [t.lower().strip(";") for t in tokens]
    preset = None
    venue = None
    freq = None
    size = None
    count = None
    opts = {}
    positional = []
    for lt in low:
        if lt in PRESET_ALIASES:
            if preset is not None:
                raise InputError("Pick one example: small-bag, casual or degen.")
            preset = PRESET_ALIASES[lt]
            continue
        if lt in VENUE_ALIASES:
            if venue is not None:
                raise InputError("Pick one venue: jupiter, phantom, metamask, bots or custom.")
            venue = VENUE_ALIASES[lt]
            continue
        if lt in DAY_WORDS or lt in WEEK_WORDS:
            f = "week" if lt in WEEK_WORDS else "day"
            if freq is not None and freq != f:
                raise InputError("Pick day or week, not both.")
            freq = f
            continue
        m = OPT_RE.match(lt)
        if m:
            key = OPT_KEYS.get(m.group(1))
            if key is None:
                raise InputError("Unknown option. Options: pri= tip= slip= sol= cfee= cpri= ctip= cslip=")
            if key in opts:
                raise InputError("%s was given twice." % m.group(1))
            v = _num(m.group(2).rstrip("%"))
            if v is None:
                raise InputError("%s= needs a number, e.g. %s=1.5." % (m.group(1), m.group(1)))
            opts[key] = v
            continue
        m = COUNT_RE.match(lt)
        if m and not lt.startswith("$"):
            if count is not None:
                raise InputError("The number of trades was given twice.")
            count = float(m.group(1))
            f = m.group(2) or m.group(3) or m.group(4) or m.group(5)
            if f:
                f = "week" if f.lower().startswith("w") else "day"
                if freq is not None and freq != f:
                    raise InputError("Pick day or week, not both.")
                freq = f
            continue
        v = _num(lt)
        if v is not None:
            positional.append(v)
            continue
        raise InputError("I didn't understand one part of that. Try /feemeter 25 5 bots, or /feemeter for examples.")

    if "tradeSizeUsd" in opts:
        if size is not None or positional:
            raise InputError("The trade size was given twice.")
        size = opts.pop("tradeSizeUsd")
    if "tradesPerPeriod" in opts:
        if count is not None:
            raise InputError("The number of trades was given twice.")
        count = opts.pop("tradesPerPeriod")
    if len(positional) > 2 or (len(positional) == 2 and count is not None) or (len(positional) == 1 and count is not None and size is not None):
        raise InputError("Too many numbers. Use: /feemeter <trade size $> <trades per day> [venue].")
    if len(positional) == 2:
        size, count = positional
    elif len(positional) == 1:
        if count is not None:
            size = positional[0]
        elif size is None and preset is None:
            raise InputError("Add how many trades, e.g. /feemeter %s 5 bots (5 trades a day)." % tokens[0])
        else:
            size = positional[0]

    base_preset = preset or WEB_DEFAULT_PRESET
    p = preset_by_id(base_preset)
    inputs = inputs_from_preset(p, 0)
    venue_id = p["venueId"] if preset else "bots"
    if size is not None:
        inputs["tradeSizeUsd"] = size
    if count is not None:
        inputs["tradesPerPeriod"] = count
    if freq is not None:
        inputs["frequencyMode"] = freq
    if venue is not None:
        venue_id = venue
    for key, v in opts.items():
        if key.startswith("custom."):
            inputs["custom"][key.split(".", 1)[1]] = v
            if venue is None and preset is None:
                venue_id = "custom"
        else:
            inputs[key] = v
    for v in [inputs["tradeSizeUsd"], inputs["tradesPerPeriod"], inputs["priorityFeeSol"], inputs["jitoTipSol"],
              inputs["slippagePct"], inputs["solPriceUsd"]] + list(inputs["custom"].values()):
        if v > MAX_VALUE:
            raise InputError("One of those numbers is too big for Fee Meter.")
    sol_typed = "solPriceUsd" in opts
    title = p["label"] if preset and size is None and count is None else None
    return {"kind": "calc", "inputs": inputs, "venueId": venue_id, "preset": preset, "title": title,
            "solTyped": sol_typed, "customTouched": any(k.startswith("custom.") for k in opts)}
