export const APP_NAME = "Costco Cat Portfolio Rug-Exposure Scan";
export const NFA_FOOTER = "NFA · Research aid only. Not affiliated with Costco Wholesale.";
export const REVOKE_OBJECT_URL_DELAY_MS = 5000;
export const MAX_SCAN_TOKENS = 28;
export const DUST_USD_THRESHOLD = 1;
export const THIN_LP_USD = 10_000;
export const DEAD_LP_USD = 500;
export const DEXSCREENER_BATCH_SIZE = 6;
export const RUGCHECK_CONCURRENCY = 3;
export const FETCH_TIMEOUT_MS = 15_000;
export const SYSTEM_PROGRAM_ID = "11111111111111111111111111111111";

export const TOKEN_PROGRAM_ID = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
export const TOKEN_2022_PROGRAM_ID = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb";
export const WRAPPED_SOL_MINT = "So11111111111111111111111111111111111111112";
export const USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v";
export const USDT_MINT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB";
export const JUP_MINT = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN";
export const BONK_MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263";

export const REGULATED_STABLE_MINTS = new Set([USDC_MINT, USDT_MINT]);

export const ESTABLISHED_MINTS = new Set([
  WRAPPED_SOL_MINT,
  USDC_MINT,
  USDT_MINT,
  JUP_MINT,
  "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R", // RAY
  "orcaEKTdK7LKz57vaAYr9QeNsVEPfiu6QeMU1kektZE", // ORCA
  "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3", // PYTH
  "jtojtomepa8beP8AuQc6eXt5FriJwfFMwQx2v2f9mCL", // JTO
]);
