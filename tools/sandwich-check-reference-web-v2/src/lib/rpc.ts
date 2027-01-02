import {
  BLOCK_TIMEOUT_MS,
  MAX_CONCURRENCY,
  RPC_ENDPOINTS,
  RPC_TIMEOUT_MS,
} from "./constants";
import type { RpcBlock, RpcBlockTransaction, SignatureInfo } from "./types";

export type RpcFailureKind = "rate_limited" | "unavailable" | "aborted" | "rpc";

export class RpcError extends Error {
  readonly kind: RpcFailureKind;
  readonly endpoint?: string;

  constructor(kind: RpcFailureKind, message: string, endpoint?: string) {
    super(message);
    this.name = "RpcError";
    this.kind = kind;
    this.endpoint = endpoint;
  }
}

export type FetchLike = typeof fetch;

type JsonRpcSuccess<T> = { jsonrpc: "2.0"; id: number; result: T };
type JsonRpcFailure = {
  jsonrpc: "2.0";
  id: number;
  error: { code: number; message: string };
};

function mergeSignals(timeoutMs: number, signal?: AbortSignal): {
  signal: AbortSignal;
  cleanup: () => void;
} {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const onAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener("abort", onAbort, { once: true });
  }
  return {
    signal: controller.signal,
    cleanup: () => {
      clearTimeout(timer);
      signal?.removeEventListener("abort", onAbort);
    },
  };
}

function classifyHttp(status: number): RpcFailureKind {
  if (status === 429) return "rate_limited";
  return "unavailable";
}

async function postRpc<T>(
  endpoint: string,
  method: string,
  params: unknown[],
  timeoutMs: number,
  fetchImpl: FetchLike,
  signal?: AbortSignal,
): Promise<T> {
  const { signal: combined, cleanup } = mergeSignals(timeoutMs, signal);
  try {
    const response = await fetchImpl(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
      signal: combined,
    });

    if (!response.ok) {
      throw new RpcError(
        classifyHttp(response.status),
        `RPC HTTP ${response.status} from ${endpoint}`,
        endpoint,
      );
    }

    const payload = (await response.json()) as JsonRpcSuccess<T> | JsonRpcFailure;
    if ("error" in payload && payload.error) {
      const message = payload.error.message || "RPC error";
      const rateLimited = /rate|limit|too many/i.test(message) || payload.error.code === 429;
      throw new RpcError(rateLimited ? "rate_limited" : "rpc", message, endpoint);
    }
    return (payload as JsonRpcSuccess<T>).result;
  } catch (error) {
    if (error instanceof RpcError) throw error;
    if (signal?.aborted || (error instanceof DOMException && error.name === "AbortError")) {
      if (signal?.aborted) {
        throw new RpcError("aborted", "Request cancelled");
      }
      throw new RpcError("unavailable", `RPC timeout from ${endpoint}`, endpoint);
    }
    throw new RpcError(
      "unavailable",
      error instanceof Error ? error.message : "RPC unavailable",
      endpoint,
    );
  } finally {
    cleanup();
  }
}

export async function rpcCall<T>(
  method: string,
  params: unknown[],
  options?: {
    signal?: AbortSignal;
    timeoutMs?: number;
    fetchImpl?: FetchLike;
    endpoints?: readonly string[];
  },
): Promise<T> {
  const endpoints = options?.endpoints ?? RPC_ENDPOINTS;
  const fetchImpl = options?.fetchImpl ?? fetch;
  const timeoutMs = options?.timeoutMs ?? RPC_TIMEOUT_MS;
  let lastError: RpcError | null = null;

  for (const endpoint of endpoints) {
    try {
      return await postRpc<T>(
        endpoint,
        method,
        params,
        timeoutMs,
        fetchImpl,
        options?.signal,
      );
    } catch (error) {
      if (error instanceof RpcError && error.kind === "aborted") throw error;
      lastError =
        error instanceof RpcError
          ? error
          : new RpcError("unavailable", "RPC unavailable", endpoint);
    }
  }

  throw lastError ?? new RpcError("unavailable", "RPC unavailable");
}

export async function getSignaturesForAddress(
  address: string,
  options?: { limit?: number; signal?: AbortSignal; fetchImpl?: FetchLike },
): Promise<SignatureInfo[]> {
  return rpcCall<SignatureInfo[]>(
    "getSignaturesForAddress",
    [address, { limit: options?.limit ?? 50 }],
    { signal: options?.signal, fetchImpl: options?.fetchImpl },
  );
}

export type RpcTransactionResult = {
  slot: number;
  transactionIndex?: number;
  meta: RpcBlockTransaction["meta"];
  transaction: RpcBlockTransaction["transaction"] & { signatures: string[] };
};

export async function getTransaction(
  signature: string,
  options?: { signal?: AbortSignal; fetchImpl?: FetchLike },
): Promise<RpcTransactionResult | null> {
  const versions = [1, 0];
  let lastError: unknown;
  for (const version of versions) {
    try {
      return await rpcCall(
        "getTransaction",
        [
          signature,
          {
            encoding: "json",
            commitment: "confirmed",
            maxSupportedTransactionVersion: version,
          },
        ],
        { signal: options?.signal, fetchImpl: options?.fetchImpl },
      );
    } catch (error) {
      lastError = error;
      if (error instanceof RpcError && error.kind === "aborted") throw error;
      const message = error instanceof Error ? error.message : "";
      if (!/maxSupportedTransactionVersion|Transaction version/i.test(message)) {
        throw error;
      }
    }
  }
  throw lastError;
}

export async function getBlock(
  slot: number,
  options?: { signal?: AbortSignal; fetchImpl?: FetchLike },
): Promise<RpcBlock | null> {
  const versions = [1, 0];
  let lastError: unknown;
  for (const version of versions) {
    try {
      return await rpcCall<RpcBlock | null>(
        "getBlock",
        [
          slot,
          {
            encoding: "json",
            transactionDetails: "accounts",
            rewards: false,
            commitment: "confirmed",
            maxSupportedTransactionVersion: version,
          },
        ],
        {
          signal: options?.signal,
          fetchImpl: options?.fetchImpl,
          timeoutMs: BLOCK_TIMEOUT_MS,
        },
      );
    } catch (error) {
      lastError = error;
      if (error instanceof RpcError && error.kind === "aborted") throw error;
      const message = error instanceof Error ? error.message : "";
      if (!/maxSupportedTransactionVersion|Transaction version/i.test(message)) {
        throw error;
      }
    }
  }
  throw lastError;
}

export async function mapPool<T, R>(
  items: T[],
  worker: (item: T, index: number) => Promise<R>,
  options?: { concurrency?: number; signal?: AbortSignal },
): Promise<R[]> {
  const concurrency = Math.max(1, options?.concurrency ?? MAX_CONCURRENCY);
  const results: R[] = new Array(items.length);
  let next = 0;

  async function run(): Promise<void> {
    while (next < items.length) {
      if (options?.signal?.aborted) {
        throw new RpcError("aborted", "Request cancelled");
      }
      const index = next;
      next += 1;
      results[index] = await worker(items[index]!, index);
    }
  }

  const runners = Array.from({ length: Math.min(concurrency, items.length) }, () => run());
  await Promise.all(runners);
  return results;
}

