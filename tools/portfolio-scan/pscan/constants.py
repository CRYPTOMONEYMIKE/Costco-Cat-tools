"""Constants ported from portfolio-scan v3 web src/lib/constants.ts."""
APP_NAME = "Costco Cat Portfolio Rug-Exposure Scan"
NFA_FOOTER = "NFA \u00b7 Research aid only. Not affiliated with Costco Wholesale."
MAX_SCAN_TOKENS = 28
DUST_USD_THRESHOLD = 1
THIN_LP_USD = 10_000
DEAD_LP_USD = 500
DEXSCREENER_BATCH_SIZE = 6
RUGCHECK_CONCURRENCY = 3
FETCH_TIMEOUT_MS = 15_000
SYSTEM_PROGRAM_ID = "11111111111111111111111111111111"

TOKEN_PROGRAM_ID = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105  # nosec B105 - public program id, not a secret
TOKEN_2022_PROGRAM_ID = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105  # nosec B105 - public program id, not a secret
WRAPPED_SOL_MINT = "So11111111111111111111111111111111111111112"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT_MINT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"
JUP_MINT = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
BONK_MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"

REGULATED_STABLE_MINTS = frozenset([USDC_MINT, USDT_MINT])

ESTABLISHED_MINTS = frozenset([
    WRAPPED_SOL_MINT,
    USDC_MINT,
    USDT_MINT,
    JUP_MINT,
    "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R",  # RAY
    "orcaEKTdK7LKz57vaAYr9QeNsVEPfiu6QeMU1kektZE",  # ORCA
    "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3",  # PYTH
    "jtojtomepa8beP8AuQc6eXt5FriJwfFMwQx2v2f9mCL",  # JTO
])
