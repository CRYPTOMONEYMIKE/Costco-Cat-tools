import { BIP39_WORDS } from "./bip39";
import type { Chain, FieldKind, SecretHit } from "./types";

const B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";

const RE_SOL_KEYPAIR = /\[\s*(?:\d{1,3}\s*,\s*){60,63}\d{1,3}\s*\]/;
const RE_WIF = /(^|[^1-9A-HJ-NP-Za-km-z])[5KL][1-9A-HJ-NP-Za-km-z]{50,51}(?![1-9A-HJ-NP-Za-km-z])/;
const RE_XPRV = /\b(?:xprv|yprv|zprv|tprv)[1-9A-HJ-NP-Za-km-z]{100,112}\b/;
const RE_PEM = /-----BEGIN [A-Z ]*PRIVATE KEY-----/;
const RE_HEX64 = /(^|[^0-9a-fA-F])(0x)?([0-9a-fA-F]{64})(?![0-9a-fA-F])/;
const RE_MNEMONIC_FIELD =
  /["']?(?:mnemonic|seed[ _-]?phrase|seedPhrase|secretKey|private[ _-]?key)["']?\s*[:=]\s*["']?\s*(?:[a-z]{3,8}[\s,]+){11,23}[a-z]{3,8}/i;

export function b58decode(input: string): number[] | null {
  let n = 0n;
  for (const ch of input) {
    const i = B58.indexOf(ch);
    if (i < 0) return null;
    n = n * 58n + BigInt(i);
  }
  let hex = n.toString(16);
  if (hex.length % 2) hex = `0${hex}`;
  const bytes = hex === "00" ? [] : (hex.match(/../g) ?? []).map((h) => Number.parseInt(h, 16));
  for (const ch of input) {
    if (ch === "1") bytes.unshift(0);
    else break;
  }
  return bytes;
}

function isValidWif(candidate: string): boolean {
  const bytes = b58decode(candidate);
  if (!bytes || (bytes.length !== 37 && bytes.length !== 38)) return false;
  return bytes[0] === 0x80;
}

function looksLikeSolanaSecret(text: string): boolean {
  const re = /(^|[^1-9A-HJ-NP-Za-km-z])([1-9A-HJ-NP-Za-km-z]{86,90})(?![1-9A-HJ-NP-Za-km-z])/g;
  let match: RegExpExecArray | null;
  while ((match = re.exec(text)) !== null) {
    const candidate = match[2];
    if (!candidate) continue;
    const bytes = b58decode(candidate);
    if (bytes && bytes.length === 64) return true;
  }
  return false;
}

function looksLikeHex64(text: string): boolean {
  return RE_HEX64.test(text);
}

function looksLikeSeedPhrase(text: string, field: FieldKind): boolean {
  const words = text.toLowerCase().match(/[a-z]+/g) ?? [];
  if (words.length < 12) return false;

  const allBip39 = (slice: string[]): boolean => slice.every((word) => BIP39_WORDS.has(word));

  if ([12, 15, 18, 21, 24].includes(words.length) && allBip39(words)) return true;

  for (const win of [24, 21, 18, 15, 12] as const) {
    if (words.length < win) continue;
    for (let i = 0; i + win <= words.length; i++) {
      const slice = words.slice(i, i + win);
      if (allBip39(slice)) {
        const uniq = new Set(slice);
        if (field !== "notes" || words.length <= win + 2 || uniq.size >= (win === 12 ? 8 : 12)) {
          return true;
        }
      }
      const uniq = new Set(slice);
      const uniqueNeed = win === 12 ? 8 : win <= 18 ? 12 : 14;
      if (uniq.size < uniqueNeed) continue;
      let hits = 0;
      const uniqBip = new Set<string>();
      for (const word of slice) {
        if (BIP39_WORDS.has(word)) {
          hits += 1;
          uniqBip.add(word);
        }
      }
      const need = win === 12 ? 10 : win === 15 ? 12 : win === 18 ? 15 : win === 21 ? 17 : 20;
      if (hits >= need && uniqBip.size >= uniqueNeed) return true;
    }
  }
  return false;
}

function isEvmChain(chain: Chain | undefined): boolean {
  return chain === "ethereum" || chain === "base";
}

/**
 * Detect pasted secrets. Tx-hash rules depend on the selected chain:
 * EVM chains allow `0x` + 64 hex public hashes and block 86–90 char base58 keys;
 * Solana allows base58 signatures and blocks `0x` + 64 hex private keys.
 * Bare 64-hex (no 0x) is treated as a private key in every field.
 */
export function detectSecret(
  text: string,
  field: FieldKind = "notes",
  chain?: Chain,
): SecretHit | null {
  if (!text) return null;
  const s = text.trim();
  if (!s) return null;

  if (RE_SOL_KEYPAIR.test(s)) return { kind: "keypair" };
  if (RE_PEM.test(s)) return { kind: "pem" };
  if (RE_XPRV.test(s) || RE_MNEMONIC_FIELD.test(s)) return { kind: "xprv" };

  const wifMatch = s.match(new RegExp(RE_WIF.source, "g"));
  if (wifMatch) {
    for (const raw of wifMatch) {
      const key = raw.replace(/^[^5KL]/, "");
      if (isValidWif(key)) return { kind: "wif" };
    }
  }

  if (looksLikeSeedPhrase(s, field)) return { kind: "seed" };

  if (field === "txHash") {
    const compact = s.replace(/\s+/g, "");
    if (/^[0-9a-fA-F]{64}$/.test(compact)) return { kind: "hex64" };

    const evmTx = /^0x[0-9a-fA-F]{64}$/.test(compact);
    const base58Long = /^[1-9A-HJ-NP-Za-km-z]{86,90}$/.test(compact);

    if (chain === "solana") {
      if (evmTx || looksLikeHex64(s)) return { kind: "hex64" };
      if (/^[1-9A-HJ-NP-Za-km-z]{64,90}$/.test(compact)) return null;
      if (looksLikeSolanaSecret(s)) return { kind: "solana-secret" };
      return null;
    }

    if (isEvmChain(chain)) {
      if (evmTx) return null;
      if (base58Long || looksLikeSolanaSecret(s)) return { kind: "solana-secret" };
      if (looksLikeHex64(s)) return { kind: "hex64" };
      return null;
    }

    // No chain supplied: fail closed on both ambiguous public-looking forms.
    if (evmTx || looksLikeHex64(s)) return { kind: "hex64" };
    if (base58Long || looksLikeSolanaSecret(s)) return { kind: "solana-secret" };
    return null;
  }

  if (looksLikeHex64(s)) return { kind: "hex64" };
  if (looksLikeSolanaSecret(s)) return { kind: "solana-secret" };
  return null;
}

export function isSecretPaste(text: string, field: FieldKind = "notes", chain?: Chain): boolean {
  return detectSecret(text, field, chain) !== null;
}

/** True when the clipboard text, alone or appended to the field, is a secret. */
export function pasteContainsSecret(
  pasted: string,
  currentValue: string,
  field: FieldKind,
  chain: Chain,
): boolean {
  return (
    isSecretPaste(pasted, field, chain) || isSecretPaste(`${currentValue}${pasted}`, field, chain)
  );
}
