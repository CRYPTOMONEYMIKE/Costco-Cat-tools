"""Wallet address format, burn-address and address-poisoning visual diff checker (offline)."""
import re

from .safety import b58decode, clean_text

BURN_ADDRESSES = {
    "0x0000000000000000000000000000000000000000": "EVM zero / burn address",
    "0x000000000000000000000000000000000000dead": "EVM dead (burn) address",
    "11111111111111111111111111111111": "Solana System Program (not a person's wallet; tokens sent here are lost)",
    "1nc1nerator11111111111111111111111111111111": "Solana incinerator (burn) address",
}
KNOWN_PROGRAMS = {
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA": "SPL Token Program",
    "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb": "SPL Token-2022 Program",
    "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL": "Associated Token Program",
}


def classify(tok):
    t = (tok or "").strip()
    if re.fullmatch(r"0x[0-9a-fA-F]{40}", t):
        body = t[2:]
        mixed = any(c.islower() for c in body if c.isalpha()) and any(c.isupper() for c in body if c.isalpha())
        return {"chain": "EVM", "address": t, "valid": True, "mixed_case": mixed}
    if re.fullmatch(r"0x[0-9a-fA-F]+", t):
        return {"chain": "EVM", "address": t, "valid": False,
                "problem": "An EVM address is 0x + 40 hex characters; this one has %d." % (len(t) - 2)}
    if re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", t):
        raw = b58decode(t)
        if raw is not None and len(raw) == 32:
            return {"chain": "Solana", "address": t, "valid": True}
        return {"chain": "Solana", "address": t, "valid": False,
                "problem": "Looks like a Solana address but does not decode to 32 bytes."}
    if re.fullmatch(r"[0-9A-Za-z]{20,60}", t) and re.search(r"[0OIl]", t) and re.fullmatch(r"[1-9A-HJ-NP-Za-km-z0OIl]{32,44}", t):
        return {"chain": "Solana", "address": t, "valid": False,
                "problem": "Contains characters Solana addresses never use (0, O, I or l)."}
    return {"chain": None, "address": t, "valid": False, "problem": "Not a recognizable Solana or EVM address."}


def _norm(a):
    return a["address"].lower() if a["chain"] == "EVM" else a["address"]


def compare(a, b):
    """Visual diff between two classified valid addresses."""
    if a["chain"] != b["chain"]:
        return {"same": False, "different_chains": True, "poisoning": False}
    x, y = _norm(a), _norm(b)
    if x == y:
        case_only = a["address"] != b["address"]
        return {"same": True, "case_only": case_only, "poisoning": False}
    p = 0
    while p < len(x) and p < len(y) and x[p] == y[p]:
        p += 1
    s = 0
    while s < len(x) - p and s < len(y) - p and x[len(x) - 1 - s] == y[len(y) - 1 - s]:
        s += 1
    strip = 2 if a["chain"] == "EVM" else 0
    pre = max(0, p - strip)
    diff_positions = [i for i in range(min(len(x), len(y))) if x[i] != y[i]]
    middle_changes = len(diff_positions)
    return {"same": False, "prefix": pre, "suffix": s, "middle_changes": middle_changes,
            "poisoning": pre >= 3 and s >= 3}


def visual(a, b):
    """Two-line visual diff marking differing characters with '^'."""
    x = a["address"]
    y = b["address"]
    xn = x.lower() if a["chain"] == "EVM" else x
    yn = y.lower() if b["chain"] == "EVM" else y
    marks = "".join(" " if i < len(yn) and xn[i] == yn[i] else "^" for i in range(len(xn)))
    if len(yn) > len(xn):
        marks += "^" * (len(yn) - len(xn))
    marks2 = "".join(" " if i < len(xn) and xn[i] == yn[i] else "^" for i in range(len(yn)))
    return x, marks, y, marks2


def check_address(addr, vs=None):
    res = {"level": "ok", "addresses": [], "comparison": None, "flags": [], "warn": [], "notes": []}
    a = classify(addr)
    res["addresses"].append(_describe(a, res))
    if vs is not None:
        b = classify(vs)
        res["addresses"].append(_describe(b, res))
        if a["valid"] and b["valid"]:
            c = compare(a, b)
            res["comparison"] = c
            if c.get("different_chains"):
                res["notes"].append("These are addresses on different chains (%s vs %s)." % (a["chain"], b["chain"]))
            elif c["same"]:
                if c.get("case_only"):
                    res["notes"].append("Same address; only the letter case differs (EVM checksum letter case does not change the address).")
                else:
                    res["notes"].append("The two addresses are exactly the same.")
            elif c["poisoning"]:
                res["level"] = "danger"
                res["flags"].append("Address poisoning pattern: the first %d and last %d characters match, but the middle is "
                                    "different (%d position(s) changed). Scammers plant lookalike addresses in your "
                                    "transaction history. Always compare the WHOLE address." % (c["prefix"], c["suffix"], c["middle_changes"]))
            else:
                res["notes"].append("The addresses are different (matching start: %d, matching end: %d). Always compare the "
                                    "whole address, not just the start and end." % (c["prefix"], c["suffix"]))
    if any(not d["valid"] for d in res["addresses"]):
        if res["level"] == "ok":
            res["level"] = "caution"
    elif any(d.get("burn") for d in res["addresses"]) and res["level"] == "ok":
        res["level"] = "caution"
    return res


def _describe(a, res):
    d = {"chain": a["chain"], "address": clean_text(a["address"], 80), "valid": a["valid"]}
    if not a["valid"]:
        d["problem"] = a.get("problem")
        res["warn"].append("%s: %s" % (clean_text(a["address"], 60), a.get("problem")))
        return d
    key = a["address"].lower() if a["chain"] == "EVM" else a["address"]
    if key in BURN_ADDRESSES:
        d["burn"] = True
        res["warn"].append("%s is a %s. Anything sent there is gone forever." % (a["address"], BURN_ADDRESSES[key]))
    if a["address"] in KNOWN_PROGRAMS:
        d["program"] = KNOWN_PROGRAMS[a["address"]]
        res["notes"].append("%s is the %s, not a person's wallet." % (a["address"], KNOWN_PROGRAMS[a["address"]]))
    if a["chain"] == "EVM" and a.get("mixed_case"):
        d["mixed_case"] = True
        res["notes"].append("Mixed upper/lower case letters are the EVM checksum style; compare letters carefully.")
    res["notes"].append("%s address, format looks valid. A valid format does NOT mean it is safe or belongs to who you think."
                        % a["chain"])
    return d
