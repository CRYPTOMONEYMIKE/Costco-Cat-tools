export const SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
export const TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb";

export const TOKEN_PROGRAMS = [SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM] as const;

export const STANDARD_ATA_LAMPORTS = 2_039_280;
export const LAMPORTS_PER_SOL = 1_000_000_000;

export const POCKET_RPC = "https://solana.api.pocket.network";
export const MAINNET_RPC = "https://api.mainnet-beta.solana.com";
export const DEXSCREENER_SOL =
  "https://api.dexscreener.com/latest/dex/tokens/So11111111111111111111111111111111111111112";

export const SOL_USD_FALLBACK = 100;

export const DUST_USD_LIMIT = 0.5;

export const ALLOWED_RPC_METHODS = [
  "getTokenAccountsByOwner",
  "getBalance",
  "getAccountInfo",
] as const;

export type AllowedRpcMethod = (typeof ALLOWED_RPC_METHODS)[number];
