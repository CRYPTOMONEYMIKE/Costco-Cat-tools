#!/usr/bin/env python3
"""Same-Dev Bag Check CLI: python3 cli.py [token mint | link | public wallet | demo serialrug|clean|fresh|wallet]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from samedev import check  # noqa: E402

if __name__ == "__main__":
    rest = " ".join(sys.argv[1:])
    text, secret = check.run(rest)
    print(text)
    sys.exit(2 if secret else 0)
