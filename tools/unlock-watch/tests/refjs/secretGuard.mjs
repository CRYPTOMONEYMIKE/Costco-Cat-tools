// src/lib/base58.ts
var ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";
var INDEX = new Map(
  [...ALPHABET].map((char, index) => [char, index])
);
function decodeBase58(value) {
  if (value.length === 0) return null;
  let zeros = 0;
  while (zeros < value.length && value[zeros] === "1") zeros += 1;
  const bytes = [];
  for (let i = zeros; i < value.length; i += 1) {
    const char = value[i];
    if (char === void 0) return null;
    const digit = INDEX.get(char);
    if (digit === void 0) return null;
    let carry = digit;
    for (let j = 0; j < bytes.length; j += 1) {
      const current = bytes[j];
      if (current === void 0) return null;
      carry += current * 58;
      bytes[j] = carry & 255;
      carry >>= 8;
    }
    while (carry > 0) {
      bytes.push(carry & 255);
      carry >>= 8;
    }
  }
  const decoded = new Uint8Array(zeros + bytes.length);
  for (let i = 0; i < bytes.length; i += 1) {
    const current = bytes[i];
    if (current === void 0) return null;
    decoded[decoded.length - 1 - i] = current;
  }
  return decoded;
}

// src/lib/constants.ts
var SECRET_WARNING = "That looks like a secret, so Unlock Watch cleared the box and made no network request. Never paste a seed phrase or private key into any website.";

// src/lib/secretGuard.ts
var WORD = /^[A-Za-z]+$/;
var HEX = /^(?:0x)?[0-9a-fA-F]+$/;
function wordsOf(value) {
  const words = [];
  for (const part of value.trim().split(/[\s,]+/)) {
    if (part.length === 0) continue;
    if (/^\d+[.)]?$/.test(part)) continue;
    const stripped = part.replace(/^\d+[.):-]/, "");
    if (WORD.test(stripped)) {
      words.push(stripped);
      continue;
    }
    if (WORD.test(part)) {
      words.push(part);
      continue;
    }
    return [];
  }
  return words;
}
function looksLikeSeedPhrase(value) {
  const words = wordsOf(value);
  if (words.length < 12 || words.length > 24) return false;
  return words.every((word) => WORD.test(word));
}
function isByteArray(value) {
  return Array.isArray(value) && value.length === 64 && value.every(
    (item) => typeof item === "number" && Number.isInteger(item) && item >= 0 && item <= 255
  );
}
function looksLikeJsonKeypair(value) {
  const trimmed = value.trim();
  if (!trimmed.startsWith("[") && !trimmed.startsWith("{")) return false;
  try {
    const parsed = JSON.parse(trimmed);
    if (isByteArray(parsed)) return true;
    if (parsed && typeof parsed === "object" && "secretKey" in parsed) {
      return isByteArray(parsed.secretKey);
    }
    return false;
  } catch {
    return false;
  }
}
function looksLikeBase58PrivateKey(value) {
  const trimmed = value.trim();
  if (/\s/.test(trimmed)) return false;
  if (trimmed.length < 80 || trimmed.length > 90) return false;
  const decoded = decodeBase58(trimmed);
  return decoded !== null && decoded.length === 64;
}
function looksLikeHexPrivateKey(value) {
  const trimmed = value.trim();
  if (!HEX.test(trimmed)) return false;
  const hex = trimmed.startsWith("0x") || trimmed.startsWith("0X") ? trimmed.slice(2) : trimmed;
  return hex.length === 64 || hex.length === 128;
}
function inspectSecretInput(value) {
  if (looksLikeSeedPhrase(value) || looksLikeJsonKeypair(value) || looksLikeBase58PrivateKey(value) || looksLikeHexPrivateKey(value)) {
    return { secret: true, message: SECRET_WARNING };
  }
  return { secret: false, message: null };
}
export {
  inspectSecretInput
};
