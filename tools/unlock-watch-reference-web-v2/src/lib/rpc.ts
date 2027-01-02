import { chunkAccounts } from "./chunk";
import {
  FALLBACK_RPC_URL,
  GET_MULTIPLE_ACCOUNTS_LIMIT,
  PRIMARY_RPC_URL,
} from "./constants";
import { decodeBase64 } from "./bytes";

export type FetchLike = typeof fetch;

export interface RpcAccount {
  owner: string;
  data: Uint8Array<ArrayBuffer>;
  lamports: number;
  executable: boolean;
}

export class RpcUnavailableError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "RpcUnavailableError";
  }
}

interface JsonRpcSuccess<T> {
  result: T;
}

function isAbort(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && error.name === "AbortError")
  );
}

async function postRpc<T>(
  url: string,
  method: string,
  params: unknown[],
  signal: AbortSignal,
  fetchImpl: FetchLike,
): Promise<T> {
  const response = await fetchImpl(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
    signal,
  });
  if (!response.ok) {
    throw new RpcUnavailableError(`RPC HTTP ${response.status}`);
  }
  const body: unknown = await response.json();
  if (!body || typeof body !== "object") {
    throw new RpcUnavailableError("RPC returned an unreadable response.");
  }
  if ("error" in body && body.error) {
    const message =
      typeof body.error === "object" &&
      body.error !== null &&
      "message" in body.error &&
      typeof body.error.message === "string"
        ? body.error.message
        : "RPC error";
    throw new RpcUnavailableError(message);
  }
  if (!("result" in body)) {
    throw new RpcUnavailableError("RPC response had no result.");
  }
  return (body as JsonRpcSuccess<T>).result;
}

export async function rpcCall<T>(
  method: string,
  params: unknown[],
  signal: AbortSignal,
  fetchImpl: FetchLike = fetch,
): Promise<{ result: T; source: string }> {
  const endpoints = [PRIMARY_RPC_URL, FALLBACK_RPC_URL];
  let lastError: unknown = null;

  for (const url of endpoints) {
    try {
      const result = await postRpc<T>(url, method, params, signal, fetchImpl);
      return { result, source: url };
    } catch (error) {
      if (isAbort(error) || signal.aborted) throw error;
      lastError = error;
    }
  }

  const detail =
    lastError instanceof Error ? lastError.message : "both public RPCs failed";
  throw new RpcUnavailableError(detail);
}

function parseAccount(value: unknown): RpcAccount | null {
  if (value === null) return null;
  if (!value || typeof value !== "object") {
    throw new RpcUnavailableError("RPC account entry was unreadable.");
  }
  const record = value as {
    owner?: unknown;
    data?: unknown;
    lamports?: unknown;
    executable?: unknown;
  };
  if (typeof record.owner !== "string") {
    throw new RpcUnavailableError("RPC account was missing an owner.");
  }
  let data = new Uint8Array();
  if (Array.isArray(record.data) && typeof record.data[0] === "string") {
    data = decodeBase64(record.data[0]);
  }
  return {
    owner: record.owner,
    data,
    lamports: typeof record.lamports === "number" ? record.lamports : 0,
    executable: record.executable === true,
  };
}

export interface AccountBatchProgress {
  checked: number;
  total: number;
}

/**
 * Fetches accounts in chunks of 10. A new chunk is not started after abort.
 */
export async function getMultipleAccountsChunked(
  addresses: readonly string[],
  signal: AbortSignal,
  onProgress?: (progress: AccountBatchProgress) => void,
  fetchImpl: FetchLike = fetch,
): Promise<Array<RpcAccount | null>> {
  const chunks = chunkAccounts(addresses, GET_MULTIPLE_ACCOUNTS_LIMIT);
  const accounts: Array<RpcAccount | null> = [];
  let checked = 0;

  for (const chunk of chunks) {
    if (signal.aborted) {
      throw new DOMException("The check was cancelled.", "AbortError");
    }
    if (chunk.length > GET_MULTIPLE_ACCOUNTS_LIMIT) {
      throw new Error("Refusing to request more than 10 accounts at once.");
    }

    const { result } = await rpcCall<{ value: unknown[] }>(
      "getMultipleAccounts",
      [chunk, { encoding: "base64", commitment: "confirmed" }],
      signal,
      fetchImpl,
    );

    if (!result || !Array.isArray(result.value) || result.value.length !== chunk.length) {
      throw new RpcUnavailableError(
        "RPC returned the wrong number of accounts.",
      );
    }

    for (const entry of result.value) {
      accounts.push(parseAccount(entry));
    }
    checked += chunk.length;
    onProgress?.({ checked, total: addresses.length });
  }

  return accounts;
}

export interface TokenSupply {
  amountRaw: bigint;
  decimals: number;
  uiAmount: number;
  source: string;
}

function parseMintAccount(data: Uint8Array): { amountRaw: bigint; decimals: number } | null {
  // SPL Mint: supply is a u64 at offset 36, decimals is a u8 at offset 44.
  if (data.length < 45) return null;
  let amount = 0n;
  for (let i = 7; i >= 0; i -= 1) {
    amount = (amount << 8n) | BigInt(data[36 + i] ?? 0);
  }
  const decimals = data[44] ?? 0;
  return { amountRaw: amount, decimals };
}

function uiFromRaw(amountRaw: bigint, decimals: number): number {
  return Number(amountRaw) / 10 ** decimals;
}

/**
 * Publicnode rejects getTokenSupply as an indexed method, so supply is read
 * from the mint account first. getTokenSupply is the fallback on each RPC.
 */
export async function fetchTokenSupply(
  mint: string,
  signal: AbortSignal,
  fetchImpl: FetchLike = fetch,
): Promise<TokenSupply> {
  const endpoints = [PRIMARY_RPC_URL, FALLBACK_RPC_URL];
  let lastError: unknown = null;

  for (const url of endpoints) {
    try {
      const result = await postRpc<{
        value: { data: [string, string]; owner: string } | null;
      }>(
        url,
        "getAccountInfo",
        [mint, { encoding: "base64", commitment: "confirmed" }],
        signal,
        fetchImpl,
      );
      if (!result.value) {
        throw new RpcUnavailableError("Mint account was not found.");
      }
      const parsed = parseMintAccount(decodeBase64(result.value.data[0]));
      if (!parsed) {
        throw new RpcUnavailableError("Mint account data was too short.");
      }
      return {
        amountRaw: parsed.amountRaw,
        decimals: parsed.decimals,
        uiAmount: uiFromRaw(parsed.amountRaw, parsed.decimals),
        source: `${url} mint account`,
      };
    } catch (error) {
      if (isAbort(error) || signal.aborted) throw error;
      lastError = error;
    }

    try {
      const result = await postRpc<{
        value: { amount: string; decimals: number; uiAmount: number | null };
      }>(url, "getTokenSupply", [mint], signal, fetchImpl);
      const amountRaw = BigInt(result.value.amount);
      const decimals = result.value.decimals;
      const uiAmount =
        typeof result.value.uiAmount === "number"
          ? result.value.uiAmount
          : uiFromRaw(amountRaw, decimals);
      return { amountRaw, decimals, uiAmount, source: `${url} getTokenSupply` };
    } catch (error) {
      if (isAbort(error) || signal.aborted) throw error;
      lastError = error;
    }
  }

  const detail =
    lastError instanceof Error ? lastError.message : "supply lookup failed";
  throw new RpcUnavailableError(detail);
}

