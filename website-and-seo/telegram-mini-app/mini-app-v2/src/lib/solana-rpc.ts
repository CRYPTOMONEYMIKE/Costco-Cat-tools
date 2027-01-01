import { fetchAllowed, SourceError } from "./http";

type RpcResponse = {
  result?: unknown;
  error?: unknown;
};

export async function solanaRpc(method: string, params: unknown[]): Promise<RpcResponse> {
  const endpoints = ["https://api.mainnet-beta.solana.com", "https://solana-rpc.publicnode.com"];
  let lastError: unknown;
  for (const url of endpoints) {
    try {
      const response = await fetchAllowed(url, {
        method: "POST",
        timeoutMs: 10000,
        headers: { "content-type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
      });
      if (!response.ok) continue;
      const parsed = (await response.json()) as RpcResponse;
      if (parsed.error) {
        lastError = new SourceError();
        continue;
      }
      return parsed;
    } catch (error) {
      lastError = error;
    }
  }
  throw lastError instanceof Error ? lastError : new SourceError();
}
