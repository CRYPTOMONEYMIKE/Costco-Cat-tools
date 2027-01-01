import { isBase58, isSolanaPublicKey } from "./base58";
import { isBip39Word } from "./bip39";

export type StopReason =
  | "seed-phrase"
  | "extended-key"
  | "hex-private-key"
  | "base58-private-key"
  | "base64-private-key"
  | "json-keypair";

export interface StopMatch {
  blocked: boolean;
  reason: StopReason | null;
  message: string;
}

const EXTENDED_PRIVATE_PREFIXES = ["xprv", "yprv", "zprv", "tprv", "uprv", "vprv"];
const EXTENDED_PUBLIC_PREFIXES = ["xpub", "ypub", "zpub", "tpub", "upub", "vpub"];
const CLEAR: StopMatch = { blocked: false, reason: null, message: "" };
const LABEL_RE =
  /(?:private[_\s-]?key|secret[_\s-]?key|secretkey|priv(?:ate)?key|privkey)\s*[:=]\s*["']?(.+?)["']?\s*$/i;

function stripZeroWidth(text: string): string {
  return text.normalize("NFKC").replace(/[\u200B-\u200D\uFEFF]/g, "");
}

function normalizeSecretText(text: string): string {
  return stripZeroWidth(text).replace(/\u3000/g, " ");
}

function zeroWidthAsSpaces(text: string): string {
  return text.normalize("NFKC").replace(/[\u200B-\u200D\uFEFF]/g, " ").replace(/\u3000/g, " ");
}

function wordsOf(text: string): string[] {
  return text
    .trim()
    .split(/[\s,;:|/\\_\-–—]+/)
    .map((w) => w.replace(/^[^A-Za-z]+|[^A-Za-z]+$/g, ""))
    .filter(Boolean);
}

function seedLike(list: string[]): boolean {
  return list.length >= 12 && list.length <= 24 && list.every((w) => isBip39Word(w));
}

function looksLikeSeedPhrase(text: string): boolean {
  const variants = [normalizeSecretText(text), zeroWidthAsSpaces(text)];
  for (const variant of variants) {
    const words = wordsOf(variant);
    if (seedLike(words)) return true;
    const lower = variant.toLowerCase();
    const runs = lower.match(/\b([a-z]{2,12}[\s,;:|/\\_\-–—]+){11,23}[a-z]{2,12}\b/g) ?? [];
    if (runs.some((run) => seedLike(wordsOf(run)))) return true;
  }
  return false;
}

function looksLikeExtendedPrivateKey(text: string): boolean {
  const tokens = normalizeSecretText(text).split(/[^1-9A-HJ-NP-Za-km-z]+/).filter(Boolean);
  return tokens.some((token) => {
    const lower = token.toLowerCase();
    if (EXTENDED_PUBLIC_PREFIXES.some((prefix) => lower.startsWith(prefix))) return false;
    if (!EXTENDED_PRIVATE_PREFIXES.some((prefix) => lower.startsWith(prefix))) return false;
    return token.length >= 100 && token.length <= 120 && isBase58(token);
  });
}

function labeledPayload(text: string): string | null {
  const match = normalizeSecretText(text).match(LABEL_RE);
  return match?.[1] ?? null;
}

function hexPayload(text: string): string | null {
  const source = labeledPayload(text) ?? normalizeSecretText(text).trim();
  const compact = source.replace(/^0x/i, "").replace(/[:\s-]+/g, "");
  if (!/^[0-9a-fA-F]+$/.test(compact)) return null;
  return compact;
}

function looksLikeHexPrivateKey(text: string): boolean {
  const hex = hexPayload(text);
  return hex !== null && (hex.length === 64 || hex.length === 128);
}

function unwrapQuotes(text: string): string {
  const trimmed = text.trim();
  const quoted = trimmed.match(/^["'](.+)["']$/);
  return quoted?.[1]?.trim() ?? trimmed;
}

function looksLikeBase58PrivateKey(text: string): boolean {
  const labeled = labeledPayload(text);
  const compact = unwrapQuotes(labeled ?? normalizeSecretText(text)).replace(/\s+/g, "");
  if (compact.length < 85 || compact.length > 90) return false;
  return isBase58(compact);
}

function looksLikeBase64PrivateKey(text: string): boolean {
  const normalized = normalizeSecretText(text).trim();
  const labeled = labeledPayload(normalized);
  // Seed phrases contain spaces. Do not strip those spaces and then treat the
  // compacted letters as a base64 private key.
  if (!labeled && /\s/.test(normalized)) return false;
  const candidate = unwrapQuotes(labeled ?? normalized).replace(/\s+/g, "");
  if (!/^[A-Za-z0-9+/_-]+={0,2}$/.test(candidate)) return false;
  if (candidate.length < 43 || candidate.length > 90) return false;
  if (!labeled && isSolanaPublicKey(candidate)) return false;
  if (isBase58(candidate) && candidate.length >= 32 && candidate.length <= 44) return false;
  try {
    const padded = candidate.replace(/-/g, "+").replace(/_/g, "/");
    const decoded = atob(padded + "=".repeat((4 - (padded.length % 4)) % 4));
    return decoded.length === 32 || decoded.length === 64;
  } catch {
    return Boolean(labeled);
  }
}

function byteValue(value: unknown): number | null {
  if (typeof value === "number" && Number.isInteger(value) && value >= 0 && value <= 255) return value;
  if (typeof value === "string" && /^\d{1,3}$/.test(value.trim())) {
    const parsed = Number(value.trim());
    if (Number.isInteger(parsed) && parsed >= 0 && parsed <= 255) return parsed;
  }
  return null;
}

function isByteArray(value: unknown): boolean {
  if (!Array.isArray(value)) return false;
  if (value.length !== 64 && value.length !== 32) return false;
  return value.every((item) => byteValue(item) !== null);
}

function isNumericByteObject(value: unknown): boolean {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const record = value as Record<string, unknown>;
  const keys = Object.keys(record);
  if (keys.length !== 64 && keys.length !== 32) return false;
  return keys.every((key, index) => key === String(index) && byteValue(record[key]) !== null);
}

function extractJsonCandidate(text: string): string | null {
  const trimmed = normalizeSecretText(text).trim();
  const start = trimmed.search(/[\[{]/);
  if (start < 0) return null;
  return trimmed.slice(start);
}

function looksLikeJsonKeypair(text: string): boolean {
  const candidate = extractJsonCandidate(text);
  if (!candidate) return false;
  try {
    const parsed: unknown = JSON.parse(candidate);
    if (isByteArray(parsed) || isNumericByteObject(parsed)) return true;
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      const secret = (parsed as { secretKey?: unknown }).secretKey;
      if (isByteArray(secret) || isNumericByteObject(secret)) return true;
    }
  } catch {
    if (/^\s*\[\s*"?\d{1,3}"?\s*,/.test(candidate) && (candidate.match(/,/g) ?? []).length >= 31) {
      return true;
    }
    if (/"secretKey"\s*:\s*\[/.test(candidate)) return true;
  }
  return false;
}

const MESSAGES: Record<StopReason, string> = {
  "seed-phrase":
    "STOP: that looks like a seed phrase. This scanner only accepts a public wallet address. The field was cleared.",
  "extended-key":
    "STOP: extended private keys (xprv/yprv/zprv/tprv/uprv/vprv) are blocked. Paste a public address only.",
  "hex-private-key":
    "STOP: that looks like a hex private key. The field was cleared. Paste a public wallet address only.",
  "base58-private-key":
    "STOP: that looks like a Solana private key. The field was cleared. Public addresses are 32–44 characters.",
  "base64-private-key":
    "STOP: that looks like a base64 or labeled private key. The field was cleared. Paste a public wallet address only.",
  "json-keypair":
    "STOP: JSON keypair / secretKey arrays are blocked. The field was cleared. Never paste wallet secrets here.",
};

export function inspectSecretInput(raw: string): StopMatch {
  const text = raw ?? "";
  if (!text.trim()) return CLEAR;
  if (looksLikeJsonKeypair(text)) {
    return { blocked: true, reason: "json-keypair", message: MESSAGES["json-keypair"] };
  }
  if (looksLikeExtendedPrivateKey(text)) {
    return { blocked: true, reason: "extended-key", message: MESSAGES["extended-key"] };
  }
  if (looksLikeHexPrivateKey(text)) {
    return { blocked: true, reason: "hex-private-key", message: MESSAGES["hex-private-key"] };
  }
  if (looksLikeBase58PrivateKey(text)) {
    return { blocked: true, reason: "base58-private-key", message: MESSAGES["base58-private-key"] };
  }
  if (looksLikeBase64PrivateKey(text)) {
    return { blocked: true, reason: "base64-private-key", message: MESSAGES["base64-private-key"] };
  }
  if (looksLikeSeedPhrase(text)) {
    return { blocked: true, reason: "seed-phrase", message: MESSAGES["seed-phrase"] };
  }
  return CLEAR;
}

export function guardIncomingText(current: string, incoming: string): StopMatch {
  const combined = `${current}${incoming}`;
  const incomingMatch = inspectSecretInput(incoming);
  if (incomingMatch.blocked) return incomingMatch;
  return inspectSecretInput(combined);
}

export function isPartialPublicAddress(value: string): boolean {
  const trimmed = value.trim();
  return trimmed.length > 0 && trimmed.length <= 44 && /^[1-9A-HJ-NP-Za-km-z]+$/.test(trimmed);
}
