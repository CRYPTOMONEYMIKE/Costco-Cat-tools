"""Constants (port of rent-reclaim web lib/constants.ts)."""

SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105  # nosec B105 - public program id, not a secret
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105  # nosec B105 - public program id, not a secret

TOKEN_PROGRAMS = (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM)

STANDARD_ATA_LAMPORTS = 2_039_280
LAMPORTS_PER_SOL = 1_000_000_000

POCKET_RPC = "https://solana.api.pocket.network"
MAINNET_RPC = "https://api.mainnet-beta.solana.com"
DEXSCREENER_SOL = "https://api.dexscreener.com/latest/dex/tokens/So11111111111111111111111111111111111111112"

SOL_USD_FALLBACK = 100

DUST_USD_LIMIT = 0.5

ALLOWED_RPC_METHODS = ("getTokenAccountsByOwner", "getBalance", "getAccountInfo")
