#!/usr/bin/env python3
"""Dev Cash-Out Trace CLI: python3 cli.py <token mint | pool address | $TICKER | link> | demo holding|partial|cashed-exchange|transferred-not-sold|unknown-creator"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from devcashout import check  # noqa: E402

if __name__ == "__main__":
    text, secret = check.run(" ".join(sys.argv[1:]))
    print(text)
    sys.exit(2 if secret else 0)
