import bip39Words from "./bip39-words.json";
import { isSolanaSecretKey, isWifPrivateKey, MAX_INPUT_CHARS } from "./base58";

const BIP39 = new Set(bip39Words);

export const STOP_MESSAGE =
  "STOP. That looks like a seed phrase or private key. The box was cleared and nothing was sent. This radar never needs wallet secrets. Paste only a public Solana contract address.";

const HEX_SECRET = /(?:^|[^a-fA-F0-9])(?:0x)?(?:[a-fA-F0-9]{128}|[a-fA-F0-9]{64})(?:$|[^a-fA-F0-9])/;
const JSON_ARRAY = /\[[^[\]]{2,2048}\]/g;
const BASE58_TOKEN = /[1-9A-HJ-NP-Za-km-z]{32,90}/g;

function wordsOf(input: string): string[] {
  return input
    .toLowerCase()
    .replace(/[^a-z\s]/g, " ")
    .split(/\s+/)
    .filter(Boolean);
}

function hasSeedPhrase(input: string): boolean {
  const words = wordsOf(input);
  if (words.length < 12) return false;

  const alphaWord = (word: string) => /^[a-z]+$/.test(word);
  if ((words.length === 12 || words.length === 24) && words.every(alphaWord)) {
    return true;
  }

  const isSeedWord = (word: string) => BIP39.has(word);
  for (const size of [24, 12]) {
    if (words.length < size) continue;
    for (let i = 0; i <= words.length - size; i += 1) {
      const slice = words.slice(i, i + size);
      if (slice.every(isSeedWord)) return true;
    }
  }
  return false;
}

function isByteArray(values: unknown[]): boolean {
  if (values.length !== 32 && values.length !== 64) return false;
  return values.every(
    (value) => typeof value === "number" && Number.isInteger(value) && value >= 0 && value <= 255,
  );
}

function parseJsonKeypair(candidate: string): boolean {
  const trimmed = candidate.trim();
  if (!trimmed.startsWith("[") || !trimmed.endsWith("]")) return false;
  try {
    const parsed: unknown = JSON.parse(trimmed);
    return Array.isArray(parsed) && isByteArray(parsed);
  } catch {
    const parts = trimmed
      .slice(1, -1)
      .split(",")
      .map((part) => part.trim())
      .filter(Boolean);
    if (parts.length !== 32 && parts.length !== 64) return false;
    return parts.every((part) => {
      if (!/^\d{1,3}$/.test(part)) return false;
      const value = Number(part);
      return value >= 0 && value <= 255;
    });
  }
}

function findJsonKeypair(input: string): boolean {
  if (parseJsonKeypair(input)) return true;
  const matches = input.match(JSON_ARRAY) ?? [];
  return matches.some((match) => parseJsonKeypair(match));
}

function findWifOrSecret(input: string): boolean {
  const tokens = input.match(BASE58_TOKEN) ?? [];
  return tokens.some((token) => isWifPrivateKey(token) || isSolanaSecretKey(token));
}

export function looksLikeWalletSecret(raw: string): boolean {
  const text = raw ?? "";
  if (!text.trim()) return false;
  if (text.length > MAX_INPUT_CHARS) return true;
  if (hasSeedPhrase(text)) return true;
  if (HEX_SECRET.test(` ${text} `)) return true;
  if (findJsonKeypair(text)) return true;
  if (findWifOrSecret(text)) return true;
  return false;
}

export function splicePaste(
  current: string,
  pasted: string,
  start: number | null,
  end: number | null,
): string {
  const from = start ?? current.length;
  const to = end ?? current.length;
  return `${current.slice(0, from)}${pasted}${current.slice(to)}`;
}
