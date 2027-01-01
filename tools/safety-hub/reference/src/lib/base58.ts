const ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const INDEX = new Map([...ALPHABET].map((ch, i) => [ch, i]));

/** Solana secrets are at most 88 base58 chars; keep a hard cap so huge pastes cannot stall the UI. */
export const MAX_BASE58_LENGTH = 128;

export function decodeBase58(input: string): Uint8Array | null {
  if (!input || input.length > MAX_BASE58_LENGTH) return null;
  if (/[^1-9A-HJ-NP-Za-km-z]/.test(input)) return null;
  let zeros = 0;
  while (zeros < input.length && input[zeros] === "1") zeros += 1;
  const bytes: number[] = [];
  for (let i = zeros; i < input.length; i += 1) {
    const value = INDEX.get(input[i]!);
    if (value === undefined) return null;
    let carry = value;
    for (let j = 0; j < bytes.length; j += 1) {
      carry += bytes[j]! * 58;
      bytes[j] = carry & 0xff;
      carry >>= 8;
    }
    while (carry > 0) {
      bytes.push(carry & 0xff);
      carry >>= 8;
    }
  }
  const out = new Uint8Array(zeros + bytes.length);
  for (let i = 0; i < bytes.length; i += 1) {
    out[out.length - 1 - i] = bytes[i]!;
  }
  return out;
}

export function encodeBase58(bytes: Uint8Array): string {
  let zeros = 0;
  while (zeros < bytes.length && bytes[zeros] === 0) zeros += 1;
  const digits = [0];
  for (let i = zeros; i < bytes.length; i += 1) {
    let carry = bytes[i]!;
    for (let j = 0; j < digits.length; j += 1) {
      carry += digits[j]! << 8;
      digits[j] = carry % 58;
      carry = (carry / 58) | 0;
    }
    while (carry > 0) {
      digits.push(carry % 58);
      carry = (carry / 58) | 0;
    }
  }
  return "1".repeat(zeros) + digits.reverse().map((d) => ALPHABET[d]).join("");
}

export function isSolanaPubkey(input: string): boolean {
  if (input.length < 32 || input.length > 44) return false;
  const decoded = decodeBase58(input);
  return decoded !== null && decoded.length === 32;
}

export function isSolanaSecretKey(input: string): boolean {
  if (input.length < 64 || input.length > 90) return false;
  const decoded = decodeBase58(input);
  return decoded !== null && decoded.length === 64;
}

export function isWifPrivateKey(input: string): boolean {
  if (input.length !== 51 && input.length !== 52) return false;
  if (!/^[5KL]/.test(input)) return false;
  const decoded = decodeBase58(input);
  if (!decoded || decoded[0] !== 0x80) return false;
  if (decoded.length === 37) return true;
  return decoded.length === 38 && decoded[33] === 0x01;
}
