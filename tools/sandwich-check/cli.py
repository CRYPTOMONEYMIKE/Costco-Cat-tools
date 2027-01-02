#!/usr/bin/env python3
"""Sandwich Check CLI: python3 cli.py [<public wallet> | tx <signature> | pool <mint or pool> | demo sandwich|clean|partial] [--json]"""
import json
import sys

from swc import render
from swc.check import run_check


def main(argv):
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    res = run_check(" ".join(args))
    if as_json and res.get("status") != "blocked":
        print(json.dumps(res, indent=1, default=str))
    else:
        print(render.render(res))
    return {"invalid": 2, "blocked": 3}.get(res.get("status"), 0)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
