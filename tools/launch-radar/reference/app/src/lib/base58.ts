export const CA_REGEX = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/;
export const BASE58_REGEX = /^[1-9A-HJ-NP-Za-km-z]+$/;
export const WIF_REGEX = /^[5KL][1-9A-HJ-NP-Za-km-z]{50,51}$/;
export const SOLANA_SECRET_KEY_REGEX = /^[1-9A-HJ-NP-Za-km-z]{80,90}$/;
export const MAX_INPUT_CHARS = 4000;

const BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const BASE58_MAP = new Map([...BASE58_ALPHABET].map((char, index) => [char, index]));

export function decodeBase58(value: string): Uint8Array | null {
  if (!value) return null;

  let zeros = 0;
  while (zeros < value.length && value[zeros] === "1") zeros += 1;

  const bytes: number[] = [];
  for (const char of value) {
    const digit = BASE58_MAP.get(char);
    if (digit === undefined) return null;

    let carry = digit;
    for (let i = 0; i < bytes.length; i += 1) {
      const next = bytes[i]! * 58 + carry;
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
    decoded[decoded.length - 1 - i] = bytes[i]!;
  }
  return decoded;
}

export function isValidSolanaCa(value: string): boolean {
  const trimmed = value.trim();
  if (!CA_REGEX.test(trimmed)) return false;
  const decoded = decodeBase58(trimmed);
  return decoded !== null && decoded.length === 32;
}

export function isWifPrivateKey(value: string): boolean {
  if (!WIF_REGEX.test(value)) return false;
  const decoded = decodeBase58(value);
  if (!decoded) return false;
  return decoded.length === 37 || decoded.length === 38;
}

export function isSolanaSecretKey(value: string): boolean {
  if (!SOLANA_SECRET_KEY_REGEX.test(value)) return false;
  const decoded = decodeBase58(value);
  return decoded !== null && decoded.length === 64;
}
