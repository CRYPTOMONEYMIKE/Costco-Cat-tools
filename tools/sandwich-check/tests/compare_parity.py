import gzip
import json


def load(p):
    op = gzip.open if p.endswith(".gz") else open
    with op(p, "rt") as f:
        return json.load(f)
import sys
sys.path.insert(0, '.')
import parity_py

cases = load(sys.argv[1])
ref = load(sys.argv[2])
py = json.loads(json.dumps(parity_py.run(cases)))


def norm(x):
    if isinstance(x, float) and x.is_integer():
        return int(x)
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items()}
    if isinstance(x, list):
        return [norm(v) for v in x]
    return x


total = bad = 0
for k in ref:
    a, b = ref[k], py[k]
    items = list(a.items()) if isinstance(a, dict) else list(enumerate(a))
    bb = b if isinstance(b, dict) else b
    diffs = 0
    for i, x in items:
        y = bb[i]
        total += 1
        if k in ("secret", "validate"):
            x = {kk: vv for kk, vv in x.items() if kk != "message"}
            y = {kk: vv for kk, vv in y.items() if kk != "message"}
        if norm(x) != norm(y):
            diffs += 1
            bad += 1
            if diffs <= 2:
                print("DIFF", k, i)
                print(" ref", json.dumps(x)[:900])
                print(" py ", json.dumps(y)[:900])
    print(k, len(items), "diffs", diffs)
print("parity checks: %d, mismatches: %d" % (total, bad))
sys.exit(1 if bad else 0)
