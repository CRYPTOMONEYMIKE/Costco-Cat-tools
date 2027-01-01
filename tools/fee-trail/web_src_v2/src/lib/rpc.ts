import { decodeBase64 } from "./bytes";
import {
  RPC_FALLBACK,
  RPC_PRIMARY,
  RPC_TIMEOUT_MS,
} from "./constants";

export type AccountInfo = {
  lamports: number;
  owner: string;
  data: Uint8Array;
  executable: boolean;
  space: number;
};

export class RpcReadError extends Error {
  constructor(message = "RPC read failed") {
    super(message);
    this.name = "RpcReadError";
  }
}

type JsonRpcSuccess<T> = { result: T };
type JsonRpcFailure = { error: { message?: string } };

function isAbortError(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && error.name === "AbortError")
  );
}

async function postJson(
  url: string,
  body: unknown,
  timeoutMs: number,
  parentSignal?: AbortSignal,
): Promise<unknown> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const onParentAbort = () => controller.abort();
  parentSignal?.addEventListener("abort", onParentAbort);

  try {
    if (parentSignal?.aborted) {
      throw new DOMException("Aborted", "AbortError");
    }
    const response = await fetch(url, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body),
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new RpcReadError(`RPC HTTP ${response.status}`);
    }
    return await response.json();
  } finally {
    clearTimeout(timer);
    parentSignal?.removeEventListener("abort", onParentAbort);
  }
}

async function rpcRequest<T>(
  method: string,
  params: unknown[],
  signal?: AbortSignal,
): Promise<T> {
  const endpoints = [RPC_PRIMARY, RPC_FALLBACK, RPC_PRIMARY, RPC_FALLBACK];
  let lastError: unknown;

  for (const endpoint of endpoints) {
    if (signal?.aborted) {
      throw new DOMException("Aborted", "AbortError");
    }
    try {
      const payload = (await postJson(
        endpoint,
        { jsonrpc: "2.0", id: 1, method, params },
        RPC_TIMEOUT_MS,
        signal,
      )) as JsonRpcSuccess<T> | JsonRpcFailure;
      if ("error" in payload && payload.error) {
        throw new RpcReadError(payload.error.message ?? "RPC error");
      }
      if (!("result" in payload)) {
        throw new RpcReadError("RPC response missing result");
      }
      return payload.result;
    } catch (error) {
      if (signal?.aborted || isAbortError(error)) {
        if (signal?.aborted) {
          throw new DOMException("Aborted", "AbortError");
        }
      }
      lastError = error;
    }
  }

  throw lastError instanceof Error ? lastError : new RpcReadError();
}

type RawAccountInfo = {
  lamports: number;
  owner: string;
  data: [string, string] | string;
  executable: boolean;
  space?: number;
};

export async function getMinimumBalanceForRentExemption(
  dataLength: number,
  signal?: AbortSignal,
): Promise<number> {
  const result = await rpcRequest<number>(
    "getMinimumBalanceForRentExemption",
    [dataLength],
    signal,
  );
  if (typeof result !== "number" || !Number.isFinite(result) || result < 0) {
    throw new RpcReadError("Rent exemption lookup failed");
  }
  return result;
}

export async function getAccountInfo(
  address: string,
  signal?: AbortSignal,
): Promise<AccountInfo | null> {
  const result = await rpcRequest<{ value: RawAccountInfo | null }>(
    "getAccountInfo",
    [address, { encoding: "base64", commitment: "confirmed" }],
    signal,
  );

  if (!result || result.value === null) return null;
  const value = result.value;
  const encoded = Array.isArray(value.data) ? value.data[0] : value.data;
  if (typeof encoded !== "string") {
    throw new RpcReadError("Account data was not base64");
  }
  const data = decodeBase64(encoded);
  return {
    lamports: value.lamports,
    owner: value.owner,
    data,
    executable: value.executable,
    space: typeof value.space === "number" ? value.space : data.length,
  };
}
