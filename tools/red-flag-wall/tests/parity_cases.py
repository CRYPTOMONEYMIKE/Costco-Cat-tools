"""Parity cases + Python outputs, compared with the Red-Flag Wall web TypeScript reference (parity_ref.mjs)."""
import json
import os
import random  # nosec B311 - deterministic fixtures only, not security
import subprocess  # noqa: S404  # nosec B404 - runs the local node reference only
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from rfw import receipt_card as RCC, sanitize as S, search as SE, share as SH  # noqa: E402
from rfw.data import CASE_STUDIES, CATEGORIES, CHAINS, SEVERITIES  # noqa: E402
from rfw.sanitize import sanitize_id  # noqa: E402

VITE = "/workspace/tools/tokenomics-lab/reference/node_modules/.bin/vite-node"

WORDS = ["freeze", "authority", "solana", "lock", "fake", "honeypot", "LP", "drainer", "airdrop", "mint", "bundle",
         "copycat", "ticker", "ethereum", "base", "bnb", "tax", "rug", "telegram", "liquidity", "deployer", "wallet",
         "approval", "the", "a", "zzz", "Critical", "HIGH", "Serial", "Ruggers"]
JUNK = ["", " ", "   ", "<<<>>>", "<freeze>", '<script>alert(1)</script>', "freeze\u0000authority", '  fake   "lock"  ',
        "javascript:alert(1)", "data:text/html,hi", "vbscript :x", "FILE : y", "blob:abc", "a" * 120,
        "freeze ", " freeze", "\t\nfreeze\u00a0lock", "\ufeffsolana", "\uff26\uff32\uff25\uff25\uff3a\uff25",
        "\u0130stanbul", "\u00df", "\ud83d\ude00 cat", "\u2003honeypot\u3000", "'; DROP", "\x60code\x60", "a\u007fb",
        "\u000bb", "\u000cb", "x" * 79 + " y", "x" * 80 + "z", "\U0001F600" * 45, "javascript\u00a0:alert"]
URLS = ["https://costcocat.com", "javascript:alert(1)", "data:text/html,hi", "http://a.b", "HTTPS://X.COM",
        " https://x.com ", "https:x.com", "https:/x.com", "https:///x.com", "https://", "http://", "ftp://x.com",
        "//x.com", "x.com", "", "https://x.com/a?b#c", "http:\\\\x", "https://x y.com", "https://[::1]/",
        "\u0001https://x.com", "https://x.com\n", "http://\u00e9.com", "https://xn--9ca.com"]
SPECIALS = [{"__t": "nul"}, {"__t": "undef"}, {"__t": "obj"}, {"__t": "arr"}, 12, True]


def build_cases():
    rng = random.Random(20261225)  # noqa: S311  # nosec B311 - deterministic fixtures only
    sanitize = list(JUNK) + list(URLS) + list(SPECIALS)
    for _ in range(400):
        parts = [rng.choice(WORDS + JUNK + ["<", ">", "'", '"', "\x60", "\u0000", "\n", "  "]) for _ in range(rng.randint(1, 6))]
        sanitize.append(rng.choice(["", " ", "<", "/"]).join(parts))
    display_max = []
    for v in JUNK + ["hello <b>world</b> " * 200, "javascript:x " * 5]:
        for m in [None, 0, -1, 5, 16, 24, 80, 90, 2000, 5000, 10.7, {"__t": "nan"}, {"__t": "inf"}]:
            display_max.append([v, m])
    matches = []
    for i in range(len(CASE_STUDIES)):
        for q in JUNK + WORDS + SPECIALS[:2]:
            matches.append([i, q])
        for _ in range(60):
            matches.append([i, " ".join(rng.choice(WORDS) for _ in range(rng.randint(1, 3)))])
    cats = ["All", *CATEGORIES, "honeypots", "", "Nope"]
    sevs = ["All", *SEVERITIES, "critical", ""]
    filt = []
    for q in JUNK + WORDS:
        for c in cats:
            for s in sevs:
                filt.append([q, c, s])
    for _ in range(300):
        filt.append([" ".join(rng.choice(WORDS) for _ in range(rng.randint(0, 2))), rng.choice(cats), rng.choice(sevs)])
    ids = [c["id"] for c in CASE_STUDIES]
    find = ids + [i.upper() for i in ids] + [" " + i + " " for i in ids] + ["missing-case", "", "serial", "serial-ruggers x"]
    draw = list(range(len(CASE_STUDIES)))
    wrap_titles = ["Short title", "A very long title that definitely needs to wrap onto a second line and then more",
                   "Supercalifragilisticexpialidocious" * 4, "   spaced    words   here   " + "word " * 30, ""]
    wrap_flags = ["Tiny", "Same deployer funded several short-lived tokens in one week and kept going for a while longer",
                  "x" * 120, "one two three four five six seven eight nine ten " * 4]
    app = []
    ops_pool = [("query", None), ("category", None), ("severity", None), ("open", None), ("close", None), ("pop", None)]
    for _n in range(400):
        ops = []
        for _ in range(rng.randint(1, 14)):
            op = rng.choice(ops_pool)[0]
            if op == "query":
                v = rng.choice(JUNK + WORDS + [" ".join(rng.choice(WORDS) for _ in range(2))])
            elif op == "category":
                v = rng.choice(cats)
            elif op == "severity":
                v = rng.choice(sevs)
            elif op == "open":
                v = rng.choice(ids + [i.upper() for i in ids] + ["Fake-LP<script>", "../etc/passwd", "", "nope-id", 5])
            else:
                v = None
            ops.append([op, v])
        app.append({"initialCase": rng.choice([None, "", rng.choice(ids), "SERIAL-RUGGERS", "bad!!"]), "ops": ops})
    return {"sanitize": sanitize, "displayMax": display_max, "matches": matches, "filter": filt, "find": find,
            "draw": draw, "wrapProbe": draw, "wrapTitles": wrap_titles, "wrapFlags": wrap_flags, "app": app}


def _dec(v):
    if isinstance(v, dict) and "__t" in v:
        return {"nan": float("nan"), "inf": float("inf"), "ninf": float("-inf"), "undef": None, "obj": {"title": "x"},
                "arr": [], "nul": None}[v["__t"]]
    return v


def _att(fn):
    try:
        v = fn()
    except Exception as e:  # noqa: BLE001
        return {"thrown": type(e).__name__}
    return "undef" if v is None and False else v


def run_app(trace):
    query, category, severity = "", "All", "All"
    open_id = sanitize_id(trace["initialCase"] if trace["initialCase"] is not None else "")
    stack = [{"state": None, "case": open_id}]

    def snap():
        oc = SE.find_case_by_id(CASE_STUDIES, open_id) if open_id else None
        return {"query": query, "category": category, "severity": severity, "openId": open_id,
                "open": oc["id"] if oc else None,
                "results": [x["id"] for x in SE.filter_cases(CASE_STUDIES, query, category, severity)],
                "hrefCase": stack[-1]["case"]}

    steps = [snap()]
    for op, v in trace["ops"]:
        if op == "query":
            query = S.sanitize_search_input(v)
        elif op == "category":
            category = v
        elif op == "severity":
            severity = v
        elif op == "open":
            nxt = sanitize_id(v)
            if nxt and nxt != open_id:
                stack.append({"state": {"redFlagCase": nxt}, "case": nxt})
                open_id = nxt
        elif op == "close":
            st = stack[-1]["state"]
            if st and isinstance(st, dict) and st.get("redFlagCase") and len(stack) > 1:
                stack.pop()
            else:
                stack[-1] = {"state": {}, "case": ""}
            open_id = sanitize_id(stack[-1]["case"])
        elif op == "pop":
            if len(stack) > 1:
                stack.pop()
            open_id = sanitize_id(stack[-1]["case"])
        steps.append(snap())
    return steps


def py_outputs(c):
    out = {"cases": [CASE_STUDIES, CATEGORIES, SEVERITIES, CHAINS]}
    out["sanitize"] = [[_att(lambda d=d: S.sanitize_search_input(d)), _att(lambda d=d: S.sanitize_search_query(d)),
                        _att(lambda d=d: S.sanitize_display_text(d)), _att(lambda d=d: S.sanitize_id(d)),
                        _att(lambda d=d: S.is_safe_http_url(d))] for d in map(_dec, c["sanitize"])]
    out["displayMax"] = [_att(lambda v=v, m=m: S.sanitize_display_text(_dec(v), _dec(m)) if m is not None
                             else S.sanitize_display_text(_dec(v))) for v, m in c["displayMax"]]
    out["matches"] = [_att(lambda i=i, q=q: SE.matches_query(CASE_STUDIES[i], _dec(q))) for i, q in c["matches"]]
    out["filter"] = [_att(lambda q=q, k=k, s=s: [x["id"] for x in SE.filter_cases(CASE_STUDIES, _dec(q), _dec(k), _dec(s))])
                     for q, k, s in c["filter"]]
    out["find"] = [(SE.find_case_by_id(CASE_STUDIES, i) or {}).get("id") for i in c["find"]]
    out["share"] = [SH.format_share_summary(x) for x in CASE_STUDIES]
    out["model"] = [SH.build_receipt_card_model(x) for x in CASE_STUDIES]
    out["draw"] = [RCC.record_draw(SH.build_receipt_card_model(CASE_STUDIES[i])) for i in c["draw"]]
    probes = []
    for i in c["wrapProbe"]:
        m = SH.build_receipt_card_model(CASE_STUDIES[i])
        m["title"] = c["wrapTitles"][i % len(c["wrapTitles"])]
        m["flags"] = c["wrapFlags"][:3]
        probes.append([e[5] for e in RCC.record_draw(m) if e[0] == "fillText"])
    out["wrapProbe"] = probes
    out["app"] = [run_app(t) for t in c["app"]]
    return out


def groups(x):
    return len(x) if isinstance(x, list) else 1


def leaves(x):
    if isinstance(x, dict):
        return sum(leaves(v) for v in x.values()) or 1
    if isinstance(x, list):
        return sum(leaves(v) for v in x) or 1
    return 1


def diff(a, b, path, out):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in set(a) | set(b):
            diff(a.get(k, "<missing>"), b.get(k, "<missing>"), path + "." + str(k), out)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            diff(x, y, path + "[%d]" % i, out)
    elif a != b:
        out.append((path, a, b))


def main():
    c = build_cases()
    path = os.path.join(HERE, ".parity_cases.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(c, f)
    ref = json.loads(subprocess.run([VITE, os.path.join(HERE, "parity_ref.mjs"), path], check=True,  # noqa: S603  # nosec B603
                                    capture_output=True, text=True).stdout)
    os.remove(path)
    py = json.loads(json.dumps(py_outputs(c)))
    mism = []
    tg = tl = 0
    for k in sorted(set(ref) | set(py)):
        d = []
        diff(ref.get(k), py.get(k), k, d)
        mism += d
        tg += groups(ref.get(k))
        tl += leaves(ref.get(k))
        print("%-12s groups=%-6d mismatches=%d" % (k, groups(ref.get(k)), len(d)))
    for m in mism[:25]:
        print("MISMATCH", repr(m)[:500])
    print("PARITY: %d case groups, %d leaf values, %d mismatches" % (tg, tl, len(mism)))
    return 1 if mism else 0


if __name__ == "__main__":
    sys.exit(main())
