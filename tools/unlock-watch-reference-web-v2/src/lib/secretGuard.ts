import { decodeBase58 } from "./base58";
import { SECRET_WARNING } from "./constants";

export interface SecretGuardResult {
  secret: boolean;
  message: string | null;
}

const WORD = /^[A-Za-z]+$/;
const HEX = /^(?:0x)?[0-9a-fA-F]+$/;

function wordsOf(value: string): string[] {
  const words: string[] = [];
  for (const part of value.trim().split(/[\s,]+/)) {
    if (part.length === 0) continue;
    // Numbered backups look like "1. abandon" or "1) abandon".
    if (/^\d+[.)]?$/.test(part)) continue;
    const stripped = part.replace(/^\d+[.):-]/, "");
    if (WORD.test(stripped)) {
      words.push(stripped);
      continue;
    }
    if (WORD.test(part)) {
      words.push(part);
      continue;
    }
    return [];
  }
  return words;
}

function looksLikeSeedPhrase(value: string): boolean {
  const words = wordsOf(value);
  if (words.length < 12 || words.length > 24) return false;
  return words.every((word) => WORD.test(word));
}

function isByteArray(value: unknown): value is number[] {
  return (
    Array.isArray(value) &&
    value.length === 64 &&
    value.every(
      (item) =>
        typeof item === "number" &&
        Number.isInteger(item) &&
        item >= 0 &&
        item <= 255,
    )
  );
}

function looksLikeJsonKeypair(value: string): boolean {
  const trimmed = value.trim();
  if (!trimmed.startsWith("[") && !trimmed.startsWith("{")) return false;
  try {
    const parsed: unknown = JSON.parse(trimmed);
    if (isByteArray(parsed)) return true;
    if (parsed && typeof parsed === "object" && "secretKey" in parsed) {
      return isByteArray((parsed as { secretKey: unknown }).secretKey);
    }
    return false;
  } catch {
    return false;
  }
}

function looksLikeBase58PrivateKey(value: string): boolean {
  const trimmed = value.trim();
  if (/\s/.test(trimmed)) return false;
  if (trimmed.length < 80 || trimmed.length > 90) return false;
  const decoded = decodeBase58(trimmed);
  return decoded !== null && decoded.length === 64;
}

function looksLikeHexPrivateKey(value: string): boolean {
  const trimmed = value.trim();
  if (!HEX.test(trimmed)) return false;
  const hex = trimmed.startsWith("0x") || trimmed.startsWith("0X")
    ? trimmed.slice(2)
    : trimmed;
  return hex.length === 64 || hex.length === 128;
}

/**
 * Local-only check. Callers must clear the field and skip every network call
 * when this returns secret: true.
 */
export function inspectSecretInput(value: string): SecretGuardResult {
  if (
    looksLikeSeedPhrase(value) ||
    looksLikeJsonKeypair(value) ||
    looksLikeBase58PrivateKey(value) ||
    looksLikeHexPrivateKey(value)
  ) {
    return { secret: true, message: SECRET_WARNING };
  }
  return { secret: false, message: null };
}

