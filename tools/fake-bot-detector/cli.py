#!/usr/bin/env python3
"""CLI for the Costco Cat Fake AI Trading-Bot Detector.

  python3 cli.py check "guaranteed 10% daily AI bot"
  python3 cli.py check https://example.com/bot
  python3 cli.py check --file pitch.txt --json
  python3 cli.py check --no-fetch URL          (don't open the link, check the link text only)
  echo "pitch" | python3 cli.py check -
  python3 cli.py history                       (recent logged checks: time, kind, score, flags)
"""
import argparse
import json
import os
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fbd import analyze as A  # noqa: E402
from fbd import fmt as FMT  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description="Fake AI Trading-Bot Detector")
    sub = ap.add_subparsers(dest="cmd")
    c = sub.add_parser("check")
    c.add_argument("text", nargs="*", help="pitch, URL, GitHub link, handle, or '-' for stdin")
    c.add_argument("--file", help="read the input from a file")
    c.add_argument("--json", action="store_true")
    c.add_argument("--no-fetch", action="store_true")
    c.add_argument("--no-log", action="store_true")
    c.add_argument("--db")
    h = sub.add_parser("history")
    h.add_argument("--limit", type=int, default=20)
    h.add_argument("--db")
    a = ap.parse_args(argv)
    if a.cmd == "history":
        path = a.db or A.DEFAULT_DB
        if not os.path.exists(path):
            print("No checks logged yet.")
            return 0
        conn = sqlite3.connect(path)
        try:
            rows = conn.execute("SELECT ts, kind, score, band, flag_ids FROM checks ORDER BY id DESC LIMIT ?", (a.limit,)).fetchall()
        finally:
            conn.close()
        for ts, kind, score, band, ids in rows:
            print("%s  %-8s  %3d  %-8s  %s" % (time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)), kind, score, band, ids))
        return 0
    if a.cmd != "check":
        ap.print_help()
        return 2
    if a.file:
        with open(a.file, encoding="utf-8", errors="replace") as f:
            text = f.read(A.MAX_INPUT + 1)
    elif a.text == ["-"] or (not a.text and not sys.stdin.isatty()):
        text = sys.stdin.read(A.MAX_INPUT + 1)
    else:
        text = " ".join(a.text)
    if not text.strip():
        print(FMT.usage())
        return 2
    res = A.check(text, fetch=not a.no_fetch, log=not a.no_log, db_path=a.db)
    if a.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(FMT.render(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
