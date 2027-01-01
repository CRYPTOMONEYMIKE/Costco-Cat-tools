import bs58 from "bs58";

const BASE58_RE = /^[1-9A-HJ-NP-Za-km-z]+$/;

export function isBase58(value: string): boolean {
  return value.length > 0 && BASE58_RE.test(value);
}

export function decodeBase58(value: string): Uint8Array {
  return bs58.decode(value);
}

export function encodeBase58(bytes: Uint8Array): string {
  return bs58.encode(bytes);
}
