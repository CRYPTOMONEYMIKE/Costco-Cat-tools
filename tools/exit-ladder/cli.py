#!/usr/bin/env python3
"""Exit Ladder CLI: python3 cli.py [args...]   e.g. python3 cli.py 2000 3 stop=25"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from el.check import run  # noqa: E402

if __name__ == "__main__":
    print(run(" ".join(sys.argv[1:]))[0])
