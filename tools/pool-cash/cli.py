#!/usr/bin/env python3
"""Pool Cash Check CLI: python3 cli.py <token mint | pool address | $TICKER | link> | demo healthy|thin|drained|site-mismatch|curve|quote-other"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from poolcash import check  # noqa: E402

if __name__ == "__main__":
    text, secret = check.run(" ".join(sys.argv[1:]))
    print(text)
    sys.exit(2 if secret else 0)
