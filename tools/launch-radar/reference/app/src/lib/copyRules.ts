export const DISCLAIMER = "NFA · Research aid only";
export const AFFILIATION = "Not affiliated with Costco Wholesale.";
export const SITE = "costcocat.com";

export const FORBIDDEN_COPY = [
  /\$CCAT\b/i,
  /\bdoxxed\b/i,
  /\bdoxed\b/i,
  /zero minimum/i,
];

export function findForbiddenCopy(text: string): string[] {
  return FORBIDDEN_COPY.filter((pattern) => pattern.test(text)).map((pattern) => pattern.source);
}

export function assertSafeCopy(text: string): void {
  const hits = findForbiddenCopy(text);
  if (hits.length > 0) {
    throw new Error(`Forbidden copy found: ${hits.join(", ")}`);
  }
}
