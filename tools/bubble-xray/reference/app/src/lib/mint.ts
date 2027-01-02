import { detectSecret } from "./stopGuard";

const BASE58_RE = /^[1-9A-HJ-NP-Za-km-z]+$/;

export function isLikelyMint(value: string): boolean {
  const mint = value.trim();
  return mint.length >= 32 && mint.length <= 44 && BASE58_RE.test(mint);
}

export function extractMint(raw: string): string | null {
  const text = raw.trim();
  if (!text || detectSecret(text)) return null;
  if (isLikelyMint(text)) return text;

  const matches = text.match(/[1-9A-HJ-NP-Za-km-z]{32,44}/g) ?? [];
  const candidates = matches.filter((item) => isLikelyMint(item));
  if (candidates.length === 0) return null;
  candidates.sort((a, b) => b.length - a.length);
  return candidates[0] ?? null;
}

export function mintValidationError(raw: string): string | null {
  if (!raw.trim()) return "Paste a Solana token mint address to scan.";
  if (detectSecret(raw)) return "Secret material was blocked. Paste a token mint only.";
  if (!extractMint(raw)) {
    return "That does not look like a Solana mint. Addresses are 32–44 base58 characters.";
  }
  return null;
}
