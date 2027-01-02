const CONTROL_AND_BIDI =
  /[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F\u200B-\u200F\u202A-\u202E\u2066-\u2069]/g;

export const FIELD_LIMITS = {
  address: 88,
  txHash: 90,
  url: 300,
  notes: 500,
} as const;

export function stripUnsafeChars(value: string): string {
  return value.replace(CONTROL_AND_BIDI, "").replace(/\s+/g, " ").trim();
}

export function clamp(value: string, max: number): string {
  return value.length > max ? value.slice(0, max) : value;
}

export function sanitizePlain(value: string, max: number): string {
  return clamp(stripUnsafeChars(value), max);
}

export function sanitizeAddress(value: string): string {
  const cleaned = sanitizePlain(value, FIELD_LIMITS.address);
  return cleaned.replace(/[^1-9A-HJ-NP-Za-km-z0-9xXa-fA-F]/g, "");
}

export function sanitizeTxHash(value: string): string {
  const cleaned = sanitizePlain(value, FIELD_LIMITS.txHash);
  return cleaned.replace(/[^1-9A-HJ-NP-Za-km-z0-9xXa-fA-F]/g, "");
}

export function sanitizeUrl(value: string): string {
  const cleaned = sanitizePlain(value, FIELD_LIMITS.url);
  if (!cleaned) return "";
  const withScheme = /^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(cleaned) ? cleaned : `https://${cleaned}`;
  try {
    const parsed = new URL(withScheme);
    if (parsed.protocol !== "https:" && parsed.protocol !== "http:") return "";
    if (parsed.username || parsed.password) return "";
    parsed.hash = "";
    return parsed.toString();
  } catch {
    return "";
  }
}

export function sanitizeNotes(value: string): string {
  return sanitizePlain(value, FIELD_LIMITS.notes);
}

export function isLikelySolanaAddress(value: string): boolean {
  return /^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(value);
}

export function isLikelyEvmAddress(value: string): boolean {
  return /^0x[0-9a-fA-F]{40}$/.test(value);
}

export function isLikelyEvmTxHash(value: string): boolean {
  return /^0x[0-9a-fA-F]{64}$/.test(value);
}

export function isLikelySolanaSignature(value: string): boolean {
  return /^[1-9A-HJ-NP-Za-km-z]{64,90}$/.test(value);
}
