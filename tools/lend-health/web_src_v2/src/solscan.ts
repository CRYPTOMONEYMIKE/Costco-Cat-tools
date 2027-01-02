const BASE58 = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/;

export function solscanAccountUrl(address: string): string | null {
  if (!BASE58.test(address)) return null;
  return `https://solscan.io/account/${address}`;
}

export function solscanTokenUrl(mint: string): string | null {
  if (!BASE58.test(mint)) return null;
  return `https://solscan.io/token/${mint}`;
}

