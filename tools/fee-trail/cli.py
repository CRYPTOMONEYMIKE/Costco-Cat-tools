#!/usr/bin/env python3
"""Fee Trail CLI: python3 cli.py [coin mint | link | demo single|sharing|locked] [--json]"""
import json
import sys

from ft import render
from ft.check import run_check
from ft.net import FeeTrailClient


def main(argv):
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    res = run_check(" ".join(args), FeeTrailClient())
    if as_json:
        print(json.dumps(res, indent=1, default=str))
    else:
        print(render.render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
