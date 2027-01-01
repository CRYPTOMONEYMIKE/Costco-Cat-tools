import { isSolanaPubkey } from "./base58";
import { detectSecret } from "./secrets";

export type InputKind =
  | "empty"
  | "secret"
  | "solana"
  | "evm"
  | "url"
  | "ticker"
  | "unknown";

export type ToolId = "rug-check" | "copycat" | "wallet" | "xray" | "academy";

export interface DetectedInput {
  kind: InputKind;
  raw: string;
  normalized: string;
  tool: ToolId | null;
  label: string;
}

const EVM_ADDRESS = /^0x[a-fA-F0-9]{40}$/;
const TICKER = /^\$?[A-Za-z][A-Za-z0-9]{1,14}$/;

export function looksLikeUrl(input: string): boolean {
  const value = input.trim();
  if (!value) return false;
  if (/^[a-z][a-z0-9+.-]*:/i.test(value)) return true;
  if (/\s/.test(value)) return false;
  if (value.includes("/") && value.includes(".")) return true;
  if (/^(?:[a-z0-9-]+\.)+[a-z]{2,}(?::\d+)?(?:[/?#].*)?$/i.test(value)) return true;
  if (/^\[?[0-9a-f:.]+\]?(?::\d+)?(?:[/?#].*)?$/i.test(value) && /[.:]/.test(value)) return true;
  if (/^\[[0-9a-f:.]+\](?::\d+)?(?:[/?#].*)?$/i.test(value)) return true;
  if (/xn--/i.test(value)) return true;
  if (value.startsWith("//") && value.includes(".")) return true;
  return false;
}

export function detectInput(raw: string): DetectedInput {
  const normalized = raw.trim();
  if (!normalized) {
    return { kind: "empty", raw, normalized, tool: null, label: "Waiting for input" };
  }
  if (detectSecret(normalized)) {
    return { kind: "secret", raw, normalized: "", tool: null, label: "Secret blocked" };
  }
  if (looksLikeUrl(normalized)) {
    return {
      kind: "url",
      raw,
      normalized,
      tool: "xray",
      label: "Crypto URL / domain",
    };
  }
  if (EVM_ADDRESS.test(normalized)) {
    return {
      kind: "evm",
      raw,
      normalized: normalized.toLowerCase(),
      tool: "wallet",
      label: "EVM 0x wallet",
    };
  }
  if (isSolanaPubkey(normalized)) {
    return {
      kind: "solana",
      raw,
      normalized,
      tool: "rug-check",
      label: "Solana mint or wallet",
    };
  }
  if (TICKER.test(normalized)) {
    return {
      kind: "ticker",
      raw,
      normalized: normalized.replace(/^\$/, "").toUpperCase(),
      tool: "copycat",
      label: "Ticker keyword",
    };
  }
  return {
    kind: "unknown",
    raw,
    normalized,
    tool: null,
    label: "Unrecognized input",
  };
}

export const PLACEHOLDER =
  "Paste a Solana CA, 0x wallet, ticker, or crypto URL to route & inspect...";
