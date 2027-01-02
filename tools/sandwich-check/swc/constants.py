"""Constants from the approved sandwich-check web v2 (src/lib/constants.ts)."""

WSOL_MINT = "So11111111111111111111111111111111111111112"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
USDT_MINT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"

QUOTE_MINTS = frozenset([WSOL_MINT, USDC_MINT, USDT_MINT])

# Health fix Dec 29 2026: mainnet-beta first, then PublicNode, because PublicNode / Pocket drop older history
# (PublicNode returned 0 of 1,000 signatures for the Binance hot wallet, 1 of 14 for a quiet wallet).
MAINNET_RPC = "https://api.mainnet-beta.solana.com"
RPC_ENDPOINTS = (
    MAINNET_RPC,
    "https://solana-rpc.publicnode.com",
)

GECKO_BASE = "https://api.geckoterminal.com/api/v2/networks/solana"

MAX_SWAP_BLOCKS = 25
SIGNATURE_FETCH_LIMIT = 60
RPC_TIMEOUT_MS = 18_000
BLOCK_TIMEOUT_MS = 25_000
MAX_CONCURRENCY = 2

UNCHECKED_MESSAGE = "Couldn't check (RPC unavailable / rate-limited)"

SOLSCAN_TX = "https://solscan.io/tx/"
SOLSCAN_ACCOUNT = "https://solscan.io/account/"

KNOWN_PROGRAMS = frozenset([
    "11111111111111111111111111111111",
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
    "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
    "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL",
    "ComputeBudget111111111111111111111111111111",
    "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr",
    "Memo1UhkJRfHyvLMcVucJwxXeuD728EqVDDwQDxFMNo",
    "SysvarRent111111111111111111111111111111111",
    "SysvarC1ock11111111111111111111111111111111",
])

DISCLAIMER = ("Educational read-only tool - estimated losses only, not financial advice. Public RPC data can be "
              "delayed or rate-limited. A missing block is reported as Couldn't check.")
