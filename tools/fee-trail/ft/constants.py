"""Constants for Fee Trail (port of fee-trail web v2 src/lib/constants.ts, Kepler #2 APPROVED Dec 23 2026)."""

PUMP_PROGRAM_ID = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"
PUMP_FEES_PROGRAM_ID = "pfeeUxB6jkeY1Hxd7CsFCAjcbHA9rWtchMGdZ6VojVZ"

BONDING_CURVE_SEED = b"bonding-curve"
CREATOR_VAULT_SEED = b"creator-vault"
SHARING_CONFIG_SEED = b"sharing-config"

BONDING_CURVE_DISCRIMINATOR = bytes([23, 183, 248, 55, 96, 216, 172, 96])
SHARING_CONFIG_DISCRIMINATOR = bytes([216, 74, 9, 0, 56, 140, 93, 75])

RPC_PRIMARY = "solana-rpc.publicnode.com"
RPC_FALLBACK = "solana.api.pocket.network"
# Telegram addition: a third public endpoint so one more host outage does not fail the check (same as Program Guard).
RPC_THIRD = "api.mainnet-beta.solana.com"

DEXSCREENER_HOST = "api.dexscreener.com"
DEXSCREENER_TOKENS = "https://api.dexscreener.com/tokens/v1/solana"
COINGECKO_HOST = "api.coingecko.com"
COINGECKO_SOL = "https://api.coingecko.com/api/v3/simple/price?ids=solana&vs_currencies=usd"

WRAPPED_SOL_MINT = "So11111111111111111111111111111111111111112"
DEFAULT_PUBKEY = "11111111111111111111111111111111"

LAMPORTS_PER_SOL = 1_000_000_000
ACCOUNT_STORAGE_OVERHEAD = 128
LAMPORTS_PER_BYTE_YEAR = 3480
RENT_EXEMPTION_THRESHOLD = 2

NOT_PUMP_MESSAGE = "Not a Pump.fun bonding-curve token"
RPC_ERROR_MESSAGE = "Couldn't read this coin right now, try again"
