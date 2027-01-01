/** Official Costco Cat mint, published on costcocat.com. Used only as a verified reference pin. */
export const OFFICIAL_CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH";

export const CANONICAL_MINTS: Record<string, string> = {
  USDC: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
  BONK: "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
  CCAT: OFFICIAL_CCAT_MINT,
};

export function normalizeTicker(value: string): string {
  return value
    .trim()
    .replace(/^\$+/, "")
    .replace(/\s+/g, " ")
    .toUpperCase();
}

export function isOfficialReferenceQuery(raw: string, classifiedMint?: string | null): boolean {
  if (classifiedMint === OFFICIAL_CCAT_MINT) return true;
  const ticker = normalizeTicker(raw);
  return (
    ticker === "CCAT" ||
    ticker === "COSTCO CAT" ||
    ticker === "COSTCOCAT" ||
    ticker === "COSTCO PUSSY CAT" ||
    ticker === "COSTCOPUSSYCAT"
  );
}

export function canonicalMintForQuery(normalizedTicker: string): string | null {
  if (normalizedTicker === "COSTCO CAT" || normalizedTicker === "COSTCOCAT") {
    return OFFICIAL_CCAT_MINT;
  }
  if (normalizedTicker === "COSTCO PUSSY CAT" || normalizedTicker === "COSTCOPUSSYCAT") {
    return OFFICIAL_CCAT_MINT;
  }
  return CANONICAL_MINTS[normalizedTicker] ?? null;
}

export function isCanonicalMint(mint: string): boolean {
  return Object.values(CANONICAL_MINTS).includes(mint);
}
