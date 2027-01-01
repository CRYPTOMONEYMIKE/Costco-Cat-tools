import bip39Words from "./bip39-words.json";
import { isSolanaSecretKey, isWifPrivateKey } from "./base58";

const BIP39 = new Set(bip39Words);

export type SecretKind = "bip39" | "evm-privkey" | "solana-secret" | "json-keypair" | "wif";

export interface SecretHit {
  kind: SecretKind;
  label: string;
}

const EVM_PRIVKEY = /(?:^|[^a-fA-F0-9])0x[a-fA-F0-9]{64}(?:$|[^a-fA-F0-9])/;
const BARE_HEX_64 = /(?:^|[^a-fA-F0-9])[a-fA-F0-9]{64}(?:$|[^a-fA-F0-9])/;
const JSON_ARRAY = /\[[^[\]]{8,400}\]/g;
const BASE58_TOKEN = /[1-9A-HJ-NP-Za-km-z]{32,90}/g;

const EXPLORER_HOSTS = [
  "etherscan.io",
  "basescan.org",
  "arbiscan.io",
  "polygonscan.com",
  "bscscan.com",
  "optimistic.etherscan.io",
  "snowtrace.io",
  "solscan.io",
  "explorer.solana.com",
  "solana.fm",
];

function wordsOf(input: string): string[] {
  return input
    .toLowerCase()
    .replace(/[^a-z\s]/g, " ")
    .split(/\s+/)
    .filter(Boolean);
}

function hasBip39Phrase(input: string): boolean {
  const words = wordsOf(input);
  if (words.length < 12) return false;
  const isSeedWord = (word: string) => BIP39.has(word);

  if ((words.length === 12 || words.length === 24) && words.every(isSeedWord)) {
    return true;
  }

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
  if (values.length !== 64) return false;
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
    if (parts.length !== 64) return false;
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

function isExplorerTxUrl(input: string): boolean {
  try {
    const url = new URL(input.trim());
    const host = url.hostname.toLowerCase();
    const known = EXPLORER_HOSTS.some((explorer) => host === explorer || host.endsWith(`.${explorer}`));
    return known && /\/(tx|transaction)\//i.test(url.pathname);
  } catch {
    return false;
  }
}

function findBase58Secret(input: string): boolean {
  const tokens = input.match(BASE58_TOKEN) ?? [];
  return tokens.some((token) => isSolanaSecretKey(token) || isWifPrivateKey(token));
}

function findWif(input: string): boolean {
  const tokens = input.match(BASE58_TOKEN) ?? [];
  return tokens.some((token) => isWifPrivateKey(token));
}

export function detectSecret(input: string): SecretHit | null {
  const text = input ?? "";
  if (!text.trim()) return null;

  if (hasBip39Phrase(text)) {
    return { kind: "bip39", label: "12/24-word recovery phrase" };
  }

  const explorerTx = isExplorerTxUrl(text);
  if (!explorerTx && (EVM_PRIVKEY.test(` ${text} `) || BARE_HEX_64.test(` ${text} `))) {
    return { kind: "evm-privkey", label: "EVM private key or 64-hex secret" };
  }
  if (findJsonKeypair(text)) {
    return { kind: "json-keypair", label: "JSON keypair array" };
  }
  if (findWif(text)) {
    return { kind: "wif", label: "WIF private key" };
  }
  if (findBase58Secret(text)) {
    return { kind: "solana-secret", label: "Solana secret key" };
  }
  return null;
}

export const STOP_MESSAGE =
  "STOP. That looks like a seed phrase or private key. The hub cleared the box and did not send anything. Real tools never need your secret words or keys. A 64-hex EVM transaction hash can trigger this safely — paste the explorer URL instead.";
