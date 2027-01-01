"""Run the same parity cases through the Python port."""
import copy

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from swc import demos, detector, fixtures as FX, loss_estimate as L, parse_block as P, report_format as RF, scan  # noqa
from swc.base58 import decode_base58  # noqa
from swc.secret_guard import inspect_secret_input, validate_public_input  # noqa

FIX = {"sandwich": FX.make_sandwich_block, "clean": FX.make_clean_block, "arb": FX.make_arb_noise_block,
       "ooo": FX.make_out_of_order_block, "sell": FX.make_sell_sandwich_block, "incomplete": FX.make_incomplete_block}


class MockNet:
    def __init__(self, routes):
        self.routes = copy.deepcopy(routes)
        self.calls = 0

    def _take(self, key):
        q = self.routes.get(key)
        if not q:
            return {"status": 404, "body": {}}
        return q.pop(0) if len(q) > 1 else q[0]

    def __call__(self, url, payload=None, timeout=18):
        self.calls += 1
        if payload is None:
            r = self._take(url)
        else:
            m = payload["method"]
            if m == "getTransaction" and "__tx" in self.routes:
                s = payload["params"][0]
                if s in self.routes.get("__fail", []):
                    return 503, {}
                return 200, {"jsonrpc": "2.0", "id": 1, "result": self.routes["__tx"].get(s)}
            if m == "getBlock" and "__blocks" in self.routes:
                b = self.routes["__blocks"].get(str(payload["params"][0]))
                if not b:
                    return 404, {}
                return 200, {"jsonrpc": "2.0", "id": 1, "result": b}
            r = self._take(m)
        if r.get("throw"):
            raise OSError("network down")
        return r.get("status", 200), r.get("body", {})


def run(cases):
    out = {"fixtures": {k: fn() for k, fn in FIX.items()}}
    out["detect"] = [detector.find_sandwich_in_block(c.get("block") or FIX[c["fixture"]](), c["sig"], c.get("solUsd"))
                     for c in cases["detect"]]
    out["victim"] = [detector.check_victim_against_block(
        None if c.get("block", "x") is None else (c.get("block") or FIX[c["fixture"]]()), c["slot"], c["sig"],
        c.get("fetchFailed", False), c.get("solUsd")) for c in cases["victim"]]
    out["blockHits"] = [detector.find_sandwiches_in_block(c.get("block") or FIX[c["fixture"]](), c.get("mint"),
                                                        c.get("solUsd")) for c in cases["blockHits"]]
    out["legs"] = [P.extract_swap_legs(c["tx"], c.get("trader")) for c in cases["legs"]]
    out["parseTx"] = [P.parse_rpc_transaction(c["raw"], c["index"]) for c in cases["parseTx"]]
    out["parseBlock"] = [P.parse_rpc_block(c["slot"], c["block"]) for c in cases["parseBlock"]]
    out["overall"] = [detector.overall_wallet_status([{"status": s} for s in sts]) for sts in cases["overall"]]
    out["headline"] = [detector.coverage_headline(c[0], c[1]) for c in cases["headline"]]
    out["summary"] = [detector.coverage_summary(c[0], c[1], c[2]) for c in cases["summary"]]
    out["estimate"] = [L.estimate_mev_loss(c[0], c[1]) for c in cases["estimate"]]
    out["sol"] = [L.format_sol(x) for x in cases["sol"]]
    out["usd"] = [L.format_usd(x) for x in cases["usd"]]
    out["hero"] = [L.format_hero_loss(h) for h in cases["hero"]]
    out["row"] = [RF.format_check_row(c) for c in cases["row"]]
    res = []
    for s in cases["secret"]:
        k = inspect_secret_input(s)
        res.append({"blocked": False} if k is None else {"blocked": True, "kind": k, "message": "x"})
    out["secret"] = res
    out["validate"] = [validate_public_input(c[0], c[1]) for c in cases["validate"]]
    out["b58"] = [None if decode_base58(s.strip()) is None else list(decode_base58(s.strip())) for s in cases["b58"]]
    out["poolFilter"] = [scan.pool_scan_token_filter(c[0], c[1]) for c in cases["poolFilter"]]
    out["demos"] = [demos.run_demo(i) for i in ("sandwich", "clean", "partial")]
    scans = []
    for c in cases["scans"]:
        net = MockNet(c["routes"])
        fn = {"wallet": scan.scan_wallet, "transaction": scan.scan_transaction, "pool": scan.scan_pool}[c["mode"]]
        try:
            rep = fn(c["value"], transport=net, gecko=net)
        except Exception as e:  # noqa
            rep = {"error": str(e)}
        scans.append({"report": rep, "calls": net.calls})
    out["scans"] = scans
    return out
