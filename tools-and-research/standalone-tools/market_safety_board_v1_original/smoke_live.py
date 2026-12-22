"""Live API smoke tests: python3 smoke_live.py"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from market_safety_board import fetch_fees, fetch_funding, fetch_pegs, find_banned_words, format_fees, format_funding, format_pegs

CAS = [
    ("pump.fun on bonding curve", "3gXwGTogQwMtWR1KtsABnuGrDBTZ49sNDGUmspwspump"),
    ("pump.fun graduated to PumpSwap", "EXiQMqzNRBMwdC68e42ErHjWoQSQzXTwjYWDMXvTpump"),
    ("pump.fun fee sharing 99/1", "64LN752u12vdQffbL2LMys6NJM9rWArR7AjB6sQZpump"),
    ("not pump.fun ($CCAT)", "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"),
    ("invalid CA", "not-a-valid-ca"),
]


def show(title, text, info):
    print("=" * 70)
    print("### %s   [ok=%s status=%s]" % (title, info.get("ok"), info.get("status")))
    print(text)
    bad = find_banned_words(text)
    print("[banned-word check: %s]" % ("clean" if not bad else "FAILED %s" % bad))
    return not bad


def main():
    clean = True
    info = fetch_pegs()
    clean &= show("/pegs", format_pegs(info), info)
    info = fetch_funding()
    clean &= show("/funding", format_funding(info), info)
    info = fetch_funding(symbol="SOL")
    clean &= show("/funding SOL", format_funding(info), info)
    for label, ca in CAS:
        info = fetch_fees(ca)
        clean &= show("/fees %s (%s)" % (ca, label), format_fees(ca, info=info), info)
    print("=" * 70)
    print("Smoke test finished. Banned-word check:", "clean" if clean else "FAILED")
    return 0 if clean else 3


if __name__ == "__main__":
    sys.exit(main())
