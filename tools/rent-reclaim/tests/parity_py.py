"""Run the Python port on the parity fixtures and compare with the web TypeScript reference output."""
import json
import math
import os
import subprocess  # nosec B404 - runs the local Node reference generator for parity
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from parity_cases import build  # noqa: E402
from rrec import demos, net, phishing, price, rent, scan, secret_guard, summary  # noqa: E402
from rrec.jsnum import format_usd  # noqa: E402

REF = os.path.join(ROOT, "reference")
POCKET = "https://solana.api.pocket.network"
MAINNET = "https://api.mainnet-beta.solana.com"


def _str_big(obj):
    if isinstance(obj, dict):
        return {k: (str(v) if k == "rawAmount" and isinstance(v, int) else _str_big(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_str_big(v) for v in obj]
    return obj


def plain(obj):
    return json.loads(json.dumps(_str_big(obj), default=str))


def norm(obj):
    """Normalize numbers so 1 and 1.0 compare equal, and NaN compares equal."""
    if isinstance(obj, dict):
        return {k: norm(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [norm(v) for v in obj]
    if isinstance(obj, bool) or obj is None or isinstance(obj, str):
        return obj
    if isinstance(obj, (int, float)):
        if isinstance(obj, float) and math.isnan(obj):
            return "NaN"
        return float(obj)
    return obj


def main():
    fixtures = build()
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(fixtures, f)
        path = f.name
    try:
        proc = subprocess.run(["node", "--no-warnings", "--import", os.path.join(REF, "hooks", "register.mjs"),  # nosec B603 B607  # noqa: S603 S607 - local Node reference generator
                               os.path.join(HERE, "parity_ref.mjs"), path], capture_output=True, text=True,
                              timeout=300, check=True)
    finally:
        os.unlink(path)
    ref = json.loads(proc.stdout)
    checks = 0
    mismatches = []

    def cmp(label, got, want):
        nonlocal checks
        checks += 1
        if norm(plain(got)) != norm(want):
            mismatches.append((label, plain(got), want))

    for i, c in enumerate(fixtures["reports"]):
        rep = rent.build_rent_report(c["accounts"], c["solUsd"], c["prices"])
        want = ref["reports"][i]
        cmp("report %d" % i, rep, want["report"])
        cmp("summary %d" % i, summary.build_summary(rep), want["summary"])
        cmp("summary demo %d" % i, summary.build_summary(rep, "Demo Name"), want["summaryDemo"])
        cmp("sol6 %d" % i, rent.format_sol(rep["recoverableLamports"], 6), want["sol6"])
        cmp("sol4 %d" % i, rent.format_sol(rep["recoverableLamports"], 4), want["sol4"])
        cmp("usd %d" % i, format_usd(rep["recoverableUsd"]), want["usd"])
    for i, c in enumerate(fixtures["parsed"]):
        got = [{k: v for k, v in a.items() if k not in ("owner", "closeAuthority")}   # Telegram extras
               for a in rent.parse_rpc_token_accounts(c["value"], c["programId"])]
        cmp("parsed %d" % i, got, ref["parsed"][i])
    for i, c in enumerate(fixtures["classified"]):
        cmp("classified %d" % i, rent.classify_account(c["account"], c["prices"]), ref["classified"][i])
    for di, d in enumerate(demos.DEMO_ORDER):
        for pi, usd in enumerate(fixtures["demoPrices"]):
            want = ref["demos"][di][pi]
            rep = demos.demo_report(d, usd)
            cmp("demo %s %s" % (d, usd), rep, want["report"])
            cmp("demo summary %s" % d, summary.build_summary(rep, demos.DEMO_WALLETS[d]["name"]), want["summary"])
            cmp("demo accounts %s" % d, demos.DEMO_WALLETS[d]["accounts"], want["accounts"])
            cmp("demo address %s" % d, demos.DEMO_WALLETS[d]["address"], want["address"])
    for i, s in enumerate(fixtures["secrets"]):
        cmp("secret %d" % i, secret_guard.web_detect_secret(s), ref["secrets"][i])
    for i, u in enumerate(fixtures["urls"]):
        cmp("url %d %r" % (i, u), phishing.check_reclaim_url(u), ref["urls"][i])
    for i, h in enumerate(fixtures["puny"]):
        cmp("puny %d" % i, phishing.decode_host(h), ref["puny"][i])
    for i, p in enumerate(fixtures["solprice"]):
        cmp("solprice %d" % i, price.pick_sol_usdc_price(p), ref["solprice"][i])
    for i, s in enumerate(fixtures["pubkeys"]):
        cmp("pubkey %d" % i, [secret_guard.is_solana_pubkey(s), secret_guard.is_likely_secret_key_base58(s)],
            ref["pubkeys"][i])
    for i, n in enumerate(fixtures["backoff"]):
        cmp("backoff %d" % i, net.backoff_ms(n), ref["backoff"][i])

    def price_transport(routes):
        def tp(url):
            r = routes.get(url)
            if not r or r.get("throw") or r.get("status", 200) != 200:
                raise net.RpcError("fail")
            return r.get("body", {})
        return tp

    for i, c in enumerate(fixtures["solusd"]):
        cmp("solusd %d" % i, price.fetch_sol_usd(price_transport(c["routes"])), ref["solusd"][i])
    for i, c in enumerate(fixtures["mintprices"]):
        cmp("mintprices %d" % i, price.fetch_mint_prices(c["mints"], price_transport(c["routes"])),
            ref["mintprices"][i])

    for i, c in enumerate(fixtures["scans"]):
        routes = c["routes"]

        def transport(method, params, routes=routes):
            last = None
            for upstream in (POCKET, MAINNET):
                r = routes.get(upstream + "|" + method)
                if r is None or r.get("status", 200) != 200:
                    last = net.RpcError("RPC HTTP %s" % (r.get("status", 500) if r else 500))
                    continue
                if r.get("throw"):
                    last = net.RpcError("fetch failed")
                    continue
                body = r.get("body", {})
                if body.get("error"):
                    last = net.RpcError(body["error"].get("message", "RPC error"))
                    continue
                return body.get("result")
            raise last
        want = ref["scans"][i]
        try:
            res = scan.scan_wallet_accounts(c["owner"], transport)
            got = {"ok": True, "res": res}
        except Exception as e:
            got = {"ok": False, "error": str(e)}
        cmp("scan ok %d" % i, got["ok"], want["ok"])
        if want["ok"] and got["ok"]:
            cmp("scan res %d" % i, got["res"], want["res"])
        elif not want["ok"]:
            cmp("scan err %d" % i, got.get("error"), want["error"])

    for label, got, want in mismatches[:15]:
        print("MISMATCH", label)
        print("  py :", json.dumps(got, default=str)[:700])
        print("  web:", json.dumps(want)[:700])
    print("parity checks: %d, mismatches: %d" % (checks, len(mismatches)))
    return 1 if mismatches else 0


if __name__ == "__main__":
    sys.exit(main())
