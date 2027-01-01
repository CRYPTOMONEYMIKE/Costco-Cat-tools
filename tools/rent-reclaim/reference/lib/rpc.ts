import { isSolanaPubkey } from "./base58";
import {
  MAINNET_RPC,
  POCKET_RPC,
  SPL_TOKEN_PROGRAM,
  TOKEN_2022_PROGRAM,
  type AllowedRpcMethod,
} from "./constants";

export interface RpcCallOptions {
  fetchImpl?: typeof fetch;
  signal?: AbortSignal;
  timeoutMs?: number;
  retries?: number;
  sleep?: (ms: number, signal?: AbortSignal) => Promise<void>;
}

export class RpcError extends Error {
  status?: number;
  retryable: boolean;
  constructor(message: string, retryable = false, status?: number) {
    super(message);
    this.name = "RpcError";
    this.retryable = retryable;
    this.status = status;
  }
}

export function defaultSleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(signal.reason ?? new DOMException("Aborted", "AbortError"));
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(timer);
      reject(signal?.reason ?? new DOMException("Aborted", "AbortError"));
    };
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

function combineSignals(signals: AbortSignal[]): AbortSignal {
  const controller = new AbortController();
  const onAbort = (signal: AbortSignal) => {
    if (!controller.signal.aborted) controller.abort(signal.reason);
  };
  for (const signal of signals) {
    if (signal.aborted) {
      onAbort(signal);
      break;
    }
    signal.addEventListener("abort", () => onAbort(signal), { once: true });
  }
  return controller.signal;
}

export function backoffMs(attempt: number): number {
  return Math.min(2000, 250 * 2 ** attempt);
}

async function postJson(
  url: string,
  body: unknown,
  options: RpcCallOptions,
): Promise<unknown> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const timeoutMs = options.timeoutMs ?? 12_000;
  const timeout = AbortSignal.timeout(timeoutMs);
  const signals = options.signal ? [options.signal, timeout] : [timeout];
  const signal = combineSignals(signals);
  const response = await fetchImpl(url, {
    method: "POST",
    headers: { "content-type": "application/json", accept: "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok) {
    const retryable = response.status === 429 || response.status >= 500;
    throw new RpcError(`RPC HTTP ${response.status}`, retryable, response.status);
  }
  const json = (await response.json()) as { error?: { message?: string; code?: number }; result?: unknown };
  if (json.error) {
    const message = json.error.message ?? "RPC error";
    const retryable = /rate|timeout|temporar|unavailable|try again/i.test(message);
    throw new RpcError(message, retryable);
  }
  return json.result;
}

export async function rpcRequest(
  url: string,
  method: AllowedRpcMethod,
  params: unknown[],
  options: RpcCallOptions = {},
): Promise<unknown> {
  const retries = options.retries ?? 3;
  const sleep = options.sleep ?? defaultSleep;
  let lastError: unknown;
  for (let attempt = 0; attempt <= retries; attempt++) {
    if (options.signal?.aborted) {
      throw options.signal.reason ?? new DOMException("Aborted", "AbortError");
    }
    try {
      return await postJson(url, { jsonrpc: "2.0", id: 1, method, params }, options);
    } catch (error) {
      lastError = error;
      const aborted =
        (error instanceof DOMException && error.name === "AbortError") ||
        (options.signal?.aborted ?? false);
      if (aborted && options.signal?.aborted) throw error;
      const timedOut =
        error instanceof DOMException && (error.name === "TimeoutError" || error.name === "AbortError");
      const retryable =
        error instanceof RpcError
          ? error.retryable
          : error instanceof TypeError || timedOut;
      if (attempt === retries || !retryable) {
        throw error;
      }
      await sleep(backoffMs(attempt), options.signal);
    }
  }
  throw lastError instanceof Error ? lastError : new RpcError("RPC failed");
}

export function tokenAccountParams(owner: string, programId: string): unknown[] {
  return [owner, { programId }, { encoding: "jsonParsed" }];
}

function proxyBody(method: AllowedRpcMethod, params: unknown[]): Record<string, string> {
  if (method === "getTokenAccountsByOwner") {
    const owner = String(params[0] ?? "");
    const filter = params[1] as { programId?: string } | undefined;
    return { method, owner, programId: String(filter?.programId ?? "") };
  }
  return { method, pubkey: String(params[0] ?? "") };
}

async function proxyRequest(
  method: AllowedRpcMethod,
  params: unknown[],
  options: RpcCallOptions,
): Promise<unknown> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const timeout = AbortSignal.timeout(options.timeoutMs ?? 12_000);
  const signal = options.signal ? combineSignals([options.signal, timeout]) : timeout;
  const response = await fetchImpl("/api/rpc", {
    method: "POST",
    headers: { "content-type": "application/json", accept: "application/json" },
    body: JSON.stringify(proxyBody(method, params)),
    signal,
  });
  if (!response.ok) {
    throw new RpcError(`Proxy HTTP ${response.status}`, response.status === 429 || response.status >= 500, response.status);
  }
  const json = (await response.json()) as { error?: string; result?: unknown };
  if (json.error) throw new RpcError(json.error, false);
  return json.result;
}

async function tryEndpoints(
  method: AllowedRpcMethod,
  params: unknown[],
  options: RpcCallOptions,
): Promise<unknown> {
  const endpoints = [POCKET_RPC, "/api/rpc", MAINNET_RPC];
  let lastError: unknown;
  for (const endpoint of endpoints) {
    try {
      if (endpoint === "/api/rpc") {
        return await proxyRequest(method, params, options);
      }
      return await rpcRequest(endpoint, method, params, options);
    } catch (error) {
      lastError = error;
      if (options.signal?.aborted) throw error;
    }
  }
  throw lastError instanceof Error ? lastError : new RpcError("All RPC endpoints failed");
}

export async function scanWalletAccounts(
  owner: string,
  options: RpcCallOptions = {},
): Promise<{
  balanceLamports: number;
  spl: unknown;
  token2022: unknown;
  token2022Error: string | null;
}> {
  if (!isSolanaPubkey(owner)) {
    throw new RpcError("Enter a public Solana wallet address.");
  }
  const balanceResult = (await tryEndpoints("getBalance", [owner], options)) as {
    value?: number;
  };
  const spl = await tryEndpoints(
    "getTokenAccountsByOwner",
    tokenAccountParams(owner, SPL_TOKEN_PROGRAM),
    options,
  );
  let token2022: unknown = { value: [] };
  let token2022Error: string | null = null;
  try {
    token2022 = await tryEndpoints(
      "getTokenAccountsByOwner",
      tokenAccountParams(owner, TOKEN_2022_PROGRAM),
      options,
    );
  } catch (error) {
    token2022Error = error instanceof Error ? error.message : "Token-2022 scan failed";
  }
  return {
    balanceLamports: balanceResult?.value ?? 0,
    spl,
    token2022,
    token2022Error,
  };
}
