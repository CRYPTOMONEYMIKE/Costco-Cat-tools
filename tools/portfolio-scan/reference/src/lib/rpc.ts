import { FETCH_TIMEOUT_MS, TOKEN_2022_PROGRAM_ID, TOKEN_PROGRAM_ID, WRAPPED_SOL_MINT } from "./constants";
import { isSolanaPublicKey } from "./base58";
import type { TokenHoldingInput } from "./types";

export class ScanHttpError extends Error {
  status: number;
  rateLimited: boolean;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
    this.rateLimited = status === 429;
  }
}

interface RpcResponse<T> {
  result?: T;
  error?: { code?: number; message?: string };
}

const PUBLIC_RPCS = ["https://solana-rpc.publicnode.com", "https://api.mainnet-beta.solana.com"];

export function tokenAmountToUi(tokenAmount: {
  amount?: string;
  decimals?: number;
  uiAmount?: number | null;
  uiAmountString?: string;
} | null | undefined): number {
  if (!tokenAmount) return 0;
  if (typeof tokenAmount.uiAmountString === "string" && tokenAmount.uiAmountString.trim()) {
    const parsed = Number(tokenAmount.uiAmountString);
    if (Number.isFinite(parsed)) return parsed;
  }
  if (typeof tokenAmount.amount === "string" && tokenAmount.amount.trim()) {
    const raw = Number(tokenAmount.amount);
    const decimals = tokenAmount.decimals ?? 0;
    if (Number.isFinite(raw) && Number.isFinite(decimals)) {
      return raw / 10 ** decimals;
    }
  }
  return 0;
}

function withTimeout(signal: AbortSignal, ms = FETCH_TIMEOUT_MS): AbortSignal {
  return AbortSignal.any([signal, AbortSignal.timeout(ms)]);
}

async function postJson<T>(url: string, body: unknown, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json", accept: "application/json" },
    body: JSON.stringify(body),
    signal: withTimeout(signal),
  });
  if (response.status === 429) {
    throw new ScanHttpError("Solana RPC rate limit reached. Wait a moment and scan again.", 429);
  }
  if (!response.ok) {
    throw new ScanHttpError(`RPC request failed (${response.status}).`, response.status);
  }
  return (await response.json()) as T;
}

export async function solanaRpc<T>(
  method: string,
  params: unknown[],
  signal: AbortSignal,
): Promise<T> {
  const payload = { jsonrpc: "2.0", id: 1, method, params };
  let lastError: unknown = null;

  try {
    const json = await postJson<RpcResponse<T>>("/api/solana-rpc", payload, signal);
    if (json.error) {
      const message = json.error.message ?? "RPC error";
      const rateLimited = /rate|limit|too many/i.test(message) || json.error.code === 429;
      throw new ScanHttpError(
        rateLimited ? "Solana RPC rate limit reached. Wait a moment and scan again." : message,
        rateLimited ? 429 : 502,
      );
    }
    if (json.result === undefined) {
      throw new ScanHttpError("RPC returned an empty result.", 502);
    }
    return json.result;
  } catch (error) {
    if (signal.aborted) throw error;
    lastError = error;
    const proxyMissing = error instanceof ScanHttpError && (error.status === 404 || error.status === 405);
    if (!proxyMissing && !(error instanceof TypeError)) {
      // Proxy answered; do not leak the wallet to third-party RPCs.
      throw error instanceof Error ? error : new ScanHttpError("Solana RPC proxy failed.", 502);
    }
  }

  for (const endpoint of PUBLIC_RPCS) {
    try {
      const json = await postJson<RpcResponse<T>>(endpoint, payload, signal);
      if (json.error) {
        const message = json.error.message ?? "RPC error";
        const rateLimited = /rate|limit|too many/i.test(message) || json.error.code === 429;
        throw new ScanHttpError(
          rateLimited ? "Solana RPC rate limit reached. Wait a moment and scan again." : message,
          rateLimited ? 429 : 502,
        );
      }
      if (json.result === undefined) {
        throw new ScanHttpError("RPC returned an empty result.", 502);
      }
      return json.result;
    } catch (error) {
      if (signal.aborted) throw error;
      lastError = error;
    }
  }

  if (lastError instanceof Error) throw lastError;
  throw new ScanHttpError("Could not reach a Solana RPC endpoint.", 503);
}

interface ParsedTokenAccount {
  account?: {
    data?: {
      parsed?: {
        info?: {
          mint?: string;
          tokenAmount?: {
            amount?: string;
            decimals?: number;
            uiAmount?: number | null;
            uiAmountString?: string;
          };
        };
      };
    };
    owner?: string;
  };
}

function mapAccounts(value: ParsedTokenAccount[] | undefined, program: "spl" | "token2022"): TokenHoldingInput[] {
  const out: TokenHoldingInput[] = [];
  for (const row of value ?? []) {
    const info = row.account?.data?.parsed?.info;
    const mint = info?.mint;
    if (!mint) continue;
    out.push({
      mint,
      symbol: mint.slice(0, 4),
      name: mint,
      amount: tokenAmountToUi(info?.tokenAmount),
      decimals: info?.tokenAmount?.decimals ?? 0,
      program,
    });
  }
  return out;
}

export async function fetchWalletHoldings(wallet: string, signal: AbortSignal): Promise<TokenHoldingInput[]> {
  if (!isSolanaPublicKey(wallet)) {
    throw new Error("Enter a valid public Solana wallet address.");
  }

  const [lamports, spl, token2022] = await Promise.all([
    solanaRpc<{ value: number }>("getBalance", [wallet], signal),
    solanaRpc<{ value: ParsedTokenAccount[] }>(
      "getTokenAccountsByOwner",
      [wallet, { programId: TOKEN_PROGRAM_ID }, { encoding: "jsonParsed" }],
      signal,
    ),
    solanaRpc<{ value: ParsedTokenAccount[] }>(
      "getTokenAccountsByOwner",
      [wallet, { programId: TOKEN_2022_PROGRAM_ID }, { encoding: "jsonParsed" }],
      signal,
    ),
  ]);

  const holdings: TokenHoldingInput[] = [];
  const solAmount = (lamports.value ?? 0) / 1e9;
  if (solAmount > 0) {
    holdings.push({
      mint: WRAPPED_SOL_MINT,
      symbol: "SOL",
      name: "Solana",
      amount: solAmount,
      decimals: 9,
      program: "native",
    });
  }

  const merged = new Map<string, TokenHoldingInput>();
  for (const row of [...mapAccounts(spl.value, "spl"), ...mapAccounts(token2022.value, "token2022")]) {
    const prev = merged.get(row.mint);
    if (prev) prev.amount += row.amount;
    else merged.set(row.mint, { ...row });
  }
  holdings.push(...merged.values());
  return holdings;
}

export async function fetchJson<T>(urls: string[], signal: AbortSignal): Promise<T> {
  let lastError: unknown = null;
  const proxy = urls.find((url) => url.startsWith("/api/"));
  const fallbacks = urls.filter((url) => !url.startsWith("/api/"));

  if (proxy) {
    try {
      const response = await fetch(proxy, {
        signal: withTimeout(signal),
        headers: { accept: "application/json" },
      });
      if (response.status === 404 || response.status === 405) {
        lastError = new ScanHttpError("Local proxy unavailable.", response.status);
      } else if (response.status === 429) {
        throw new ScanHttpError("A public API rate limit was reached. Wait a moment and try again.", 429);
      } else if (!response.ok) {
        throw new ScanHttpError(`Request failed (${response.status}).`, response.status);
      } else {
        return (await response.json()) as T;
      }
    } catch (error) {
      if (signal.aborted) throw error;
      lastError = error;
      const proxyMissing =
        error instanceof ScanHttpError && (error.status === 404 || error.status === 405);
      if (!proxyMissing && !(error instanceof TypeError)) {
        throw error instanceof Error ? error : new Error("Proxy request failed.");
      }
    }
  }

  for (const url of fallbacks) {
    try {
      const response = await fetch(url, {
        signal: withTimeout(signal),
        headers: { accept: "application/json" },
      });
      if (response.status === 429) {
        throw new ScanHttpError("A public API rate limit was reached. Wait a moment and try again.", 429);
      }
      if (!response.ok) {
        throw new ScanHttpError(`Request failed (${response.status}).`, response.status);
      }
      return (await response.json()) as T;
    } catch (error) {
      if (signal.aborted) throw error;
      lastError = error;
    }
  }
  if (lastError instanceof Error) throw lastError;
  throw new Error("Request failed.");
}
