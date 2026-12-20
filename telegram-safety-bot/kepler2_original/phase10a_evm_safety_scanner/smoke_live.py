"""Live API smoke tests: python3 smoke_live.py  (needs internet; no keys)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from evm_safety_scanner import (clear_cache, count_emojis, find_banned_words, format_evm_result,
                                handle_evm_command, scan_evm_token)

CASES = [
    ("/evm base 0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913", "Base USDC, explicit chain hint"),
    ("/evm 0x6982508145454Ce325dDbE47a25d4ec3d2311933", "ETH PEPE, auto-detected chain"),
    ("/evm bsc 0x0e09fabb73bd3ade0a17ecc321fd13a19e81ce82", "BSC Cake, explicit chain hint"),
    ("/evm arb 0x912CE59144191C1204E64559FE8253a0e49E6548", "Arbitrum ARB, explicit chain hint"),
    ("/evm EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH", "Solana address (should be rejected cleanly)"),
]


def main():
    clean = True
    clear_cache()
    for cmd, label in CASES:
        text = handle_evm_command(cmd)
        print("=" * 70)
        print("### %s   (%s)" % (cmd, label))
        print(text)
        bad = find_banned_words(text)
        n = count_emojis(text)
        print("[banned-word check: %s] [emoji count: %d]" % ("clean" if not bad else "FAILED %s" % bad, n))
        clean &= not bad and n >= 3
    # cache check: repeat the PEPE scan; a complete result should come back cached
    a = scan_evm_token("0x6982508145454Ce325dDbE47a25d4ec3d2311933")
    b = scan_evm_token("0x6982508145454Ce325dDbE47a25d4ec3d2311933")
    print("=" * 70)
    print("### Cache check (PEPE repeat): first partial=%s status=%s · second cached=%s (partial results are never cached)"
          % (a.partial, a.status, b.cached))
    for cmd, _ in CASES[:4]:
        parts = cmd.split()
        addr = parts[-1]
        chain = parts[1] if len(parts) == 3 else None
        r = scan_evm_token(addr, chain=chain, use_cache=False)
        print("### Structured: %s chain=%s (%s) status=%s verdict=%s partial=%s sources=%s buy_tax=%s%% sell_tax=%s%%"
              % (r.token_symbol, r.chain_name, r.chain_source, r.status, r.verdict, r.partial, r.sources,
                 r.security.get("buy_tax_pct"), r.security.get("sell_tax_pct")))
    print("=" * 70)
    print("Smoke test finished. Banned-word + emoji check:", "clean" if clean else "FAILED")
    return 0 if clean else 3


if __name__ == "__main__":
    sys.exit(main())
