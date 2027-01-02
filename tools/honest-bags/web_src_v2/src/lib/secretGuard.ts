import { SECRET_WARNING } from '../constants';
import type { GuardResult } from '../types';
import { extractAddressCandidate, isValidPublicAddress } from './address';
import { decodeBase58, isBase58 } from './base58';

const BIP39_LENGTHS = new Set([12, 15, 18, 21, 24]);

export function looksLikeJsonByteArray(raw: string): boolean {
  const trimmed = raw.trim();
  if (!trimmed.startsWith('[') || !trimmed.endsWith(']')) return false;
  const inner = trimmed.slice(1, -1).trim();
  if (!inner) return false;
  const parts = inner.split(',');
  if (parts.length < 8) return false;
  return parts.every((part) => /^\s*\d{1,3}\s*$/.test(part) && Number(part) <= 255);
}

export function looksLikeSeedPhrase(raw: string): boolean {
  const words = raw
    .trim()
    .split(/[\s,]+/)
    .map((word) => word.replace(/[^a-zA-Z]/g, ''))
    .filter(Boolean);
  if (!BIP39_LENGTHS.has(words.length)) return false;
  return words.every((word) => /^[a-zA-Z]{2,}$/.test(word));
}

export function looksLikePrivateKey(raw: string): boolean {
  const trimmed = raw.trim();
  const compact = trimmed.replace(/\s+/g, '');
  if (!compact) return false;

  if (/-----BEGIN [A-Z ]*PRIVATE KEY-----/i.test(trimmed)) return true;
  if (/^(xprv|nsec1)/i.test(compact)) return true;
  if (/^(0x)?[0-9a-fA-F]{64}$/.test(compact)) return true;
  if (/^(0x)?[0-9a-fA-F]{128}$/.test(compact)) return true;

  if (!isBase58(compact)) return false;
  if (compact.length >= 87 && compact.length <= 88) return true;

  const decoded = decodeBase58(compact);
  return decoded !== null && decoded.length === 64;
}

export function inspectSecretInput(raw: string): GuardResult | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;

  if (looksLikeJsonByteArray(trimmed) || looksLikeSeedPhrase(trimmed) || looksLikePrivateKey(trimmed)) {
    return { ok: false, kind: 'secret', message: SECRET_WARNING };
  }

  const candidate = extractAddressCandidate(trimmed);
  if (candidate !== trimmed && (looksLikeJsonByteArray(candidate) || looksLikePrivateKey(candidate))) {
    return { ok: false, kind: 'secret', message: SECRET_WARNING };
  }

  return null;
}

export function inspectWalletInput(raw: string): GuardResult {
  const trimmed = raw.trim();
  if (!trimmed) {
    return {
      ok: false,
      kind: 'invalid',
      message: 'Paste a public Solana wallet address or a Solscan wallet link.',
    };
  }

  const secret = inspectSecretInput(trimmed);
  if (secret) return secret;

  const address = extractAddressCandidate(trimmed);
  if (!isValidPublicAddress(address)) {
    return {
      ok: false,
      kind: 'invalid',
      message: 'That does not look like a Solana public wallet address. Use a 32-byte base58 address or a Solscan wallet link.',
    };
  }

  return { ok: true, address };
}

export function inspectMintInput(raw: string): GuardResult {
  const trimmed = raw.trim();
  if (!trimmed) {
    return {
      ok: false,
      kind: 'invalid',
      message: 'Paste a Solana token contract address (CA).',
    };
  }

  const secret = inspectSecretInput(trimmed);
  if (secret) return secret;

  const address = extractAddressCandidate(trimmed);
  if (!isValidPublicAddress(address)) {
    return {
      ok: false,
      kind: 'invalid',
      message: 'That does not look like a Solana token mint. Use the full base58 contract address.',
    };
  }

  return { ok: true, address };
}
