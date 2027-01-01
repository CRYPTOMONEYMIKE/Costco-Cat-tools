"""Parity cases + Python outputs, compared with the bubble-xray web TypeScript reference (parity_ref.mjs)."""
import copy
import json
import math
import os
import random  # nosec B311 - deterministic fixtures only, not security
import subprocess  # nosec B404 - runs the local node reference only
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from bxray import clusters, dexscreener, format as fmt, known_accounts as ka, mint as M, presets, scan, summary, verdict  # noqa: E402
from bxray import web_guard as WG  # noqa: E402

JUP = presets.LIVE_JUP_MINT
USDC = presets.LIVE_USDC_MINT
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
FIXED = "2026-12-23T07:00:00.000Z"


def rnd_addr(rng, n=44):
    return "".join(rng.choice(B58) for _ in range(n))


def build_cases():
    rng = random.Random(20261225)  # noqa: S311  # nosec B311
    secrets = ["", "   ", PHRASE, PHRASE.upper(), "  " + PHRASE + "  ", " ".join(PHRASE.split()[:11]),
               " ".join(["word"] * 15), " ".join(["word"] * 24), " ".join(["word"] * 13), " ".join(["word"] * 21),
               " ".join(["a"] * 12), "word " * 12, "one, two", JUP, USDC, "xprv" + "1" * 10, "ZPRVabc",
               "0x" + "a" * 64, "b" * 64, "c" * 128, "d" * 63, "e" * 65, "ff " * 5,
               "[" + ",".join(["12"] * 64) + "]", "[" + ",".join(["1"] * 31) + "]", "[" + ",".join(["1"] * 32) + "]",
               "[" + ",".join(["256"] * 64) + "]", "[1,2,", '{"secretKey":[' + ",".join(["7"] * 64) + "]}",
               '{"secret_key":[' + ",".join(["7"] * 32) + "]}", '{"publicKey":"abc"}', "[[1,2],[3]]",
               "[" + ",".join(["3"] * 40), '{"secretKey": [' + ",".join(["3"] * 33), "[abc",
               "hello world", "\u00e9\u00e9 " * 12, "my seed phrase", "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"]
    for n in (31, 32, 44, 45, 64, 84, 85, 87, 88, 90, 91):
        secrets.append(rnd_addr(rng, n))
    secrets.append("key: " + rnd_addr(rng, 88))
    secrets.append("[" + ",".join(str(rng.randint(0, 255)) for _ in range(64)) + "]")

    mints = secrets + [JUP, "  " + JUP + " ", "https://solscan.io/token/" + JUP, "https://dexscreener.com/solana/" + USDC,
                       "mint: " + USDC + " please", "abc", "a" * 31, "1" * 32, "O0Il" + "1" * 30, JUP[:-1] + "O",
                       rnd_addr(rng, 32), rnd_addr(rng, 43), "short " + rnd_addr(rng, 40) + " " + rnd_addr(rng, 44)]

    demo_report = presets.get_demo_report()
    labels = []
    for h in demo_report["topHolders"]:
        labels.append([h, demo_report])
    extra_reports = [
        {"mint": "M", "markets": [{"pubkey": "POOL", "marketType": "raydium", "liquidityA": "tA", "liquidityB": "tB", "mintA": "M"}]},
        {"mint": "M", "markets": [{"pubkey": "POOL", "mintB": "M"}]},
        {"mint": "M", "lockers": {"tL": {}}},
        {"mint": "M", "lockers": {"ownL": {}}},
        {"mint": "M", "lockerOwners": ["ownL2"]},
        {"mint": "M", "lockerOwners": {"tL3": 1}},
        {"mint": "M", "lockerOwners": "bad"},
        {"mint": "M", "knownAccounts": {"tK": {"name": "Meteora DLMM", "type": "whatever"}}},
        {"mint": "M", "knownAccounts": {"tC": {"name": "Creator", "type": "CREATOR"}}},
        {"mint": "M", "knownAccounts": {"tC2": {"name": "Dev wallet", "type": "CREATOR"}}},
        {"mint": "M", "knownAccounts": {"tV": {"name": "Vault", "type": "vault"}}},
        None,
    ]
    hs = [{"address": "tA", "owner": "POOL"}, {"address": "POOL", "owner": None}, {"address": "tB"},
          {"address": "tL", "owner": "ownL"}, {"address": "x", "owner": "ownL2"}, {"address": "tL3"},
          {"address": "tK"}, {"address": "tC"}, {"address": "tC2"}, {"address": "tV"},
          {"address": "11111111111111111111111111111111"}, {"address": "q", "owner": "9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM"},
          {"address": "q", "owner": "H8sMJSCQxfKiFTCfDR3DUMLPwcRbM61LGFJ8N4dK3WjS"}, {"address": "zz", "owner": "yy"}]
    for r in extra_reports:
        for h in hs:
            labels.append([h, r])
    label_addr = [[a, r] for a in ["tK", "tC", "POOL", "11111111111111111111111111111111", "tL", "nope",
                                   "1nc1nerator11111111111111111111111111111111"]
                  for r in extra_reports + [demo_report, {"lockers": ["tL"]}]]

    analysis = [[demo_report, presets.get_demo_graph()], [demo_report, []], [demo_report, None],
                [None, None], [{}, []], [{"topHolders": []}, presets.get_demo_graph()],
                [{"topHolders": None}, None]]
    # clusters.test.ts fixture
    holders = [{"address": "tok" + c, "owner": "wal" + c, "pct": p} for c, p in
               zip("ABCDE", [18.2, 9.1, 6.4, 5.0, 4.0], strict=True)]
    holders.insert(5, {"address": "tokPool", "owner": "poolOwner", "pct": 22.0})
    holders.insert(6, {"address": "tokLock", "owner": "lockOwner", "pct": 8.0})
    holders += [{"address": "tok" + c, "owner": "wal" + c, "pct": p} for c, p in zip("FGHI", [3.5, 2.5, 2.0, 1.5], strict=True)]
    rep = {"mint": "Mint1111111111111111111111111111111111111", "token": {"supply": 1_000_000, "decimals": 6},
           "topHolders": holders, "knownAccounts": {"poolOwner": {"name": "Raydium Pool", "type": "AMM"},
                                                    "lockOwner": {"name": "Streamflow Vault", "type": "LOCKER"}}}
    graph = [{"net_id": "main", "nodes": [{"id": "walA"}, {"id": "walB"}, {"id": "walC"}, {"id": "poolOwner"}],
              "links": [{"source": "walA", "target": "walB"}, {"source": "walB", "target": "walC"},
                        {"source": "walC", "target": "poolOwner"}]},
             {"net_id": "side", "nodes": [{"id": "walD"}, {"id": "walE"}], "links": [{"source": "walD", "target": "walE"}]}]
    analysis += [[rep, graph], [dict(rep, lockerOwners={"lockOwner": {"name": "vault"}}), []], [rep, None]]
    g2 = copy.deepcopy(graph)
    g2[0]["links"].append({"source": {"id": "tokA"}, "target": {"id": "walD"}})
    g2[0]["links"].append({"source": "walB", "target": "walB"})
    g2[0]["links"].append({"source": "ghost", "target": "walA"})
    analysis.append([rep, g2])

    # random analyses incl. graph-only nodes, duplicates, odd values
    for _ in range(120):
        n = rng.randint(0, 22)
        hs2 = []
        owners = ["w%d" % i for i in range(14)]
        for i in range(n):
            h = {"address": "t%d" % i, "owner": rng.choice(owners + [None, ""])}
            h["pct"] = rng.choice([rng.random() * 20, 0, rng.randint(0, 5), "3", None])
            if rng.random() < 0.3:
                h["insider"] = rng.choice([True, False, 1])
            if rng.random() < 0.3:
                h["uiAmount"] = rng.choice([rng.random() * 1000, None])
            hs2.append(h)
        if rng.random() < 0.1:
            hs2.append(None)
        r = {"mint": "M", "topHolders": hs2, "token": {"supply": rng.choice([1000, 0, 10**9, None])}}
        if rng.random() < 0.5:
            r["knownAccounts"] = {rng.choice(owners + ["t%d" % j for j in range(n)] or ["x"]):
                                  {"name": rng.choice(["Raydium Pool", "Locker", "Binance", "Creator", "Vault"]),
                                   "type": rng.choice(["AMM", "LOCKER", "EXCHANGE", "CREATOR", "VAULT"])}
                                  for _ in range(rng.randint(0, 3))}
        if rng.random() < 0.3:
            r["markets"] = [{"pubkey": rng.choice(owners), "marketType": rng.choice(["orca", None]),
                             "liquidityA": "t%d" % rng.randint(0, 22), "mintA": "M"}]
        nets = []
        for _k in range(rng.randint(0, 3)):
            ids = [rng.choice(owners + ["t%d" % j for j in range(n)] + ["g%d" % j for j in range(16)]) for _ in range(rng.randint(0, 6))]
            nets.append({"nodes": [{"id": i, "holdings": rng.choice([0, 1, 50, 500, 10**7, None])} for i in ids] +
                                  ([None] if rng.random() < 0.1 else []),
                         "links": [{"source": rng.choice(ids + [{"id": rng.choice(ids)}]) if ids else "x",
                                    "target": rng.choice(ids) if ids else "y"} for _ in range(rng.randint(0, 6))]})
        analysis.append([r, nets if rng.random() < 0.9 else {"bad": 1}])

    dex = []
    dd = presets.get_demo_dex()
    dex += [[dd, presets.DEMO_BUNDLE_MINT], [dd, JUP], [dd, "none"], [None, JUP], [{}, JUP], [{"pairs": None}, JUP],
            [{"pairs": []}, JUP]]
    for _ in range(60):
        ps = []
        for _j in range(rng.randint(0, 6)):
            base = rng.choice([JUP, USDC, None])
            p = {"chainId": rng.choice(["solana", "solana", "bsc", None]),
                 "baseToken": {"address": base, "name": "N", "symbol": "S"} if base else None,
                 "liquidity": rng.choice([{"usd": rng.random() * 1e6}, {"usd": None}, None, {}]),
                 "volume": rng.choice([{"h24": rng.random() * 1e5}, None, {"h24": None}]),
                 "priceUsd": rng.choice(["0.0042", 1.5, None, "", "abc", "0"]),
                 "dexId": rng.choice(["raydium", None])}
            if rng.random() < 0.5:
                p["marketCap"] = rng.choice([123, None])
            if rng.random() < 0.5:
                p["fdv"] = rng.choice([456, None])
            if rng.random() < 0.3:
                p["pairAddress"] = "pair" + str(_j)
            ps.append(p)
        dex.append([{"pairs": ps}, rng.choice([JUP, USDC])])

    vals = [0, 1, -1, 0.5, 12.345, 99.95, 100, 999.5, 1000, 1234.5678, 999999, 1e6, 1.5e6, 1e9, 2.5e9, 1e12,
            0.0042, 0.00005198, 1e-7, 1e-11, 1e-13, 0.0001, 0.1, 2.5, 0.125, 33.75, 1.005, 2.675, -0.000123]
    pct = [[v, d] for v in vals for d in (1, 2)] + [[None, 1], ["x", 1]]
    usd = [[v, d] for v in vals for d in (2, 6)] + [[None, 2]]
    num = vals + [None, 1234567.891, 1000]
    short = [[a, s] for a in [JUP, "short", "123456789", "", "abcd1234x"] for s in (4, 3)]
    stamp = ["2026-12-23T07:00:00.000Z", "2026-01-01T00:00:00Z", "2026-12-31T23:59:59.999Z", 1798000000000]

    verdicts = []
    for r, g in analysis[:60]:
        for o in (None, {}, {"holdersMissing": True}, {"graphFailed": True}, {"graphEmpty": True},
                  {"graphFailed": False}):
            verdicts.append([r, g, o])
    market = {"priceUsd": 0.1, "liquidityUsd": 186000.4, "marketCap": 1, "volume24h": 2, "pairCount": 1,
              "dexId": "raydium", "pairAddress": "p"}

    demo_graph = presets.get_demo_graph()
    scans = []
    ok_report = {"match": "/report", "body": demo_report}
    ok_graph = {"match": "/insiders/graph", "body": demo_graph}
    ok_dex = {"match": "dexscreener", "body": dd}
    scans.append({"mint": presets.DEMO_BUNDLE_MINT, "script": [ok_graph, ok_report, ok_dex]})
    scans.append({"mint": JUP, "script": [ok_graph, ok_report, ok_dex]})
    scans.append({"mint": JUP, "script": [{"match": "/report", "status": 500}, ok_graph, ok_dex]})
    scans.append({"mint": JUP, "script": [ok_report, {"match": "/insiders/graph", "status": 429}, ok_dex]})
    scans.append({"mint": JUP, "script": [ok_report, {"match": "/insiders/graph", "body": {"error": "x"}}, ok_dex]})
    scans.append({"mint": JUP, "script": [ok_report, ok_graph, {"match": "dexscreener", "error": "network"}]})
    scans.append({"mint": JUP, "script": [ok_report, ok_graph, {"match": "dexscreener", "badJson": True}]})
    scans.append({"mint": JUP, "script": [{"match": "/report", "error": "network"}, {"match": "/insiders/graph", "error": "network"},
                                          {"match": "dexscreener", "status": 503}]})
    scans.append({"mint": JUP, "script": [{"match": "/report", "status": 404}, {"match": "/insiders/graph", "status": 404},
                                          {"match": "dexscreener", "body": {"pairs": []}}]})
    scans.append({"mint": JUP, "script": [{"match": "/report", "body": {"tokenMeta": {"name": "X"}}}, ok_graph,
                                          {"match": "dexscreener", "body": {"pairs": []}}]})
    scans.append({"mint": JUP, "script": [ok_report, ok_graph, {"match": "dexscreener", "body": {"pairs": [
        {"chainId": "solana", "baseToken": {"address": JUP}, "liquidity": {"usd": 0}}]}}]})
    scans.append({"mint": JUP, "script": [{"match": "/report", "body": dict(demo_report, topHolders=[], tokenMeta=None,
                                                                          fileMeta={"name": "F", "symbol": "FS"})},
                                          {"match": "/insiders/graph", "body": []},
                                          {"match": "dexscreener", "body": {"pairs": [
                                              {"chainId": "solana", "baseToken": {"address": JUP, "name": "DN", "symbol": "DS"},
                                               "liquidity": {"usd": 5}}]}}]})
    scans.append({"mint": JUP, "script": [{"match": "/report", "body": None}, ok_graph, ok_dex]})
    scans.append({"mint": JUP, "script": [ok_report, {"match": "/insiders/graph", "body": None}, ok_dex]})
    scans.append({"mint": JUP, "script": [{"match": "/report", "error": "abort"}, ok_graph, ok_dex]})
    for _ in range(25):
        rep_s = rng.choice([ok_report, {"match": "/report", "status": rng.choice([404, 500, 429])},
                            {"match": "/report", "body": {"topHolders": None}}])
        g_s = rng.choice([ok_graph, {"match": "/insiders/graph", "body": []}, {"match": "/insiders/graph", "status": 500},
                          {"match": "/insiders/graph", "body": {"a": 1}}, {"match": "/insiders/graph", "error": "network"}])
        d_s = rng.choice([ok_dex, {"match": "dexscreener", "body": {"pairs": []}}, {"match": "dexscreener", "status": 502}])
        scans.append({"mint": rng.choice([JUP, presets.DEMO_BUNDLE_MINT]), "script": [g_s, rep_s, d_s]})

    return {"secrets": secrets, "mints": mints, "labels": labels, "labelAddr": label_addr, "analysis": analysis,
            "dex": dex, "fmt": {"pct": pct, "usd": usd, "num": num, "short": short, "stamp": stamp},
            "verdict": verdicts, "market": market, "scans": scans}


def _norm(x):
    if isinstance(x, float):
        if not math.isfinite(x):
            return "num:" + ("NaN" if math.isnan(x) else ("Infinity" if x > 0 else "-Infinity"))
        return x
    if isinstance(x, dict):
        return {k: _norm(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_norm(v) for v in x]
    return x


class _Mock:
    def __init__(self, script, calls):
        self.script = script
        self.calls = calls

    def __call__(self, url):
        u = str(url)
        self.calls.append(u)
        step = None
        for s in self.script:
            if s["match"] in u:
                step = s
                break
        if step is None:
            raise scan.ScanFetchError("http", "Request failed (404)", 404)
        if step.get("error") == "network":
            raise scan.ScanFetchError("network")
        if step.get("error") == "abort":
            raise scan.ScanFetchError("abort")
        if step.get("badJson"):
            raise scan.ScanFetchError("parse")
        st = step.get("status", 200)
        if not (200 <= st < 300):
            raise scan.ScanFetchError("http", "Request failed (%d)" % st, st)
        return copy.deepcopy(step.get("body"))


def python_outputs(c):
    out = {}
    out["secret"] = [[WG.detect_secret(s), WG.guard_incoming_text(s), WG.looks_like_json_keypair(s)] for s in c["secrets"]]
    out["mint"] = [[M.is_likely_mint(s), M.extract_mint(s), M.mint_validation_error(s)] for s in c["mints"]]
    out["labels"] = [[ka.label_holder(h, r), ka.is_infrastructure_label(ka.label_holder(h, r))] for h, r in c["labels"]]
    out["labelAddr"] = [ka.label_address(a, r) for a, r in c["labelAddr"]]
    out["analysis"] = [clusters.analyze_holders(r, g) for r, g in c["analysis"]]
    pairs_of = lambda p: p.get("pairs") if isinstance(p, dict) else None  # noqa: E731
    out["dex"] = [[dexscreener.summarize_dex_market(p, m), len(dexscreener.match_base_token_pairs(pairs_of(p), m))]
                  for p, m in c["dex"]]
    out["format"] = {
        "pct": [fmt.format_pct(v if not isinstance(v, str) else math.nan, d) for v, d in c["fmt"]["pct"]],
        "usd": [fmt.format_usd(v, d) for v, d in c["fmt"]["usd"]],
        "num": [fmt.format_number(v) for v in c["fmt"]["num"]],
        "short": [fmt.shorten_address(v, s) for v, s in c["fmt"]["short"]],
        "stamp": [fmt.utc_stamp(summary.parse_iso(v) if isinstance(v, str) else v) for v in c["fmt"]["stamp"]],
    }
    vd = []
    for r, g, o in c["verdict"]:
        a = clusters.analyze_holders(r, g)
        vd.append([verdict.build_verdict(a, o), verdict.build_technical_notes(a, r, c["market"])])
    out["verdict"] = vd
    demo = presets.build_demo_scan(FIXED)
    out["demo"] = demo
    out["demoSummary"] = summary.build_plain_summary(demo)
    scans = []
    for s in c["scans"]:
        calls = []
        try:
            r = scan.scan_live_mint(s["mint"], fetch_impl=_Mock(s["script"], calls), scanned_at=FIXED)
            summ = summary.build_plain_summary(dict(r, scannedAt=FIXED))
            r["scannedAt"] = "FIXED"
            scans.append({"result": r, "calls": sorted(calls), "summary": summ})
        except scan.ScanError as e:
            scans.append({"error": str(e), "calls": sorted(calls)})
    out["scans"] = scans
    return _norm(json.loads(json.dumps(out)))


def _count(a, b, path, diffs):
    if isinstance(a, dict) and isinstance(b, dict):
        n = 1
        for k in set(a) | set(b):
            if k not in a or k not in b:
                diffs.append((path + "." + k, a.get(k, "<missing>"), b.get(k, "<missing>")))
                continue
            n += _count(a[k], b[k], path + "." + k, diffs)
        return n
    if isinstance(a, list) and isinstance(b, list):
        n = 1
        if len(a) != len(b):
            diffs.append((path + ".length", len(a), len(b)))
        for i, (x, y) in enumerate(zip(a, b, strict=False)):
            n += _count(x, y, "%s[%d]" % (path, i), diffs)
        return n
    if isinstance(a, float) or isinstance(b, float):
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) \
                and math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12):
            return 1
    if a != b or type(a) is not type(b) and not (isinstance(a, (int, float)) and isinstance(b, (int, float))):
        diffs.append((path, a, b))
    return 1


def main():
    c = build_cases()
    cf = os.path.join(HERE, ".parity_cases.json")
    with open(cf, "w", encoding="utf-8") as f:
        json.dump(c, f)
    ref = json.loads(subprocess.run(  # noqa: S603,S607  # nosec B603 B607
        ["node", "--import", os.path.join(ROOT, "reference", "app", "hooks", "register.mjs"),  # noqa: S607
         os.path.join(HERE, "parity_ref.mjs"), cf], check=True, capture_output=True, text=True).stdout)
    py = python_outputs(c)
    diffs = []
    total = 0
    for k in ref:
        total += _count(ref[k], py.get(k), k, diffs)
    print("parity comparisons: %d, mismatches: %d" % (total, len(diffs)))
    for d in diffs[:40]:
        print("MISMATCH", json.dumps(d, default=str)[:600])
    return 0 if not diffs else 1


if __name__ == "__main__":
    sys.exit(main())
