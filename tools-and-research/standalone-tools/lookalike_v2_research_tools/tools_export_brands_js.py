#!/usr/bin/env python3
"""Export the Phase 11A brand list / confusables / benign list as a JS snippet for the extension.
Keeps the extension's data in sync with lookalike_v2.py. Prints to stdout."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lookalike_v2 as L

def js(o):
    return json.dumps(o, ensure_ascii=False, indent=2)

brands = []
for b in L.BRANDS:
    e = {"brand": b["brand"], "officialDomains": list(b["official"]) + list(b.get("extra_official", [])), "tokens": b["tokens"]}
    if b.get("weak"):
        e["weak"] = b["weak"]
    g = b.get("guard_prefix", []) + b.get("guard_suffix", [])
    if g:
        e["guard"] = g
    brands.append(e)

conf = dict(L.CONFUSABLES)
leet = dict(L.LEET)
print("// ---- BEGIN generated from phase11a_lookalike/lookalike_v2.py by tools_export_brands_js.py ----")
print("export const V2_BRANDS = " + js(brands) + ";")
print("export const V2_CONFUSABLES = Object.freeze(" + js(conf) + ");")
print("export const V2_LEET = Object.freeze(" + js(leet) + ");")
print("export const V2_BENIGN_DOMAINS = new Set(" + js(sorted(L.BENIGN_DOMAINS)) + ");")
print("export const V2_BAIT_WORDS = " + js(L.BAIT_WORDS) + ";")
print("export const V2_STRONG_BAIT = " + js(L.STRONG_BAIT) + ";")
print("export const V2_RISKY_TLDS = new Set(" + js(sorted(L.RISKY_TLDS)) + ");")
print("export const V2_MULTI_SUFFIXES = new Set(" + js(sorted(L.MULTI_SUFFIXES)) + ");")
print("// ---- END generated ----")
