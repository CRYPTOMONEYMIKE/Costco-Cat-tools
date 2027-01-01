import {
  POCKET_RPC,
  PUBLICNODE_RPC,
  RPC_MAX_ATTEMPTS,
  TOKEN_2022_PROGRAM_ID,
  TOKEN_PROGRAM_ID,
  WALLET_READ_ERROR,
} from '../constants';
import type { TokenProgram } from '../types';
import { fetchWithTimeout, isAbortError, throwIfAborted } from './http';

export class WalletReadError extends Error {
  constructor(message = WALLET_READ_ERROR) {
    super(message);
    this.name = 'WalletReadError';
  }
}

export interface ParsedTokenAccount {
  mint: string;
  amountRaw: string;
  decimals: number;
  tokenProgram: TokenProgram;
}

interface RpcErrorBody {
  error?: { code?: number; message?: string };
  result?: unknown;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export function isTransientRpcFailure(status: number | null, body: RpcErrorBody | null, thrown: boolean): boolean {
  if (thrown) return true;
  if (status == null) return true;
  if (status === 429 || status >= 500) return true;
  const code = body?.error?.code;
  if (code === -32010 || code === -32005 || code === -32429) return true;
  return false;
}

export async function rpcCall<T>(
  url: string,
  method: string,
  params: unknown[],
  options: { fetchImpl?: typeof fetch; attempts?: number; signal?: AbortSignal; timeoutMs?: number } = {},
): Promise<T> {
  const fetchImpl = options.fetchImpl ?? fetch;
  const attempts = options.attempts ?? RPC_MAX_ATTEMPTS;
  let lastError: unknown = null;

  for (let attempt = 1; attempt <= attempts; attempt += 1) {
    throwIfAborted(options.signal);
    let status: number | null = null;
    let body: RpcErrorBody | null = null;
    let thrown = false;
    try {
      const response = await fetchWithTimeout(
        fetchImpl,
        url,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
          body: JSON.stringify({ jsonrpc: '2.0', id: 1, method, params }),
        },
        options.timeoutMs,
        options.signal,
      );
      status = response.status;
      try {
        body = (await response.json()) as RpcErrorBody;
      } catch {
        body = null;
      }

      if (response.ok && body && body.error == null && body.result !== undefined) {
        return body.result as T;
      }

      lastError = body?.error ?? new Error(`RPC HTTP ${response.status}`);
      if (!isTransientRpcFailure(status, body, false) && attempt === attempts) {
        break;
      }
      if (!isTransientRpcFailure(status, body, false) && body?.error && body.error.code !== -32010) {
        // Still retry a few times for flaky public RPCs, unless this is clearly a bad request.
        if (body.error.code === -32602) break;
      }
    } catch (error) {
      if (options.signal?.aborted || isAbortError(error) && options.signal?.aborted) {
        throw error;
      }
      thrown = true;
      lastError = error;
    }

    if (attempt < attempts && (thrown || isTransientRpcFailure(status, body, thrown) || status !== 200)) {
      await sleep(300 * 2 ** (attempt - 1));
      continue;
    }
    if (attempt < attempts) {
      await sleep(300 * 2 ** (attempt - 1));
    }
  }

  throw new WalletReadError(
    lastError instanceof Error && lastError.message === WALLET_READ_ERROR ? lastError.message : WALLET_READ_ERROR,
  );
}

function parseTokenAccounts(result: unknown, tokenProgram: TokenProgram): ParsedTokenAccount[] {
  if (!result || typeof result !== 'object') return [];
  const value = (result as { value?: unknown }).value;
  if (!Array.isArray(value)) return [];

  const accounts: ParsedTokenAccount[] = [];
  for (const entry of value) {
    if (!entry || typeof entry !== 'object') continue;
    const parsed = (entry as { account?: { data?: { parsed?: { info?: Record<string, unknown> } } } }).account?.data
      ?.parsed?.info;
    if (!parsed) continue;
    const mint = parsed.mint;
    const tokenAmount = parsed.tokenAmount as { amount?: unknown; decimals?: unknown } | undefined;
    if (typeof mint !== 'string' || !tokenAmount || typeof tokenAmount.amount !== 'string') continue;
    if (tokenAmount.amount === '0') continue;
    const decimals = typeof tokenAmount.decimals === 'number' ? tokenAmount.decimals : 0;
    accounts.push({ mint, amountRaw: tokenAmount.amount, decimals, tokenProgram });
  }
  return accounts;
}

export async function fetchTokenAccounts(
  owner: string,
  options: { fetchImpl?: typeof fetch; signal?: AbortSignal } = {},
): Promise<ParsedTokenAccount[]> {
  const programs: Array<{ id: string; program: TokenProgram }> = [
    { id: TOKEN_PROGRAM_ID, program: 'spl-token' },
    { id: TOKEN_2022_PROGRAM_ID, program: 'spl-token-2022' },
  ];

  const groups = await Promise.all(
    programs.map(async ({ id, program }) => {
      const result = await rpcCall<unknown>(
        POCKET_RPC,
        'getTokenAccountsByOwner',
        [owner, { programId: id }, { encoding: 'jsonParsed' }],
        options,
      );
      return parseTokenAccounts(result, program);
    }),
  );

  return groups.flat();
}

export async function fetchSolBalance(
  owner: string,
  options: { fetchImpl?: typeof fetch; signal?: AbortSignal } = {},
): Promise<string> {
  try {
    const result = await rpcCall<{ value?: number }>(PUBLICNODE_RPC, 'getBalance', [owner], options);
    if (typeof result?.value === 'number' && Number.isFinite(result.value)) {
      return String(Math.trunc(result.value));
    }
    throw new WalletReadError();
  } catch (error) {
    if (options.signal?.aborted || isAbortError(error)) throw error;
    const result = await rpcCall<{ value?: number }>(POCKET_RPC, 'getBalance', [owner], options);
    if (typeof result?.value === 'number' && Number.isFinite(result.value)) {
      return String(Math.trunc(result.value));
    }
    throw new WalletReadError();
  }
}

export function mergeTokenAccounts(accounts: ParsedTokenAccount[]): ParsedTokenAccount[] {
  const merged = new Map<string, ParsedTokenAccount>();
  for (const account of accounts) {
    const key = `${account.tokenProgram}:${account.mint}`;
    const existing = merged.get(key);
    if (!existing) {
      merged.set(key, { ...account });
      continue;
    }
    existing.amountRaw = (BigInt(existing.amountRaw) + BigInt(account.amountRaw)).toString();
  }
  return [...merged.values()];
}
