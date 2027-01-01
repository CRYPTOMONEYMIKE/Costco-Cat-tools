import { decodeBase58 } from "./base58";
import { inspectSecretInput } from "./secretGuard";

export type InputKind = "address" | "signature";

export type ValidationResult =
  | { ok: true; value: string }
  | { ok: false; reason: "empty" | "secret" | "invalid"; message: string };

export function isSolanaAddress(value: string): boolean {
  const decoded = decodeBase58(value.trim());
  return decoded !== null && decoded.length === 32;
}

export function isSolanaSignature(value: string): boolean {
  const decoded = decodeBase58(value.trim());
  return decoded !== null && decoded.length === 64;
}

export function validatePublicInput(raw: string, kind: InputKind): ValidationResult {
  const value = raw.trim();
  if (!value) {
    return { ok: false, reason: "empty", message: "Paste a public value first." };
  }

  const secret = inspectSecretInput(value);
  if (secret.blocked) {
    return { ok: false, reason: "secret", message: secret.message };
  }

  if (kind === "address") {
    if (!isSolanaAddress(value)) {
      return {
        ok: false,
        reason: "invalid",
        message: "That is not a valid Solana address. Public addresses decode to 32 bytes.",
      };
    }
    return { ok: true, value };
  }

  if (!isSolanaSignature(value)) {
    return {
      ok: false,
      reason: "invalid",
      message: "That is not a valid Solana transaction signature. Signatures decode to 64 bytes.",
    };
  }
  return { ok: true, value };
}

