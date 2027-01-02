const MAX_QUERY_LENGTH = 80;
const MAX_DISPLAY_LENGTH = 2000;

const CONTROL_CHARS = /[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g;
const ANGLE_AND_QUOTES = /[<>"'`]/g;
const DANGEROUS_SCHEMES = /(?:javascript|data|vbscript|file|blob)\s*:/gi;

function stripUnsafeSearchChars(raw: string): string {
  return raw
    .normalize("NFKC")
    .replace(CONTROL_CHARS, "")
    .replace(ANGLE_AND_QUOTES, "")
    .replace(DANGEROUS_SCHEMES, "")
    .replace(/\s+/g, " ")
    .slice(0, MAX_QUERY_LENGTH);
}

/**
 * Sanitize a live search-box value. Keeps a trailing space so multi-word
 * queries can be typed, while still stripping markup and control characters.
 */
export function sanitizeSearchInput(raw: unknown): string {
  if (typeof raw !== "string") {
    return "";
  }

  return stripUnsafeSearchChars(raw);
}

/**
 * Sanitize a search box value before it is matched.
 * Strips control characters, markup punctuation, and dangerous URL schemes.
 */
export function sanitizeSearchQuery(raw: unknown): string {
  if (typeof raw !== "string") {
    return "";
  }

  return stripUnsafeSearchChars(raw).trim();
}

/**
 * Sanitize any string that will be rendered or copied.
 * React text nodes already escape HTML; this still strips control chars
 * and markup so copied receipts and canvas text stay plain.
 */
export function sanitizeDisplayText(raw: unknown, maxLength = MAX_DISPLAY_LENGTH): string {
  if (typeof raw !== "string") {
    return "";
  }

  const limit = Number.isFinite(maxLength) && maxLength > 0 ? Math.min(maxLength, MAX_DISPLAY_LENGTH) : MAX_DISPLAY_LENGTH;

  return raw
    .normalize("NFKC")
    .replace(CONTROL_CHARS, "")
    .replace(/[<>]/g, "")
    .replace(DANGEROUS_SCHEMES, "")
    .slice(0, limit);
}

export function sanitizeId(raw: unknown): string {
  if (typeof raw !== "string") {
    return "";
  }

  return raw
    .normalize("NFKC")
    .toLowerCase()
    .replace(/[^a-z0-9-]/g, "")
    .slice(0, 64);
}

export function isSafeHttpUrl(raw: unknown): boolean {
  if (typeof raw !== "string") {
    return false;
  }

  try {
    const url = new URL(raw);
    return url.protocol === "https:" || url.protocol === "http:";
  } catch {
    return false;
  }
}
