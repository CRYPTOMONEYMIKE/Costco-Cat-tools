"""Phase 10 wiring for the Costco Cat Telegram bot (Dec 19 2026).

  /evm <0xAddress> [chain]   EVM Safety Check (Ethereum, Base, BSC, Arbitrum) - Kepler #2 Phase 10A package,
                             adversarially reviewed + fixed in evm_safety_scanner/.
  weekly_recap_cli.py        Phase 10B Weekly "Scams Blocked & Safety Recap" draft generator (preview only,
                             never posts) - Kepler #2 package, reviewed + fixed in weekly_safety_recap/.

Safety rules enforced here:
  * A private key / seed phrase / key file pasted after /evm gets the standard Stop! warning, is never echoed,
    and is checked on the WHOLE message before any length trimming.
  * The scanner's own 10-minute in-memory cache only stores complete, non-partial results.
  * Any unexpected exception becomes an honest yellow message (never green, never a crash).
Read-only public data. Not financial advice.
"""

UNKNOWN = ("🔎 EVM Safety Check 🛡️\n🟡 Status: UNKNOWN (couldn't finish the check)\n"
           "⏳ Please try again in a minute. Until then, treat this as unknown, not safe. 🙏\n\n"
           "Read-only check. Not financial advice (NFA). 🐈")


def evm_reply(rest=""):
    """Reply text for '/evm <rest>'."""
    try:
        from evm_safety_scanner import handle_evm_command
        rest = str(rest or "").strip()
        out = handle_evm_command("/evm " + rest if rest else "/evm")
        return out if isinstance(out, str) and out.strip() else UNKNOWN
    except Exception:
        return UNKNOWN


def evm_secret_pasted(text):
    try:
        from evm_safety_scanner.scanner import looks_like_secret
        return looks_like_secret(text)
    except Exception:
        return False
