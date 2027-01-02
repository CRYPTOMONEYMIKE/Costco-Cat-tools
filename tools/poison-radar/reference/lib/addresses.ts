import { decodeBase58, isBase58 } from "./base58";
import type { LookalikeMatch } from "./types";

export const USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v";
export const SOL_DUST_THRESHOLD = 0.001;
export const USDC_DUST_THRESHOLD = 0.01;
export const TOKEN_DUST_THRESHOLD = 0.01;

const EVM_RE = /^0x[0-9a-fA-F]{40}$/;

export function stripInvisible(value: string): string {
  return value
    .normalize("NFKC")
    .replace(/[\u200B-\u200F\u202A-\u202E\u2060-\u2064\uFEFF\u00AD\u180E]/g, "");
}

export function normalizeAddressInput(value: string): string {
  return stripInvisible(value).trim();
}

export function isEvmAddress(value: string): boolean {
  return EVM_RE.test(normalizeAddressInput(value));
}

export function isSolanaAddress(value: string): boolean {
  const trimmed = normalizeAddressInput(value);
  if (trimmed.length < 32 || trimmed.length > 44) return false;
  if (!isBase58(trimmed)) return false;
  const decoded = decodeBase58(trimmed);
  return decoded !== null && decoded.length === 32;
}

export function isPublicAddress(value: string): boolean {
  return isSolanaAddress(value) || isEvmAddress(value);
}

export function canonicalizeAddress(value: string): string {
  const trimmed = normalizeAddressInput(value);
  if (isEvmAddress(trimmed)) return trimmed.toLowerCase();
  return trimmed;
}

export function detectChain(value: string): "solana" | "evm" | "unknown" {
  if (isEvmAddress(value)) return "evm";
  if (isSolanaAddress(value)) return "solana";
  return "unknown";
}

export function commonPrefixLength(a: string, b: string): number {
  const max = Math.min(a.length, b.length);
  let i = 0;
  while (i < max && a[i] === b[i]) i += 1;
  return i;
}

export function commonSuffixLength(a: string, b: string, prefixLength = 0): number {
  const max = Math.min(a.length, b.length) - prefixLength;
  let i = 0;
  while (i < max && a[a.length - 1 - i] === b[b.length - 1 - i]) i += 1;
  return i;
}

export function lookalikeMatch(aRaw: string, bRaw: string): LookalikeMatch | null {
  const a = canonicalizeAddress(aRaw);
  const b = canonicalizeAddress(bRaw);
  if (!a || !b || a === b) return null;

  const prefixLength = commonPrefixLength(a, b);
  const suffixLength = commonSuffixLength(a, b, prefixLength);
  const endsMatch =
    (prefixLength >= 3 && suffixLength >= 3) ||
    (prefixLength >= 4 && suffixLength >= 4);

  if (!endsMatch) return null;

  return {
    prefixLength,
    suffixLength,
    prefix: a.slice(0, prefixLength),
    suffix: a.slice(a.length - suffixLength),
  };
}

export function isLookalikeAddress(a: string, b: string): boolean {
  return lookalikeMatch(a, b) !== null;
}

export function isDustAmount(asset: "SOL" | "USDC" | "SPL", amount: number): boolean {
  if (!Number.isFinite(amount) || amount <= 0) return true;
  if (asset === "SOL") return amount < SOL_DUST_THRESHOLD;
  if (asset === "USDC") return amount < USDC_DUST_THRESHOLD;
  return amount < TOKEN_DUST_THRESHOLD;
}

export function shortenAddress(address: string, size = 4): string {
  if (address.length <= size * 2 + 1) return address;
  return `${address.slice(0, size)}…${address.slice(-size)}`;
}
