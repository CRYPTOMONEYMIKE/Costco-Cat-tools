import { isSolanaPublicKey } from "./base58";
import type { ChainKind } from "./types";

export type SecretKind = "seed_phrase" | "private_key";

export interface SecretDetection {
  blocked: true;
  kind: SecretKind;
  message: string;
}

export interface AddressDetection {
  blocked: false;
  kind: ChainKind;
  address: string;
}

export interface InvalidDetection {
  blocked: false;
  kind: "invalid";
  address: string;
  message: string;
}

export type InputDetection = SecretDetection | AddressDetection | InvalidDetection;

const STOP_MESSAGE =
  "STOP. That looks like a seed phrase or private key. This site never needs those. Clear it from your clipboard, and never paste a seed phrase or private key on any website.";

const WORD_RE = /^[a-z]+$/;
const HEX_RE = /^[0-9a-fA-F]+$/;
const EVM_ADDRESS_RE = /^0x[0-9a-fA-F]{40}$/;
const EVM_KEY_RE = /^(0x)?[0-9a-fA-F]{64}$/;

function wordsOf(value: string): string[] {
  return value
    .trim()
    .toLowerCase()
    .split(/[\s,;]+/)
    .map((word) => word.replace(/[^a-z]/g, ""))
    .filter(Boolean);
}

export function looksLikeSeedPhrase(value: string): boolean {
  const words = wordsOf(value);
  if (![12, 15, 18, 21, 24].includes(words.length)) return false;
  return words.every((word) => WORD_RE.test(word) && word.length >= 2 && word.length <= 12);
}

export function looksLikePrivateKey(value: string): boolean {
  const trimmed = value.trim();
  if (EVM_KEY_RE.test(trimmed) && !EVM_ADDRESS_RE.test(trimmed)) return true;

  const compact = trimmed.replace(/\s+/g, "");
  if (compact.startsWith("[") && compact.endsWith("]")) {
    const parts = compact
      .slice(1, -1)
      .split(",")
      .map((part) => part.trim())
      .filter(Boolean);
    if (parts.length === 64 && parts.every((part) => /^\d{1,3}$/.test(part))) {
      return true;
    }
  }

  if (/^[1-9A-HJ-NP-Za-km-z]{80,90}$/.test(compact)) return true;
  if (HEX_RE.test(compact) && compact.length === 128) return true;
  return false;
}

export function detectSecretMaterial(value: string): SecretDetection | null {
  if (looksLikeSeedPhrase(value) || looksLikePrivateKey(value)) {
    return {
      blocked: true,
      kind: looksLikeSeedPhrase(value) ? "seed_phrase" : "private_key",
      message: STOP_MESSAGE,
    };
  }
  return null;
}

export function detectWalletInput(raw: string): InputDetection {
  const secret = detectSecretMaterial(raw);
  if (secret) return secret;

  const address = raw.trim();
  if (!address) {
    return {
      blocked: false,
      kind: "invalid",
      address,
      message: "Paste a public Solana or EVM wallet address.",
    };
  }

  if (EVM_ADDRESS_RE.test(address)) {
    return { blocked: false, kind: "evm", address: address.toLowerCase() };
  }

  if (isSolanaPublicKey(address)) {
    return { blocked: false, kind: "solana", address };
  }

  return {
    blocked: false,
    kind: "invalid",
    address,
    message:
      "That does not look like a public Solana address or a 0x EVM address. Paste only a public wallet address.",
  };
}

export function shortenAddress(address: string): string {
  if (address.length <= 12) return address;
  return `${address.slice(0, 6)}…${address.slice(-4)}`;
}
