import type { BorrowPosition, Vault } from "./types";

export const JUPITER_LEND_POSITIONS = "https://lite-api.jup.ag/lend/v1/borrow/positions";
export const JUPITER_LEND_VAULTS = "https://lite-api.jup.ag/lend/v1/borrow/vaults";
export const REQUEST_TIMEOUT_MS = 15_000;

export class RequestGate {
  private controller: AbortController | null = null;
  private inflight = false;

  get busy(): boolean {
    return this.inflight;
  }

  cancel(): void {
    this.controller?.abort();
    this.controller = null;
    this.inflight = false;
  }

  async run<T>(work: (signal: AbortSignal) => Promise<T>): Promise<T> {
    if (this.inflight) {
      this.controller?.abort();
    }
    const controller = new AbortController();
    this.controller = controller;
    this.inflight = true;
    const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
    try {
      return await work(controller.signal);
    } finally {
      clearTimeout(timer);
      if (this.controller === controller) {
        this.inflight = false;
        this.controller = null;
      }
    }
  }
}

async function fetchJson<T>(url: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(url, {
    method: "GET",
    signal,
    headers: { Accept: "application/json" },
  });
  if (!response.ok) {
    throw new Error(`Jupiter Lend returned ${response.status} for ${url}`);
  }
  return (await response.json()) as T;
}

export async function fetchVaults(signal: AbortSignal): Promise<Vault[]> {
  const data = await fetchJson<Vault[]>(JUPITER_LEND_VAULTS, signal);
  if (!Array.isArray(data)) throw new Error("Vault list was not an array.");
  return data;
}

export async function fetchPositions(wallet: string, signal: AbortSignal): Promise<BorrowPosition[]> {
  const url = `${JUPITER_LEND_POSITIONS}?users=${encodeURIComponent(wallet)}`;
  const data = await fetchJson<BorrowPosition[]>(url, signal);
  if (!Array.isArray(data)) throw new Error("Position list was not an array.");
  return data;
}

export function isAbortError(error: unknown): boolean {
  return error instanceof DOMException
    ? error.name === "AbortError"
    : error instanceof Error && error.name === "AbortError";
}

