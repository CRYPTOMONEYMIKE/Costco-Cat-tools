import {
  FALLBACK_RPC,
  PRIMARY_RPC,
  RPC_RETRIES,
  RPC_TIMEOUT_MS,
} from "./constants";
import type { AccountSnapshot } from "./types";

export class RpcError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "RpcError";
  }
}

type JsonRpcResponse = {
  result?: unknown;
  error?: { message?: string };
};

export function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new RpcError("RPC aborted"));
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    function onAbort() {
      clearTimeout(timer);
      reject(new RpcError("RPC aborted"));
    }
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

function throwIfAborted(signal?: AbortSignal): void {
  if (signal?.aborted) {
    throw new RpcError("RPC aborted");
  }
}

async function postRpc(
  endpoint: string,
  method: string,
  params: unknown[],
  signal?: AbortSignal,
): Promise<unknown> {
  throwIfAborted(signal);
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), RPC_TIMEOUT_MS);
  const onAbort = () => controller.abort();
  signal?.addEventListener("abort", onAbort, { once: true });
  try {
    const response = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        jsonrpc: "2.0",
        id: 1,
        method,
        params,
      }),
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new RpcError(`RPC HTTP ${response.status}`);
    }
    const payload = (await response.json()) as JsonRpcResponse;
    if (payload.error) {
      throw new RpcError(payload.error.message || "RPC error");
    }
    return payload.result;
  } catch (error) {
    if (signal?.aborted) throw new RpcError("RPC aborted");
    if (error instanceof RpcError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new RpcError("RPC timeout");
    }
    throw new RpcError("RPC request failed");
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onAbort);
  }
}

async function withRetry(
  endpoint: string,
  method: string,
  params: unknown[],
  signal?: AbortSignal,
): Promise<unknown> {
  let lastError: unknown;
  for (let attempt = 0; attempt <= RPC_RETRIES; attempt += 1) {
    try {
      return await postRpc(endpoint, method, params, signal);
    } catch (error) {
      lastError = error;
      const message = error instanceof Error ? error.message : "";
      if (signal?.aborted || message === "RPC aborted") {
        throw error;
      }
      if (/maxSupportedTransactionVersion/i.test(message)) {
        throw error;
      }
      if (attempt < RPC_RETRIES) {
        await sleep(350 * (attempt + 1), signal);
      }
    }
  }
  throw lastError instanceof Error ? lastError : new RpcError("RPC request failed");
}

export async function rpcCall(
  method: string,
  params: unknown[],
  signal?: AbortSignal,
): Promise<{ result: unknown; endpoint: string }> {
  try {
    const result = await withRetry(PRIMARY_RPC, method, params, signal);
    return { result, endpoint: PRIMARY_RPC };
  } catch (error) {
    if (signal?.aborted) throw error;
    const result = await withRetry(FALLBACK_RPC, method, params, signal);
    return { result, endpoint: FALLBACK_RPC };
  }
}

function asRecord(value: unknown): Record<string, unknown> | null {
  if (value && typeof value === "object" && !Array.isArray(value)) {
    return value as Record<string, unknown>;
  }
  return null;
}

function previewData(data: unknown): string | null {
  if (typeof data === "string") return data.slice(0, 120);
  if (Array.isArray(data) && typeof data[0] === "string") {
    return String(data[0]).slice(0, 120);
  }
  const record = asRecord(data);
  if (!record) return null;
  try {
    return JSON.stringify(record).slice(0, 180);
  } catch {
    return null;
  }
}

export function snapshotFromAccountInfo(result: unknown): AccountSnapshot | null {
  const root = asRecord(result);
  const value = root?.value;
  if (value === null || value === undefined) return null;
  const account = asRecord(value);
  if (!account) return null;
  const data = account.data;
  const parsedProgram = asRecord(data)?.program;
  return {
    owner: typeof account.owner === "string" ? account.owner : null,
    lamports: typeof account.lamports === "number" ? account.lamports : null,
    executable: typeof account.executable === "boolean" ? account.executable : null,
    space: typeof account.space === "number" ? account.space : null,
    dataPreview: previewData(data),
    parsedProgram: typeof parsedProgram === "string" ? parsedProgram : null,
  };
}

export async function getAccountInfo(
  address: string,
  signal?: AbortSignal,
): Promise<{
  snapshot: AccountSnapshot | null;
  raw: unknown;
  endpoint: string;
}> {
  const { result, endpoint } = await rpcCall(
    "getAccountInfo",
    [address, { encoding: "jsonParsed" }],
    signal,
  );
  return {
    snapshot: snapshotFromAccountInfo(result),
    raw: result,
    endpoint,
  };
}

export async function getSignaturesForAddress(
  address: string,
  limit: number,
  signal?: AbortSignal,
): Promise<{ signatures: string[]; endpoint: string }> {
  const { result, endpoint } = await rpcCall(
    "getSignaturesForAddress",
    [address, { limit }],
    signal,
  );
  if (!Array.isArray(result)) {
    throw new RpcError("Unexpected signatures response");
  }
  const signatures = result
    .map((item) => {
      const record = asRecord(item);
      return typeof record?.signature === "string" ? record.signature : null;
    })
    .filter((value): value is string => Boolean(value));
  return { signatures, endpoint };
}

export function needsHigherTransactionVersion(message: string): boolean {
  return /maxSupportedTransactionVersion/i.test(message);
}

async function fetchTransaction(
  endpoint: string,
  signature: string,
  version: 0 | 1,
  signal?: AbortSignal,
): Promise<unknown> {
  return withRetry(
    endpoint,
    "getTransaction",
    [signature, { encoding: "jsonParsed", maxSupportedTransactionVersion: version }],
    signal,
  );
}

export async function getTransaction(
  signature: string,
  signal?: AbortSignal,
): Promise<unknown> {
  const endpoints = [PRIMARY_RPC, FALLBACK_RPC];
  let lastError: unknown;

  for (const endpoint of endpoints) {
    for (const version of [0, 1] as const) {
      try {
        const result = await fetchTransaction(endpoint, signature, version, signal);
        if (result !== null && result !== undefined) {
          return result;
        }
        lastError = new RpcError("Transaction not found");
        // A null version-0 read means the transaction is missing, not that a
        // newer maxSupportedTransactionVersion is required.
        break;
      } catch (error) {
        lastError = error;
        if (signal?.aborted) throw error;
        const message = error instanceof Error ? error.message : "";
        if (version === 0 && needsHigherTransactionVersion(message)) {
          continue;
        }
        break;
      }
    }
  }

  throw lastError instanceof Error ? lastError : new RpcError("RPC request failed");
}
