"""Offline demos for Supply Gap Check (made-up data, no network lookup)."""

DEMO_ORDER = ("all", "some", "most", "missing")
DEMO_BLURB = {
    "all": "a pump.fun-style coin where almost all supply is circulating",
    "some": "a coin with about 15% of supply not circulating yet",
    "most": "a coin with most of its supply not circulating (BIRB-style)",
    "missing": "no circulating supply found, so it could not check",
}


def _rep(symbol, total, circ, mcap, fdv, **kw):
    rep = {
        "mint": kw.get("mint", "DemoMint1111111111111111111111111111111111"), "input": None, "pasted_pair": None,
        "ticker": None, "symbol": symbol, "name": kw.get("name", symbol), "launchpad": kw.get("launchpad"),
        "total": total, "total_basis": "on-chain" if total else None, "chain_supply": total,
        "jup_total": total, "supply_mismatch": kw.get("supply_mismatch", False), "chain_program": "spl-token",
        "circ": circ, "circ_basis": kw.get("circ_basis", "jupiter" if circ is not None else None),
        "mcap": mcap, "fdv": fdv, "notes": kw.get("notes", []),
        "sources": {"jupiter": True, "dexscreener": True, "rpc": True},
        "elapsed_s": 0.0, "cached": False, "demo": True,
    }
    if total and circ is not None and circ <= total:
        rep["not_circ"] = total - circ
        rep["pct"] = (total - circ) / total * 100.0
    else:
        rep["not_circ"] = None
        rep["pct"] = None
    rep["fdv_ratio"] = (fdv / mcap) if (mcap and fdv) else None
    p = rep["pct"]
    rep["verdict"] = "unknown" if p is None else ("all" if p < 5 else ("some" if p <= 30 else "most"))
    return rep


def demo_report(name):
    if name == "all":
        return _rep("DEMOALL", 1_000_000_000, 999_100_000, 250_000, 250_200, launchpad="pump.fun")
    if name == "some":
        return _rep("DEMOSOME", 1_000_000_000, 850_000_000, 8_500_000, 10_000_000)
    if name == "most":
        return _rep("DEMOMOST", 1_000_000_000, 285_000_000, 27_500_000, 96_500_000)
    if name == "missing":
        return _rep("DEMONONE", 1_000_000_000, None, None, None, circ_basis=None)
    raise KeyError(name)
