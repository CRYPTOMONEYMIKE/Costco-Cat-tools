#!/usr/bin/env python3
"""Volume X-Ray CLI: python3 cli.py [mint | ticker | demo wash|mixed|organic] [--json]"""
import json
import sys

from vx import render
from vx.lookup import run_check
from vx.net import VolumeClient


def main(argv):
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    res = run_check(" ".join(args), VolumeClient())
    if as_json:
        print(json.dumps(res, indent=1, default=str))
    else:
        print(render.render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
