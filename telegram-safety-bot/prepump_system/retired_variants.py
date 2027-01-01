"""Sidecar retirement flags for losing paper-only buy-side exits.

Does not edit frozen configs or ledgers. A rule is retired for an entry when
the entry's t0 is strictly after retired_at. Historical and in-flight (t0 at or
before retired_at) rows still get scored so open trades can close.
"""
import json
from common import CODE, P, parse_iso

CFG_PATH = CODE / "retired_variants.json"

def cfg_path():
    """Use the sidecar in the active PREPUMP_ROOT when present.

    Offline tests set PREPUMP_ROOT to a temp directory with no sidecar so
    synthetic future-dated entries still score. Production uses CODE (the
    same tree as P.root) and applies retirement.
    """
    local = P.root / "retired_variants.json"
    if local.exists():
        return local
    if P.root.resolve() == CODE.resolve():
        return CFG_PATH
    return local

def rcfg():
    path = cfg_path()
    if not path.exists():
        return {"version": "retired-variants-v1", "retired_at": None, "rules": []}
    return json.loads(path.read_text())

def retired_at_ts(cfg=None):
    return parse_iso((cfg or rcfg())["retired_at"])

def retired_names(cfg=None):
    cfg = cfg or rcfg()
    names = set()
    for r in cfg.get("rules") or []:
        names.add(r["name"])
        for a in r.get("aliases") or []:
            names.add(a)
    return names

def is_retired(rule_name, t0=None, cfg=None):
    """True when this rule should not generate a NEW paper trade for this t0."""
    cfg = cfg or rcfg()
    if rule_name not in retired_names(cfg):
        return False
    if t0 is None:
        return True
    cut = retired_at_ts(cfg)
    if cut is None:
        return False
    return float(t0) > cut

def retired_label(rule_name, cfg=None):
    cfg = cfg or rcfg()
    if rule_name not in retired_names(cfg):
        return ""
    return (f"RETIRED for new paper trades after {cfg['retired_at']} "
            "(history kept; reviews still show closed rows).")
