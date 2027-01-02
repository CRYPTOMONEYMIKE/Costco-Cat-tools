"""Compare approved web v2 reference output with the Python port. Prints counts; exit 1 on any mismatch."""
import json
import math
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import parity_cases  # noqa: E402
import parity_py  # noqa: E402

ref = json.load(open(sys.argv[1]))
py = json.loads(json.dumps(parity_py.run(parity_cases.build())))


def norm(x):
    if isinstance(x, float):
        if math.isnan(x):
            return "NaN"
        if x.is_integer():
            return int(x)
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items()}
    if isinstance(x, list):
        return [norm(v) for v in x]
    return x


def close(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b or abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(close(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y) for x, y in zip(a, b, strict=True))
    return a == b


total = bad = 0
for k in ref:
    a, b = norm(ref[k]), norm(py[k])
    items = list(enumerate(a)) if isinstance(a, list) else [(0, a)]
    bb = b if isinstance(b, list) else [b]
    diffs = 0
    for i, x in items:
        total += 1
        if not close(x, bb[i]):
            bad += 1
            diffs += 1
            if diffs <= 3:
                print("MISMATCH", k, i, json.dumps(x)[:600], "\n   PY:", json.dumps(bb[i])[:600])
    print("%s: %d items, %d mismatches" % (k, len(items), diffs))
print("PARITY total %d, mismatches %d" % (total, bad))
sys.exit(1 if bad else 0)
