import nacl from "tweetnacl";
import { decodeBase58, isBase58 } from "./base58";
import { decodeBase64, isBase64 } from "./base64";
import { BIP39_ENGLISH } from "./bip39";
import { equalBytes } from "./bytes";

export const SECRET_WARNING =
  "STOP — That looks like a private key or seed phrase. Never paste it anywhere.";

export type SecretKind = "seed-phrase" | "json-keypair" | "base58-secret" | "base64-secret";

export interface SecretGuardHit {
  blocked: true;
  kind: SecretKind;
  warning: string;
}

export interface SecretGuardClear {
  blocked: false;
}

export type SecretGuardResult = SecretGuardHit | SecretGuardClear;

function normalizeWords(input: string): string[] {
  return input
    .trim()
    .toLowerCase()
    .replace(/[^a-z\s]/g, " ")
    .split(/\s+/)
    .filter(Boolean);
}

export function looksLikeSeedPhrase(input: string): boolean {
  const words = normalizeWords(input);
  if (words.length !== 12 && words.length !== 24) return false;
  return words.every((word) => BIP39_ENGLISH.has(word));
}

function parseJsonByteArray(input: string): number[] | null {
  const trimmed = input.trim();
  if (!trimmed.startsWith("[") || !trimmed.endsWith("]")) return null;
  try {
    const parsed = JSON.parse(trimmed) as unknown;
    if (!Array.isArray(parsed)) return null;
    if (!parsed.every((n) => Number.isInteger(n) && n >= 0 && n <= 255)) return null;
    return parsed as number[];
  } catch {
    const inner = trimmed.slice(1, -1).trim();
    if (!inner) return null;
    const parts = inner.split(",").map((part) => part.trim());
    if (!parts.every((part) => /^\d+$/.test(part))) return null;
    const nums = parts.map((part) => Number(part));
    if (!nums.every((n) => Number.isInteger(n) && n >= 0 && n <= 255)) return null;
    return nums;
  }
}

export function looksLikeJsonKeypair(input: string): boolean {
  const bytes = parseJsonByteArray(input);
  if (!bytes) return false;
  return bytes.length === 64 || bytes.length === 32;
}

export function isSolanaSecretKey(bytes: Uint8Array): boolean {
  if (bytes.length !== 64) return false;
  try {
    const pair = nacl.sign.keyPair.fromSeed(bytes.slice(0, 32));
    return equalBytes(pair.publicKey, bytes.slice(32));
  } catch {
    return false;
  }
}

function hit(kind: SecretKind): SecretGuardHit {
  return { blocked: true, kind, warning: SECRET_WARNING };
}

export function inspectSecretInput(raw: string): SecretGuardResult {
  const input = raw.trim();
  if (!input) return { blocked: false };

  if (looksLikeSeedPhrase(input)) return hit("seed-phrase");
  if (looksLikeJsonKeypair(input)) return hit("json-keypair");

  const compact = input.replace(/\s+/g, "");

  if (isBase58(compact) && compact.length > 80) {
    try {
      const decoded = decodeBase58(compact);
      if (decoded.length === 64 && isSolanaSecretKey(decoded)) {
        return hit("base58-secret");
      }
    } catch {
      // Not a valid base58 payload.
    }
  }

  if (isBase64(compact)) {
    try {
      const decoded = decodeBase64(compact);
      if (decoded.length === 64 && isSolanaSecretKey(decoded)) {
        return hit("base64-secret");
      }
    } catch {
      // Not a valid base64 payload.
    }
  }

  return { blocked: false };
}
