#!/usr/bin/env python3
"""Portfolio Rug-Exposure Scan CLI: python3 cli.py [public wallet | solscan link | demo [degen|clean|risky]]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pscan import check  # noqa: E402

if __name__ == "__main__":
    rest = " ".join(sys.argv[1:])
    text, secret = check.run(rest)
    print(text)
    sys.exit(2 if secret else 0)
