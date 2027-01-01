"""Constants for Excess Rent Finder."""

SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105  # nosec B105 - public program id, not a secret
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105  # nosec B105 - public program id, not a secret

TOKEN_PROGRAMS = (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM)

LAMPORTS_PER_SOL = 1_000_000_000

# Rent-exempt minimum for a standard 165-byte token account before SIMD-0437 (the "old" deposit).
OLD_STANDARD_ATA_LAMPORTS = 2_039_280
# Same account after SIMD-0437 step 3 (live on mainnet since Dec 9 2026). Only used for display; live scans always
# ask the RPC for the current minimum of each account's actual byte length.
NEW_STANDARD_ATA_LAMPORTS = 754_475

DEXSCREENER_SOL = "https://api.dexscreener.com/latest/dex/tokens/So11111111111111111111111111111111111111112"
SOL_USD_FALLBACK = 100
