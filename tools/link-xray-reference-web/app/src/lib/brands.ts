export interface Brand {
  name: string;
  tokens: string[];
  officialHosts: string[];
}

export const BRANDS: Brand[] = [
  { name: "Phantom", tokens: ["phantom"], officialHosts: ["phantom.app", "phantom.com"] },
  { name: "Jupiter", tokens: ["jupiter", "jup"], officialHosts: ["jup.ag", "jupiter.ag", "jup.live"] },
  { name: "Raydium", tokens: ["raydium"], officialHosts: ["raydium.io"] },
  { name: "MetaMask", tokens: ["metamask"], officialHosts: ["metamask.io"] },
  { name: "Uniswap", tokens: ["uniswap"], officialHosts: ["uniswap.org", "app.uniswap.org"] },
  { name: "OpenSea", tokens: ["opensea"], officialHosts: ["opensea.io"] },
  { name: "Pump.fun", tokens: ["pumpfun", "pump.fun"], officialHosts: ["pump.fun"] },
  { name: "Ledger", tokens: ["ledger"], officialHosts: ["ledger.com"] },
  { name: "Trezor", tokens: ["trezor"], officialHosts: ["trezor.io"] },
  { name: "Coinbase", tokens: ["coinbase"], officialHosts: ["coinbase.com", "wallet.coinbase.com"] },
  { name: "Binance", tokens: ["binance"], officialHosts: ["binance.com"] },
  { name: "Solflare", tokens: ["solflare"], officialHosts: ["solflare.com"] },
  { name: "Backpack", tokens: ["backpack"], officialHosts: ["backpack.app", "backpack.exchange"] },
  { name: "Blur", tokens: ["blur"], officialHosts: ["blur.io"] },
  { name: "Magic Eden", tokens: ["magiceden", "magic-eden"], officialHosts: ["magiceden.io"] },
  { name: "Solana", tokens: ["solana"], officialHosts: ["solana.com"] },
  { name: "Ethereum", tokens: ["ethereum"], officialHosts: ["ethereum.org"] },
];

export const SUSPICIOUS_TLDS = new Set([
  "xyz",
  "top",
  "click",
  "buzz",
  "tk",
  "ml",
  "ga",
  "cf",
  "gq",
  "icu",
  "vip",
  "site",
]);

export const URL_SHORTENERS = new Set([
  "bit.ly",
  "tinyurl.com",
  "t.co",
  "cutt.ly",
  "rb.gy",
]);

export const DRAINER_KEYWORDS = [
  "airdrop",
  "claim",
  "verify",
  "sync",
  "rectify",
  "connect-wallet",
  "connectwallet",
  "verify-wallet",
  "verifywallet",
  "wallet-connect",
  "walletconnect",
  "bonus",
  "reward",
  "giveaway",
  "free-mint",
  "freemint",
  "urgent",
  "unlock",
];

export const MULTI_PART_TLDS = new Set([
  "co.uk",
  "org.uk",
  "ac.uk",
  "com.au",
  "net.au",
  "co.jp",
  "com.br",
  "co.nz",
]);

export function hostMatchesOfficial(hostname: string, official: string): boolean {
  const host = hostname.toLowerCase().replace(/\.$/, "");
  const target = official.toLowerCase();
  return host === target || host.endsWith(`.${target}`);
}

export function findOfficialBrand(hostname: string): Brand | null {
  for (const brand of BRANDS) {
    if (brand.officialHosts.some((h) => hostMatchesOfficial(hostname, h))) {
      return brand;
    }
  }
  return null;
}
