#!/usr/bin/env python3
"""Excess Rent Finder CLI: python3 cli.py [public wallet | solscan link | demo whale|held|scamlink | url <link>]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xrent import check  # noqa: E402

if __name__ == "__main__":
    rest = " ".join(sys.argv[1:])
    text, secret = check.run(rest)
    print(text)
    sys.exit(2 if secret else 0)
