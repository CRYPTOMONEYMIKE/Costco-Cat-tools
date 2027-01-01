import { decodeBase64 } from "./bytes";
import { JUPITER_PRICE_URL, SOLANA_RPC_URL } from "./catalog";

export type RpcAccount = {
  owner: string;
  lamports: number;
  executable: boolean;
  data: Uint8Array;
};

type JsonRpcResponse<T> = {
  result?: T;
  error?: { message?: string };
};

async function rpcCall<T>(method: string, params: unknown[]): Promise<T> {
  const response = await fetch(SOLANA_RPC_URL, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
  });
  if (!response.ok) {
    throw new Error(`Solana RPC returned HTTP ${response.status}.`);
  }
  const json = (await response.json()) as JsonRpcResponse<T>;
  if (json.error) {
    throw new Error(json.error.message || "Solana RPC request failed.");
  }
  if (json.result === undefined) {
    throw new Error("Solana RPC returned an empty result.");
  }
  return json.result;
}

export async function getAccount(address: string): Promise<RpcAccount | null> {
  const result = await rpcCall<{
    value: null | {
      owner: string;
      lamports: number;
      executable: boolean;
      data: [string, string];
    };
  }>("getAccountInfo", [address, { encoding: "base64" }]);
  if (!result.value) return null;
  return {
    owner: result.value.owner,
    lamports: result.value.lamports,
    executable: result.value.executable,
    data: decodeBase64(result.value.data[0]),
  };
}

export async function getMultipleAccounts(addresses: string[]): Promise<Array<RpcAccount | null>> {
  const result = await rpcCall<{
    value: Array<null | {
      owner: string;
      lamports: number;
      executable: boolean;
      data: [string, string];
    }>;
  }>("getMultipleAccounts", [addresses, { encoding: "base64" }]);
  return result.value.map((account) => {
    if (!account) return null;
    return {
      owner: account.owner,
      lamports: account.lamports,
      executable: account.executable,
      data: decodeBase64(account.data[0]),
    };
  });
}

export async function getEpoch(): Promise<number> {
  const result = await rpcCall<{ epoch: number }>("getEpochInfo", []);
  return result.epoch;
}

export type JupiterPrice = {
  usdPrice: number;
  decimals?: number;
};

export async function getJupiterPrices(mints: string[]): Promise<Record<string, JupiterPrice>> {
  const url = `${JUPITER_PRICE_URL}?ids=${mints.join(",")}`;
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`Jupiter price API returned HTTP ${response.status}.`);
  }
  const json = (await response.json()) as Record<string, { usdPrice?: number; decimals?: number }>;
  const out: Record<string, JupiterPrice> = {};
  for (const mint of mints) {
    const row = json[mint];
    if (row && typeof row.usdPrice === "number") {
      out[mint] = { usdPrice: row.usdPrice, decimals: row.decimals };
    }
  }
  return out;
}


