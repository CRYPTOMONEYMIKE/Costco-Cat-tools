import { BIP39_SET } from "./bip39-words";
import type { SecretHit } from "./types";

const HEX_KEY = /^(?:0x)?[0-9a-fA-F]{64}$/;
const XPRV = /\b(?:xprv|yprv|zprv|tprv)[1-9A-HJ-NP-Za-km-z]{100,120}\b/;
const WIF = /^[5KL][1-9A-HJ-NP-Za-km-z]{50,51}$/;
const PEM = /-----BEGIN(?: [A-Z]+)? PRIVATE KEY-----/;
const SOLANA_JSON = /^\s*\[\s*(?:\d{1,3}\s*,\s*){63}\d{1,3}\s*\]\s*$/;
const BASE58_SECRET = /^[1-9A-HJ-NP-Za-km-z]{86,90}$/;

function normalizeWords(input: string): string[] {
  return input
    .toLowerCase()
    .replace(/[^a-z\s]/g, " ")
    .split(/\s+/)
    .map((w) => w.trim())
    .filter(Boolean);
}

function looksLikeUrl(input: string): boolean {
  const t = input.trim();
  if (/^https?:\/\//i.test(t) || /^hxxps?:\/\//i.test(t)) return true;
  if (/^[a-z0-9.-]+\.[a-z]{2,}([/:?#].*)?$/i.test(t) && !/\s/.test(t)) return true;
  return false;
}

function seedWindowHit(words: string[]): boolean {
  if (words.length < 12) return false;
  const windows = [12, 24];
  for (const size of windows) {
    if (words.length < size) continue;
    for (let i = 0; i <= words.length - size; i += 1) {
      const slice = words.slice(i, i + size);
      const unique = new Set(slice);
      const hits = slice.filter((w) => BIP39_SET.has(w)).length;
      // Require a dense BIP-39 window so ordinary sentences do not trip the guard.
      if (hits >= size - 1 && unique.size >= Math.min(8, size - 2)) {
        return true;
      }
    }
  }
  return false;
}

export function detectSecret(raw: string): SecretHit | null {
  const input = raw.trim();
  if (!input) return null;

  if (PEM.test(input) || XPRV.test(input)) {
    return { kind: "private-key", reason: "This looks like a private key." };
  }

  const compact = input.replace(/\s+/g, "");
  if (HEX_KEY.test(compact) || WIF.test(compact) || BASE58_SECRET.test(compact) || SOLANA_JSON.test(input)) {
    return { kind: "private-key", reason: "This looks like a private key." };
  }

  // URLs can contain long hex path pieces; only treat hex as a key when it is the whole paste.
  if (!looksLikeUrl(input)) {
    const words = normalizeWords(input);
    if (seedWindowHit(words) || ((words.length === 12 || words.length === 24) && words.every((w) => BIP39_SET.has(w)))) {
      return { kind: "seed", reason: "This looks like a 12- or 24-word seed phrase." };
    }
  } else {
    const words = normalizeWords(input);
    if (words.length >= 12 && seedWindowHit(words)) {
      return { kind: "seed", reason: "This looks like a 12- or 24-word seed phrase." };
    }
  }

  return null;
}

export const STOP_WARNING =
  "STOP. That looks like a seed phrase or private key. Link X-Ray cleared the box and did not send it anywhere. Never paste wallet secrets into a website, chat, or checker. If this was a real seed, move funds to a new wallet from a trusted device.";
