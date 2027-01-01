import { isPublicKeyBytes } from './base58';

const SOLSCAN_HOSTS = new Set(['solscan.io', 'www.solscan.io']);

export function extractAddressCandidate(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) return '';

  const maybeUrl = trimmed.includes('solscan.io')
    ? trimmed.startsWith('http://') || trimmed.startsWith('https://')
      ? trimmed
      : `https://${trimmed}`
    : trimmed;

  try {
    const url = new URL(maybeUrl);
    if (SOLSCAN_HOSTS.has(url.hostname.toLowerCase())) {
      const parts = url.pathname.split('/').filter(Boolean);
      const marker = parts.findIndex((part) => part === 'account' || part === 'address' || part === 'token');
      if (marker >= 0 && parts[marker + 1]) {
        return decodeURIComponent(parts[marker + 1]).trim();
      }
    }
  } catch {
    // Not a URL — treat the whole string as a candidate address.
  }

  return trimmed;
}

export function isValidPublicAddress(value: string): boolean {
  return isPublicKeyBytes(value);
}
