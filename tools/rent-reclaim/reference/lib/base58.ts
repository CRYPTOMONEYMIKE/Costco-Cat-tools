const ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
const INDEX = new Map<string, number>([...ALPHABET].map((ch, i) => [ch, i]));

export function decodeBase58(input: string): Uint8Array | null {
  if (!input || /[^1-9A-HJ-NP-Za-km-z]/.test(input)) return null;
  const bytes: number[] = [0];
  for (const ch of input) {
    const value = INDEX.get(ch);
    if (value === undefined) return null;
    let carry = value;
    for (let i = 0; i < bytes.length; i++) {
      carry += bytes[i] * 58;
      bytes[i] = carry & 0xff;
      carry >>= 8;
    }
    while (carry > 0) {
      bytes.push(carry & 0xff);
      carry >>= 8;
    }
  }
  let leading = 0;
  for (const ch of input) {
    if (ch === "1") leading += 1;
    else break;
  }
  const decoded = new Uint8Array(leading + bytes.length);
  for (let i = 0; i < bytes.length; i++) {
    decoded[decoded.length - 1 - i] = bytes[i];
  }
  // A lone "1" encodes a single zero byte; extra leading ones are padding.
  if (input === "1") return new Uint8Array([0]);
  return decoded;
}

export function isSolanaPubkey(value: string): boolean {
  const trimmed = value.trim();
  if (trimmed.length < 32 || trimmed.length > 44) return false;
  const decoded = decodeBase58(trimmed);
  return decoded !== null && decoded.length === 32;
}

export function isLikelySecretKeyBase58(value: string): boolean {
  const trimmed = value.trim();
  if (trimmed.length < 80 || trimmed.length > 90) return false;
  const decoded = decodeBase58(trimmed);
  return decoded !== null && (decoded.length === 64 || decoded.length === 32);
}
