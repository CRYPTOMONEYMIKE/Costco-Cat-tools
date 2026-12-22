"""CLI: python -m weekly_safety_recap --log-dir <bot_source> [--days 7 | --since YYYY-MM-DD --until YYYY-MM-DD]"""
import argparse
import json
import os
import sys

from . import build_weekly_recap


def build_parser():
    p = argparse.ArgumentParser(prog="weekly_safety_recap",
                                description="Weekly safety recap drafts from the bot's logs (preview only, never posts).")
    p.add_argument("--log-dir", default=".", help="folder holding actions.log, recent.jsonl, red_flags_watch_queue.jsonl")
    p.add_argument("--actions", default=None, help="path to actions.log (overrides --log-dir)")
    p.add_argument("--recent", default=None, help="path to recent.jsonl (overrides --log-dir)")
    p.add_argument("--redflags", default=None, help="path to Red Flags queue JSONL (overrides --log-dir)")
    p.add_argument("--extra", action="append", default=[], help="extra generic JSONL/pipe/text log (repeatable)")
    g = p.add_argument_group("date window (America/Vancouver / PT)")
    g.add_argument("--days", type=int, default=7, help="look back N days from now (default 7)")
    g.add_argument("--since", default=None, help="start day YYYY-MM-DD (PT, inclusive)")
    g.add_argument("--until", default=None, help="end day YYYY-MM-DD (PT, inclusive)")
    p.add_argument("--include-dry-run", action="store_true", help="also count dry_run test entries in actions.log")
    p.add_argument("--json", action="store_true", help="print metrics + drafts as JSON")
    p.add_argument("--out-dir", default=None, help="also save telegram_draft.txt, x_draft.txt, metrics.json here")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        out = build_weekly_recap(log_dir=args.log_dir, actions=args.actions, recent=args.recent,
                                 redflags=args.redflags, extra=args.extra, days=args.days, since=args.since,
                                 until=args.until, include_dry_run=args.include_dry_run)
    except (ValueError, OverflowError, OSError) as e:
        print("Date window error: %s" % e, file=sys.stderr)
        return 2
    x_text = "MAIN POST (%d/280):\n%s\n\nTHREAD REPLY (optional):\n%s" % (
        out["x"]["main_length"], out["x"]["main"], out["x"]["reply"])
    if args.json:
        print(json.dumps(out, indent=2, default=str))
    else:
        print("=" * 70)
        print("TELEGRAM WEEKLY RECAP DRAFT")
        print("=" * 70)
        print(out["telegram"])
        print()
        print("=" * 70)
        print("X WEEKLY RECAP DRAFT")
        print("=" * 70)
        print(x_text)
        if out["problems"]:
            print("\nDRAFT CHECK FAILED: %s" % out["problems"], file=sys.stderr)
    if args.out_dir:
        try:
            os.makedirs(args.out_dir, exist_ok=True)
        except OSError as e:
            print("Couldn't create --out-dir %s: %s" % (args.out_dir, e.__class__.__name__), file=sys.stderr)
            return 2
        with open(os.path.join(args.out_dir, "telegram_draft.txt"), "w", encoding="utf-8") as f:
            f.write(out["telegram"] + "\n")
        with open(os.path.join(args.out_dir, "x_draft.txt"), "w", encoding="utf-8") as f:
            f.write(x_text + "\n")
        with open(os.path.join(args.out_dir, "metrics.json"), "w", encoding="utf-8") as f:
            json.dump(out["metrics"], f, indent=2, default=str)
    return 3 if out["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
