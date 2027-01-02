export const WSOL_MINT = "So11111111111111111111111111111111111111112";
export const USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v";
export const USDT_MINT = "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB";
export const QUOTE_MINTS = new Set([WSOL_MINT, USDC_MINT, USDT_MINT]);
export const RPC_ENDPOINTS = [
    "https://solana-rpc.publicnode.com",
    "https://solana.api.pocket.network",
];
export const GECKO_BASE = "https://api.geckoterminal.com/api/v2/networks/solana";
export const MAX_SWAP_BLOCKS = 25;
export const SIGNATURE_FETCH_LIMIT = 60;
export const RPC_TIMEOUT_MS = 18_000;
export const BLOCK_TIMEOUT_MS = 25_000;
export const MAX_CONCURRENCY = 2;
export const UNCHECKED_MESSAGE = "Couldn't check (RPC unavailable / rate-limited)";
export const SOLSCAN_TX = "https://solscan.io/tx/";
export const SOLSCAN_ACCOUNT = "https://solscan.io/account/";
export const KNOWN_PROGRAMS = new Set([
    "11111111111111111111111111111111",
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
    "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
    "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL",
    "ComputeBudget111111111111111111111111111111",
    "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr",
    "Memo1UhkJRfHyvLMcVucJwxXeuD728EqVDDwQDxFMNo",
    "SysvarRent111111111111111111111111111111111",
    "SysvarC1ock11111111111111111111111111111111",
]);
