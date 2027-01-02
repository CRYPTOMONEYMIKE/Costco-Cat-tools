const BASE64_RE = /^[A-Za-z0-9+/]+={0,2}$/;

export function isBase64(value: string): boolean {
  if (value.length < 4 || value.length % 4 !== 0) return false;
  return BASE64_RE.test(value);
}

export function decodeBase64(value: string): Uint8Array {
  const binary = atob(value);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) out[i] = binary.charCodeAt(i);
  return out;
}

export function encodeBase64(bytes: Uint8Array): string {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}
