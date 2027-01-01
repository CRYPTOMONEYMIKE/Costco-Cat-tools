import { BIP39_WORDS } from "./bip39";
import { isLikelySecretKeyBase58 } from "./base58";

export type SecretKind = "seed-phrase" | "json-keypair" | "private-key";

export interface SecretDetection {
  secret: boolean;
  kind: SecretKind | null;
}

const SEED_LENGTHS = [12, 15, 18, 21, 24];

function wordsOf(text: string): string[] {
  return text
    .toLowerCase()
    .replace(/[^a-z\s]/g, " ")
    .split(/\s+/)
    .filter(Boolean);
}

function windowLooksLikeSeed(words: string[], start: number, length: number): boolean {
  if (start + length > words.length) return false;
  let hits = 0;
  const unique = new Set<string>();
  for (let i = start; i < start + length; i++) {
    const word = words[i];
    unique.add(word);
    if (BIP39_WORDS.has(word)) hits += 1;
  }
  const needed = length <= 12 ? 11 : Math.ceil(length * 0.9);
  const uniqueNeeded = length <= 12 ? 8 : 12;
  return hits >= needed && unique.size >= uniqueNeeded;
}

export function looksLikeSeedPhrase(text: string): boolean {
  const words = wordsOf(text);
  if (words.length < 12) return false;
  for (const length of SEED_LENGTHS) {
    if (words.length < length) continue;
    for (let start = 0; start <= words.length - length; start++) {
      if (windowLooksLikeSeed(words, start, length)) return true;
    }
  }
  return false;
}

export function looksLikeJsonKeypair(text: string): boolean {
  const trimmed = text.trim();
  if (!trimmed.startsWith("[") || !trimmed.endsWith("]")) return false;
  try {
    const parsed = JSON.parse(trimmed) as unknown;
    if (!Array.isArray(parsed)) return false;
    if (parsed.length !== 64 && parsed.length !== 32) return false;
    return parsed.every(
      (item) => typeof item === "number" && Number.isInteger(item) && item >= 0 && item <= 255,
    );
  } catch {
    const nums = trimmed
      .slice(1, -1)
      .split(/[\s,]+/)
      .filter(Boolean);
    if (nums.length !== 64 && nums.length !== 32) return false;
    return nums.every((item) => /^\d{1,3}$/.test(item) && Number(item) <= 255);
  }
}

export function looksLikePrivateKey(text: string): boolean {
  const compact = text.trim().replace(/\s+/g, "");
  if (isLikelySecretKeyBase58(compact)) return true;
  if (/^(0x)?[0-9a-fA-F]{64}$/.test(compact) || /^(0x)?[0-9a-fA-F]{128}$/.test(compact)) {
    return true;
  }
  if (/^(?:secret(?:Key)?|private(?:Key)?)\s*[:=]/i.test(text.trim()) && compact.length > 40) {
    return true;
  }
  return false;
}

export function detectSecret(text: string): SecretDetection {
  if (!text || !text.trim()) return { secret: false, kind: null };
  if (looksLikeJsonKeypair(text)) return { secret: true, kind: "json-keypair" };
  if (looksLikePrivateKey(text)) return { secret: true, kind: "private-key" };
  if (looksLikeSeedPhrase(text)) return { secret: true, kind: "seed-phrase" };
  return { secret: false, kind: null };
}

export const SECRET_STOP_MESSAGE =
  "STOP. That looks like a seed phrase or private key. It was erased immediately and was not sent anywhere. This tool only needs a public wallet address. Never paste a seed phrase, keypair file, or private key into any website, chat, or app.";
