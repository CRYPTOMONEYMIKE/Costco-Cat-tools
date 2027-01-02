"""Parity cases + Python outputs, compared with the web TypeScript reference (parity_ref.mjs)."""
import json
import math
import os
import random  # nosec B311 - deterministic fixtures only, not security
import subprocess  # nosec B404 - runs the local node reference only
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from ccradar import aggregate, api, classify, demo, format as fmt, group, official, rank, scan, secrets, signals  # noqa: E402

NOW = 1798000000000
CLOCK = NOW + 3 * 86_400_000
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
CCAT = official.OFFICIAL_CCAT_MINT
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def rnd_addr(rng, n=44):
    return "".join(rng.choice(B58) for _ in range(n))


def build_cases():
    rng = random.Random(20261225)  # noqa: S311  # nosec B311
    secrets_cases = ["", "   ", PHRASE, PHRASE.upper(), "  " + PHRASE + "  ", " ".join(PHRASE.split()[:11]),
                     " ".join(["word"] * 15), " ".join(["word"] * 24), " ".join(["word"] * 13),
                     "my private key is here", "PRIVATE KEY", "secretkey", "recovery phrase", "mnemonic",
                     "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ", "0x" + "a" * 64, "b" * 64, "c" * 128,
                     "d" * 63, "[" + ",".join(["12"] * 64) + "]", "[" + ",".join(["1"] * 31) + "]",
                     "[" + ",".join(["1"] * 32) + "]", BONK, USDC, CCAT, "$BONK", "bonk", "Fake Cat",
                     "hello world foo", "\u00e9\u00e9 " * 12, "abc,def", "seed phrase", "0x" + "g" * 64]
    for n in (50, 51, 52, 53, 63, 64, 70, 90, 91):
        secrets_cases.append(rnd_addr(rng, n))
    classify_cases = secrets_cases + ["", "   ", BONK, "  " + BONK + " ", "$" + BONK, "$$BONK", "$BONK", "usdc",
                                      "Fake Cat", "costco cat", "CCAT", "costcopussycat",
                                      "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB26O",
                                      "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB26I",
                                      "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB26l",
                                      "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB260",
                                      "a" * 31, "a" * 32, "a" * 45, "$WIF", "  spaced   ticker  ", "\u00a0BONK\u00a0",
                                      "stra\u00dfe", "POPCAT", "1" * 32]
    official_cases = [[s, None] for s in ["CCAT", "$ccat", "costco cat", "CostcoCat", "costco pussy cat", "BONK", ""]]
    official_cases += [["x", CCAT], ["x", BONK], [CCAT, CCAT]]

    def pair(chain="solana", base=None, quote=None, liq=100, vol=50, created=NOW, socials=False, web=False, url=None):
        p = {"chainId": chain, "baseToken": base, "quoteToken": quote, "liquidity": {"usd": liq},
             "volume": {"h24": vol}, "pairCreatedAt": created}
        if url:
            p["url"] = url
        info = {}
        if socials:
            info["socials"] = [{"url": "https://x.com/a"}]
        if web:
            info["websites"] = [{"url": "https://a.example"}]
        if info:
            p["info"] = info
        return p

    A = {"address": "MintA" + "1" * 39, "name": "Bonk", "symbol": "BONK"}
    B = {"address": "MintB" + "1" * 39, "name": "Bonk Inu", "symbol": "BONK"}
    U = {"address": USDC, "name": "USD Coin", "symbol": "USDC"}
    aggregate_cases = [
        {"pairs": [pair(base=A, quote=U), pair(base=A, quote=U, liq=40, vol=10, created=NOW - 5000, socials=True),
                   pair(chain="ethereum", base=B, quote=U)], "queryTicker": "BONK"},
        {"pairs": [pair(base=U, quote=A)], "focusMint": A["address"]},
        {"pairs": [pair(base=U, quote=B), pair(base=A, quote=U, liq=None, vol="x", created=None)], "queryTicker": "$bonk"},
        {"pairs": [pair(base=None, quote=None), pair(chain=None, base=A), {"chainId": "SOLANA", "baseToken": B}],
         "queryTicker": "bonk inu"},
        {"pairs": [], "queryTicker": "BONK"},
    ]
    for _ in range(25):
        ps = []
        for _ in range(rng.randint(0, 8)):
            base = rng.choice([A, B, U, {"address": rnd_addr(rng), "name": rng.choice(["Bonk", "BONK 2", "Other", "bonk"]),
                                         "symbol": rng.choice(["BONK", "bonk", "XYZ", ""])}])
            ps.append(pair(chain=rng.choice(["solana", "solana", "bsc", "Solana"]), base=base, quote=rng.choice([U, A]),
                           liq=rng.choice([0, 10, 5000, 250000, None]), vol=rng.choice([0, 1, 49, 90000, None]),
                           created=rng.choice([None, NOW - rng.randint(0, 10**9)]), socials=rng.random() < 0.5,
                           web=rng.random() < 0.5, url=rng.choice([None, "https://dexscreener.com/solana/x"])))
        aggregate_cases.append({"pairs": ps, "focusMint": rng.choice([None, A["address"], B["address"]]),
                                "queryTicker": rng.choice([None, "BONK", "$bonk", "other"])})

    def rug(creator=None, sn=40, **kw):
        r = {"mint": "m", "creator": creator, "score": 10, "scoreNormalised": sn, "risks": kw.get("risks", []),
             "mintAuthorityActive": kw.get("ma", False), "freezeAuthorityActive": kw.get("fa", False),
             "mutableMetadata": kw.get("mut", False), "jupVerified": kw.get("jv", False), "name": None, "symbol": None,
             "totalMarketLiquidity": 1000, "copycatFlag": kw.get("cc", False), "insiderFlag": kw.get("ins", False),
             "dangerFlag": kw.get("dg", False)}
        return r

    def tok(mint, symbol, name=None, liq=1000, vol=100, created=NOW - 10 * 86_400_000, socials=False, web=False, r=None):
        return {"mint": mint, "symbol": symbol, "name": name or symbol, "liquidityUsd": liq, "volume24h": vol,
                "pairCreatedAt": created, "pairCount": 1, "hasSocials": socials, "hasWebsite": web, "dexUrl": None,
                "rug": r, "rugError": None}

    group_cases = [
        [tok("Mint1", "FAKECAT", r=rug("CreatorA", ins=True)), tok("Mint2", "FAKECAT2", r=rug("CreatorA", dg=True)),
         tok("Mint3", "OTHER", r=rug("CreatorB")), tok("Mint4", "NONE")],
        [tok("M1", "A", r=rug(" C ")), tok("M1", "A", r=rug("C")), tok("M2", "B", r=rug(""))],
    ]
    rank_cases = [
        {"tokens": [tok("CloneMint" + "1" * 35, "BONK", "Bonk", 1_700_000, 0.52, NOW - 20 * 86_400_000),
                    tok("OriginalMint" + "1" * 32, "BONK", "Bonk", 220_000, 90_000, NOW - 900 * 86_400_000, True, True)],
         "queryTicker": "BONK", "now": NOW},
        {"tokens": [tok(USDC, "USDC", "USD Coin", 2_000_000, 5_000_000, NOW - 1000 * 86_400_000, True, True, rug(jv=True)),
                    tok("U2" + "1" * 42, "USDC", "USD Coin", 300, 2)], "queryTicker": "USDC", "now": NOW,
         "preferredMint": USDC},
        {"tokens": [tok(CCAT, "CCAT", "Costco Cat"), tok(BONK, "BONK")], "queryTicker": "CCAT", "now": NOW,
         "preferredMint": CCAT},
        {"tokens": [], "queryTicker": "X", "now": NOW},
    ]
    syms = ["BONK", "bonk", "BONK2", "WIF", "Bonk Inu", "USDC"]
    for _ in range(60):
        ts = []
        for _ in range(rng.randint(1, 9)):
            s = rng.choice(syms)
            r = None
            if rng.random() < 0.8:
                r = rug(rng.choice([None, "Cr1", "Cr2", "Cr3"]), rng.choice([None, 0, 15, 55, 90]),
                        ma=rng.random() < 0.4, fa=rng.random() < 0.4, mut=rng.random() < 0.4, jv=rng.random() < 0.2,
                        cc=rng.random() < 0.3, ins=rng.random() < 0.3, dg=rng.random() < 0.3,
                        risks=rng.choice([[], [{"name": "Honeypot", "level": "danger", "description": "", "score": 1}],
                                          [{"name": "x", "level": "warn", "description": "honeypot risk", "score": 1}]]))
            ts.append(tok(rng.choice([rnd_addr(rng), BONK, USDC, CCAT]), s, rng.choice([s, s + " coin", "Other"]),
                          rng.choice([0, 150, 1500, 3000, 4999, 50000, 100000, 1_700_000]),
                          rng.choice([0, 0.5, 12, 49, 5000, 90000]),
                          rng.choice([None, CLOCK - rng.randint(0, 40) * 86_400_000, NOW - 1000 * 86_400_000]),
                          rng.random() < 0.5, rng.random() < 0.5, r))
        rank_cases.append({"tokens": ts, "queryTicker": rng.choice(["BONK", "WIF", "", "USDC"]), "now": NOW,
                           "preferredMint": rng.choice([None, BONK, USDC, CCAT])})

    fmt_cases = {
        "usd": [None, 0, 0.5, 0.12345, 1, 12.345, 999.999, 1000, 1234.5, 999999, 1_000_000, 2.5e6, 1e9, 3.456e9,
                -5, -1500, 1e21],
        "age": [[None, NOW], [0, NOW], [NOW, NOW], [NOW - 3600_000, NOW], [NOW - 5 * 3600_000, NOW],
                [NOW - 86_400_000 * 1.5, NOW], [NOW - 86_400_000 * 59.4, NOW], [NOW - 86_400_000 * 61, NOW],
                [NOW - 86_400_000 * 700, NOW], [NOW - 86_400_000 * 800, NOW], [NOW + 5000, NOW]],
        "short": [[None, 4], ["", 4], [BONK, 4], [BONK, 5], ["short", 4], ["123456789", 4]],
        "ts": [NOW, 0, 1798000000000, 1788000000000, -1],
        "risk": [None, 0, 7, 78.5, 100],
        "html": ["<img src=x onerror=alert(1)>", "\"onclick='x'", "a&b", "plain"],
        "url": [None, "", "javascript:alert(1)", "http://dexscreener.com/solana/pair", "https://dexscreener.com/solana/pair",
                "https://a.b/c?d=1", "HTTPS://X.Y"],
    }
    rug_cases = [
        [{}, "MintX"], [None, "M"],
        [{"mint": BONK, "creator": "Cr", "score": 100, "score_normalised": 12, "risks": [
            {"name": "Copycat token", "level": "warn", "description": "x", "score": 5},
            {"name": "Single holder", "level": "danger"}], "mintAuthority": None, "freezeAuthority": "Frz",
          "tokenMeta": {"mutable": True, "name": "Bonk", "symbol": "BONK"}, "verification": {"jup_verified": True}}, BONK],
        [{"token": {"mintAuthority": "abc", "freezeAuthority": None}, "insiderNetworks": [{}], "risks": "no"}, "M2"],
        [{"graphInsidersDetected": True, "risks": [None, 3, {"description": "copycat?"}], "freezeAuthority": {"a": 1},
          "verification": {"jup_strict": True}, "mintAuthority": ""}, "M3"],
        [{"mint": "  ", "creator": "", "score": "5", "tokenMeta": {"mutable": "yes"}}, "M4"],
    ]
    dex_cases = [{"pairs": None}, {}, None, {"pairs": [1, None, {"a": 1}, [], "x"]}, []]

    def dp(base, quote, liq, vol, created, socials=False, web=False, chain="solana"):
        return pair(chain=chain, base=base, quote=quote, liq=liq, vol=vol, created=created, socials=socials, web=web,
                    url="https://dexscreener.com/solana/p")

    clones = [dp(A, U, 220_000, 90_000, NOW - 900 * 86_400_000, True, True),
              dp(B, U, 1_700_000, 0.52, NOW - 20 * 86_400_000),
              dp({"address": "MintC" + "1" * 39, "name": "Bonk", "symbol": "BONK"}, U, 900, 30, CLOCK - 86_400_000)]

    def rugrep(creator, sn, **kw):
        return {"creator": creator, "score_normalised": sn, "risks": kw.get("risks", []),
                "mintAuthority": "M" if kw.get("ma") else None, "freezeAuthority": "F" if kw.get("fa") else None,
                "tokenMeta": {"mutable": kw.get("mut", False)}}

    scans = [
        {"query": "BONK", "now": NOW, "script": [{"match": "search", "body": {"pairs": clones}},
                                                 {"match": "rugcheck", "body": rugrep("CrX", 20)}]},
        {"query": "BONK", "now": NOW, "script": [{"match": "", "status": 500, "body": {"error": "nope"}}]},
        {"query": "USDC", "now": NOW, "script": [{"match": "rugcheck", "status": 503, "body": {}},
                                                {"match": "/tokens/", "body": {"pairs": [dp(U, A, 2_000_000, 5_000_000, 1_700_000_000_000, True, True)]}},
                                                {"match": "search", "body": {"pairs": [dp(U, A, 2_000_000, 5_000_000, 1_700_000_000_000)]}}]},
        {"query": USDC, "now": NOW, "script": [{"match": "/tokens/" + USDC, "body": {"pairs": [dp(U, A, 2_000_000, 5_000_000, NOW - 900 * 86_400_000, True, True)]}},
                                              {"match": "search", "body": {"pairs": clones[:1] + [dp(U, A, 5, 1, NOW)]}},
                                              {"match": "rugcheck", "body": rugrep("CrU", 1)}]},
        {"query": PHRASE, "now": NOW, "script": []},
        {"query": "", "now": NOW, "script": []},
        {"query": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB26O", "now": NOW, "script": []},
        {"query": "CCAT", "now": NOW, "script": [{"match": "search", "body": {"pairs": [dp({"address": "Cc2" + "1" * 41, "name": "Costco Cat", "symbol": "CCAT"}, U, 50, 2, NOW)]}},
                                                {"match": "/tokens/", "body": {"pairs": [dp({"address": CCAT, "name": "Costco Cat", "symbol": "CCAT"}, U, 5000, 800, NOW - 300 * 86_400_000, True, True)]}},
                                                {"match": "rugcheck", "body": rugrep("CrC", 30)}]},
        {"query": "costco cat", "now": NOW, "script": [{"match": "", "status": 500, "body": {}}]},
        {"query": CCAT, "now": NOW, "script": [{"match": "/tokens/", "body": {"pairs": []}}, {"match": "search", "body": {"pairs": []}}]},
        {"query": "demo", "now": NOW, "demo": "serial", "script": []},
        {"query": "ZZZNOPE", "now": NOW, "script": [{"match": "search", "body": {"pairs": []}}]},
        {"query": "BONK", "now": NOW, "script": [{"match": "search", "error": "network"}]},
        {"query": "BONK", "now": NOW, "script": [{"match": "search", "status": 429, "body": {}}]},
        {"query": "BONK", "now": NOW, "script": [{"match": "search", "badJson": True}]},
        {"query": "BONK", "now": NOW, "script": [{"match": "search", "error": "abort"}]},
        {"query": BONK, "now": NOW, "script": [{"match": "/tokens/", "body": {"pairs": []}}, {"match": "rugcheck", "body": rugrep(None, 50, fa=True)}]},
        {"query": BONK, "now": NOW, "script": [{"match": "/tokens/", "body": {"pairs": [dp(A, U, 1000, 100, NOW)]}},
                                              {"match": "search", "status": 500, "body": {}},
                                              {"match": "rugcheck", "body": rugrep("c", 10)}]},
        {"query": "USDC", "now": NOW, "script": [{"match": "search", "status": 500, "body": {}},
                                                {"match": "/tokens/", "body": {"pairs": [dp(U, A, 1000, 100, NOW)]}},
                                                {"match": "rugcheck", "status": 500, "body": {}}]},
        {"query": "WIF", "now": NOW, "script": [{"match": "search", "body": {"pairs": [dp({"address": rnd_addr(random.Random(i), 44), "name": "dogwifhat", "symbol": "WIF"}, U, 1000 * (i + 1), 10 * i, NOW - i * 86_400_000 * 3) for i in range(8)]}},  # noqa: S311  # nosec B311
                                               {"match": "rugcheck", "body": rugrep("same", 60, mut=True)}]},
    ]
    rng2 = random.Random(7)  # noqa: S311  # nosec B311
    for _ in range(40):
        tick = rng2.choice(["BONK", "WIF", "POPCAT", "USDC", "CCAT", "MEW"])
        ps = []
        for _ in range(rng2.randint(0, 7)):
            sym = rng2.choice([tick, tick, tick.lower(), "OTHER", tick + "2"])
            ps.append(dp({"address": rng2.choice([rnd_addr(rng2), BONK, USDC]), "name": rng2.choice([sym, sym + " Inu"]), "symbol": sym},
                         U, rng2.choice([0, 300, 4000, 60000, 900000]), rng2.choice([0, 5, 60, 40000]),
                         rng2.choice([None, CLOCK - rng2.randint(0, 60) * 86_400_000]), rng2.random() < 0.5, rng2.random() < 0.5))
        script = [{"match": "search", "body": {"pairs": ps}}]
        if rng2.random() < 0.3:
            script.insert(0, {"match": "rugcheck", "status": 503, "body": {}})
        else:
            script.append({"match": "rugcheck", "body": rugrep(rng2.choice([None, "S1", "S2"]), rng2.randint(0, 99),
                                                              ma=rng2.random() < 0.5, fa=rng2.random() < 0.5,
                                                              mut=rng2.random() < 0.5)})
        q = rng2.choice([tick, "$" + tick.lower(), ps[0]["baseToken"]["address"] if ps else tick])
        scans.append({"query": q, "now": NOW, "script": script})
    return {"clock": CLOCK, "now": NOW, "secrets": secrets_cases, "classify": classify_cases, "official": official_cases,
            "aggregate": aggregate_cases, "group": group_cases, "rank": rank_cases, "fmt": fmt_cases, "rug": rug_cases,
            "dex": dex_cases, "scans": scans}


class MockFetch:
    def __init__(self, script):
        self.script = script
        self.calls = []

    def __call__(self, url, timeout_ms=12000):
        self.calls.append(url)
        step = None
        for s in self.script:
            if s["match"] in url:
                step = s
                break
        if step is None:
            return {"pairs": []}
        if step.get("error") == "network":
            raise api.ApiError("network", "Could not reach the public lookup service. Check your connection and try again.")
        if step.get("error") == "abort":
            raise api.ApiError("timeout", "The public lookup took too long. Check your connection and try again.")
        if step.get("badJson"):
            raise api.ApiError("parse", "The public lookup returned data we could not read.", 200)
        status = step.get("status", 200)
        if status == 429:
            raise api.ApiError("rate_limit", "The public data service asked us to slow down. Try again in a minute.", 429)
        if not 200 <= status < 300:
            raise api.ApiError("http", "Public lookup failed (%d)." % status, status)
        return step.get("body")


def py_outputs(c):
    out = {}
    out["secrets"] = [secrets.looks_like_secret_paste(s) for s in c["secrets"]]
    out["classify"] = [classify.classify_query(s) for s in c["classify"]]
    out["isMint"] = [classify.is_solana_mint(s) for s in c["classify"]]
    out["normalize"] = [official.normalize_ticker(s) for s in c["classify"]]
    out["official"] = [[official.is_official_reference_query(raw, m),
                        official.canonical_mint_for_query(official.normalize_ticker(raw))] for raw, m in c["official"]]
    out["aggregate"] = [aggregate.aggregate_solana_pairs(x["pairs"], x.get("focusMint"), x.get("queryTicker")) for x in c["aggregate"]]
    out["group"] = [[group.group_by_creator(t), group.serial_creator_groups(t)] for t in c["group"]]
    rk = []
    for x in c["rank"]:
        rk.append([[rank.originality_score(t, x["now"]) for t in x["tokens"]],
                   rank.rank_tokens(x["tokens"], x["queryTicker"], x["now"], x.get("preferredMint"), clock_ms=c["clock"]),
                   [rank.collect_warnings(t) for t in x["tokens"]]])
    out["rank"] = rk
    f = c["fmt"]
    out["format"] = {
        "usd": [fmt.format_usd(v) for v in f["usd"]],
        "age": [fmt.format_age(a, n) for a, n in f["age"]],
        "short": [fmt.short_addr(v, s) for v, s in f["short"]],
        "ts": [fmt.format_timestamp(v) for v in f["ts"]],
        "risk": [fmt.format_risk_score(v) for v in f["risk"]],
        "html": [fmt.escape_html(v) for v in f["html"]],
        "url": [fmt.safe_https_url(v) for v in f["url"]],
    }
    out["rug"] = [api.parse_rug_report(p, m) for p, m in c["rug"]]
    out["dex"] = [api.parse_dex_pairs(p) for p in c["dex"]]
    out["demo"] = [demo.build_serial_rugger_demo(), demo.build_serial_rugger_demo(c["now"])]
    out["demoShare"] = signals.summarize_for_share(demo.build_serial_rugger_demo(c["now"]))
    out["scans"] = []
    for s in c["scans"]:
        mf = MockFetch(s["script"])
        r = scan.run_scan(s["query"], fetch_impl=mf, now=s["now"], timeout_ms=1000, demo=s.get("demo"), clock_ms=c["clock"])
        out["scans"].append({"result": r, "calls": mf.calls, "share": signals.summarize_for_share(r)})
    return out


def norm(x):
    if isinstance(x, float):
        if math.isinf(x):
            return "num:" + ("Infinity" if x > 0 else "-Infinity")
        if math.isnan(x):
            return "num:NaN"
        if x.is_integer() and abs(x) < 1e15:
            return int(x)
        return round(x, 9)
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items()}
    if isinstance(x, list):
        return [norm(v) for v in x]
    return x


def diff(a, b, path, out):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append((path + "." + k, a.get(k, "<missing>"), b.get(k, "<missing>")))
            else:
                diff(a[k], b[k], path + "." + k, out)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append((path + ".length", len(a), len(b)))
        for i, (x, y) in enumerate(zip(a, b, strict=False)):
            diff(x, y, "%s[%d]" % (path, i), out)
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        if abs(a - b) > 1e-9 * max(1, abs(a), abs(b)):
            out.append((path, a, b))
    elif a != b or type(a) is not type(b) and not (a is None and b is None):
        out.append((path, a, b))


def count_leaves(x):
    if isinstance(x, dict):
        return sum(count_leaves(v) for v in x.values()) or 1
    if isinstance(x, list):
        return sum(count_leaves(v) for v in x) or 1
    return 1


def main():
    c = build_cases()
    cf = os.path.join(HERE, ".parity_cases.json")
    with open(cf, "w", encoding="utf-8") as fh:
        json.dump(c, fh)
    ref = json.loads(subprocess.run(["node", "--import", os.path.join(ROOT, "reference", "app", "hooks", "register.mjs"), os.path.join(HERE, "parity_ref.mjs"), cf], check=True,  # noqa: S603,S607  # nosec B603 B607
                                    capture_output=True, text=True, timeout=300).stdout)
    py = json.loads(json.dumps(norm(py_outputs(c))))
    ref = norm(ref)
    mism = []
    diff(py, ref, "", mism)
    total = count_leaves(ref)
    print("parity comparisons: %d, mismatches: %d" % (total, len(mism)))
    for m in mism[:40]:
        print("MISMATCH", m[0], "| py=", json.dumps(m[1])[:200], "| ts=", json.dumps(m[2])[:200])
    return 0 if not mism else 1


if __name__ == "__main__":
    sys.exit(main())
