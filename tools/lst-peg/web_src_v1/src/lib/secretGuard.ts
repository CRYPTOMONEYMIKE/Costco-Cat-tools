import { decodeBase58 } from "./base58";

export type SecretGuardResult =
  | { blocked: false }
  | { blocked: true; reason: string };

const SEED_REASON =
  "That looks like a seed phrase. This page never needs wallet words. Paste only a public mint or stake pool address.";
const KEY_REASON =
  "That looks like a private key. This page never needs secret keys. Paste only a public mint or stake pool address.";

function normalize(input: string): string {
  return input.replace(/\u00a0/g, " ").trim();
}

function stripNumbering(token: string): string {
  return token.replace(/^\d{1,2}\s*[-:.)\]]\s*/, "").replace(/^\d{1,2}\s+/, "");
}

function wordTokens(input: string): string[] {
  return normalize(input)
    .split(/[\s,;|/]+/)
    .map((part) => stripNumbering(part).toLowerCase().replace(/[^a-z]/g, ""))
    .filter(Boolean);
}

function looksLikeSeedPhrase(input: string): boolean {
  const words = wordTokens(input);
  if (words.length < 12 || words.length > 24) return false;
  if (![12, 15, 18, 21, 24].includes(words.length)) return false;
  return words.every((word) => word.length >= 3 && word.length <= 8);
}

function looksLikeNumberedSeedPhrase(input: string): boolean {
  const numbered = normalize(input).match(/(?:^|\s)\d{1,2}\s*[-:.)\]]\s*[A-Za-z]{3,8}/g);
  if (!numbered || numbered.length < 12) return false;
  return numbered.length <= 24;
}

function looksLikeHexKey(input: string): boolean {
  const compact = normalize(input).replace(/^0x/i, "").replace(/\s+/g, "");
  return /^(?:[0-9a-fA-F]{64}|[0-9a-fA-F]{128})$/.test(compact);
}

function looksLikeJsonKey(input: string): boolean {
  const trimmed = normalize(input);
  if (!trimmed.startsWith("[") || !trimmed.endsWith("]")) return false;
  try {
    const parsed = JSON.parse(trimmed) as unknown;
    if (!Array.isArray(parsed)) return false;
    if (parsed.length !== 32 && parsed.length !== 64) return false;
    return parsed.every((n) => Number.isInteger(n) && n >= 0 && n <= 255);
  } catch {
    return false;
  }
}

function looksLikeBase58Secret(input: string): boolean {
  const compact = normalize(input).replace(/\s+/g, "");
  if (compact.length < 80 || compact.length > 90) return false;
  if (!/^[1-9A-HJ-NP-Za-km-z]+$/.test(compact)) return false;
  const decoded = decodeBase58(compact);
  return decoded !== null && (decoded.length === 64 || decoded.length === 32);
}

export function inspectSecretInput(input: string): SecretGuardResult {
  const value = normalize(input);
  if (!value) return { blocked: false };

  if (looksLikeSeedPhrase(value) || looksLikeNumberedSeedPhrase(value)) {
    return { blocked: true, reason: SEED_REASON };
  }
  if (looksLikeHexKey(value) || looksLikeJsonKey(value) || looksLikeBase58Secret(value)) {
    return { blocked: true, reason: KEY_REASON };
  }
  return { blocked: false };
}


