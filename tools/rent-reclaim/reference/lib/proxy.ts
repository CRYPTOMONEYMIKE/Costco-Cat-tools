import { isSolanaPubkey } from "./base58";
import {
  ALLOWED_RPC_METHODS,
  MAINNET_RPC,
  POCKET_RPC,
  SPL_TOKEN_PROGRAM,
  TOKEN_2022_PROGRAM,
  type AllowedRpcMethod,
} from "./constants";
import { rpcRequest, RpcError, type RpcCallOptions } from "./rpc";

export interface ProxyRequest {
  method: AllowedRpcMethod;
  params: unknown[];
}

const MAX_BODY_BYTES = 2048;

export function parseProxyBody(raw: string): ProxyRequest | { error: string; status: number } {
  if (raw.length > MAX_BODY_BYTES) {
    return { error: "Request too large.", status: 413 };
  }
  let body: unknown;
  try {
    body = JSON.parse(raw);
  } catch {
    return { error: "Invalid JSON.", status: 400 };
  }
  if (!body || typeof body !== "object" || Array.isArray(body)) {
    return { error: "Invalid request.", status: 400 };
  }
  const record = body as Record<string, unknown>;
  const method = record.method;
  if (typeof method !== "string" || !ALLOWED_RPC_METHODS.includes(method as AllowedRpcMethod)) {
    return { error: "Method not allowed.", status: 400 };
  }

  if (method === "getTokenAccountsByOwner") {
    const owner = typeof record.owner === "string" ? record.owner.trim() : "";
    const programId = typeof record.programId === "string" ? record.programId.trim() : "";
    if (!isSolanaPubkey(owner)) return { error: "Invalid owner address.", status: 400 };
    if (programId !== SPL_TOKEN_PROGRAM && programId !== TOKEN_2022_PROGRAM) {
      return { error: "Program id not allowed.", status: 400 };
    }
    return {
      method,
      params: [owner, { programId }, { encoding: "jsonParsed" }],
    };
  }

  const pubkey = typeof record.pubkey === "string" ? record.pubkey.trim() : "";
  if (!isSolanaPubkey(pubkey)) return { error: "Invalid address.", status: 400 };
  if (method === "getBalance") {
    return { method, params: [pubkey] };
  }
  return { method: "getAccountInfo", params: [pubkey, { encoding: "jsonParsed" }] };
}

export async function forwardRpc(
  request: ProxyRequest,
  options: RpcCallOptions = {},
): Promise<unknown> {
  const upstreams = [POCKET_RPC, MAINNET_RPC];
  let lastError: unknown;
  for (const url of upstreams) {
    try {
      return await rpcRequest(url, request.method, request.params, {
        ...options,
        retries: options.retries ?? 2,
        timeoutMs: options.timeoutMs ?? 10_000,
      });
    } catch (error) {
      lastError = error;
      if (options.signal?.aborted) throw error;
    }
  }
  const message = lastError instanceof Error ? lastError.message : "Upstream RPC failed";
  throw new RpcError(message, true);
}

interface Bucket {
  count: number;
  resetAt: number;
}

const buckets = new Map<string, Bucket>();
const WINDOW_MS = 60_000;
const MAX_PER_WINDOW = 40;

export function rateLimit(key: string, now = Date.now()): { ok: boolean; retryAfter: number } {
  const current = buckets.get(key);
  if (!current || current.resetAt <= now) {
    buckets.set(key, { count: 1, resetAt: now + WINDOW_MS });
    return { ok: true, retryAfter: 0 };
  }
  if (current.count >= MAX_PER_WINDOW) {
    return { ok: false, retryAfter: Math.ceil((current.resetAt - now) / 1000) };
  }
  current.count += 1;
  return { ok: true, retryAfter: 0 };
}

export function resetRateLimit(): void {
  buckets.clear();
}

export function clientKey(headers: Headers): string {
  const forwarded = headers.get("x-forwarded-for");
  if (forwarded) return forwarded.split(",")[0]?.trim() || "unknown";
  return headers.get("x-real-ip") || "unknown";
}
