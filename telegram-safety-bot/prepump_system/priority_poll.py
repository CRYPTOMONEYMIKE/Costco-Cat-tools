#!/usr/bin/env python3
"""PAPER-ONLY plumbing (Dec 6 2026, Mike approved 10:09 PM PT): price-check coins that are inside their 30-minute exit window
(age 30-44.5 min since the exit_v1 entry) ahead of the general price-poll backlog, so the frozen t30m rule always has a poll to use.
Runs from watchdog.sh every 5 minutes, independent of the collector loop (which can be busy for 10+ minutes in one step).
Changes no rule, threshold or config; only adds ordinary price rows for coins already on the paper watch list.
Usage: priority_poll.py tick | list"""
import sys, fcntl
from common import *
import collector

def main(argv):
    cmd = argv[1] if len(argv) > 1 else "tick"
    if cmd == "list":
        print(collector.t30_window_mints()); return 0
    lk = open(P.data / ".priority_poll.lock", "a")
    try: fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: print("another priority_poll is running"); return 0
    try:
        n = collector.poll_priority(collector.CFG, 40)
        meta_set("t30_priority_standalone_last_run", now())
        print(f"{iso()} priority_poll polled={n}")
    finally:
        fcntl.flock(lk, fcntl.LOCK_UN); lk.close()
    return 0
if __name__ == "__main__": sys.exit(main(sys.argv))
