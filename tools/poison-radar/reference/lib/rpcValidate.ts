import { decodeBase58, isBase58 } from "./base58";
import { isSolanaAddress } from "./addresses";

export const ALLOWED_RPC_METHODS = [
  "getSignaturesForAddress",
  "getTransaction",
] as const;

export type AllowedRpcMethod = (typeof ALLOWED_RPC_METHODS)[number];

export interface JsonRpcRequest {
  jsonrpc?: string;
  id?: string | number | null;
  method?: string;
  params?: unknown;
}

export function isAllowedMethod(method: string): method is AllowedRpcMethod {
  return (ALLOWED_RPC_METHODS as readonly string[]).includes(method);
}

function isSignature(value: unknown): boolean {
  if (typeof value !== "string") return false;
  if (value.length < 64 || value.length > 90) return false;
  if (!isBase58(value)) return false;
  const decoded = decodeBase58(value);
  return decoded !== null && decoded.length === 64;
}

export function validateRpcCall(call: JsonRpcRequest): string | null {
  if (!call || typeof call !== "object") return "Invalid JSON-RPC payload";
  if (call.jsonrpc && call.jsonrpc !== "2.0") return "Only JSON-RPC 2.0 is allowed";
  if (typeof call.method !== "string" || !isAllowedMethod(call.method)) {
    return "Method is not on the read-only whitelist";
  }

  const params = Array.isArray(call.params) ? call.params : [];

  if (call.method === "getSignaturesForAddress") {
    const address = params[0];
    if (typeof address !== "string" || !isSolanaAddress(address)) {
      return "getSignaturesForAddress requires a valid public Solana address";
    }
    const opts = params[1];
    if (opts !== undefined) {
      if (!opts || typeof opts !== "object" || Array.isArray(opts)) {
        return "Invalid getSignaturesForAddress options";
      }
      const limit = (opts as { limit?: unknown }).limit;
      if (limit !== undefined) {
        if (typeof limit !== "number" || !Number.isInteger(limit) || limit < 1 || limit > 40) {
          return "Signature limit must be an integer from 1 to 40";
        }
      }
    }
    return null;
  }

  const signature = params[0];
  if (!isSignature(signature)) {
    return "getTransaction requires a valid transaction signature";
  }
  const opts = params[1];
  if (opts !== undefined) {
    if (!opts || typeof opts !== "object" || Array.isArray(opts)) {
      return "Invalid getTransaction options";
    }
    const encoding = (opts as { encoding?: unknown }).encoding;
    if (encoding !== undefined && encoding !== "jsonParsed") {
      return "Only jsonParsed encoding is allowed";
    }
    const version = (opts as { maxSupportedTransactionVersion?: unknown })
      .maxSupportedTransactionVersion;
    if (version !== undefined && version !== 0 && version !== 1) {
      return "maxSupportedTransactionVersion must be 0 or 1";
    }
  }
  return null;
}

export function validateRpcBody(body: unknown): {
  ok: true;
  calls: JsonRpcRequest[];
  batch: boolean;
} | { ok: false; error: string } {
  if (Array.isArray(body)) {
    if (body.length === 0 || body.length > 20) {
      return { ok: false, error: "Batch size must be between 1 and 20" };
    }
    for (const item of body) {
      const error = validateRpcCall(item as JsonRpcRequest);
      if (error) return { ok: false, error };
    }
    return { ok: true, calls: body as JsonRpcRequest[], batch: true };
  }

  const error = validateRpcCall(body as JsonRpcRequest);
  if (error) return { ok: false, error };
  return { ok: true, calls: [body as JsonRpcRequest], batch: false };
}
