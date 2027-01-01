#!/usr/bin/env python3
"""Unlock Watch CLI: python3 cli.py [mint | Solscan token URL | demo cliff|clear] [--json]"""
import json
import sys

from uw import render
from uw.check import run_check


def main(argv):
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    res = run_check(" ".join(args))
    if as_json and res.get("status") != "blocked":
        print(json.dumps(res, indent=1, default=str))
    else:
        print(render.render(res))
    return {"invalid": 2, "blocked": 3, "unavailable": 4}.get(res.get("status"), 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
