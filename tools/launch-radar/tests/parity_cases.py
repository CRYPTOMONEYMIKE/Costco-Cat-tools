"""Parity cases + Python outputs, compared with the Launch Radar web TypeScript v2 reference (parity_ref.mjs)."""
import json
import os
import random  # nosec B311 - deterministic fixtures only, not security
import subprocess  # nosec B404 - runs the local node reference only
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from lradar import base58 as B58, demos, dexscreener as DX, format as FMT, scoring as SC  # noqa: E402
from lradar import summary as SUM, validate as VAL, web_secrets as WS  # noqa: E402

USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
JUP = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
PHRASE = "abandon ability able about above absent absorb abstract absurd abuse access accident"
B58A = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
NOW = 1798200000000  # 2026-12-25 12:00 UTC
WIF = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ"


def rnd_addr(rng, n=44):
    return "".join(rng.choice(B58A) for _ in range(n))


def build_cases():
    rng = random.Random(20261225)  # noqa: S311  # nosec B311
    b58 = ["", "1", "111", "1" * 32, "1" * 44, USDC, JUP, WIF, "0OIl", USDC + "Z", "abc", "z" * 43]
    for n in (31, 32, 33, 43, 44, 45, 50, 51, 52, 64, 79, 80, 85, 87, 88, 90, 91):
        for _ in range(4):
            b58.append(rnd_addr(rng, n))
    b58 += [demos.HEALTHY_DEMO_MINT, demos.THIN_DEMO_MINT, demos.HIGH_RISK_DEMO_MINT, "  " + USDC + "  "]

    secrets = ["", "   ", PHRASE, PHRASE.upper(), "  " + PHRASE + "  ", " ".join(PHRASE.split()[:11]),
               " ".join(["word"] * 15), " ".join(["word"] * 24), " ".join(["word"] * 13), " ".join(["word"] * 21),
               " ".join(["a"] * 12), "word " * 12, "one, two", USDC, JUP, WIF,
               "0x" + "a" * 64, "b" * 64, "c" * 128, "d" * 63, "e" * 65, "ff " * 5, "x" + "a" * 64,
               "[" + ",".join(["12"] * 64) + "]", "[" + ",".join(["1"] * 31) + "]", "[" + ",".join(["1"] * 32) + "]",
               "[" + ",".join(["256"] * 64) + "]", '{"secretKey":[' + ",".join(["7"] * 64) + "]}",
               '{"secret_key":[' + ",".join(["7"] * 32) + "]}", '{"publicKey":"abc"}', "[[1,2],[3]]",
               "[" + ",".join(["3"] * 40), '{"secretKey": [' + ",".join(["3"] * 33), "[abc", "[1.5," + ",".join(["1"] * 31) + "]",
               "hello world", "my seed phrase", "a" * 4001, "a" * 4000, PHRASE + " " + USDC,
               "check " + "0x" + "f" * 64 + " please"]
    for n in (31, 32, 44, 45, 64, 79, 80, 84, 85, 87, 88, 90, 91):
        secrets.append(rnd_addr(rng, n))
    secrets.append("key: " + rnd_addr(rng, 88))
    secrets.append("[" + ",".join(str(rng.randint(0, 255)) for _ in range(64)) + "]")
    secrets.append("[" + ",".join(str(rng.randint(0, 255)) for _ in range(32)) + "]")

    validate = secrets + ["", "  ", "hello", "not-a-mint", USDC, " " + USDC + "\n", "1" * 31, "1" * 32,
                          "0OIl1111111111111111111111111111111", demos.THIN_DEMO_MINT]

    fmt = {
        "usd": [None, 0, 1, 2.5, 999.4, 999.5, 1000, 1234.5, 12345, 999949, 999950, 1_000_000, 9.2e6, 1.85e6,
                999_999_999, 1e9, 1.234e9, -1500, -0.4, 0.5, 1.5, 123456789012],
        "pct": [[None, None], [0, None], [-0.0, None], [0.4, None], [-3.2, None], [12.55, None], [62, None],
                [140, None], [-99.123, 2], [1.25, 0], [2.5, 0], [-2.5, 0]],
        "ratio": [[None, None], [0, None], [5, None], [316.13, None], [2.25, None], [0.333, None], [1.05, 2],
                  [12345.678, 1]],
        "age": [[None, NOW], [0, NOW], [NOW - 60_000, NOW], [NOW - 3 * 60_000, NOW], [NOW - 59 * 60_000, NOW],
                [NOW - 60 * 60_000, NOW], [NOW - 47 * 3_600_000, NOW], [NOW - 48 * 3_600_000, NOW],
                [NOW - 59 * 86_400_000, NOW], [NOW - 60 * 86_400_000, NOW], [NOW - 420 * 86_400_000, NOW],
                [NOW - 719 * 86_400_000, NOW], [NOW - 720 * 86_400_000, NOW], [NOW - 1500 * 86_400_000, NOW],
                [NOW + 5000, NOW], [5, 4]],
        "stamp": ["2026-12-23T06:00:00.000Z", "2026-01-05T00:05:00Z", "2026-07-04T12:00:00Z",
                  "2026-12-25T23:59:59.999Z", "garbage", ""],
        "receipt": ["2026-12-23T06:00:00.000Z", "2026-01-05T00:05:00Z", "garbage"],
        "short": [[USDC, None], [USDC, 6], ["abcdefghij", 4], ["abcdefghi", 4], ["", None]],
        "clip": [["  abc  ", None], ["x" * 60, None], ["y" * 48, None], ["  " + "z" * 20 + "  ", 10],
                 ["emoji \U0001F680\U0001F680 name", 8]],
    }

    def snap(**kw):
        base = {"mint": USDC, "name": "USD Coin", "symbol": "USDC", "source": "live", "pairAddress": "PAIR",
                "dexId": "raydium", "quoteSymbol": "SOL", "liquidityUsd": 100_000, "fdvUsd": 1_000_000,
                "pairCreatedAt": NOW - 10 * 86_400_000, "volumeH1": 10_000, "volumeH24": 200_000,
                "buysH1": 50, "sellsH1": 40, "buysH24": 900, "sellsH24": 800, "priceChangeM5": 1.0,
                "priceChangeH1": 2.0, "priceChangeH24": -5.0, "pairCount": 1, "notes": [],
                "fetchedAt": FMT.iso_from_ms(NOW)}
        base.update(kw)
        return base

    snapshots = []
    for s in (demos.healthy_snapshot(NOW), demos.thin_snapshot(NOW), demos.high_risk_snapshot(NOW)):
        snapshots.append([s, NOW])
    fixed = [
        snap(liquidityUsd=None), snap(liquidityUsd=0), snap(liquidityUsd=9_999), snap(liquidityUsd=10_000),
        snap(liquidityUsd=29_999), snap(liquidityUsd=30_000), snap(liquidityUsd=99_999), snap(liquidityUsd=100_000),
        snap(liquidityUsd=499_999), snap(liquidityUsd=500_000),
        snap(pairCreatedAt=None), snap(pairCreatedAt=NOW - 60_000), snap(pairCreatedAt=NOW - 5 * 60_000),
        snap(pairCreatedAt=NOW - 59 * 60_000), snap(pairCreatedAt=NOW - 3_600_000),
        snap(pairCreatedAt=NOW - 23 * 3_600_000), snap(pairCreatedAt=NOW - 86_400_000),
        snap(pairCreatedAt=NOW - 6 * 86_400_000), snap(pairCreatedAt=NOW - 7 * 86_400_000),
        snap(pairCreatedAt=NOW - 29 * 86_400_000), snap(pairCreatedAt=NOW - 30 * 86_400_000),
        snap(pairCreatedAt=NOW + 60_000),
        snap(fdvUsd=None), snap(liquidityUsd=5_000, fdvUsd=600_000), snap(liquidityUsd=20_000, fdvUsd=500_000),
        snap(liquidityUsd=600_000, fdvUsd=90_000_000), snap(liquidityUsd=150_000, fdvUsd=30_000_000),
        snap(volumeH24=None, volumeH1=None), snap(volumeH24=5_000_000), snap(volumeH1=2_000_000),
        snap(volumeH24=3_000_000), snap(volumeH1=900_000), snap(volumeH24=100, pairCreatedAt=NOW - 7_200_000),
        snap(volumeH24=100, pairCreatedAt=NOW - 600_000), snap(volumeH24=5_000), snap(volumeH1=100),
        snap(buysH1=None, sellsH1=None, buysH24=None, sellsH24=None), snap(buysH1=5, sellsH1=30),
        snap(buysH24=10, sellsH24=60), snap(buysH1=40, sellsH1=2), snap(buysH24=100, sellsH24=5),
        snap(buysH1=80, sellsH1=20), snap(buysH24=80, sellsH24=20), snap(buysH1=0, sellsH1=0, buysH24=0, sellsH24=0),
        snap(buysH1=None, sellsH1=None), snap(buysH24=None, sellsH24=None),
        snap(priceChangeM5=None, priceChangeH1=None, priceChangeH24=None), snap(priceChangeM5=-45),
        snap(priceChangeH1=85), snap(priceChangeH24=-350), snap(priceChangeM5=25), snap(priceChangeH1=-41),
        snap(priceChangeH24=151), snap(priceChangeM5=-11), snap(priceChangeH1=21), snap(priceChangeH24=-61),
        snap(pairCount=0), snap(pairCount=2), snap(pairCount=3), snap(pairCount=4, liquidityUsd=10_000),
        snap(pairCount=5, liquidityUsd=60_000), snap(pairCount=9, liquidityUsd=10_000),
        snap(pairCount=12, liquidityUsd=200_000), snap(pairCount=1, dexId="", quoteSymbol=""),
        snap(liquidityUsd=None, fdvUsd=None, pairCreatedAt=None, volumeH1=None, volumeH24=None, buysH1=None,
             sellsH1=None, buysH24=None, sellsH24=None, priceChangeM5=None, priceChangeH1=None, priceChangeH24=None,
             pairCount=0),
    ]
    snapshots += [[s, NOW] for s in fixed]

    def rnum(choices):
        return rng.choice(choices)

    for _ in range(250):
        liq = rnum([None, 0, 500, 3_100, 8_400, 9_999, 12_000, 29_000, 45_000, 99_000, 120_000, 480_000, 700_000,
                    2_000_000, round(rng.uniform(0, 3_000_000), 2)])
        s = snap(
            liquidityUsd=liq,
            fdvUsd=rnum([None, 0, 1000, 50_000, 420_000, 980_000, 9_200_000, round(rng.uniform(0, 5e8), 2)]),
            pairCreatedAt=rnum([None, 0, NOW - rng.randint(0, 800) * 60_000 * rng.choice([1, 60, 1440]),
                                NOW + 10_000]),
            volumeH1=rnum([None, 0, 100, 5_000, 21_000, 186_000, round(rng.uniform(0, 5e6), 2)]),
            volumeH24=rnum([None, 0, 50, 1000, 21_000, 186_000, 610_000, round(rng.uniform(0, 5e7), 2)]),
            buysH1=rnum([None, 0, 3, 20, 40, 64, 86, 210, rng.randint(0, 500)]),
            sellsH1=rnum([None, 0, 1, 2, 18, 30, 41, 79, rng.randint(0, 500)]),
            buysH24=rnum([None, 0, 10, 80, 100, 1420, rng.randint(0, 5000)]),
            sellsH24=rnum([None, 0, 5, 18, 40, 60, 1360, rng.randint(0, 5000)]),
            priceChangeM5=rnum([None, 0, 0.4, -11, 12.5, 25, -45, 62, round(rng.uniform(-100, 300), 2)]),
            priceChangeH1=rnum([None, 0, 1.8, 21, -41, 48, 85, 140, round(rng.uniform(-100, 900), 2)]),
            priceChangeH24=rnum([None, 0, -3.2, 61, 140, -151, 350, round(rng.uniform(-100, 2000), 2)]),
            pairCount=rng.choice([0, 1, 2, 3, 4, 5, 8, 9, 11, 15]),
            source=rng.choice(["live", "demo"]),
        )
        snapshots.append([s, NOW - rng.randint(0, 1000)])

    def pair(mint=USDC, chain="solana", **kw):
        p = {"chainId": chain, "dexId": "raydium", "pairAddress": "P" + str(rng.randint(1000, 9999)),
             "baseToken": {"address": mint, "name": "USD Coin", "symbol": "USDC"},
             "quoteToken": {"address": "So11111111111111111111111111111111111111112", "symbol": "SOL"},
             "liquidity": {"usd": 1000}, "fdv": 5000, "pairCreatedAt": NOW - 1000, "volume": {"h1": 10, "h24": 100},
             "txns": {"h1": {"buys": 1, "sells": 2}, "h24": {"buys": 3, "sells": 4}},
             "priceChange": {"m5": 0.1, "h1": -1, "h24": 5}}
        p.update(kw)
        return p

    pick = [[USDC, []], [USDC, [pair()]], [USDC, [pair(liquidity={"usd": 5}), pair(liquidity={"usd": 50})]],
            [USDC, [pair(chain="ethereum"), pair(chain="SOLANA")]], [USDC, [pair(mint=JUP)]],
            [USDC, [pair(baseToken={"address": JUP}), pair()]], [USDC, [pair(liquidity=None), pair()]],
            [USDC, [pair()]], [USDC, [pair(chain=None)]]]
    snap_from = [[USDC, [pair()], "2026-12-25T12:00:00.000Z"],
                 [USDC, [pair(), pair(liquidity={"usd": 9000})], "2026-12-25T12:00:00.000Z"],
                 [USDC, [pair(chain="bsc")], "2026-12-25T12:00:00.000Z"],
                 [USDC, [pair(baseToken={"address": USDC}, fdv=None, marketCap=777)], "F"],
                 [USDC, [pair(baseToken={"address": USDC, "name": "  " + "N" * 80, "symbol": "S" * 30},
                              quoteToken={"symbol": "Q" * 30}, dexId="d" * 40)], "F"],
                 [USDC, [pair(liquidity={"usd": -5}, fdv="12", pairCreatedAt=-1, volume={"h1": "3"},
                              txns={"h1": {"buys": 1.5}}, priceChange={"m5": -3, "h1": None})], "F"],
                 [USDC, [pair(pairAddress=None)], "F"]]
    for _ in range(60):
        ps = []
        for _ in range(rng.randint(0, 5)):
            ps.append(pair(mint=rng.choice([USDC, USDC, JUP]), chain=rng.choice(["solana", "solana", "Solana", "bsc"]),
                           liquidity=rng.choice([{"usd": rng.randint(0, 100000)}, None, {"usd": None}]),
                           fdv=rng.choice([None, rng.randint(0, 10**7)]),
                           pairCreatedAt=rng.choice([None, NOW - rng.randint(0, 10**9)])))
        pick.append([USDC, ps])
        snap_from.append([USDC, ps, "2026-12-25T12:00:00.000Z"])

    urls = [USDC, JUP, "hello", "1" * 31, demos.HIGH_RISK_DEMO_MINT]
    allowed = [DX.DEXSCREENER_TOKEN_URL + "/" + USDC, DX.DEXSCREENER_TOKEN_URL + "/hello",
               "http://api.dexscreener.com/latest/dex/tokens/" + USDC,
               "https://evil.example/latest/dex/tokens/" + USDC, DX.DEXSCREENER_TOKEN_URL + "/" + USDC + "?x=1"]
    numbers = [None, 0, -1, 1.5, "3", True, False, "abc"]

    good = {"pairs": [pair(liquidity={"usd": 250_000}, fdv=2_000_000, pairCreatedAt=NOW - 40 * 86_400_000)]}
    scans = []
    for raw in [PHRASE, WIF, "0x" + "a" * 64, "[" + ",".join(["1"] * 64) + "]", "", "   ", "hello", "1" * 31,
                demos.HEALTHY_DEMO_MINT, demos.THIN_DEMO_MINT, demos.HIGH_RISK_DEMO_MINT, " " + demos.THIN_DEMO_MINT]:
        scans.append({"raw": raw, "now": NOW, "step": {"body": good}})
    live_steps = [
        {"body": good},
        {"body": {"pairs": []}},
        {"body": {"pairs": None}},
        {"body": {}},
        {"body": {"pairs": [pair(chain="bsc")]}},
        {"body": {"pairs": [pair(mint=JUP)]}},
        {"body": {"pairs": [pair(liquidity={"usd": 4_000}, fdv=900_000, pairCreatedAt=NOW - 120_000,
                                volume={"h1": 80_000, "h24": 80_000}, txns={"h1": {"buys": 150, "sells": 10},
                                                                         "h24": {"buys": 150, "sells": 10}},
                                priceChange={"m5": 30, "h1": 90, "h24": 90}),
                            pair(liquidity={"usd": 900})]}},
        {"status": 429, "body": {}},
        {"status": 500, "body": {}},
        {"status": 404, "body": {}},
        {"error": "network"},
        {"error": "abort"},
        {"badJson": True},
        {"body": [1, 2]},
        {"body": {"pairs": "nope"}},
    ]
    for st in live_steps:
        scans.append({"raw": USDC, "now": NOW, "step": st})
    for _ in range(40):
        ps = []
        for _ in range(rng.randint(0, 4)):
            ps.append(pair(mint=rng.choice([USDC, USDC, JUP]), chain=rng.choice(["solana", "solana", "base"]),
                           liquidity=rng.choice([{"usd": rng.randint(0, 900000)}, None]),
                           fdv=rng.choice([None, rng.randint(0, 10**8)]),
                           marketCap=rng.choice([None, rng.randint(0, 10**8)]),
                           pairCreatedAt=rng.choice([None, NOW - rng.randint(0, 60) * 60_000 * rng.choice([1, 60, 24])]),
                           volume=rng.choice([None, {"h1": rng.randint(0, 10**6), "h24": rng.randint(0, 10**7)}]),
                           txns=rng.choice([None, {"h1": {"buys": rng.randint(0, 300), "sells": rng.randint(0, 300)},
                                                    "h24": {"buys": rng.randint(0, 3000), "sells": rng.randint(0, 3000)}}]),
                           priceChange=rng.choice([None, {"m5": rng.randint(-90, 200), "h1": rng.randint(-90, 500),
                                                          "h24": rng.randint(-99, 3000)}])))
        scans.append({"raw": rng.choice([USDC, "  " + USDC + " "]), "now": NOW, "step": {"body": {"pairs": ps}}})

    return {"b58": b58, "secrets": secrets, "validate": validate, "fmt": fmt, "snapshots": snapshots,
            "verdicts": list(range(0, 101)) + [-5, 150], "demoNow": [NOW, NOW - 86_400_000, 1798243199999],
            "demoMint": [[demos.HEALTHY_DEMO_MINT, NOW], [demos.THIN_DEMO_MINT, NOW], [demos.HIGH_RISK_DEMO_MINT, NOW],
                         [USDC, NOW]],
            "pick": pick, "snapFrom": snap_from, "urls": urls, "allowed": allowed, "numbers": numbers,
            "scans": scans}


class PyFetchError(DX.FetchError):
    pass


def py_fetch_factory(step, calls):
    def f(url):
        calls.append(url)
        if step.get("error") == "network":
            raise DX.FetchError("offline")
        if step.get("error") == "abort":
            raise DX.FetchError("timed out")
        if step.get("badJson"):
            raise DX.FetchError("offline")
        status = step.get("status", 200)
        if status == 429:
            raise DX.FetchError("rate-limit")
        if not (200 <= status < 300):
            raise DX.FetchError("HTTP %d" % status)
        return step.get("body")
    return f


def norm(x):
    return json.loads(json.dumps(x, default=str))


def python_outputs(cases):
    out = {}
    out["b58"] = [[(list(B58.decode_base58(s)) if B58.decode_base58(s) is not None else None),
                   B58.is_valid_solana_ca(s), B58.is_wif_private_key(s), B58.is_solana_secret_key(s),
                   B58.CA_REGEX.match(s) is not None] for s in cases["b58"]]
    out["secret"] = [WS.looks_like_wallet_secret(s) for s in cases["secrets"]]
    out["validate"] = [VAL.validate_scan_input(s) for s in cases["validate"]]
    f = cases["fmt"]
    out["format"] = {
        "usd": [FMT.format_usd(v) for v in f["usd"]],
        "pct": [FMT.format_pct(v) if d is None else FMT.format_pct(v, d) for v, d in f["pct"]],
        "ratio": [FMT.format_ratio(v) if d is None else FMT.format_ratio(v, d) for v, d in f["ratio"]],
        "age": [FMT.format_age(c, n) for c, n in f["age"]],
        "stamp": [FMT.format_timestamp(v) for v in f["stamp"]],
        "receipt": [FMT.format_receipt_timestamp(v) for v in f["receipt"]],
        "short": [FMT.shorten_ca(v) if s is None else FMT.shorten_ca(v, s) for v, s in f["short"]],
        "clip": [FMT.clip_text(v) if m is None else FMT.clip_text(v, m) for v, m in f["clip"]],
    }
    snaps = []
    for snap, now in cases["snapshots"]:
        card = SC.score_snapshot(snap, now)
        snaps.append({"card": card, "metrics": SC.top_metrics(card), "summary": SUM.build_share_summary(card)})
    out["snapshots"] = snaps
    out["verdicts"] = [SC.verdict_from_score(s) for s in cases["verdicts"]]
    out["demos"] = [[{"card": demos.demo_card(i, now), "summary": SUM.build_share_summary(demos.demo_card(i, now))}
                     for i in ("healthy", "thin", "high")] for now in cases["demoNow"]]
    out["demoMint"] = [demos.demo_card_for_mint(m, now) for m, now in cases["demoMint"]]
    out["pick"] = [{"pair": DX.pick_top_pair(m, p)[0], "count": DX.pick_top_pair(m, p)[1]} for m, p in cases["pick"]]
    out["snapFrom"] = [DX.snapshot_from_pairs(m, p, fa) for m, p, fa in cases["snapFrom"]]
    urls = []
    for m in cases["urls"]:
        try:
            u = DX.build_dexscreener_url(m)
            urls.append([u, DX.is_allowed_dexscreener_url(u)])
        except ValueError:
            urls.append(["ERR", False])
    out["urls"] = urls
    out["allowed"] = [DX.is_allowed_dexscreener_url(u) for u in cases["allowed"]]
    out["numbers"] = [[DX.as_number(v), DX.as_signed_number(v)] for v in cases["numbers"]]
    scans = []
    for c in cases["scans"]:
        calls = []
        r = DX.scan_contract(c["raw"], c["now"], fetch_impl=py_fetch_factory(c["step"], calls))
        scans.append({"result": r, "calls": calls, "summary": SUM.build_share_summary(r["card"]) if r["ok"] else None})
    out["scans"] = scans
    return norm(out)


def diff(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                # demoLabel absent vs undefined: both normalize to missing
                out.append("%s.%s missing on %s" % (path, k, "py" if k not in a else "js"))
                continue
            out += diff(a[k], b[k], path + "." + k)
        return out
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return ["%s length %d vs %d" % (path, len(a), len(b))]
        out = []
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            out += diff(x, y, "%s[%d]" % (path, i))
        return out
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return [] if abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b)) else ["%s %r vs %r" % (path, a, b)]
    return [] if a == b else ["%s %r vs %r" % (path, a, b)]


def count_leaves(x):
    if isinstance(x, dict):
        return sum(count_leaves(v) for v in x.values()) or 1
    if isinstance(x, list):
        return sum(count_leaves(v) for v in x) or 1
    return 1


def main():
    cases = build_cases()
    cpath = os.path.join(HERE, ".parity_cases.json")
    with open(cpath, "w", encoding="utf-8") as fh:
        json.dump(cases, fh)
    ref_app = os.path.join(ROOT, "reference", "app")
    proc = subprocess.run(["node", "--import", "./hooks/register.mjs", os.path.join(HERE, "parity_ref.mjs"), cpath],  # noqa: S603,S607  # nosec B603 B607 - fixed local node command
                          cwd=ref_app, capture_output=True, text=True, timeout=300, check=False)
    if proc.returncode != 0:
        print("reference failed:", proc.stderr[-2000:])
        return 1
    js = json.loads(proc.stdout)

    def drop_undef(x):
        if isinstance(x, dict):
            return {k: drop_undef(v) for k, v in x.items() if v != "undef"}
        if isinstance(x, list):
            return [drop_undef(v) for v in x]
        return x
    js = drop_undef(js)
    py = python_outputs(cases)
    total = 0
    bad = 0
    for key in sorted(js):
        d = diff(py.get(key), js[key], key)
        n = count_leaves(js[key])
        total += n
        bad += len(d)
        print("%-10s comparisons=%5d mismatches=%d" % (key, n, len(d)))
        for line in d[:8]:
            print("   ", line[:300])
    print("TOTAL comparisons=%d mismatches=%d" % (total, bad))
    try:
        os.remove(cpath)
    except OSError:
        pass
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
