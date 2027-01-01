export const PUMP_PROGRAM_ID = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P";
export const PUMP_FEES_PROGRAM_ID = "pfeeUxB6jkeY1Hxd7CsFCAjcbHA9rWtchMGdZ6VojVZ";

export const BONDING_CURVE_SEED = "bonding-curve";
export const CREATOR_VAULT_SEED = "creator-vault";
export const SHARING_CONFIG_SEED = "sharing-config";

export const BONDING_CURVE_DISCRIMINATOR = Uint8Array.from([
  23, 183, 248, 55, 96, 216, 172, 96,
]);

export const SHARING_CONFIG_DISCRIMINATOR = Uint8Array.from([
  216, 74, 9, 0, 56, 140, 93, 75,
]);

export const RPC_PRIMARY = "https://solana-rpc.publicnode.com";
export const RPC_FALLBACK = "https://solana.api.pocket.network";
export const DEXSCREENER_TOKENS = "https://api.dexscreener.com/tokens/v1/solana";
export const COINGECKO_SOL =
  "https://api.coingecko.com/api/v3/simple/price?ids=solana&vs_currencies=usd";

export const WRAPPED_SOL_MINT = "So11111111111111111111111111111111111111112";
export const DEFAULT_PUBKEY = "11111111111111111111111111111111";

export const RPC_TIMEOUT_MS = 8000;
export const LAMPORTS_PER_SOL = 1_000_000_000;

/** Solana account storage overhead used by the rent-exempt formula. */
export const ACCOUNT_STORAGE_OVERHEAD = 128;
/** Default lamports per byte-year on Solana. */
export const LAMPORTS_PER_BYTE_YEAR = 3480;
/** Default rent exemption threshold (years). */
export const RENT_EXEMPTION_THRESHOLD = 2;

export const NOT_PUMP_MESSAGE = "Not a Pump.fun bonding-curve token";
export const RPC_ERROR_MESSAGE = "Couldn't read this coin right now, try again";

export const SOLSCAN_ACCOUNT = "https://solscan.io/account/";
export const SOLSCAN_TOKEN = "https://solscan.io/token/";
