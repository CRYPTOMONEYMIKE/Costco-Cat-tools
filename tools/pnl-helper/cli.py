#!/usr/bin/env python3
"""Year-End PnL Helper CLI: python3 cli.py [public wallet | Solscan account link | demo profit|loss|active] [csv]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pnlhelper import check  # noqa: E402

if __name__ == "__main__":
    rest = " ".join(sys.argv[1:])
    text, secret, csv_text, _name = check.run(rest)
    print(text)
    if csv_text:
        print()
        print(csv_text)
    sys.exit(2 if secret else 0)
