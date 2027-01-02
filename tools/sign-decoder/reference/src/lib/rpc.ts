import type { RpcTransactionResult } from "./analyze";
import type { SimulationResult } from "./types";

export const SOLANA_RPC_URL = "https://solana-rpc.publicnode.com";

interface RpcResponse<T> {
  result?: T;
  error?: { code: number; message: string };
}

async function rpcCall<T>(method: string, params: unknown[]): Promise<T> {
  const response = await fetch(SOLANA_RPC_URL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
  });
  if (!response.ok) {
    throw new Error(`RPC HTTP ${response.status}`);
  }
  const payload = (await response.json()) as RpcResponse<T>;
  if (payload.error) {
    throw new Error(payload.error.message || `RPC error ${payload.error.code}`);
  }
  return payload.result as T;
}

export async function fetchTransaction(signature: string): Promise<RpcTransactionResult | null> {
  return rpcCall<RpcTransactionResult | null>("getTransaction", [
    signature,
    {
      encoding: "jsonParsed",
      commitment: "confirmed",
      maxSupportedTransactionVersion: 1,
    },
  ]);
}

export async function simulateRawTransaction(base64Tx: string): Promise<SimulationResult> {
  const result = await rpcCall<{
    value: {
      err: unknown;
      logs: string[] | null;
      unitsConsumed?: number;
      replacementBlockhash?: { blockhash: string };
    };
  }>("simulateTransaction", [
    base64Tx,
    {
      encoding: "base64",
      sigVerify: false,
      replaceRecentBlockhash: true,
      commitment: "confirmed",
      innerInstructions: true,
    },
  ]);

  return {
    ok: result.value.err == null,
    err: result.value.err,
    logs: result.value.logs ?? [],
    unitsConsumed: result.value.unitsConsumed ?? null,
    replacementBlockhash: result.value.replacementBlockhash?.blockhash,
  };
}
