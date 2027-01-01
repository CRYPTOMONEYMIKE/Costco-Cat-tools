#!/usr/bin/env python3
"""lend-health CLI: python3 cli.py <public wallet> [--json]"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lh import check as C  # noqa: E402
from lh import fmt as FMT  # noqa: E402


def main(argv):
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    if not args:
        print(FMT.usage())
        return 0
    res = C.check(" ".join(args))
    if as_json:
        safe = dict(res)
        safe["positions"] = [{k: v for k, v in h.items() if k not in ("position", "vault")} for h in res.get("positions", [])]
        print(json.dumps(safe, indent=2, default=str))
    else:
        print(FMT.render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
