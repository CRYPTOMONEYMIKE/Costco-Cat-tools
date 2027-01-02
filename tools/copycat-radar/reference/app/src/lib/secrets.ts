const SECRET_WORD = /^[a-z]+$/i;
const BASE58 = /^[1-9A-HJ-NP-Za-km-z]+$/;
const HEX_KEY = /^(0x)?[0-9a-fA-F]{64}([0-9a-fA-F]{64})?$/;
const KEY_PHRASE = /\b(seed phrase|recovery phrase|mnemonic|private key|secret key|secretkey)\b/i;

export const SECRET_STOP_MESSAGE =
  "STOP. This radar never accepts a seed phrase or private key. Nothing was searched or sent. Clear the box and paste only a public mint or ticker.";

export function looksLikeSecretPaste(input: string): boolean {
  const trimmed = input.trim();
  if (!trimmed) return false;
  if (KEY_PHRASE.test(trimmed)) return true;

  const words = trimmed.split(/\s+/).filter(Boolean);
  if ([12, 15, 18, 21, 24].includes(words.length) && words.every((word) => SECRET_WORD.test(word))) {
    return true;
  }

  const compact = trimmed.replace(/\s+/g, "");
  if (HEX_KEY.test(compact)) return true;
  if (
    BASE58.test(compact) &&
    ((compact.length >= 64 && compact.length <= 90) || compact.length === 51 || compact.length === 52)
  ) {
    return true;
  }

  if (trimmed.startsWith("[") && trimmed.endsWith("]")) {
    const parts = trimmed
      .slice(1, -1)
      .split(",")
      .map((part) => part.trim())
      .filter(Boolean);
    if (parts.length >= 32 && parts.every((part) => /^\d{1,3}$/.test(part))) {
      return true;
    }
  }

  return false;
}
