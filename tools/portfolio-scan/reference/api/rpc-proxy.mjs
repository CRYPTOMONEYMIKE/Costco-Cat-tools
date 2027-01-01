const TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";
const TOKEN_2022 = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb";
const ALLOWED_METHODS = new Set(["getHealth", "getBalance", "getTokenAccountsByOwner"]);
const RPC_UPSTREAMS = ["https://api.mainnet-beta.solana.com", "https://solana-rpc.publicnode.com"];
const BASE58 = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/;
const MAX_UPSTREAM_BYTES = 8_000_000;
const UPSTREAM_TIMEOUT_MS = 12_000;

export const SECURITY_HEADERS = {
  "content-security-policy":
    "default-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'; object-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self' https://api.dexscreener.com https://api.rugcheck.xyz https://solana-rpc.publicnode.com https://api.mainnet-beta.solana.com; worker-src 'self' blob:;",
  "x-content-type-options": "nosniff",
  "referrer-policy": "no-referrer",
  "x-frame-options": "DENY",
};

export function isMint(value) {
  return typeof value === "string" && BASE58.test(value);
}

export function sanitizeRpc(payload) {
  if (!payload || typeof payload !== "object") return null;
  if (!ALLOWED_METHODS.has(payload.method)) return null;
  const params = Array.isArray(payload.params) ? payload.params : [];
  const id = payload.id ?? 1;
  if (payload.method === "getHealth") {
    return { jsonrpc: "2.0", id, method: "getHealth", params: [] };
  }
  if (payload.method === "getBalance") {
    if (typeof params[0] !== "string" || !BASE58.test(params[0])) return null;
    return { jsonrpc: "2.0", id, method: "getBalance", params: [params[0]] };
  }
  if (payload.method === "getTokenAccountsByOwner") {
    const owner = params[0];
    const filter = params[1];
    const program = filter && typeof filter === "object" ? filter.programId : null;
    if (typeof owner !== "string" || !BASE58.test(owner)) return null;
    if (program !== TOKEN_PROGRAM && program !== TOKEN_2022) return null;
    return {
      jsonrpc: "2.0",
      id,
      method: "getTokenAccountsByOwner",
      params: [owner, { programId: program }, { encoding: "jsonParsed" }],
    };
  }
  return null;
}

export function validRpc(payload) {
  return sanitizeRpc(payload) !== null;
}

async function readLimited(response, maxBytes = MAX_UPSTREAM_BYTES) {
  const reader = response.body?.getReader?.();
  if (!reader) {
    const text = await response.text();
    if (text.length > maxBytes) throw new Error("upstream response too large");
    return text;
  }
  const chunks = [];
  let size = 0;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > maxBytes) {
      try {
        await reader.cancel();
      } catch {
        // Ignore cancel failures after the size guard trips.
      }
      throw new Error("upstream response too large");
    }
    chunks.push(value);
  }
  return new TextDecoder().decode(Buffer.concat(chunks.map((chunk) => Buffer.from(chunk))));
}

export async function fetchUpstream(url, init = {}, maxBytes = MAX_UPSTREAM_BYTES) {
  const response = await fetch(url, {
    ...init,
    signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
  });
  const text = await readLimited(response, maxBytes);
  return { status: response.status, body: text };
}

export async function forwardRpc(payload) {
  const sanitized = sanitizeRpc(payload);
  if (!sanitized) {
    return {
      status: 400,
      body: JSON.stringify({ error: "RPC method or params are not allowed" }),
    };
  }
  let lastStatus = 502;
  let lastBody = JSON.stringify({
    jsonrpc: "2.0",
    error: { code: 502, message: "RPC upstream failed" },
    id: sanitized.id ?? 1,
  });
  for (const upstream of RPC_UPSTREAMS) {
    try {
      const result = await fetchUpstream(upstream, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(sanitized),
      });
      lastStatus = result.status;
      lastBody = result.body;
      if (result.status === 429 || result.status === 403) continue;
      try {
        const json = JSON.parse(result.body);
        if (json?.error) continue;
      } catch {
        continue;
      }
      return { status: result.status, body: result.body };
    } catch {
      lastStatus = 502;
    }
  }
  return { status: lastStatus === 429 ? 429 : lastStatus || 502, body: lastBody };
}

export function jsonResponse(body, status = 200) {
  return new Response(typeof body === "string" ? body : JSON.stringify(body), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
      ...SECURITY_HEADERS,
    },
  });
}
