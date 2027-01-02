export type StopReason =
  | "seed"
  | "xprv"
  | "hex-key"
  | "base58-secret"
  | "json-keypair";

const BASE58_RE = /^[1-9A-HJ-NP-Za-km-z]+$/;
const WORD_RE = /^[A-Za-z]+$/;
const SEED_LENGTHS = new Set([12, 15, 18, 21, 24]);
const EXTENDED_KEY_RE = /(?:x|y|z|t|u|v)prv/i;

export const STOP_MESSAGES: Record<StopReason, string> = {
  seed: "That looks like a seed phrase. It was blocked and cleared. Never paste recovery words into any website.",
  xprv: "That looks like an extended private key. It was blocked and cleared.",
  "hex-key": "That looks like a hex private key. It was blocked and cleared.",
  "base58-secret": "That looks like a Solana private key. It was blocked and cleared. Paste a token mint address only.",
  "json-keypair": "That looks like a Solana JSON keypair. It was blocked and cleared.",
};

function isByteValue(item: unknown): boolean {
  return Number.isInteger(item) && (item as number) >= 0 && (item as number) <= 255;
}

function isSecretByteArray(value: unknown): boolean {
  return (
    Array.isArray(value) &&
    (value.length === 32 || value.length === 64) &&
    value.every((item) => isByteValue(item))
  );
}

function wrappedSecretKey(value: unknown): boolean {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const record = value as Record<string, unknown>;
  return isSecretByteArray(record.secretKey) || isSecretByteArray(record.secret_key);
}

export function looksLikeJsonKeypair(raw: string): boolean {
  const text = raw.trim();
  if (!text.startsWith("[") && !text.startsWith("{")) return false;
  try {
    const parsed: unknown = JSON.parse(text);
    if (isSecretByteArray(parsed) || wrappedSecretKey(parsed)) return true;
    if (Array.isArray(parsed) && parsed.length > 0 && parsed.every((row) => isSecretByteArray(row))) {
      return true;
    }
    return false;
  } catch {
    const nums = text.match(/\d+/g) ?? [];
    const looksTruncatedArray = /^\[\s*\d+/.test(text) && nums.length >= 32;
    const looksTruncatedWrapped = /^\{\s*"(?:secretKey|secret_key)"\s*:\s*\[\s*\d+/.test(text) && nums.length >= 32;
    if (!looksTruncatedArray && !looksTruncatedWrapped) return false;
    return nums.every((item) => {
      const n = Number(item);
      return Number.isInteger(n) && n >= 0 && n <= 255;
    });
  }
}

function containsHexKey(text: string): boolean {
  const compact = text.trim().replace(/^0x/i, "");
  if (/^[0-9a-fA-F]{64}$/.test(compact) || /^[0-9a-fA-F]{128}$/.test(compact)) {
    return true;
  }
  return /(?:^|[^0-9a-fA-F])(?:0x)?(?:[0-9a-fA-F]{128}|[0-9a-fA-F]{64})(?:[^0-9a-fA-F]|$)/.test(
    text,
  );
}

function isBase58SecretLength(length: number): boolean {
  return length >= 85 && length <= 90;
}

function containsBase58Secret(text: string): boolean {
  const compact = text.trim().replace(/\s+/g, "");
  if (isBase58SecretLength(compact.length) && BASE58_RE.test(compact)) {
    return true;
  }
  const tokens = text.split(/[^1-9A-HJ-NP-Za-km-z]+/).filter(Boolean);
  return tokens.some((token) => isBase58SecretLength(token.length) && BASE58_RE.test(token));
}

function looksLikeSeedPhrase(text: string): boolean {
  const words = text
    .trim()
    .split(/\s+/)
    .map((word) => word.replace(/[^A-Za-z]/g, ""))
    .filter(Boolean);
  if (!SEED_LENGTHS.has(words.length)) return false;
  return words.every((word) => WORD_RE.test(word) && word.length >= 2 && word.length <= 12);
}

export function detectSecret(raw: string): StopReason | null {
  if (!raw || !raw.trim()) return null;
  const text = raw.trim();
  if (EXTENDED_KEY_RE.test(text)) return "xprv";
  if (looksLikeJsonKeypair(text)) return "json-keypair";
  if (containsHexKey(text)) return "hex-key";
  if (containsBase58Secret(text)) return "base58-secret";
  if (looksLikeSeedPhrase(text)) return "seed";
  return null;
}

export function guardIncomingText(raw: string): {
  blocked: boolean;
  reason: StopReason | null;
  message: string | null;
} {
  const reason = detectSecret(raw);
  if (!reason) {
    return { blocked: false, reason: null, message: null };
  }
  return { blocked: true, reason, message: STOP_MESSAGES[reason] };
}
