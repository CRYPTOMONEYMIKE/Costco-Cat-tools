import { parseTransactionTransfers, type JsonParsedTx } from "./parseTx";
import { analyzeTransfers } from "./poison";
import { inspectSecretInput } from "./secretGuard";
import { isSolanaAddress, normalizeAddressInput } from "./addresses";
import type { ScanReport, WalletTransfer } from "./types";

export const PUBLIC_RPC_URL = "https://solana-rpc.publicnode.com";
export const FALLBACK_RPC_PATH = "/api/rpc";
export const SCAN_SIGNATURE_LIMIT = 40;

export class RpcError extends Error {
  constructor(
    message: string,
    readonly code: "aborted" | "timeout" | "network" | "rpc" | "invalid" = "rpc",
  ) {
    super(message);
    this.name = "RpcError";
  }
}

interface RpcClientOptions {
  fetchImpl?: typeof fetch;
  timeoutMs?: number;
  retries?: number;
  signal?: AbortSignal;
  preferFallback?: boolean;
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new RpcError("Scan cancelled", "aborted"));
      return;
    }
    const timer = setTimeout(resolve, ms);
    const onAbort = () => {
      clearTimeout(timer);
      reject(new RpcError("Scan cancelled", "aborted"));
    };
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

export function combineSignals(signals: AbortSignal[]): AbortSignal {
  const controller = new AbortController();
  for (const signal of signals) {
    if (signal.aborted) {
      controller.abort(signal.reason);
      return controller.signal;
    }
    signal.addEventListener(
      "abort",
      () => controller.abort(signal.reason),
      { once: true },
    );
  }
  return controller.signal;
}

function isAbortError(error: unknown): boolean {
  return (
    (error instanceof DOMException && error.name === "AbortError") ||
    (error instanceof Error && error.name === "AbortError") ||
    (error instanceof RpcError && (error.code === "aborted" || error.code === "timeout"))
  );
}

async function postJson(
  url: string,
  body: unknown,
  timeoutMs: number,
  signal: AbortSignal | undefined,
  fetchImpl: typeof fetch,
): Promise<unknown> {
  const timeout = AbortSignal.timeout(timeoutMs);
  const combined = signal ? combineSignals([signal, timeout]) : timeout;

  try {
    const response = await fetchImpl(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: combined,
    });
    if (!response.ok) {
      throw new RpcError(`RPC HTTP ${response.status}`, "network");
    }
    return await response.json();
  } catch (error) {
    if (signal?.aborted) throw new RpcError("Scan cancelled", "aborted");
    if (timeout.aborted) throw new RpcError("RPC request timed out", "timeout");
    if (isAbortError(error)) throw new RpcError("RPC request timed out", "timeout");
    if (error instanceof RpcError) throw error;
    throw new RpcError(
      error instanceof Error ? error.message : "RPC network error",
      "network",
    );
  }
}

async function rpcRequest(
  payload: unknown,
  options: RpcClientOptions,
): Promise<unknown> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const timeoutMs = options.timeoutMs ?? 12_000;
  const retries = options.retries ?? 3;
  const endpoints = options.preferFallback
    ? [FALLBACK_RPC_PATH, PUBLIC_RPC_URL]
    : [PUBLIC_RPC_URL, FALLBACK_RPC_PATH];

  let lastError: unknown;
  for (const endpoint of endpoints) {
    for (let attempt = 0; attempt < retries; attempt += 1) {
      try {
        const json = await postJson(
          endpoint,
          payload,
          timeoutMs,
          options.signal,
          fetchImpl,
        );
        return json;
      } catch (error) {
        lastError = error;
        if (error instanceof RpcError && error.code === "aborted") throw error;
        if (options.signal?.aborted) throw new RpcError("Scan cancelled", "aborted");
        if (attempt < retries - 1) {
          await sleep(300 * 2 ** attempt, options.signal);
        }
      }
    }
  }

  if (lastError instanceof RpcError) throw lastError;
  throw new RpcError("All RPC endpoints failed", "network");
}

function unwrapResult(json: unknown): unknown {
  if (!json || typeof json !== "object") {
    throw new RpcError("Malformed RPC response", "rpc");
  }
  const record = json as { error?: { message?: string }; result?: unknown };
  if (record.error) {
    throw new RpcError(record.error.message || "RPC error", "rpc");
  }
  return record.result;
}

export async function fetchRecentTransfers(
  wallet: string,
  options: RpcClientOptions = {},
): Promise<WalletTransfer[]> {
  const address = normalizeAddressInput(wallet);
  const secret = inspectSecretInput(address);
  if (secret.blocked) {
    throw new RpcError(secret.message, "invalid");
  }
  if (!isSolanaAddress(address)) {
    throw new RpcError("Enter a valid public Solana wallet address.", "invalid");
  }

  const signaturesJson = await rpcRequest(
    {
      jsonrpc: "2.0",
      id: 1,
      method: "getSignaturesForAddress",
      params: [address, { limit: SCAN_SIGNATURE_LIMIT }],
    },
    options,
  );
  const signatures = unwrapResult(signaturesJson);
  if (!Array.isArray(signatures)) {
    throw new RpcError("Unexpected signatures response", "rpc");
  }

  const sigs = signatures
    .map((item) =>
      item && typeof item === "object" && "signature" in item
        ? String((item as { signature: string }).signature)
        : "",
    )
    .filter(Boolean)
    .slice(0, SCAN_SIGNATURE_LIMIT);

  const transfers: WalletTransfer[] = [];
  for (let i = 0; i < sigs.length; i += 10) {
    const chunk = sigs.slice(i, i + 10);
    const batch = chunk.map((signature, index) => ({
      jsonrpc: "2.0",
      id: i + index + 1,
      method: "getTransaction",
      params: [
        signature,
        { encoding: "jsonParsed", maxSupportedTransactionVersion: 1 },
      ],
    }));

    const batchJson = await rpcRequest(batch, options);
    const rows = Array.isArray(batchJson) ? batchJson : [batchJson];
    for (let j = 0; j < chunk.length; j += 1) {
      const row = rows[j] as { result?: JsonParsedTx | null; error?: { message?: string } };
      if (!row || row.error) continue;
      transfers.push(
        ...parseTransactionTransfers(address, chunk[j], row.result ?? null),
      );
    }
  }

  return transfers;
}

export async function scanWalletLive(
  wallet: string,
  options: RpcClientOptions = {},
): Promise<ScanReport> {
  const transfers = await fetchRecentTransfers(wallet, options);
  return analyzeTransfers(normalizeAddressInput(wallet), transfers, {
    source: "live",
  });
}
