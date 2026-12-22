#!/usr/bin/env python3
"""Weekly "Scams Blocked & Safety Recap" draft generator - CLI runner (Phase 10B, reviewed + fixed).

Reads the live bot logs in this folder (actions.log, recent.jsonl, red_flags_watch_queue.jsonl) READ-ONLY and
prints ready-to-approve Telegram + X drafts for Mike's thumbs-up. It NEVER posts to Telegram or X.

  python3 weekly_recap_cli.py                          # last 7 days, live /workspace/telegram logs
  python3 weekly_recap_cli.py --since 2026-12-12 --until 2026-12-18
  python3 weekly_recap_cli.py --json
  python3 weekly_recap_cli.py --out-dir /workspace/costco_cat_tools/weekly_recap_drafts

Exit codes: 0 = ok, 2 = bad date window / out dir, 3 = draft check failed.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from weekly_safety_recap.cli import main  # noqa: E402


def run(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not any(a == "--log-dir" or a.startswith("--log-dir=") for a in argv):
        argv = ["--log-dir", HERE] + argv
    return main(argv)


if __name__ == "__main__":
    sys.exit(run())
