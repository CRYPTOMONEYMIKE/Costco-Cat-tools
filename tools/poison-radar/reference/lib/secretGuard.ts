import { decodeBase58, isBase58 } from "./base58";
import {
  isEvmAddress,
  isSolanaAddress,
  normalizeAddressInput,
  stripInvisible,
} from "./addresses";
import { BIP39_SET } from "./bip39";

export type SecretKind = "seed" | "keypair" | "privateKey";

export interface SecretGuardResult {
  blocked: boolean;
  kind: SecretKind | null;
  message: string;
}

const SAFE: SecretGuardResult = {
  blocked: false,
  kind: null,
  message: "",
};

const BLOCK_MESSAGE =
  "That looks like a secret (seed phrase, keypair, or private key). It was cleared and never sent anywhere. Paste a public wallet address only.";

function blocked(kind: SecretKind): SecretGuardResult {
  return { blocked: true, kind, message: BLOCK_MESSAGE };
}

function stripLabels(value: string): string {
  return value.replace(
    /^(?:my\s+)?(?:seed(?:\s+phrase)?|mnemonic(?:\s+phrase)?|recovery(?:\s+phrase)?|backup(?:\s+phrase)?|secret(?:\s+phrase|\s+key)?|private(?:\s+key)?|priv(?:ate)?[_-]?key|keypair|wallet\s+secret)\s*[:=\-]?\s*/i,
    "",
  );
}

function extractWords(value: string): string[] {
  return value
    .toLowerCase()
    .split(/[^a-z]+/)
    .filter((word) => word.length > 0);
}

function segmentBip39(compact: string): string[] | null {
  const letters = compact.toLowerCase().replace(/[^a-z]/g, "");
  if (letters.length < 36) return null;

  const memo = new Map<number, string[] | null>();
  function walk(index: number): string[] | null {
    if (index === letters.length) return [];
    if (memo.has(index)) return memo.get(index) ?? null;
    for (let len = 8; len >= 3; len -= 1) {
      const piece = letters.slice(index, index + len);
      if (!BIP39_SET.has(piece)) continue;
      const rest = walk(index + len);
      if (rest) {
        const found = [piece, ...rest];
        memo.set(index, found);
        return found;
      }
    }
    memo.set(index, null);
    return null;
  }

  const words = walk(0);
  if (!words || words.length < 12 || words.length > 24) return null;
  return words;
}

function looksLikeSeedPhrase(value: string): boolean {
  const words = extractWords(value);
  if (words.length >= 12 && words.length <= 24) {
    const bip39ish = words.filter((word) => word.length >= 3 && word.length <= 8);
    if (bip39ish.length >= 12 && bip39ish.length / words.length >= 0.85) {
      return true;
    }
    if (words.every((word) => BIP39_SET.has(word))) return true;
  }

  return segmentBip39(value) !== null;
}

function looksLikeJsonKeypair(value: string): boolean {
  const trimmed = value.trim();
  if (!trimmed.startsWith("[") || !trimmed.endsWith("]")) {
    const match = trimmed.match(/\[[\d,\s]+\]/);
    if (!match) return false;
    return looksLikeJsonKeypair(match[0]);
  }

  try {
    const parsed = JSON.parse(trimmed) as unknown;
    if (!Array.isArray(parsed)) return false;
    if (parsed.length !== 64 && parsed.length !== 32) return false;
    return parsed.every(
      (item) =>
        typeof item === "number" &&
        Number.isInteger(item) &&
        item >= 0 &&
        item <= 255,
    );
  } catch {
    const numbers = trimmed
      .slice(1, -1)
      .split(",")
      .map((part) => part.trim())
      .filter(Boolean);
    if (numbers.length !== 64 && numbers.length !== 32) return false;
    return numbers.every((part) => /^(?:25[0-5]|2[0-4]\d|1?\d?\d)$/.test(part));
  }
}

function looksLikeHexPrivateKey(value: string): boolean {
  const hex = value.replace(/^0x/i, "").replace(/\s+/g, "");
  return /^(?:[0-9a-fA-F]{64}|[0-9a-fA-F]{128})$/.test(hex);
}

function looksLikeBase58PrivateKey(value: string): boolean {
  const compact = value.replace(/\s+/g, "");
  if (compact.length < 64 || compact.length > 90) return false;
  if (!isBase58(compact)) return false;
  const decoded = decodeBase58(compact);
  return decoded !== null && decoded.length === 64;
}

function looksLikeExtendedPrivateKey(value: string): boolean {
  const compact = value.replace(/\s+/g, "");
  return /^(?:xprv|yprv|zprv|Yprv|Zprv)[1-9A-HJ-NP-Za-km-z]{100,120}$/.test(
    compact,
  );
}

export function inspectSecretInput(raw: string): SecretGuardResult {
  if (!raw || !raw.trim()) return SAFE;

  const visible = stripInvisible(raw);
  const normalized = normalizeAddressInput(raw);

  // Valid public addresses are always allowed, even if they contain
  // substrings such as "xprv" or "yprv".
  if (isSolanaAddress(normalized) || isEvmAddress(normalized)) {
    return SAFE;
  }

  const unlabeled = stripLabels(visible).trim();
  const zwAsSpace = raw
    .normalize("NFKC")
    .replace(/[\u200B-\u200F\u202A-\u202E\u2060-\u2064\uFEFF\u00AD\u180E]/g, " ");
  const candidates = [
    visible,
    unlabeled,
    normalized,
    stripLabels(normalized),
    zwAsSpace,
    stripLabels(zwAsSpace),
  ];

  for (const candidate of candidates) {
    if (looksLikeJsonKeypair(candidate)) return blocked("keypair");
    if (looksLikeSeedPhrase(candidate)) return blocked("seed");
    if (looksLikeBase58PrivateKey(candidate)) return blocked("privateKey");
    if (looksLikeHexPrivateKey(candidate)) return blocked("privateKey");
    if (looksLikeExtendedPrivateKey(candidate)) return blocked("privateKey");
  }

  return SAFE;
}

export function isSecretInput(raw: string): boolean {
  return inspectSecretInput(raw).blocked;
}
