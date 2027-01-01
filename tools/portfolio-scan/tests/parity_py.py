"""Run the Python port on the parity fixtures and compare with the v3 web TypeScript reference output."""
import json
import math
import os
import subprocess  # nosec B404 - runs the local Node reference generator for parity
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from parity_cases import SPL, T22, build  # noqa: E402
from pscan import dexscreener as DEX  # noqa: E402
from pscan import dust as DUST  # noqa: E402
from pscan import market_load as ML  # noqa: E402
from pscan import presets as PRE  # noqa: E402
from pscan import risk as RISK  # noqa: E402
from pscan import rpc as RPC  # noqa: E402
from pscan import rugcheck as RUG  # noqa: E402
from pscan import scan as SCAN  # noqa: E402
from pscan import score as SCORE  # noqa: E402
from pscan import stop_guard as SG  # noqa: E402
from pscan import summary as SUM  # noqa: E402
from pscan.base58 import is_base58, is_solana_public_key  # noqa: E402
from pscan.errors import ScanHttpError  # noqa: E402
from pscan.jsnum import format_pct, format_usd_portfolio  # noqa: E402

STAMP = "2026-12-25T20:00:00.000Z"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"


def norm(obj):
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


def drop_undef(obj, keys):
    """JSON.stringify drops undefined values; drop keys the TS object never sets."""
    return obj


def mk_err(e):
    if e["kind"] == "429":
        return ScanHttpError("rate", 429)
    if e["kind"] == "typeerror":
        return TypeError("fetch failed")
    return ScanHttpError("fail", e.get("status", 500))


def lookup_from(script):
    calls = []
    state = {"i": 0}

    def fn(mints):
        calls.append(list(mints))
        step = script[min(state["i"], len(script) - 1)]
        state["i"] += 1
        if step and step.get("error"):
            raise mk_err(step["error"])
        return step["payload"] if step else []
    return fn, calls


def main():
    fx = build()
    path = os.path.join(HERE, ".parity_fx.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(fx, f)
    proc = subprocess.run(["node", "--no-warnings", "--import", os.path.join(ROOT, "reference", "hooks", "register.mjs"),  # nosec B603 B607  # noqa: S603 S607
                           os.path.join(HERE, "parity_ref.mjs"), path], capture_output=True, text=True,
                          timeout=300, check=True)
    ref = json.loads(proc.stdout)
    checks = [0]
    mismatches = []

    def cmp(label, got, want):
        checks[0] += 1
        if norm(json.loads(json.dumps(got))) != norm(want):
            mismatches.append((label, got, want))

    for i, s in enumerate(fx["pubkeys"]):
        cmp("pubkey %d" % i, [is_solana_public_key(s), is_base58(s)], ref["pubkeys"][i][:2])
        cmp("partial %d" % i, SG.is_partial_public_address(s), ref["partial"][i])
    for i, c in enumerate(fx["dust"]):
        cmp("dust %d" % i, DUST.filter_dust_and_cap(c["holdings"], c["max"]), ref["dust"][i])
    for i, h in enumerate(fx["isdust"]):
        cmp("isdust %d" % i, [DUST.is_dust_holding(h), DUST.is_spam_like(h), DUST.is_zero_balance(h["amount"]),
                              DUST.holding_value_usd(h["amount"], h["priceUsd"])], ref["isdust"][i])
    for i, c in enumerate(fx["dexbatch"]):
        cmp("dexbatch %d" % i, [[k, v] for k, v in DEX.map_dexscreener_batch(c["mints"], c["payload"]).items()],
            ref["dexbatch"][i])
        cmp("dexsingle %d" % i, DEX.map_dexscreener_single(c["mints"][0], c["payload"]), ref["dexsingle"][i])
    for i, m in enumerate(fx["chunks"]):
        cmp("chunks %d" % i, DEX.chunk_mints(m), ref["chunks"][i])
    for i, c in enumerate(fx["rug"]):
        cmp("rug %d" % i, RUG.map_rugcheck_report(c["mint"], c["report"]), ref["rug"][i])
    for i, c in enumerate(fx["risk"]):
        cmp("risk %d" % i, RISK.classify_holding(c["holding"], c["market"], c["rug"]), ref["risk"][i])
    for i, toks in enumerate(fx["score"]):
        ex = SCORE.compute_exposure(toks)
        lives = SCORE.compute_lives_left(toks, ex)
        grade = SCORE.grade_from_lives(lives, ex)
        cmp("score %d" % i, {"exposure": ex, "lives": lives, "grade": grade, "var": SCORE.value_at_risk_pct(ex),
                             "priorities": SCORE.build_priorities(toks),
                             "summary": SCORE.build_kid_summary(lives, grade, ex, toks),
                             "top": SCORE.top_risk_flags(toks)}, ref["score"][i])
    for i, v in enumerate(fx["fmt"]):
        cmp("fmt %d" % i, [format_usd_portfolio(v), format_pct(v if v is not None else 0)], ref["fmt"][i])
    for i, p in enumerate(PRE.DEMO_PRESETS):
        r = PRE.scan_demo_preset(p["id"], STAMP)
        cmp("demo %d" % i, {"result": r, "text": SUM.build_plain_text_summary(r)}, ref["demos"][i])
    for i, a in enumerate(fx["amounts"]):
        cmp("amount %d" % i, RPC.token_amount_to_ui(a), ref["amounts"][i])
    for i, s in enumerate(fx["stamps"]):
        cmp("stamp %d" % i, SUM.format_utc_stamp(s), ref["stamps"][i])
    for i, s in enumerate(fx["secrets"]):
        cmp("secret %d" % i, SG.inspect_secret_input(s), ref["secrets"][i])
    for i, c in enumerate(fx["retry"]):
        markets = dict(c["markets"])
        fn, calls = lookup_from(c["script"])
        res = ML.retry_unresolved_markets(c["mints"], markets, fn)
        cmp("retry %d" % i, {"res": res, "markets": [[k, v] for k, v in markets.items()], "calls": calls,
                             "unpriced": ML.count_unpriced_kept([{"mint": m} for m in c["mints"]], markets)},
            ref["retry"][i])
    for i, c in enumerate(fx["initial"]):
        fn, calls = lookup_from(c["script"])
        res = ML.load_initial_markets(c["mints"], fn)
        cmp("initial %d" % i, {"markets": [[k, v] for k, v in res["markets"].items()],
                               "rateLimited": res["rateLimited"], "calls": calls}, ref["initial"][i])
    for i, c in enumerate(fx["select"]):
        cmp("select %d" % i, ML.select_retry_mints(c["holdings"], dict(c["markets"]), c["max"]), ref["select"][i])

    for i, c in enumerate(fx["scans"]):
        calls = []

        def rpc_holdings(wallet, c=c, calls=calls):
            from pscan.base58 import is_solana_public_key as ok
            if not ok(wallet):
                raise ValueError("Enter a valid public Solana wallet address.")
            res = []
            for key, method in (("getBalance", "getBalance"), ("getTokenAccountsByOwner|" + SPL, "getTokenAccountsByOwner"),
                                ("getTokenAccountsByOwner|" + T22, "getTokenAccountsByOwner")):
                calls.append(["RPC", method])
                r = c["rpc"].get(key)
                if not r:
                    raise ScanHttpError("RPC request failed (500).", 500)
                if r.get("error"):
                    st = r.get("status", 500)
                    raise ScanHttpError("RPC request failed (%d)." % st, st)
                res.append(r["result"])
            return RPC.holdings_from_rpc(wallet, res[0], res[1], res[2])

        def dex(mints, c=c, calls=calls):
            calls.append(["DEX", ",".join(mints)])
            if c.get("dexError"):
                raise ScanHttpError("Request failed (%d)." % c["dexError"], c["dexError"])
            pairs = [p for p in c.get("pairs", []) if (p.get("baseToken") or {}).get("address") in mints
                     or (p.get("quoteToken") or {}).get("address") in mints]
            if c.get("dexOmitMissing") and len(mints) > 1:
                pairs = [p for p in pairs if (p.get("baseToken") or {}).get("address") not in c.get("omitFromBatch", [])]
            if c.get("dexEmptySingle") and len(mints) == 1 and mints[0] in c.get("emptySingle", []):
                return []
            return pairs

        def rug(mint, c=c, calls=calls):
            calls.append(["RUG", mint])
            r = c.get("rug", {}).get(mint)
            if r is None:
                raise ScanHttpError("Request failed (404).", 404)
            return r

        try:
            r = SCAN.scan_live_wallet(c["wallet"], rpc_holdings, dex, rug, STAMP)
            got = {"ok": True, "result": r, "text": SUM.build_plain_text_summary(r)}
        except Exception as e:
            msg = str(e)
            if isinstance(e, ScanHttpError) and e.status == 429 and msg.startswith("RPC request failed"):
                msg = "Solana RPC rate limit reached. Wait a moment and scan again."  # web wording
            got = {"ok": False, "error": msg}
        want = ref["scans"][i]
        cmp("scan %d result" % i, got, {k: v for k, v in want.items() if k != "calls"})
        # Call sets: compare which services were hit (order of parallel RPC calls is not meaningful).
        # The web fetch tries the RugCheck /report then /report/summary URL, and its parallel RPC calls all start;
        # the Python transport does the summary fallback itself. Compare distinct calls: every Python call must be
        # one the web app made, and every mint the web app asked RugCheck about must have been asked by Python.
        py_set = set(map(json.dumps, calls))
        ref_set = set(map(json.dumps, want["calls"]))
        cmp("scan %d calls subset" % i, sorted(py_set - ref_set), [])
        cmp("scan %d rug mints" % i, sorted(c for c in py_set if "RUG" in c), sorted(c for c in ref_set if "RUG" in c))
        cmp("scan %d dex calls" % i, sorted(c for c in py_set if "DEX" in c), sorted(c for c in ref_set if "DEX" in c))

    print("parity checks: %d, mismatches: %d" % (checks[0], len(mismatches)))
    for label, got, want in mismatches[:200]:
        print("MISMATCH", label)
        print("  py :", json.dumps(got)[:700])
        print("  ref:", json.dumps(want)[:700])
    return len(mismatches)


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
