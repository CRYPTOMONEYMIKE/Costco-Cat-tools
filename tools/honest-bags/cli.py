#!/usr/bin/env python3
"""honest-bags CLI: python3 cli.py <public wallet | solscan link> [--json]"""
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hb import fmt  # noqa: E402
from hb.scan import scan_wallet  # noqa: E402


def main(argv):
    args = [a for a in argv if a != "--json"]
    res = scan_wallet(" ".join(args))
    if "--json" in argv:
        print(json.dumps(res, indent=1, default=str))
    else:
        print(fmt.render(res))
    return 0 if res.get("status") == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
