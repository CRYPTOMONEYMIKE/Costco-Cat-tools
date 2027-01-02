"""Parity cases + Python outputs, compared with the Tokenomics Lab web TypeScript reference (parity_ref.mjs)."""
import json
import math
import os
import random  # nosec B311 - deterministic fixtures only, not security
import subprocess  # noqa: S404  # nosec B404 - runs the local node reference only
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from tlab import export_card as EC, format as F, math as M, presets as P, summary as S  # noqa: E402

KEYS = ["circulatingSupply", "totalSupply", "price", "poolLiquidityUsd", "top10HolderPct", "monthlyUnlockPct",
        "nextCliffPct", "positionUsd"]


def enc(v):
    if isinstance(v, float) and not math.isfinite(v):
        return "NaN" if math.isnan(v) else ("Infinity" if v > 0 else "-Infinity")
    return v


def dec(v):
    if v == "NaN":
        return math.nan
    if v == "Infinity":
        return math.inf
    if v == "-Infinity":
        return -math.inf
    return v


def dec_inputs(o):
    return {k: dec(v) for k, v in o.items()}


def build_cases():
    rng = random.Random(20261225)  # noqa: S311  # nosec B311 - deterministic fixtures only
    c = {}
    fmt = []
    specials = [0, 1, -1, 0.5, 0.0001, 0.000099999, 0.00005, 1e-7, 2.5e-7, 0.002, 0.999999, 1.005, 2.675, 999.995,
                1000, 9999.995, 10000, 12345.678, 999999.5, 1e6, 1234567.891, 1e9, 2.5e9, -1234.5, -0.0005, 1e21,
                1.5e300, 1234.5678, 0.123456789, 88.888, 99.99999, 100, 5e-5, 1e-4, 0.1 + 0.2, 1 / 3]
    for v in specials:
        for d in (None, 0, 1, 2, 3):
            fmt.append([enc(v), d])
    for v in (math.nan, math.inf, -math.inf):
        fmt.append([enc(v), None])
        fmt.append([enc(v), 2])
    for _ in range(1500):
        e = rng.uniform(-9, 11)
        v = rng.uniform(-1, 1) * 10 ** e
        fmt.append([v, rng.choice([None, 0, 1, 2, 3, 4])])
    c["fmt"] = fmt

    c["parse"] = ["", " ", "-", ".", "0", "1,000", "$1,234.50", "12%", " 42 ", "1e3", "0x10", "abc", "1_000",
                  "--1", "-5", "+5", ".5", "5.", "Infinity", "-Infinity", "1e309", "\u00a07\u00a0", "1 000",
                  "$,%", "0.000000001", "1,2,3", "-0", "1e-7", "\t9\n", "\uff11\uff12", "1.2.3", "0b11",
                  "nan", "NaN", "5%", "$", ",", "1e", "+", "1,000,000,000"]
    for _ in range(300):
        s = "".join(rng.choice("0123456789.,$%-e+ xXabcdefkMB ") for _ in range(rng.randrange(0, 9)))
        c["parse"].append(s)

    c["stamp"] = [[2026, 11, 23, 6, 18], [2026, 0, 1, 0, 0], [2026, 11, 25, 23, 59], [2027, 5, 9, 12, 5]]

    inputs = []
    for p in P.PRESETS:
        inputs.append({k: p["inputs"][k] for k in KEYS})
    base = {"circulatingSupply": 1000, "totalSupply": 1000, "price": 1, "poolLiquidityUsd": 2000,
            "top10HolderPct": 20, "monthlyUnlockPct": 0, "nextCliffPct": 0, "positionUsd": 100}
    variants = [
        {"circulatingSupply": 5000}, {"totalSupply": 0}, {"totalSupply": 0, "circulatingSupply": 800},
        {"poolLiquidityUsd": 0}, {"price": 0}, {"positionUsd": 0}, {"circulatingSupply": 0},
        {"circulatingSupply": 0, "totalSupply": 0}, {"top10HolderPct": 150}, {"top10HolderPct": -5},
        {"monthlyUnlockPct": 250}, {"nextCliffPct": -1}, {"price": -3}, {"poolLiquidityUsd": -10},
        {"positionUsd": -1}, {"circulatingSupply": -50}, {"circulatingSupply": 100, "totalSupply": 200,
                                                        "monthlyUnlockPct": 10},
        {"circulatingSupply": 100, "totalSupply": 1000, "monthlyUnlockPct": 2, "nextCliffPct": 8},
        {"circulatingSupply": 1000, "totalSupply": 1000, "monthlyUnlockPct": 5, "nextCliffPct": 10},
        {"circulatingSupply": 1, "totalSupply": 1e12, "price": 1e-9, "poolLiquidityUsd": 1},
        {"price": 1e-12, "poolLiquidityUsd": 1e-6}, {"positionUsd": 1e12}, {"poolLiquidityUsd": 1e15},
        {"top10HolderPct": 70, "nextCliffPct": 10}, {"top10HolderPct": 45, "monthlyUnlockPct": 5},
        {"top10HolderPct": 30, "nextCliffPct": 4}, {"monthlyUnlockPct": 2},
        {"circulatingSupply": "NaN"}, {"price": "NaN"}, {"totalSupply": "Infinity"},
        {"poolLiquidityUsd": "Infinity"}, {"positionUsd": "NaN"}, {"circulatingSupply": "Infinity"},
        {"top10HolderPct": "NaN"}, {"monthlyUnlockPct": "Infinity"}, {"nextCliffPct": "-Infinity"},
        {"price": "-Infinity"},
    ]
    for v in variants:
        d = dict(base)
        d.update(v)
        inputs.append(d)
    for k in KEYS:
        d = dict(base)
        del d[k]
        inputs.append(d)
    for _ in range(2500):
        total = rng.choice([0, 1, 100, 1e6, 1e8, 1e9, 1e12, rng.uniform(0, 1e10)])
        circ = rng.choice([0, total, total * rng.uniform(0, 1.3), rng.uniform(0, 1e10)])
        inputs.append({
            "circulatingSupply": circ,
            "totalSupply": total,
            "price": rng.choice([0, 1e-9, 0.0001, 0.002, 0.5, 1, 150, rng.uniform(0, 100) * 10 ** rng.uniform(-8, 2)]),
            "poolLiquidityUsd": rng.choice([0, 1, 100, 8000, 4e5, 3e6, rng.uniform(0, 1e8)]),
            "top10HolderPct": rng.uniform(-10, 120),
            "monthlyUnlockPct": rng.choice([0, 1, 2, 4, 5, 10, rng.uniform(-2, 30)]),
            "nextCliffPct": rng.choice([0, 4, 8, 10, 20, rng.uniform(-2, 60)]),
            "positionUsd": rng.choice([0, 1, 100, 500, 1000, 2000, rng.uniform(-5, 1e6)]),
        })
    c["inputs"] = [{k: enc(v) for k, v in d.items()} for d in inputs]

    c["clamp"] = [[enc(v), a, b] for v in (math.nan, math.inf, -math.inf, -5, 0, 5, 50, 100, 150)
                  for a, b in ((0, 100), (10, 20))]
    c["mc"] = [[enc(a), enc(b)] for a, b in ((200, 50), (0, 50), (-1, 5), (100, -1), (100, math.nan),
                                            (math.inf, 2), (1e9, 0.002), (0.5, 0.5), (100, math.inf))]
    for _ in range(200):
        c["mc"].append([rng.uniform(-1, 1e9), rng.uniform(-1, 100)])

    sell = []
    for d in inputs[:120]:
        for t in (0, 1, 100, 1e12, -5, "NaN", "Infinity", 0.5):
            sell.append([d, t])
    for d in inputs[120:900]:
        sell.append([d, rng.choice([0, 1, 50, 1e6, rng.uniform(0, 1e9)])])
    c["sell"] = sell

    unlock = []
    for d in inputs[:200]:
        for m in (None, 0, 1, 6, 12, 24, -1, 2.7):
            unlock.append([d, m])
    for d in inputs[200:700]:
        unlock.append([d, rng.choice([None, 3, 12, 36])])
    c["unlock"] = unlock

    curve = []
    for d in inputs[:150]:
        for m, s in ((0, None), (1, None), (1000, None), (1e6, 10), (500, 1), (100, 0), (100, -3), (-5, 5),
                     ("NaN", None), (1000, 2.9)):
            curve.append([d, m, s])
    for d in inputs[150:600]:
        curve.append([d, rng.uniform(0, 1e6), rng.choice([None, 5, 48, 100])])
    c["curve"] = curve

    texts = ["", "   ", "one", "Healthy Fair Launch market cap is large while FDV is larger and unlocks keep arriving "
             "every month for a year", "supercalifragilisticexpialidocious word", "a b c d e f g h i j k l m n o p",
             "  spaced   out\twords\n here  ", "If unlocks keep coming, price would fall"]
    for _ in range(200):
        n = rng.randrange(0, 25)
        texts.append(" ".join("".join(rng.choice("abcdefghij") for _ in range(rng.randrange(1, 12))) for _ in range(n)))
    wrap = []
    for t in texts:
        for w in (0, 1, 3, 8, 24, 40, 1000):
            for m in (None, 0, 1, 2, 3, 5):
                wrap.append([t, w, m])
    c["wrap"] = wrap
    return c


def attempt(fn):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        return {"thrown": type(e).__name__}


def python_outputs(c):
    out = {}
    fmt = []
    for v, d in c["fmt"]:
        x = dec(v)
        if d is None:
            fmt.append(attempt(lambda x=x: [F.format_usd(x), F.format_usd_exact(x), F.format_price(x),
                                            F.format_tokens(x), F.format_pct(x), F.format_ratio(x)]))
        else:
            fmt.append(attempt(lambda x=x, d=d: [F.format_usd(x, d), F.format_usd_exact(x), F.format_price(x),
                                                 F.format_tokens(x), F.format_pct(x, d), F.format_ratio(x, d)]))
    out["fmt"] = fmt
    out["parse"] = [attempt(lambda s=s: F.parse_number(s)) for s in c["parse"]]
    import datetime as dt
    out["stamp"] = [[F.utc_date_stamp(dt.datetime(y, mo + 1, d, h, mi, tzinfo=dt.timezone.utc)),
                     F.utc_stamp(dt.datetime(y, mo + 1, d, h, mi, tzinfo=dt.timezone.utc))]
                    for y, mo, d, h, mi in c["stamp"]]
    ins = [dec_inputs(o) for o in c["inputs"]]
    out["inputs"] = [attempt(lambda r=r: [M.draft_inputs(r), M.sanitize_inputs(r), M.clamp_circulating_to_total(r)])
                     for r in ins]
    out["clamp"] = [M.clamp(dec(v), a, b) for v, a, b in c["clamp"]]
    out["mc"] = [[M.market_cap_from_price(dec(a), dec(b)), M.price_from_market_cap(dec(a), dec(b))]
                 for a, b in c["mc"]]
    out["val"] = [attempt(lambda r=r: M.compute_valuation(r)) for r in ins]
    out["pool"] = [attempt(lambda r=r: M.pool_from_inputs(r)) for r in ins]
    out["sell"] = [attempt(lambda d=d, t=t: M.sell_tokens(M.pool_from_inputs(dec_inputs(d)), dec(t)))
                   for d, t in c["sell"]]
    out["sellusd"] = [attempt(lambda d=d, t=t: M.sell_usd_notional(M.pool_from_inputs(dec_inputs(d)), dec(t)))
                      for d, t in c["sell"]]
    out["unlock"] = [attempt(lambda d=d, m=m: M.unlock_timeline(dec_inputs(d)) if m is None
                             else M.unlock_timeline(dec_inputs(d), m)) for d, m in c["unlock"]]
    out["curve"] = [attempt(lambda d=d, m=m, s=s: M.slippage_curve(M.pool_from_inputs(dec_inputs(d)), dec(m))
                            if s is None else M.slippage_curve(M.pool_from_inputs(dec_inputs(d)), dec(m), s))
                    for d, m, s in c["curve"]]
    out["analyze"] = [attempt(lambda r=r: M.analyze(r)) for r in ins]
    summ = []
    for i, r in enumerate(ins):
        p = P.PRESETS[i % len(P.PRESETS)]

        def one(r=r, p=p):
            a = M.analyze(r)
            return [S.float_sentence(a), S.kid_summary(a, p["name"]), S.technical_lines(a),
                    S.plain_text_summary(a, p, "Simulated 2026-12-25 00:00 UTC"), S.RISK_LABEL[a["riskLevel"]]]
        summ.append(attempt(one))
    out["summary"] = summ
    out["presets"] = [P.PRESETS, P.CUSTOM_DEFAULTS,
                      [P.get_preset(i) for i in ("healthy-fair-launch", "low-float-unlock", "thin-lp-microcap",
                                                 "bundled-insider", "custom", "nope", "")]]
    out["wrap"] = [EC.wrap_lines(t, w, len, 3 if m is None else m) for t, w, m in c["wrap"]]
    out["consts"] = [M.WHALE_CIRCULATING_FRACTION, M.INSIDER_TOTAL_FRACTION, M.UNLOCK_MONTHS, EC.REVOKE_DELAY_MS]
    return out


def norm(x):
    """JSON round trip with non-finite numbers encoded like the reference runner."""
    return json.loads(json.dumps(x, default=str), parse_constant=lambda s: "num:" + {"Infinity": "Infinity",
                                                                                     "-Infinity": "-Infinity",
                                                                                     "NaN": "NaN"}[s])


def leaves(a, b, path, diffs):
    if isinstance(a, dict) and isinstance(b, dict):
        n = 0
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                diffs.append((path + "." + k, a.get(k, "<missing>"), b.get(k, "<missing>")))
                n += 1
            else:
                n += leaves(a[k], b[k], path + "." + k, diffs)
        return n
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            diffs.append((path + ".length", len(a), len(b)))
            return 1
        return sum(leaves(x, y, path + "[%d]" % i, diffs) for i, (x, y) in enumerate(zip(a, b, strict=True)))
    if isinstance(a, bool) != isinstance(b, bool):
        diffs.append((path, a, b))
        return 1
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        # JSON has one number type: an integral double above 2^53 is printed by JavaScript as an exact-looking
        # integer literal and by Python as a float literal. Compare both as IEEE doubles.
        if type(a) is not type(b) and not (isinstance(a, bool) or isinstance(b, bool)):
            a, b = float(a), float(b)
        if a != b and not (isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b)):
            diffs.append((path, a, b))
        return 1
    if a != b or type(a) is not type(b):
        diffs.append((path, a, b))
    return 1


def main():
    cases = build_cases()
    cpath = os.path.join(HERE, ".parity_cases.json")
    with open(cpath, "w", encoding="utf-8") as f:
        json.dump(cases, f)
    ref_dir = os.path.join(ROOT, "reference")
    proc = subprocess.run(  # noqa: S603,S607  # nosec B603 B607 - fixed local node command
        [os.path.join(ref_dir, "node_modules", ".bin", "vite-node"), os.path.join(HERE, "parity_ref.mjs"), cpath],
        capture_output=True, text=True, cwd=ref_dir, timeout=600, check=False)
    if proc.returncode != 0:
        print("reference runner failed:", proc.stderr[-2000:])
        return 2
    ref = json.loads(proc.stdout)
    py = norm(python_outputs(cases))
    groups = 0
    total = 0
    diffs = []
    for key in sorted(ref):
        r_list, p_list = ref[key], py[key]
        if not isinstance(r_list, list):
            r_list, p_list = [r_list], [p_list]
        if len(r_list) != len(p_list):
            diffs.append((key + ".length", len(p_list), len(r_list)))
        for i, (p, r) in enumerate(zip(p_list, r_list, strict=True)):
            groups += 1
            d = []
            total += leaves(p, r, "%s[%d]" % (key, i), d)
            diffs.extend(d)
    os.remove(cpath)
    by_key = {}
    for d in diffs:
        k = d[0].split("[")[0]
        by_key[k] = by_key.get(k, 0) + 1
    print("PARITY: %d case groups, %d leaf values, %d mismatches" % (groups, total, len(diffs)))
    if diffs:
        print("mismatch groups:", by_key)
        for d in diffs[:40]:
            print("  ", d[0], "| py=", json.dumps(d[1], ensure_ascii=True)[:300], "| ts=",
                  json.dumps(d[2], ensure_ascii=True)[:300])
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())
