#!/usr/bin/env python3
"""Real Pool / Side-Pool Check CLI: python3 cli.py [token mint | pool address | DexScreener/Solscan link | demo single|multi|quote-side|pair-link-sidepool]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paircheck import check  # noqa: E402

if __name__ == "__main__":
    text, secret = check.run(" ".join(sys.argv[1:]))
    print(text)
    sys.exit(2 if secret else 0)
