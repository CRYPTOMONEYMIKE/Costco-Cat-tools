import { fetchWithTimeout, tryEndpoints } from "./fallback";
import {
  TOKEN_2022_PROGRAM,
  SPL_TOKEN_PROGRAM,
  findingsFromSolanaAccounts,
  parseMintAccount,
  parseTokenAccounts,
  type ParsedMint,
} from "./solanaParse";
import { applyScore } from "./score";
import type { LookupOutcome, ScanResult } from "./types";

export const SOLANA_SERVER_RPCS = [
  "https://api.mainnet-beta.solana.com",
  "https://api.mainnet.solana.com",
  "https://solana.dad",
  "https://rpc.aex402.com/",
];

export const SOLANA_BROWSER_RPCS = [
  "https://solana.dad",
  "https://rpc.aex402.com/",
  "https://solana.api.pocket.network",
];

interface RpcOk {
  result?: unknown;
  error?: { message?: string; code?: number };
}

async function rpcCall(
  fetchImpl: typeof fetch,
  endpoint: string,
  method: string,
  params: unknown[],
  timeoutMs: number,
): Promise<unknown> {
  const response = await fetchWithTimeout(
    fetchImpl,
    endpoint,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
    },
    timeoutMs,
  );

  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }

  const payload = (await response.json()) as RpcOk;
  if (payload.error) {
    throw new Error(payload.error.message || `RPC error ${payload.error.code ?? ""}`.trim());
  }
  return payload.result;
}

async function loadProgramAccounts(
  fetchImpl: typeof fetch,
  endpoints: string[],
  owner: string,
  programId: string,
  timeoutMs: number,
): Promise<{ accounts: ReturnType<typeof parseTokenAccounts>; endpoint: string }> {
  const { value, endpoint } = await tryEndpoints(endpoints, async (rpc) => {
    const result = await rpcCall(
      fetchImpl,
      rpc,
      "getTokenAccountsByOwner",
      [owner, { programId }, { encoding: "jsonParsed" }],
      timeoutMs,
    );
    return parseTokenAccounts(result, owner);
  });
  return { accounts: value, endpoint };
}

async function loadMints(
  fetchImpl: typeof fetch,
  endpoint: string,
  mints: string[],
  timeoutMs: number,
): Promise<Map<string, ParsedMint>> {
  const map = new Map<string, ParsedMint>();
  for (let i = 0; i < mints.length; i += 100) {
    const chunk = mints.slice(i, i + 100);
    const result = (await rpcCall(
      fetchImpl,
      endpoint,
      "getMultipleAccounts",
      [chunk, { encoding: "jsonParsed" }],
      timeoutMs,
    )) as { value?: unknown[] };
    const values = Array.isArray(result?.value) ? result.value : [];
    chunk.forEach((mint, index) => {
      const parsed = parseMintAccount(mint, values[index]);
      if (parsed) map.set(mint, parsed);
    });
  }
  return map;
}

export async function scanSolanaWallet(
  address: string,
  options?: {
    fetchImpl?: typeof fetch;
    endpoints?: string[];
    timeoutMs?: number;
  },
): Promise<LookupOutcome> {
  const fetchImpl = options?.fetchImpl ?? fetch;
  const endpoints = options?.endpoints ?? SOLANA_SERVER_RPCS;
  const timeoutMs = options?.timeoutMs ?? 12000;

  try {
    const spl = await loadProgramAccounts(fetchImpl, endpoints, address, SPL_TOKEN_PROGRAM, timeoutMs);
    let t22Accounts: ReturnType<typeof parseTokenAccounts> = [];
    let t22Warning: string | null = null;
    try {
      const t22 = await loadProgramAccounts(fetchImpl, [spl.endpoint, ...endpoints], address, TOKEN_2022_PROGRAM, timeoutMs);
      t22Accounts = t22.accounts;
    } catch {
      t22Warning = "Token-2022 accounts could not be loaded from the public RPC. SPL token checks still ran.";
    }

    const accounts = [...spl.accounts, ...t22Accounts];
    const t22Mints = [...new Set(t22Accounts.map((account) => account.mint))].slice(0, 80);
    let mints = new Map<string, ParsedMint>();
    let mintWarning: string | null = null;
    if (t22Mints.length > 0) {
      try {
        mints = await loadMints(fetchImpl, spl.endpoint, t22Mints, timeoutMs);
      } catch {
        mintWarning = "Token-2022 mint details could not be loaded, so permanent-delegate checks may be incomplete.";
      }
    }

    const parsed = findingsFromSolanaAccounts(address, accounts, mints);
    const notes = [...parsed.notes];
    if (t22Warning) notes.push(t22Warning);
    if (mintWarning) notes.push(mintWarning);

    const result: ScanResult = applyScore({
      address,
      chainKind: "solana",
      chainLabel: "Solana",
      emptyReclaimableCount: parsed.emptyReclaimableCount,
      findings: parsed.findings,
      notes,
      source: "live",
      provider: spl.endpoint,
      status: t22Warning || mintWarning ? "partial" : "ok",
      statusMessage:
        t22Warning || mintWarning
          ? "Live Solana lookup finished with a partial result."
          : "Live Solana lookup finished.",
    });

    return { ok: true, result };
  } catch (error) {
    const status =
      error && typeof error === "object" && "status" in error && typeof error.status === "string"
        ? error.status
        : "network";
    const message = error instanceof Error ? error.message : "Solana lookup failed.";
    return {
      ok: false,
      status: status as "timeout" | "rate_limit" | "forbidden" | "network" | "invalid" | "upstream" | "partial" | "ok" | "demo",
      message:
        message ||
        "Public Solana RPC lookup failed. The radar can still show demo wallets, and you can retry in a moment.",
    };
  }
}
