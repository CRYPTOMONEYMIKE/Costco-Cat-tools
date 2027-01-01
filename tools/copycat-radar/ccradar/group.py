"""Port of src/lib/group.ts."""
from .jsutil import js_trim


def group_by_creator(tokens):
    groups = {}
    for token in tokens:
        rug = token.get("rug")
        creator = rug.get("creator") if isinstance(rug, dict) else None
        creator = js_trim(creator) if isinstance(creator, str) else None
        if not creator:
            continue
        danger = bool(rug.get("dangerFlag") or rug.get("insiderFlag"))
        existing = groups.get(creator)
        if existing is None:
            groups[creator] = {"creator": creator, "mints": [token["mint"]], "symbols": [token["symbol"]],
                               "serial": False, "danger": danger}
            continue
        if token["mint"] not in existing["mints"]:
            existing["mints"].append(token["mint"])
            existing["symbols"].append(token["symbol"])
        existing["danger"] = existing["danger"] or danger
    out = []
    for g in groups.values():
        g = dict(g)
        g["serial"] = len(g["mints"]) >= 2
        out.append(g)
    # JS sort is stable; key: Number(b.serial) - Number(a.serial) || b.mints.length - a.mints.length
    out.sort(key=lambda g: (-int(g["serial"]), -len(g["mints"])))
    return out


def serial_creator_groups(tokens):
    return [g for g in group_by_creator(tokens) if g["serial"]]
