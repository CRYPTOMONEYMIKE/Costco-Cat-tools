#!/usr/bin/env python3
"""From-the-Peak Check CLI: python3 cli.py <mint | pool | $TICKER | link> | demo near-peak|below|collapsed|dead|spike-ignored|too-new"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from frompeak import check  # noqa: E402

if __name__ == "__main__":
    text, secret = check.run(" ".join(sys.argv[1:]))
    print(text)
    sys.exit(2 if secret else 0)
