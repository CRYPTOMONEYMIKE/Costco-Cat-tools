import { decodeBase58, decodePublicKey, isBase58 } from "./base58";
import { extractMintCandidate } from "./parseInput";

export type GuardOk = { ok: true; mint: string };
export type GuardReject = {
  ok: false;
  kind: "secret" | "invalid";
  message: string;
};
export type GuardResult = GuardOk | GuardReject;

const SECRET_MESSAGE =
  "That looks like a secret key or seed phrase. Fee Trail never needs a wallet secret. Paste only a public coin address.";

const INVALID_MESSAGE =
  "Paste a Solana coin address (a public mint), or a Pump.fun, DexScreener, or Solscan token link.";

function rejectSecret(): GuardReject {
  return { ok: false, kind: "secret", message: SECRET_MESSAGE };
}

function looksLikePem(value: string): boolean {
  const upper = value.toUpperCase();
  return (
    upper.includes("-----BEGIN") ||
    upper.includes("PRIVATE KEY") ||
    upper.includes("OPENSSH PRIVATE")
  );
}

function looksLikeExtendedOrNostrSecret(value: string): boolean {
  const trimmed = value.trim();
  const lower = trimmed.toLowerCase();
  return (
    lower.startsWith("xprv") ||
    lower.startsWith("yprv") ||
    lower.startsWith("zprv") ||
    lower.startsWith("nsec1") ||
    /\bxprv[1-9a-z]+/i.test(trimmed) ||
    /\bnsec1[0-9a-z]+/i.test(trimmed)
  );
}

function looksLikeJsonByteArray(value: string): boolean {
  const trimmed = value.trim();
  if (!trimmed.startsWith("[") || !trimmed.endsWith("]")) return false;
  const inner = trimmed.slice(1, -1).trim();
  if (inner.length === 0) return false;
  const parts = inner.split(",").map((part) => part.trim());
  if (parts.length < 32) return false;
  return parts.every((part) => /^\d{1,3}$/.test(part) && Number(part) <= 255);
}

const SEED_PHRASE_LENGTHS = new Set([12, 15, 18, 21, 24]);

function looksLikeSeedPhrase(value: string): boolean {
  const words = value
    .trim()
    .toLowerCase()
    .split(/[\s,]+/)
    .map((word) => word.replace(/^\d+[.)]?/, ""))
    .filter((word) => word.length > 0);
  if (!SEED_PHRASE_LENGTHS.has(words.length)) return false;
  return words.every((word) => /^[a-z]+$/.test(word));
}

function stripHexPrefix(value: string): string {
  return value.trim().replace(/^0x/i, "");
}

function looksLikeHexPrivateKey(value: string): boolean {
  const hex = stripHexPrefix(value).replace(/\s+/g, "");
  if (!/^[0-9a-fA-F]+$/.test(hex)) return false;
  return hex.length === 64 || hex.length === 128;
}

function looksLikeBase58PrivateKey(value: string): boolean {
  const trimmed = value.trim();
  if (!isBase58(trimmed)) return false;
  if (trimmed.length === 87 || trimmed.length === 88) return true;
  const decoded = decodeBase58(trimmed);
  return decoded !== null && decoded.length === 64;
}

export function detectSecret(raw: string): boolean {
  const value = raw.trim();
  if (!value) return false;
  if (looksLikePem(value)) return true;
  if (looksLikeExtendedOrNostrSecret(value)) return true;
  if (looksLikeJsonByteArray(value)) return true;
  if (looksLikeSeedPhrase(value)) return true;
  if (looksLikeHexPrivateKey(value)) return true;
  if (looksLikeBase58PrivateKey(value)) return true;
  return false;
}

export function guardUserInput(raw: string): GuardResult {
  const value = raw.trim();
  if (!value) {
    return { ok: false, kind: "invalid", message: INVALID_MESSAGE };
  }
  if (detectSecret(value)) {
    return rejectSecret();
  }

  const candidate = extractMintCandidate(value);
  if (!candidate) {
    return { ok: false, kind: "invalid", message: INVALID_MESSAGE };
  }
  if (detectSecret(candidate)) {
    return rejectSecret();
  }
  if (!decodePublicKey(candidate)) {
    return {
      ok: false,
      kind: "invalid",
      message:
        "That address is not a valid Solana public key. A coin mint is base58 and decodes to 32 bytes.",
    };
  }
  return { ok: true, mint: candidate };
}
