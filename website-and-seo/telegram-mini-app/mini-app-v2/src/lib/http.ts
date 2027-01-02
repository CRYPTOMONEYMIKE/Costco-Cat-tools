const ALLOWED_HOSTS = new Set([
  "api.dexscreener.com",
  "mempool.space",
  "api.alternative.me",
  "stablecoins.llama.fi",
  "api.llama.fi",
  "farside.co.uk",
  "status.solana.com",
  "status.coinbase.com",
  "status.kraken.com",
  "status.gemini.com",
  "status.bitstamp.net",
  "data-api.binance.vision",
  "www.okx.com",
  "phantom.app",
  "jup.ag",
  "lite-api.jup.ag",
  "api.mainnet-beta.solana.com",
  "solana-rpc.publicnode.com",
]);

const BROWSER_HEADERS = {
  "User-Agent":
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
  Accept: "text/html,application/json;q=0.9,*/*;q=0.8",
  "Accept-Language": "en-US,en;q=0.9",
};

export const MAX_RESPONSE_BYTES = 2_000_000;
const MAX_REDIRECTS = 3;

export class SourceError extends Error {
  constructor(message = "Source unavailable") {
    super(message);
    this.name = "SourceError";
  }
}

export function assertAllowedUrl(url: string): URL {
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    throw new SourceError();
  }
  if (parsed.protocol !== "https:" || !ALLOWED_HOSTS.has(parsed.hostname)) {
    throw new SourceError();
  }
  return parsed;
}

async function readCappedBody(response: Response): Promise<ArrayBuffer> {
  const declared = Number(response.headers.get("content-length") ?? "");
  if (Number.isFinite(declared) && declared > MAX_RESPONSE_BYTES) {
    throw new SourceError();
  }
  const reader = response.body?.getReader();
  if (!reader) {
    const buffer = await response.arrayBuffer();
    if (buffer.byteLength > MAX_RESPONSE_BYTES) throw new SourceError();
    return buffer;
  }
  const chunks: Uint8Array[] = [];
  let total = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    if (!value) continue;
    total += value.byteLength;
    if (total > MAX_RESPONSE_BYTES) {
      await reader.cancel();
      throw new SourceError();
    }
    chunks.push(value);
  }
  const out = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    out.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return out.buffer;
}

function redirectMethod(status: number, method: string): string {
  if (status === 303) return "GET";
  if ((status === 301 || status === 302) && method !== "GET" && method !== "HEAD") return "GET";
  return method;
}

export async function fetchAllowed(
  url: string,
  init: RequestInit & { timeoutMs?: number } = {},
): Promise<Response> {
  let current = assertAllowedUrl(url);
  const timeoutMs = init.timeoutMs ?? 12000;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  let method = (init.method ?? "GET").toUpperCase();
  let body = init.body;
  try {
    for (let hop = 0; hop <= MAX_REDIRECTS; hop++) {
      const response = await fetch(current.toString(), {
        ...init,
        method,
        body: method === "GET" || method === "HEAD" ? undefined : body,
        redirect: "manual",
        signal: controller.signal,
        headers: {
          ...BROWSER_HEADERS,
          ...(init.headers ?? {}),
        },
        cache: "no-store",
      });
      if (response.status >= 300 && response.status < 400) {
        const location = response.headers.get("location");
        if (!location || hop === MAX_REDIRECTS) throw new SourceError();
        current = assertAllowedUrl(new URL(location, current).toString());
        method = redirectMethod(response.status, method);
        if (method === "GET" || method === "HEAD") body = undefined;
        continue;
      }
      const capped = await readCappedBody(response);
      return new Response(capped, {
        status: response.status,
        statusText: response.statusText,
        headers: response.headers,
      });
    }
    throw new SourceError();
  } catch (error) {
    if (error instanceof SourceError) throw error;
    throw new SourceError();
  } finally {
    clearTimeout(timer);
  }
}

export async function fetchJson<T>(url: string, timeoutMs = 12000): Promise<T> {
  const response = await fetchAllowed(url, {
    timeoutMs,
    headers: { Accept: "application/json" },
  });
  if (!response.ok) throw new SourceError();
  try {
    return (await response.json()) as T;
  } catch {
    throw new SourceError();
  }
}

export async function fetchText(url: string, timeoutMs = 15000): Promise<string> {
  const response = await fetchAllowed(url, { timeoutMs });
  if (!response.ok) throw new SourceError();
  const text = await response.text();
  if (!text || text.includes("Just a moment") || text.includes("cf-mitigated")) {
    throw new SourceError();
  }
  return text;
}
