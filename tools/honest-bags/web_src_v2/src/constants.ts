export const TOKEN_PROGRAM_ID = 'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA';
export const TOKEN_2022_PROGRAM_ID = 'TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb';

export const SOL_MINT = 'So11111111111111111111111111111111111111112';
export const USDC_MINT = 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v';
export const USDT_MINT = 'Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB';

export const CASH_MINTS = new Set([SOL_MINT, USDC_MINT, USDT_MINT]);

export const POCKET_RPC = 'https://solana.api.pocket.network';
export const PUBLICNODE_RPC = 'https://solana-rpc.publicnode.com';
export const COINGECKO_SOL_PRICE =
  'https://api.coingecko.com/api/v3/simple/price?ids=solana&vs_currencies=usd,cad';
export const DEXSCREENER_TOKENS = 'https://api.dexscreener.com/tokens/v1/solana';
export const JUPITER_PRICE_V3 = 'https://lite-api.jup.ag/price/v3';
export const JUPITER_QUOTE = 'https://lite-api.jup.ag/swap/v1/quote';

export const RPC_MAX_ATTEMPTS = 5;
export const FETCH_TIMEOUT_MS = 9000;
export const QUOTE_TIMEOUT_MS = 7000;
export const QUOTE_CACHE_TTL_MS = 60_000;
export const QUOTE_MIN_INTERVAL_MS = 280;
export const DEXSCREENER_BATCH = 30;
export const MAX_QUOTED_HOLDINGS = 40;
export const JUNK_USD_THRESHOLD = 0.5;
export const QUOTE_SLIPPAGE_BPS = 300;

export const SECRET_WARNING =
  'Never paste a private key, seed phrase, or secret key anywhere — including this page. Honest Bags only needs a public wallet address. This site is read-only and never asks you to connect a wallet.';

export const WALLET_READ_ERROR =
  "Couldn't read this wallet right now, try again";
