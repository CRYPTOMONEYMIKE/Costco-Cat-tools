"""Parity cases + Python outputs, compared with the Rug-Check Scorecard web TypeScript reference (parity_ref.mjs)."""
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

from rscore import base58 as B58, demos, format as FMT, lookup as LK, scoring as SC, summary as SUM  # noqa: E402

USDC = B58.USDC_MINT
USDT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
WSOL = "So11111111111111111111111111111111111111112"
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
MID = demos.MID_RISK_DEMO_MINT
HIGH = demos.HIGH_RISK_DEMO_MINT
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"
PRIV = "1GMkH3brNXiNNs1tiFZHu4yZSRrzJwxi5wB9bHFtMinfCXNnR1adh8Vo8NTheK4evneedH4qmvjeqcBBNAefgS"
B58A = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
NOW = 1797994800000  # 2026-12-23 03:00 UTC
H = 3_600_000
D = 24 * H


def rnd_addr(rng, n=44):
    return "".join(rng.choice(B58A) for _ in range(n))


def base_snapshot(**kw):
    s = {
        "mint": JUP, "name": "Jupiter", "symbol": "JUP", "source": "live", "notes": [],
        "mintAuthority": None, "freezeAuthority": None, "authoritiesKnown": True,
        "topHolders": [{"pct": 5, "insider": False, "isLp": False}, {"pct": 4, "insider": False, "isLp": False}],
        "holdersKnown": True, "graphInsidersDetected": 0, "liquidityUsd": 120_000, "lpLockedPct": 95,
        "marketCapUsd": 900_000, "pairCreatedAt": NOW - 40 * D, "volumeH24": 300_000, "buysH24": 800,
        "sellsH24": 700, "risks": [], "risksKnown": True, "rugged": False, "jupVerified": False,
        "jupStrict": False, "creator": "Creator111", "creatorBalancePct": 1, "mutableMetadata": False,
        "rugcheckScoreNormalised": 10, "fetchedAt": "2026-12-23T03:00:00.000Z",
    }
    s.update(kw)
    return s


def build_cases():
    rng = random.Random(20261225)  # noqa: S311  # nosec B311
    b58 = ["", "1", "111", "1" * 32, "1" * 44, USDC, JUP, PRIV, "0OIl", USDC + "Z", "abc", "z" * 43, "  " + USDC]
    for n in (31, 32, 33, 43, 44, 45, 50, 63, 64, 79, 80, 85, 87, 88, 90):
        for _ in range(4):
            b58.append(rnd_addr(rng, n))
    b58 += [MID, HIGH, USDT, WSOL, BONK]

    secrets = ["", "   ", PHRASE, PHRASE.upper(), "  " + PHRASE + "  ", " ".join(PHRASE.split()[:11]),
               " ".join(["word"] * 15), " ".join(["word"] * 24), " ".join(["word"] * 13), " ".join(["word"] * 21),
               " ".join(["word"] * 18), " ".join(["a"] * 12), "word " * 12, "one, two", USDC, JUP, PRIV,
               "0x" + "a" * 64, "b" * 64, "c" * 128, "d" * 63, "e" * 65, "f" * 129, "ff " * 5, "x" + "a" * 64,
               "ab cd " + "a" * 60, "[" + ",".join(["12"] * 64) + "]", "[" + ",".join(["1"] * 31) + "]",
               "[" + ",".join(["1"] * 32) + "]", "[" + ",".join(["256"] * 64) + "]", "  [ 1, 2," + "3," * 40 + "4 ] ",
               '{"secretKey":[' + ",".join(["7"] * 64) + "]}", "[abc", "hello world", "my seed phrase",
               PHRASE + " " + USDC, "\u00a0" + PHRASE, PHRASE.replace(" ", "\u00a0"),
               "https://rugcheck.xyz/tokens/" + USDC, "https://explorer.solana.com/address/" + USDC]
    secrets = [s.encode().decode("unicode_escape") if "\\u" in s else s for s in secrets]
    for n in (31, 32, 44, 45, 64, 79, 80, 84, 85, 87, 88, 90, 91):
        secrets.append(rnd_addr(rng, n))
    secrets.append("[" + ",".join(str(rng.randint(0, 255)) for _ in range(64)) + "]")

    links = []
    for host in ("rugcheck.xyz", "www.rugcheck.xyz", "dexscreener.com", "www.dexscreener.com", "solscan.io",
                 "www.solscan.io", "birdeye.so", "www.birdeye.so", "evil.example", "solana.fm"):
        for path in ("/tokens/", "/token/", "/solana/", "/address/", "/TOKENS/"):
            links.append("https://%s%s%s" % (host, path, USDC))
            links.append("%s%s%s" % (host, path, JUP))
    links += ["https://rugcheck.xyz/tokens/" + USDC + "?x=1", "http://solscan.io/token/" + BONK,
              "https://birdeye.so/token/" + JUP + "?chain=solana", "https://dexscreener.com/solana?mint=" + USDC,
              "https://solscan.io/?token=" + JUP, "https://solscan.io/?address=" + BONK,
              "https://solscan.io/?address=bad", "https://rugcheck.xyz/", "https://rugcheck.xyz/tokens/short",
              "https://evil.example/steal?next=" + USDC, "https://", "https:///tokens/" + USDC,
              "HTTPS://RUGCHECK.XYZ/tokens/" + USDC, "  https://rugcheck.xyz/tokens/" + USDC + "  ",
              "rugcheck.xyz/tokens/" + MID, "ftp://rugcheck.xyz/tokens/" + USDC, "https://rugcheck.xyz:443/tokens/" + USDC,
              "https://user@rugcheck.xyz/tokens/" + USDC, "https://rugcheck.xyz/tokens/" + USDC + "/" + JUP,
              "www.rugcheck.xyz/tokens/" + HIGH, "https://birdeye.so/solana/token/" + JUP]
    extract = links + ["", "   ", USDC, "  " + USDC + " ", "EPjF Wdd5", "hello", "a.b/", "x.yz/" + USDC]
    validate = secrets + extract + ["not-a-mint", "1" * 31, "1" * 32, "0OIl1111111111111111111111111111111",
                                    "2" * 40, "https://example.com", "foo.bar/baz"]

    fmt = {
        "usd": [None, 0, 1, 2.5, 999.4, 999.5, 1000, 1234.5, 12345, 999949, 999950, 1_000_000, 9.2e6, 1.85e6,
                999_999_999, 1e9, 1.234e9, -1500, -0.4, -0.6, 0.5, 1.5, 123456789012, 2_068_750, 3200],
        "pct": [[None, None], [0, None], [0.4, None], [3.25, None], [12.55, None], [62, None], [140, None],
                [99.123, 2], [1.25, 0], [2.5, 0], [-2.5, 0], [55.0, 3], [0.125, 2]],
        "age": [[None, NOW], [0, NOW], [NOW - 60_000, NOW], [NOW - 3 * 60_000, NOW], [NOW - 59 * 60_000, NOW],
                [NOW - H, NOW], [NOW - 47 * H, NOW], [NOW - 48 * H, NOW], [NOW - 59 * D, NOW], [NOW - 60 * D, NOW],
                [NOW - 420 * D, NOW], [NOW - 719 * D, NOW], [NOW - 720 * D, NOW], [NOW - 1500 * D, NOW],
                [NOW + 5000, NOW], [5, 4], [NOW - 40 * 60_000, NOW]],
        "stamp": ["2026-12-23T03:06:00.000Z", "2026-01-05T00:05:00Z", "2026-07-04T12:00:00Z",
                  "2026-12-25T23:59:59.999Z", "garbage", "", "2026-12-23", "2026-12-23T03:06:00"],
        "clamp": [[5, 0, 20], [-3, 0, 20], [25, 0, 20], [0, 0, 100]],
    }
    grades = list(range(-5, 106)) + [39.9, 59.99, 74.5, 89.999, 90.0]

    snaps = []
    mid = demos.mid_risk_snapshot("2026-12-23T03:00:00.000Z")
    high = demos.high_risk_snapshot("2026-12-23T03:00:00.000Z")
    snaps += [mid, high]
    variants = [
        {}, {"mint": USDC}, {"mint": USDT}, {"mint": WSOL},
        {"authoritiesKnown": False}, {"mintAuthority": "MA"}, {"freezeAuthority": "FA"},
        {"mintAuthority": "MA", "freezeAuthority": "FA"}, {"mintAuthority": ""},
        {"mintAuthority": "MA", "mint": USDC}, {"freezeAuthority": "FA", "jupStrict": True, "liquidityUsd": 5_000_000},
        {"mintAuthority": "MA", "jupStrict": True, "liquidityUsd": 5_000_000, "rugcheckScoreNormalised": 16},
        {"mintAuthority": "MA", "jupStrict": True, "liquidityUsd": 999_999},
        {"mintAuthority": "MA", "jupStrict": True, "liquidityUsd": 2_000_000, "rugcheckScoreNormalised": None},
        {"holdersKnown": False}, {"topHolders": []}, {"holdersKnown": False, "mint": USDC},
        {"holdersKnown": False, "jupStrict": True, "liquidityUsd": 3_000_000},
    ]
    for t in (0, 14.9, 15, 24.9, 25, 30, 39.9, 40, 59.9, 60, 79.9, 80, 100):
        variants.append({"topHolders": [{"pct": t, "insider": False, "isLp": False}]})
        variants.append({"topHolders": [{"pct": t / 2, "insider": True, "isLp": False},
                                        {"pct": t / 2, "insider": False, "isLp": False}]})
    variants += [
        {"topHolders": [{"pct": 50, "insider": False, "isLp": True}, {"pct": 10, "insider": True, "isLp": True}]},
        {"topHolders": [{"pct": 3, "insider": False, "isLp": False}] * 14},
        {"graphInsidersDetected": 10}, {"graphInsidersDetected": 49}, {"graphInsidersDetected": 50},
        {"graphInsidersDetected": None}, {"graphInsidersDetected": 9, "topHolders": [{"pct": 1, "insider": True, "isLp": False}]},
    ]
    for liq in (None, 0, 100, 4999, 5000, 9999, 10_000, 19_999, 20_000, 42_000, 49_999, 50_000, 199_999, 200_000,
                3_000_000):
        for locked in (None, 0, 19.9, 20, 49.9, 50, 89.9, 90, 100):
            variants.append({"liquidityUsd": liq, "lpLockedPct": locked})
    for mcap in (None, 0, 100_000, 6_000_000, 12_000_001, 50_000_000):
        variants.append({"marketCapUsd": mcap})
    variants += [{"liquidityUsd": 3_000_000, "mint": USDC, "lpLockedPct": 0},
                 {"liquidityUsd": 150_000, "mint": USDC}]
    for age in (None, 0, 30 * 60_000, H, 5 * H, D, 3 * D, 7 * D, 29 * D, 30 * D, 31 * D, 400 * D):
        variants.append({"pairCreatedAt": None if age is None else NOW - age})
    for buys, sells in ((None, 5), (5, None), (0, 0), (10, 10), (10, 14), (10, 13), (5, 11), (9, 19), (100, 250),
                        (3, 7), (0, 25), (50, 0)):
        variants.append({"buysH24": buys, "sellsH24": sells})
    variants += [{"volumeH24": 0}, {"volumeH24": None}, {"volumeH24": -5}, {"volumeH24": None, "pairCreatedAt": None},
                 {"pairCreatedAt": None, "volumeH24": 100}]
    risk_sets = [
        [], [{"name": "Mint authority enabled", "level": "danger", "description": "x"}],
        [{"name": "Freeze", "level": "DANGER", "description": ""}],
        [{"name": "Mutable metadata", "level": "warn", "description": ""}],
        [{"name": "Low liquidity", "level": "warn", "description": "", "value": "$10"}],
        [{"name": "Something", "level": "info", "description": "Holder concentration high"}],
        [{"name": "Copycat token", "level": "warn", "description": ""}],
        [{"name": "Creator history", "level": "warn", "description": ""}],
        [{"name": "Bundled launch", "level": "danger", "description": "insider"}],
        [{"name": "Transfer fee", "level": "warn", "description": "tax"}],
        [{"name": "Other", "level": "warn", "description": "Plain description"}],
        [{"name": "Other", "level": "warn", "description": ""}],
        [{"name": "A", "level": "danger", "description": "mint"}, {"name": "B", "level": "warn", "description": "lp"},
         {"name": "C", "level": "warn", "description": "fee"}, {"name": "D", "level": "danger", "description": "x"}],
        [{"name": "A", "level": "danger", "description": ""}] * 3,
    ]
    for rs in risk_sets:
        for mut in (True, False, None):
            variants.append({"risks": rs, "mutableMetadata": mut})
    variants += [{"risksKnown": False}, {"risksKnown": False, "mint": USDC}, {"rugged": True},
                 {"rugged": True, "risksKnown": False}]
    for cbp in (None, 0, 4.9, 5, 9.9, 10, 50):
        variants.append({"creatorBalancePct": cbp})
    variants += [{"source": "partial"}, {"source": "demo"}, {"demoLabel": "Custom demo"},
                 {"name": "Weird @name https://x.com", "symbol": "W"}, {"notes": ["note one", "note two"]}]
    for v in variants:
        snaps.append(base_snapshot(**v))
    # random snapshots
    risk_names = ["Mint authority", "Freeze", "Low LP", "Top holder", "Mutable", "Copycat", "Creator", "Bundle",
                  "Fee", "Odd"]
    for _ in range(700):
        n_h = rng.randint(0, 14)
        holders = [{"pct": round(rng.uniform(0, 40), 2), "insider": rng.random() < 0.2, "isLp": rng.random() < 0.15}
                   for _ in range(n_h)]
        risks = [{"name": rng.choice(risk_names), "level": rng.choice(["danger", "warn", "info"]),
                  "description": rng.choice(["", "desc", "tax here"])} for _ in range(rng.randint(0, 4))]
        mint = rng.choice([JUP, BONK, USDC, USDT, WSOL, MID])
        snaps.append(base_snapshot(
            mint=mint, source=rng.choice(["live", "demo", "partial"]),
            mintAuthority=rng.choice([None, "MA", "MA"]), freezeAuthority=rng.choice([None, None, "FA"]),
            authoritiesKnown=rng.random() < 0.85, topHolders=holders, holdersKnown=rng.random() < 0.85,
            graphInsidersDetected=rng.choice([None, 0, 5, 10, 30, 50, 84]),
            liquidityUsd=rng.choice([None, 0, 800, 6000, 25000, 60000, 250000, 2_500_000]),
            lpLockedPct=rng.choice([None, 0, 10, 30, 55, 90, 100]),
            marketCapUsd=rng.choice([None, 0, 50_000, 500_000, 5_000_000, 9e9]),
            pairCreatedAt=rng.choice([None, NOW - rng.randint(0, 500 * D)]),
            volumeH24=rng.choice([None, 0, 500, 90_000]), buysH24=rng.choice([None, 0, 5, 40, 500]),
            sellsH24=rng.choice([None, 0, 8, 60, 900]), risks=risks, risksKnown=rng.random() < 0.85,
            rugged=rng.random() < 0.05, jupVerified=rng.random() < 0.3, jupStrict=rng.random() < 0.3,
            creatorBalancePct=rng.choice([None, 0, 3, 6, 12]), mutableMetadata=rng.choice([None, True, False]),
            rugcheckScoreNormalised=rng.choice([None, 1, 15, 16, 60])))
    snapshots = [[s, rng.choice([NOW, NOW + 5 * H, NOW + 20 * D])] for s in snaps]

    # live snapshot building
    def pair(base=JUP, quote=WSOL, liq=100_000, chain="solana", **kw):
        p = {"chainId": chain, "pairAddress": "PAIR", "dexId": "raydium",
             "baseToken": {"address": base, "name": "Base Name", "symbol": "BASE"},
             "quoteToken": {"address": quote, "name": "Quote Name", "symbol": "QUOTE"},
             "liquidity": {"usd": liq}, "fdv": 800_000, "marketCap": 750_000, "pairCreatedAt": NOW - 9 * D,
             "volume": {"h24": 40_000}, "txns": {"h24": {"buys": 120, "sells": 100}}}
        p.update(kw)
        return p

    reports = [
        None,
        {},
        {"token": {"mintAuthority": None, "freezeAuthority": None, "supply": 1000}, "tokenMeta": {"name": "Meta", "symbol": "META", "mutable": False}},
        {"token": {"mintAuthority": "MA"}, "mintAuthority": None, "freezeAuthority": "FA"},
        {"mintAuthority": None, "freezeAuthority": None, "creator": "C", "creatorBalance": 50, "token": {"supply": 1000}},
        {"token": {"supply": 0, "mintAuthority": None, "freezeAuthority": None}, "creatorBalance": 5},
        {"token": {"supply": 5000, "mintAuthority": None, "freezeAuthority": None}, "creatorBalance": 0},
        {"topHolders": [{"pct": 10, "insider": True, "owner": "LP1"}, {"pct": 5, "owner": "W2", "address": "POOL2"},
                        {"pct": "3.5", "insider": False}],
         "knownAccounts": {"LP1": {"type": "AMM"}, "X": {"type": "creator"}, "POOL2": {"type": "LOCKER"},
                           "Y": {}},
         "markets": [{"pubkey": "MKT", "lp": {"lpLockedPct": 80, "quoteUSD": 1000, "baseUSD": 1000}},
                     {"pubkey": "MKT2", "lp": {"lpLockedPct": 20, "quoteUSD": 3000}},
                     {"lp": {"lpLockedPct": 50}}, {"pubkey": "Z", "lp": {"quoteUSD": 0, "lpLockedPct": 10}}],
         "risks": [{"name": "R1", "level": "danger", "value": "v"}, {"description": "only desc"}, {}],
         "score_normalised": 33, "totalMarketLiquidity": 55_000, "graphInsidersDetected": 12, "rugged": False,
         "verification": {"jup_verified": True, "jup_strict": False}},
        {"topHolders": [], "risks": None, "totalMarketLiquidity": 0, "rugged": True},
        {"topHolders": [{"pct": 7, "address": "MKT"}], "markets": [{"pubkey": "MKT"}],
         "verification": {"jup_strict": True}},
        {"tokenMeta": {"name": "", "symbol": ""}, "token": {"mintAuthority": 5}},
    ]
    summaries = [None, {}, {"lpLockedPct": 42, "score_normalised": 7, "risks": [{"name": "S", "level": "warn"}]},
                 {"lpLockedPct": None, "risks": []}, {"lpLockedPct": "30"}]
    pairsets = [None, [], [pair()], [pair(liq=10), pair(liq=900_000)], [pair(base=WSOL, quote=JUP)],
                [pair(chain="ethereum")], [pair(base=BONK, quote=USDC, chain="bsc"), pair(base=WSOL, quote=JUP, liq=5)],
                [pair(liquidity=None, marketCap=None)], [pair(baseToken=None)],
                [pair(liquidity={"usd": 0})]]
    live = []
    for r in reports:
        for s in summaries:
            for p in pairsets[:6]:
                live.append({"mint": JUP, "report": r, "summary": s, "pairs": p, "notes": ["n"],
                             "fetchedAt": "2026-12-23T03:00:00.000Z"})
    for p in pairsets:
        live.append({"mint": JUP, "report": reports[7], "summary": None, "pairs": p, "notes": [],
                     "fetchedAt": "2026-12-23T03:00:00.000Z"})
    for _ in range(150):
        live.append({"mint": rng.choice([JUP, WSOL]), "report": rng.choice(reports), "summary": rng.choice(summaries),
                     "pairs": rng.choice(pairsets), "notes": [], "fetchedAt": "2026-12-23T03:00:00.000Z"})

    ok_report = {"status": 200, "body": reports[7]}
    ok_summary = {"status": 200, "body": summaries[2]}
    ok_dex = {"status": 200, "body": {"pairs": [pair()]}}
    lookups = []
    mints = [USDC, JUP, BONK, MID, HIGH, "not-a-mint", "1" * 32]
    step_opts = [ok_report, ok_summary, ok_dex, {"status": 404}, {"status": 429}, {"status": 500}, {"status": 503},
                 {"error": "network"}, {"error": "abort"}, {"badJson": True}, {"status": 200, "body": None},
                 {"status": 200, "body": {}}, {"status": 200, "body": {"pairs": []}},
                 {"status": 200, "body": {"pairs": None}}, {"status": 204, "raw": ""}]
    for m in mints:
        for st in step_opts:
            lookups.append({"mint": m, "steps": {"report": st if st is not ok_summary else ok_report,
                                                 "summary": ok_summary, "dex": ok_dex}, "now": NOW})
            lookups.append({"mint": m, "steps": {"report": ok_report, "summary": st, "dex": ok_dex}, "now": NOW})
            lookups.append({"mint": m, "steps": {"report": ok_report, "summary": ok_summary, "dex": st}, "now": NOW})
    for _ in range(200):
        lookups.append({"mint": rng.choice(mints), "steps": {"report": rng.choice(step_opts),
                                                             "summary": rng.choice(step_opts),
                                                             "dex": rng.choice(step_opts)},
                        "now": NOW + rng.randint(0, 10 * D)})
    for st in step_opts:
        lookups.append({"mint": JUP, "steps": {"report": st, "summary": st, "dex": st}, "now": NOW})

    urls = [USDC, JUP, MID, "bad", ""]
    allowed = ["https://api.rugcheck.xyz/v1/tokens/%s/report" % USDC,
               "https://api.rugcheck.xyz/v1/tokens/%s/report/summary" % USDC,
               "https://api.dexscreener.com/latest/dex/tokens/%s" % JUP, "https://evil.example/steal",
               "https://rugcheck.xyz/tokens/" + USDC, "http://api.rugcheck.xyz/v1/tokens/%s/report" % USDC,
               "https://api.rugcheck.xyz/v1/tokens/%s/report/summary/x" % USDC,
               "https://api.dexscreener.com/latest/dex/tokens/%s?a=1" % JUP,
               "https://api.dexscreener.com/latest/dex/tokens/short"]

    return {"b58": b58, "secrets": secrets, "extract": extract, "validate": validate, "fmt": fmt, "grades": grades,
            "snapshots": snapshots, "demoNow": [NOW, NOW + 3 * D, NOW - 10 * D],
            "demoMint": [[MID, NOW], [HIGH, NOW], [USDC, NOW], [JUP, NOW]],
            "urls": urls, "allowed": allowed, "liveSnap": live, "lookups": lookups}


def _try(fn):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        return {"thrown": "Error" if isinstance(e, ValueError) else "TypeError"}


class MockFetch:
    def __init__(self, steps, calls):
        self.steps = steps
        self.calls = calls

    def __call__(self, url, timeout_ms):
        self.calls.append(url)
        if "/report/summary" in url:
            step = self.steps.get("summary")
        elif "rugcheck" in url:
            step = self.steps.get("report")
        else:
            step = self.steps.get("dex")
        if not step or step.get("error") == "network":
            raise TypeError("fetch failed")
        if step.get("error") == "abort":
            raise TimeoutError("aborted")
        if step.get("badJson"):
            return {"status": 200, "body": None, "bad_json": True}
        status = step.get("status", 200)
        if "raw" in step:
            try:
                return {"status": status, "body": json.loads(step["raw"])}
            except ValueError:
                return {"status": status, "body": None, "bad_json": True}
        return {"status": status, "body": copy.deepcopy(step.get("body"))}


def python_outputs(c):
    out = {}
    out["b58"] = [_try(lambda s=s: [None if B58.decode_base58(s) is None else list(B58.decode_base58(s)),
                                   B58.is_valid_solana_mint(s), B58.shorten_mint(s), B58.shorten_mint(s, 6)])
                  for s in c["b58"]]
    out["secret"] = [B58.looks_like_wallet_secret(s) for s in c["secrets"]]
    out["extract"] = [B58.extract_mint_candidate(s) for s in c["extract"]]
    out["validate"] = [B58.validate_mint_input(s) for s in c["validate"]]
    f = c["fmt"]
    out["format"] = {
        "usd": [FMT.format_usd(v) for v in f["usd"]],
        "pct": [FMT.format_pct(v) if d is None else FMT.format_pct(v, d) for v, d in f["pct"]],
        "age": [FMT.format_age(a, n) for a, n in f["age"]],
        "stamp": [FMT.format_timestamp(v) for v in f["stamp"]],
        "clamp": [FMT.clamp(v, a, b) for v, a, b in f["clamp"]],
    }
    out["grades"] = [SC.grade_from_score(s) for s in c["grades"]]

    def snap_out(snap, now):
        card = SC.score_snapshot(copy.deepcopy(snap), now)
        return {"card": card, "major": SC.is_verified_major(snap), "summary": SUM.build_share_summary(card)}
    out["snapshots"] = [_try(lambda s=s, n=n: snap_out(s, n)) for s, n in c["snapshots"]]

    def demo_out(i, now):
        card = demos.demo_scorecard(i, now)
        return {"card": card, "summary": SUM.build_share_summary(card)}
    out["demos"] = [[_try(lambda i=i, n=n: demo_out(i, n)) for i in ("mid", "high")] for n in c["demoNow"]]
    out["demoMint"] = [demos.demo_scorecard_for_mint(m, n) for m, n in c["demoMint"]]
    out["demoSnap"] = [demos.mid_risk_snapshot("2026-12-23T03:00:00.000Z"),
                       demos.high_risk_snapshot("2026-12-23T03:00:00.000Z")]
    out["demoFlags"] = [demos.is_demo_mint(m) for m, _ in c["demoMint"]]
    out["urls"] = [_try(lambda m=m: (lambda u: [u, [LK.is_allowed_public_lookup_url(x) for x in u]])(
        LK.build_public_lookup_urls(m))) for m in c["urls"]]
    out["allowed"] = [LK.is_allowed_public_lookup_url(u) for u in c["allowed"]]
    out["liveSnap"] = [_try(lambda a=a: LK.build_live_snapshot(a["mint"], a["report"], a["summary"], a["pairs"],
                                                              a["notes"], a["fetchedAt"])) for a in c["liveSnap"]]
    lookups = []
    for case in c["lookups"]:
        calls = []
        r = _try(lambda case=case, calls=calls: LK.lookup_token(case["mint"], fetch_impl=MockFetch(case["steps"], calls),
                                                               now=case["now"]))
        lookups.append({"result": r, "calls": calls,
                        "summary": SUM.build_share_summary(r["card"]) if isinstance(r, dict) and r.get("ok") else None})
    out["lookups"] = lookups
    return out


def norm(x):
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items() if v != "undef"}
    if isinstance(x, list):
        return [norm(v) for v in x]
    if isinstance(x, float):
        if math.isnan(x):
            return "num:NaN"
        if math.isinf(x):
            return "num:Infinity" if x > 0 else "num:-Infinity"
        if x.is_integer() and abs(x) < 1e15:
            return int(x)
    return x


def diff(a, b, path=""):
    a, b = norm(a), norm(b)
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append("%s.%s missing (py=%s js=%s)" % (path, k, k in a, k in b))
            else:
                out += diff(a[k], b[k], path + "." + k)
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return ["%s length py=%d js=%d" % (path, len(a), len(b))]
        out = []
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            out += diff(x, y, "%s[%d]" % (path, i))
        return out
    if isinstance(a, bool) != isinstance(b, bool):
        return ["%s py=%r js=%r" % (path, a, b)]
    if a != b:
        return ["%s py=%r js=%r" % (path, a, b)]
    return []


def count_leaves(x):
    if isinstance(x, dict):
        return sum(count_leaves(v) for v in x.values()) or 1
    if isinstance(x, list):
        return sum(count_leaves(v) for v in x) or 1
    return 1


FIXED_WALL_MS = 1798239600000


def main():
    demos._wall_iso = lambda: FMT.iso_from_ms(FIXED_WALL_MS)
    cases = build_cases()
    cpath = os.path.join(HERE, ".parity_cases.json")
    with open(cpath, "w", encoding="utf-8") as fh:
        json.dump(cases, fh)
    ref = os.path.join(ROOT, "reference")
    proc = subprocess.run(["node", "--import", "./hooks/register.mjs", os.path.join(HERE, "parity_ref.mjs"), cpath],  # noqa: S603,S607  # nosec B603 B607 - fixed local node command
                          cwd=ref, capture_output=True, text=True, timeout=300, check=False)
    try:
        os.remove(cpath)
    except OSError:
        pass
    if proc.returncode != 0:
        print("reference failed:", proc.stderr[-3000:])
        return 1
    js = json.loads(proc.stdout)
    py = python_outputs(cases)
    total = 0
    bad = 0
    groups = 0
    for key in sorted(js):
        d = diff(py.get(key), js[key], key)
        n = count_leaves(js[key])
        total += n
        bad += len(d)
        v = js[key]
        groups += len(v) if isinstance(v, (list, dict)) else 1
        print("%-10s comparisons=%6d mismatches=%d" % (key, n, len(d)))
        for line in d:
            print("   ", line[:400])
    print("TOTAL case groups=%d comparisons=%d mismatches=%d" % (groups, total, bad))
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
