import { decodeBase58, isBase58 } from "./base58";
import { decodeBase64, isBase64 } from "./base64";
import { tryDecodeTransactionBytes } from "./decodeTx";
import { inspectSecretInput, SECRET_WARNING } from "./secretGuard";

export type ClassifiedInput =
  | { type: "empty" }
  | { type: "secret"; warning: string }
  | { type: "signature"; signature: string }
  | { type: "raw"; bytes: Uint8Array; encoding: "base64" | "base58" }
  | { type: "error"; message: string };

const MAX_INPUT = 16_384;

export function classifyUserInput(raw: string): ClassifiedInput {
  const trimmed = raw.trim();
  if (!trimmed) return { type: "empty" };
  if (trimmed.length > MAX_INPUT) {
    return { type: "error", message: "That paste is too large to decode safely in the browser." };
  }

  const secret = inspectSecretInput(trimmed);
  if (secret.blocked) {
    return { type: "secret", warning: SECRET_WARNING };
  }

  const compact = trimmed.replace(/\s+/g, "");

  if (isBase64(compact)) {
    try {
      const bytes = decodeBase64(compact);
      if (tryDecodeTransactionBytes(bytes)) {
        return { type: "raw", bytes, encoding: "base64" };
      }
    } catch {
      // Fall through to base58 / signature checks.
    }
  }

  if (isBase58(compact)) {
    try {
      const bytes = decodeBase58(compact);
      if (bytes.length === 64) {
        return { type: "signature", signature: compact };
      }
      if (tryDecodeTransactionBytes(bytes)) {
        return { type: "raw", bytes, encoding: "base58" };
      }
    } catch {
      // Fall through.
    }
  }

  return {
    type: "error",
    message:
      "Could not read that as a Solana transaction or signature. Paste a base64/base58 transaction, or a transaction signature.",
  };
}
