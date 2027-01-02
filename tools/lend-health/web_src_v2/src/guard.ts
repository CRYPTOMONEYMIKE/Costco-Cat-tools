const BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const BASE58_MAP = new Map([...BASE58_ALPHABET].map((ch, i) => [ch, i]));

export type GuardResult =
  | { ok: true; wallet: string }
  | { ok: false; reason: string; blockedSecret: boolean };

export function decodeBase58(value: string): Uint8Array | null {
  if (!value) return null;
  let zeros = 0;
  while (zeros < value.length && value[zeros] === "1") zeros += 1;

  const bytes: number[] = [];
  for (const ch of value) {
    const digit = BASE58_MAP.get(ch);
    if (digit === undefined) return null;
    let carry = digit;
    for (let i = 0; i < bytes.length; i += 1) {
      const next = bytes[i] * 58 + carry;
      bytes[i] = next & 0xff;
      carry = next >> 8;
    }
    while (carry > 0) {
      bytes.push(carry & 0xff);
      carry >>= 8;
    }
  }

  const decoded = new Uint8Array(zeros + bytes.length);
  for (let i = 0; i < bytes.length; i += 1) {
    decoded[decoded.length - 1 - i] = bytes[i];
  }
  return decoded;
}

export function isSolanaPublicKey(value: string): boolean {
  const decoded = decodeBase58(value);
  return decoded !== null && decoded.length === 32;
}

function looksLikeJsonKeypair(raw: string): boolean {
  const trimmed = raw.trim();
  if (!trimmed.startsWith("[") && !trimmed.startsWith("{")) return false;
  try {
    const parsed = JSON.parse(trimmed) as unknown;
    if (Array.isArray(parsed) && parsed.length >= 32 && parsed.every(isByte)) {
      return true;
    }
    if (parsed && typeof parsed === "object") {
      const record = parsed as Record<string, unknown>;
      for (const key of ["secretKey", "secret", "privateKey", "keypair"]) {
        const value = record[key];
        if (Array.isArray(value) && value.length >= 32 && value.every(isByte)) {
          return true;
        }
      }
    }
  } catch {
    const numbers = trimmed.match(/\d+/g);
    if (trimmed.includes("[") && numbers && numbers.length >= 32) return true;
  }
  return false;
}

function isByte(value: unknown): boolean {
  return typeof value === "number" && Number.isInteger(value) && value >= 0 && value <= 255;
}

function stripHexPrefix(value: string): string {
  return value.startsWith("0x") || value.startsWith("0X") ? value.slice(2) : value;
}

function looksLikeHexSecret(raw: string): boolean {
  const compact = raw.trim().replace(/\s+/g, "");
  const hex = stripHexPrefix(compact);
  return (hex.length === 64 || hex.length === 128) && /^[0-9a-fA-F]+$/.test(hex);
}

function looksLikeBase58Secret(raw: string): boolean {
  const compact = raw.trim().replace(/\s+/g, "");
  if (compact.length < 64) return false;
  if (![...compact].every((ch) => BASE58_MAP.has(ch))) return false;
  const decoded = decodeBase58(compact);
  return decoded !== null && decoded.length >= 64;
}

function tokenizeSecretCandidate(raw: string): string[] {
  return raw
    .trim()
    .split(/[\s,;]+/)
    .map((token) => token.replace(/^\d+\s*[-:.)]\s*/, "").replace(/^\d+[-:.)]/, ""))
    .map((token) => token.replace(/[^a-zA-Z]/g, "").toLowerCase())
    .filter(Boolean);
}

function looksLikeSeedPhrase(raw: string): boolean {
  const words = tokenizeSecretCandidate(raw);
  if (words.length < 12 || words.length > 24) return false;
  if (![12, 15, 18, 21, 24].includes(words.length)) return false;
  return words.every((word) => word.length >= 3 && word.length <= 8);
}

export function inspectWalletInput(raw: string): GuardResult {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { ok: false, reason: "Paste a public Solana wallet address to check.", blockedSecret: false };
  }

  if (looksLikeJsonKeypair(trimmed)) {
    return {
      ok: false,
      reason: "That looks like a private keypair file. This page only accepts a public wallet address. Nothing was sent.",
      blockedSecret: true,
    };
  }

  if (looksLikeHexSecret(trimmed)) {
    return {
      ok: false,
      reason: "That looks like a hex private key. This page only accepts a public wallet address. Nothing was sent.",
      blockedSecret: true,
    };
  }

  if (looksLikeSeedPhrase(trimmed)) {
    return {
      ok: false,
      reason: "That looks like a seed phrase. Never paste recovery words here. Use only a public wallet address. Nothing was sent.",
      blockedSecret: true,
    };
  }

  if (looksLikeBase58Secret(trimmed)) {
    return {
      ok: false,
      reason: "That looks like a base58 private key. This page only accepts a public wallet address. Nothing was sent.",
      blockedSecret: true,
    };
  }

  if (!isSolanaPublicKey(trimmed)) {
    return {
      ok: false,
      reason: "That is not a valid public Solana wallet address. Check the spelling and try again.",
      blockedSecret: false,
    };
  }

  return { ok: true, wallet: trimmed };
}

