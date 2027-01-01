import { decodeBase58 } from "./base58";
import { BIP39_ENGLISH } from "./bip39English";
import { isSolanaSecretKeyBytes } from "./ed25519";

export type SecretKind = "seed_phrase" | "json_keypair" | "private_key";

export type SecretGuardResult =
  | { blocked: false }
  | { blocked: true; kind: SecretKind; message: string };

const SECRET_WARNING =
  "That looks like a secret. This checker never needs a seed phrase or private key. The field was cleared and nothing was sent. Never paste wallet secrets into any website.";

function wordsOf(input: string): string[] {
  return input
    .trim()
    .toLowerCase()
    .split(/[^a-z]+/)
    .filter(Boolean);
}

export function looksLikeSeedPhrase(input: string): boolean {
  const words = wordsOf(input);
  if (![12, 15, 18, 21, 24].includes(words.length)) return false;
  return words.every((word) => BIP39_ENGLISH.has(word));
}

function parseByteArray(value: unknown): number[] | null {
  if (!Array.isArray(value)) return null;
  if (value.length !== 32 && value.length !== 64) return null;
  const bytes: number[] = [];
  for (const item of value) {
    if (typeof item !== "number" || !Number.isInteger(item) || item < 0 || item > 255) {
      return null;
    }
    bytes.push(item);
  }
  return bytes;
}

export function looksLikeJsonKeypair(input: string): boolean {
  const trimmed = input.trim();
  if (!trimmed.startsWith("[") || !trimmed.endsWith("]")) {
    const commaBytes = trimmed.split(/[\s,]+/).filter(Boolean);
    if (commaBytes.length === 64 || commaBytes.length === 32) {
      return commaBytes.every((part) => /^(?:25[0-5]|2[0-4]\d|1?\d?\d)$/.test(part));
    }
    return false;
  }
  try {
    return parseByteArray(JSON.parse(trimmed) as unknown) !== null;
  } catch {
    return false;
  }
}

function hexToBytes(hex: string): Uint8Array | null {
  if (!/^[0-9a-fA-F]+$/.test(hex) || hex.length % 2 !== 0) return null;
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i += 1) {
    out[i] = Number.parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  }
  return out;
}

export function looksLikePrivateKey(input: string): boolean {
  const trimmed = input.trim().replace(/^0x/i, "");

  const base58 = decodeBase58(trimmed);
  if (base58 && isSolanaSecretKeyBytes(base58)) return true;

  if (trimmed.length === 128 || trimmed.length === 64) {
    const hex = hexToBytes(trimmed);
    if (hex && hex.length === 64 && isSolanaSecretKeyBytes(hex)) return true;
    if (hex && hex.length === 32) return true;
  }

  return false;
}

export function inspectSecretInput(input: string): SecretGuardResult {
  if (!input.trim()) return { blocked: false };

  if (looksLikeSeedPhrase(input)) {
    return { blocked: true, kind: "seed_phrase", message: SECRET_WARNING };
  }
  if (looksLikeJsonKeypair(input)) {
    return { blocked: true, kind: "json_keypair", message: SECRET_WARNING };
  }
  if (looksLikePrivateKey(input)) {
    return { blocked: true, kind: "private_key", message: SECRET_WARNING };
  }
  return { blocked: false };
}

