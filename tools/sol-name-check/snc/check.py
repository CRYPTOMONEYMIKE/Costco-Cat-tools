"""sol-name-check: main API.

    from snc import check
    result = check("bonfida.sol")      # name -> wallet + lookalike check
    result = check("<wallet address>")  # reverse -> primary .sol name
"""
from . import rpc as RPC
from .lookalike import variants
from .resolve import parse_input, resolve_many, reverse_wallet

MAX_LOOKALIKES = 36


def _lookalikes(domain, base_address, accounts_fn=None):
    cands = variants(domain, MAX_LOOKALIKES)
    if not cands:
        return {"checked": 0, "registered": [], "different": [], "same": [], "unresolved": [], "error": None}
    try:
        results = resolve_many([c for c, _ in cands], accounts_fn=accounts_fn)
    except RPC.RpcError as e:
        return {"checked": 0, "registered": [], "different": [], "same": [], "unresolved": [], "error": str(e)}
    info = {"checked": len(cands), "registered": [], "different": [], "same": [], "unresolved": [], "error": None}
    for (cand, why), r in zip(cands, results, strict=True):
        if not r["registered"]:
            continue
        item = {"name": cand, "why": why, "address": r["address"], "status": r["status"], "via": r["via"]}
        info["registered"].append(item)
        if r["status"] != "resolved" or not r["address"]:
            info["unresolved"].append(item)
        elif base_address and r["address"] == base_address:
            info["same"].append(item)
        else:
            info["different"].append(item)
    return info


def check(text, lookalikes=True, accounts_fn=None):
    """Check a .sol/.sns name or a wallet address. Never raises for bad input or RPC failure."""
    p = parse_input(text)
    res = {"ok": False, "kind": p["kind"], "input": p.get("input", "")}
    if p["kind"] == "invalid":
        res["reason"] = p["reason"]
        return res
    if p["kind"] == "wallet":
        res["wallet"] = p["wallet"]
        try:
            rev = reverse_wallet(p["wallet"], accounts_fn=accounts_fn)
        except RPC.RpcError as e:
            res.update(kind="wallet", status="error", error=str(e))
            return res
        res.update(ok=True, status=rev["status"], primary=rev["primary"], stale=rev["stale"], notes=rev["notes"])
        if rev["status"] == "ok" and rev["primary"] and lookalikes:
            # resolve the primary name to confirm where it pays, and check its lookalikes
            try:
                pr = resolve_many([rev["primary"]], accounts_fn=accounts_fn)[0]
                res["primary_resolution"] = pr
                res["lookalikes"] = _lookalikes(rev["primary"], pr.get("address"), accounts_fn)
            except RPC.RpcError as e:
                res["lookalikes"] = {"error": str(e), "checked": 0, "different": [], "same": [], "registered": [], "unresolved": []}
        return res
    domain = p["domain"]
    res.update(domain=domain, tld=p["tld"], display=domain + ".sol", is_sub=p["is_sub"])
    try:
        r = resolve_many([domain], accounts_fn=accounts_fn)[0]
    except RPC.RpcError as e:
        res.update(status="error", error=str(e))
        return res
    res.update(ok=True, status=r["status"], address=r["address"], via=r["via"], registered=r["registered"],
               registry_owner=r["registry_owner"], tokenized=r["tokenized"], off_curve=r["off_curve"],
               domain_key=r["domain_key"], notes=list(r["notes"]))
    if lookalikes:
        res["lookalikes"] = _lookalikes(domain, r["address"] if r["status"] == "resolved" else None, accounts_fn)
    return res
