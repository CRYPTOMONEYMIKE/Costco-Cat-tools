import { decodeBase58, isBase58 } from "./base58";
import type { GuardResult, SecretKind } from "./types";

const SEED_WARNING =
  "STOP. That looks like a seed phrase. Never paste a seed phrase into any website, including this one. This check was blocked before any network request. If you already pasted it somewhere else, move funds to a wallet made from a brand-new seed phrase.";

const PRIVATE_KEY_WARNING =
  "STOP. That looks like a private key. Never paste a private key into any website, including this one. This check was blocked before any network request. If you already pasted it somewhere else, move funds to a wallet made from a brand-new seed phrase.";

const JSON_BYTES_WARNING =
  "STOP. That looks like a JSON byte-array secret key. Never paste wallet secret bytes into any website, including this one. This check was blocked before any network request. If you already pasted it somewhere else, move funds to a wallet made from a brand-new seed phrase.";

const INVALID_WARNING =
  "That is not a valid Solana public wallet address. Paste a public address (usually 32–44 base58 characters) or a Solscan account URL. Never paste a seed phrase or private key.";

const SEED_LENGTHS = new Set([12, 15, 18, 21, 24]);

function looksLikeJsonByteArray(input: string): boolean {
  const trimmed = input.trim();
  if (!trimmed.startsWith("[") || !trimmed.endsWith("]")) return false;
  const inner = trimmed.slice(1, -1).trim();
  if (!inner) return false;
  const parts = inner.split(",").map((part) => part.trim()).filter(Boolean);
  if (parts.length < 8) return false;
  return parts.every((part) => /^\d{1,3}$/.test(part) && Number(part) <= 255);
}

function seedWords(input: string): string[] {
  return input
    .trim()
    .toLowerCase()
    .split(/[\s,]+/)
    .map((word) => word.replace(/^\d+[.)-]?/, ""))
    .filter(Boolean);
}

function looksLikeSeedPhrase(input: string): boolean {
  const words = seedWords(input);
  if (!SEED_LENGTHS.has(words.length)) return false;
  return words.every((word) => /^[a-z]+$/.test(word));
}

function looksLikeHexPrivateKey(input: string): boolean {
  const compact = input.trim();
  if (/\s/.test(compact)) return false;
  const hex = compact.startsWith("0x") || compact.startsWith("0X")
    ? compact.slice(2)
    : compact;
  if (!/^[0-9a-fA-F]+$/.test(hex)) return false;
  return hex.length === 64 || hex.length === 128;
}

function looksLikePrefixedPrivateKey(input: string): boolean {
  const trimmed = input.trim();
  if (/-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----/i.test(trimmed)) return true;
  if (/^xprv/i.test(trimmed)) return true;
  if (/^nsec1/i.test(trimmed)) return true;
  return false;
}

function looksLikePrivateKey(input: string): boolean {
  if (looksLikePrefixedPrivateKey(input) || looksLikeHexPrivateKey(input)) {
    return true;
  }
  const compact = input.trim();
  if (/\s/.test(compact)) return false;
  if (!isBase58(compact)) return false;
  if (compact.length >= 87 && compact.length <= 88) return true;
  const decoded = decodeBase58(compact);
  return decoded !== null && decoded.length === 64;
}

export function detectSecret(input: string): SecretKind | null {
  if (looksLikeJsonByteArray(input)) return "json-bytes";
  if (looksLikeSeedPhrase(input)) return "seed";
  if (looksLikePrivateKey(input)) return "private-key";
  return null;
}

export function secretWarning(kind: SecretKind): string {
  if (kind === "seed") return SEED_WARNING;
  if (kind === "private-key") return PRIVATE_KEY_WARNING;
  return JSON_BYTES_WARNING;
}

export function extractCandidateAddress(raw: string): string {
  const trimmed = raw.trim();
  try {
    const url = new URL(trimmed);
    const host = url.hostname.replace(/^www\./, "");
    if (host === "solscan.io") {
      const parts = url.pathname.split("/").filter(Boolean);
      const accountIndex = parts.findIndex((part) => part === "account");
      if (accountIndex >= 0 && parts[accountIndex + 1]) {
        return parts[accountIndex + 1]!;
      }
    }
  } catch {
    // Not a URL. Treat the whole string as a possible address.
  }

  const solscanMatch = trimmed.match(
    /(?:https?:\/\/)?(?:www\.)?solscan\.io\/account\/([1-9A-HJ-NP-Za-km-z]+)/i,
  );
  if (solscanMatch?.[1]) return solscanMatch[1];

  return trimmed;
}

export function isValidPublicKey(address: string): boolean {
  if (!isBase58(address)) return false;
  if (address.length < 32 || address.length > 44) return false;
  const decoded = decodeBase58(address);
  return decoded !== null && decoded.length === 32;
}

export function guardWalletInput(raw: string): GuardResult {
  const trimmed = raw.trim();
  if (!trimmed) {
    return {
      ok: false,
      kind: "invalid",
      message: "Paste a public Solana wallet address or a Solscan wallet URL.",
    };
  }

  const secret = detectSecret(trimmed);
  if (secret) {
    return { ok: false, kind: secret, message: secretWarning(secret) };
  }

  const address = extractCandidateAddress(trimmed);
  const nestedSecret = detectSecret(address);
  if (nestedSecret) {
    return { ok: false, kind: nestedSecret, message: secretWarning(nestedSecret) };
  }

  if (!isValidPublicKey(address)) {
    return { ok: false, kind: "invalid", message: INVALID_WARNING };
  }

  return { ok: true, address };
}
