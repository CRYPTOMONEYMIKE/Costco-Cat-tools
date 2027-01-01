"""Run the Python port on the parity fixtures and compare with the web TypeScript reference output."""
import json
import os
import subprocess  # nosec B404 - runs the local Node reference generator for parity
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from parity_cases import build  # noqa: E402
from wradar import demos, evm_parse, net, score, solana_parse  # noqa: E402
from wradar.secret_guard import EVM_ADDRESS_RE, is_solana_public_key, web_detect_secret  # noqa: E402
from wradar import scan  # noqa: E402

REF = os.path.join(ROOT, "reference")


def web_detect(s):
    sec = web_detect_secret(s)
    if sec:
        return {"blocked": True, "kind": "seed_phrase" if sec == "seed" else "private_key"}
    a = s.strip()
    if not a:
        return {"blocked": False, "kind": "invalid", "address": a}
    if EVM_ADDRESS_RE.match(a):
        return {"blocked": False, "kind": "evm", "address": a.lower()}
    if is_solana_public_key(a):
        return {"blocked": False, "kind": "solana", "address": a}
    return {"blocked": False, "kind": "invalid", "address": a}


class FakeTransport:
    """Same routing rules as parity_ref.mjs fakeFetch."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def _route(self, url, method=None, program=None):
        for r in self.routes:
            if r.get("url") and not url.startswith(r["url"]):
                continue
            if r.get("method") and method != r["method"]:
                continue
            if r.get("programId") and program != r["programId"]:
                continue
            if r.get("throw"):
                raise net.LookupError_(r["throw"], "timeout" if "timeout" in r["throw"] else None)
            st = r.get("status", 200)
            if st != 200:
                raise net.LookupError_("HTTP %s" % st, None, st)
            return r.get("body", {})
        raise net.LookupError_("HTTP 500", None, 500)

    def rpc(self, endpoint, method, params):
        self.calls.append((endpoint, method))
        body = self._route(endpoint, method, params[1].get("programId") if method == "getTokenAccountsByOwner" else None)
        if isinstance(body, dict) and body.get("error"):
            raise net.LookupError_("rpc error", "upstream")
        return body.get("result") if isinstance(body, dict) else None

    def goplus(self, chain_id, address):
        self.calls.append(("goplus", chain_id))
        return self._route(net.goplus_url(chain_id, address))


def strip(o):
    """Drop Telegram-only additions before comparing."""
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k not in ("tokenAccountCount", "approvalCount")}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o


def norm(o):
    return json.loads(json.dumps(o, ensure_ascii=False))


def main():
    inputs = build()
    tmp = tempfile.mkdtemp(prefix="wradar_parity_")
    ip, op = os.path.join(tmp, "in.json"), os.path.join(tmp, "out.json")
    with open(ip, "w") as f:
        json.dump(inputs, f)
    subprocess.run(["node", "--experimental-strip-types", "--import", "./tests/register.mjs",  # noqa: S603,S607  # nosec
                    os.path.join(HERE, "parity_ref.mjs"), ip, op], cwd=REF, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with open(op) as f:
        ref = json.load(f)

    mism = []
    items = 0

    def cmp(label, a, b):
        nonlocal items
        items += 1
        if norm(a) != norm(b):
            mism.append((label, norm(a), norm(b)))

    for i, (s, r) in enumerate(zip(inputs["detect"], ref["detect"], strict=True)):
        d = web_detect(s)
        rd = {k: v for k, v in r["det"].items() if k in ("blocked", "kind", "address")}
        cmp("detect %d" % i, d, rd)
    for n, r in zip(inputs["grades"], ref["grades"], strict=True):
        cmp("grade %s" % n, score.grade_for_score(n), r)
    for a, r in zip(inputs["unlimited"], ref["unlimited"], strict=True):
        cmp("unlimited %r" % a, score.is_unlimited_amount(a), r)
    for f, r in zip(inputs["scores"], ref["scores"], strict=True):
        cmp("score", score.score_findings(f), r)
    for d, r in zip(demos.DEMO_PRESETS.values(), ref["demos"], strict=True):
        cmp("demo " + d["id"], strip(d["result"]), r["result"])
    for (msg, st), r in zip(inputs["classify"], ref["classify"], strict=True):
        s, m = net.classify_lookup_error(Exception(msg), st)
        cmp("classify %s %s" % (msg, st), {"status": s, "message": m}, r)

    for i, (c, r) in enumerate(zip(inputs["solana"], ref["solana"], strict=True)):
        accounts = solana_parse.parse_token_accounts(c["spl"], c["owner"]) + solana_parse.parse_token_accounts(c["t22"], c["owner"])
        mints = {}
        for mint, v in c["mints"].items():
            p = solana_parse.parse_mint_account(mint, v)
            if p:
                mints[mint] = p
        cmp("sol accounts %d" % i, accounts, r["accounts"])
        parsed = solana_parse.findings_from_solana_accounts(c["owner"], accounts, mints)
        # labels are cleaned in the port; compare ids/severities and receipts, and text when no label needed cleaning
        own_ids = set()
        for a in accounts:
            mi = mints.get(a["mint"]) or {}
            if mi.get("permanentDelegate") == c["owner"]:
                own_ids.add("sol-perm-" + a["mint"])
            if mi.get("mintCloseAuthority") == c["owner"]:
                own_ids.add("sol-mint-close-" + a["mint"])
        pf = [{k: f[k] for k in ("id", "severity")} for f in parsed["findings"]]
        # Documented fix: an authority that is the wallet itself is "info" in the port; compare as the web severity.
        pf = [dict(x, severity=("danger" if x["id"].startswith("sol-perm-") else "caution"))
              if x["id"] in own_ids and x["severity"] == "info" else x for x in pf]
        rf = [{k: f[k] for k in ("id", "severity")} for f in r["parsed"]["findings"]]
        cmp("sol findings %d" % i, pf, rf)
        cmp("sol notes %d" % i, [parsed["emptyReclaimableCount"], parsed["notes"]],
            [r["parsed"]["emptyReclaimableCount"], r["parsed"]["notes"]])
        scored = score.apply_score({"findings": parsed["findings"]})
        web_equiv = [dict(f, severity=("danger" if f["id"].startswith("sol-perm-") else "caution"))
                     if f["id"] in own_ids and f["severity"] == "info" else f for f in parsed["findings"]]
        scored = score.apply_score({"findings": web_equiv})
        cmp("sol score %d" % i, [scored["score"], scored["grade"], scored["riskyDelegateCount"]],
            [r["scored"]["score"], r["scored"]["grade"], r["scored"]["riskyDelegateCount"]])

    for i, (p, r) in enumerate(zip(inputs["evm"], ref["evm"], strict=True)):
        approvals = evm_parse.parse_goplus_approvals(p)
        cmp("evm approvals %d" % i, approvals, r["approvals"])
        f = evm_parse.findings_from_evm_approvals(approvals)
        cmp("evm findings %d" % i, [{k: x[k] for k in ("id", "severity")} for x in f],
            [{k: x[k] for k in ("id", "severity")} for x in r["findings"]])
        scored = score.apply_score({"findings": f})
        rs = score.apply_score({"findings": r["findings"]})
        cmp("evm score %d" % i, scored["riskyApprovalCount"], rs["riskyApprovalCount"])

    for i, (c, r) in enumerate(zip(inputs["scanSol"], ref["scanSol"], strict=True)):
        out = scan.scan_solana_wallet(c["owner"], transport=FakeTransport(c["routes"]), endpoints=c["endpoints"])
        if out.get("ok") and r.get("ok"):
            a, b = strip(out["result"]), dict(r["result"])
            # Documented fix: own-wallet authorities are info (-1) instead of danger/caution; undo for comparison.
            bump = 0
            for f in a["findings"]:
                if f["severity"] == "info" and "your own wallet" in f.get("title", ""):
                    bump += 21 if f["id"].startswith("sol-perm-") else 9
            if bump:
                a = dict(a, score=max(0, a["score"] - bump))
                a["grade"] = score.grade_for_score(a["score"])
            # partial notes added by the port are allowed; compare core fields
            cmp("scanSol %d" % i, [a["score"], a["grade"], a["riskyDelegateCount"], a["emptyReclaimableCount"],
                                   [x["id"] for x in a["findings"]], a["provider"]],
                [b["score"], b["grade"], b["riskyDelegateCount"], b["emptyReclaimableCount"],
                 [x["id"] for x in b["findings"]], b["provider"]])
            if b["status"] == "partial":
                cmp("scanSol partial %d" % i, a["status"], "partial")
        else:
            cmp("scanSol fail %d" % i, [out.get("ok"), out.get("status")], [r.get("ok"), r.get("status")])

    for i, (c, r) in enumerate(zip(inputs["scanEvm"], ref["scanEvm"], strict=True)):
        out = scan.scan_evm_wallet(c["address"], c["chainId"], transport=FakeTransport(c["routes"]))
        if out.get("ok") and r.get("ok"):
            a, b = strip(out["result"]), r["result"]
            cmp("scanEvm %d" % i, [a["score"], a["grade"], a["riskyApprovalCount"], [x["id"] for x in a["findings"]],
                                   a["chainLabel"], a["notes"]],
                [b["score"], b["grade"], b["riskyApprovalCount"], [x["id"] for x in b["findings"]],
                 b["chainLabel"], b["notes"]])
        elif isinstance(c["routes"][0].get("body"), dict) and c["routes"][0]["body"].get("code") == 4029:
            # Documented fix: GoPlus code 4029 (too many requests) is reported as rate_limit, not upstream.
            cmp("scanEvm 4029 fix %d" % i, [out.get("status"), r.get("status")], ["rate_limit", "upstream"])
        else:
            cmp("scanEvm fail %d" % i, [out.get("ok"), out.get("status")], [r.get("ok"), r.get("status")])

    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    for m in mism[:10]:
        print("MISMATCH", json.dumps(m, ensure_ascii=False)[:600])
    print("parity checks: %d, mismatches: %d" % (items, len(mism)))
    return 1 if mism else 0


if __name__ == "__main__":
    sys.exit(main())
