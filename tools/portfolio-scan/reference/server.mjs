import { createServer } from "node:http";
import { readFile, stat } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";
import { fetchUpstream, forwardRpc, isMint, sanitizeRpc, SECURITY_HEADERS } from "./api/rpc-proxy.mjs";

const ROOT = fileURLToPath(new URL(".", import.meta.url));
const DIST = join(ROOT, "dist");
const PORT = Number(process.env.PORT || 4173);
const HOST = process.env.HOST || "127.0.0.1";
const DEV = process.argv.includes("--dev");
const RATE_WINDOW_MS = 60_000;
const RATE_LIMIT = 80;
const RATE_MAP_CAP = 2000;

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".json": "application/json; charset=utf-8",
  ".ico": "image/x-icon",
  ".woff2": "font/woff2",
};

const hits = new Map();

function pruneRateLimit(now) {
  for (const [ip, stamps] of hits) {
    const recent = stamps.filter((stamp) => now - stamp < RATE_WINDOW_MS);
    if (recent.length === 0) hits.delete(ip);
    else hits.set(ip, recent);
  }
  if (hits.size > RATE_MAP_CAP) {
    const extra = hits.size - RATE_MAP_CAP;
    let removed = 0;
    for (const ip of hits.keys()) {
      hits.delete(ip);
      removed += 1;
      if (removed >= extra) break;
    }
  }
}

function rateLimit(ip) {
  const now = Date.now();
  pruneRateLimit(now);
  const current = hits.get(ip) ?? [];
  const recent = current.filter((stamp) => now - stamp < RATE_WINDOW_MS);
  recent.push(now);
  hits.set(ip, recent);
  return recent.length <= RATE_LIMIT;
}

function send(res, status, body, headers = {}) {
  const isBuffer = Buffer.isBuffer(body);
  const payload = typeof body === "string" || isBuffer ? body : JSON.stringify(body);
  res.writeHead(status, {
    "content-type":
      typeof body === "string" || isBuffer
        ? headers["content-type"] || "text/plain; charset=utf-8"
        : "application/json; charset=utf-8",
    "cache-control": "no-store",
    ...SECURITY_HEADERS,
    ...(DEV
      ? {
          "content-security-policy": "frame-ancestors 'none'",
        }
      : {}),
    ...headers,
  });
  res.end(payload);
}

class PayloadTooLargeError extends Error {}

async function readBody(req, limit = 8192) {
  const chunks = [];
  let size = 0;
  for await (const chunk of req) {
    size += chunk.length;
    if (size > limit) throw new PayloadTooLargeError("payload too large");
    chunks.push(chunk);
  }
  return Buffer.concat(chunks).toString("utf8");
}

function safeDecode(value) {
  try {
    return decodeURIComponent(value);
  } catch {
    return null;
  }
}

async function proxyGet(res, url, maxBytes) {
  const upstream = await fetchUpstream(url, { headers: { accept: "application/json" } }, maxBytes);
  send(res, upstream.status, upstream.body, { "content-type": "application/json; charset=utf-8" });
}

async function handleApi(req, res, url) {
  const ip = req.socket.remoteAddress || "local";
  if (!rateLimit(ip)) {
    send(res, 429, { error: "Rate limit reached. Wait a moment and try again." });
    return true;
  }
  if (req.method === "POST" && url.pathname === "/api/solana-rpc") {
    let payload;
    try {
      payload = JSON.parse(await readBody(req));
    } catch (error) {
      if (error instanceof PayloadTooLargeError) {
        send(res, 413, { error: "Payload too large" });
        return true;
      }
      send(res, 400, { error: "Invalid JSON body" });
      return true;
    }
    if (!sanitizeRpc(payload)) {
      send(res, 400, { error: "RPC method or params are not allowed" });
      return true;
    }
    const result = await forwardRpc(payload);
    send(res, result.status, result.body, { "content-type": "application/json; charset=utf-8" });
    return true;
  }

  if (req.method === "GET" && (url.pathname === "/api/dexscreener" || url.pathname.startsWith("/api/dexscreener/"))) {
    const pathPart = url.pathname.startsWith("/api/dexscreener/")
      ? safeDecode(url.pathname.slice("/api/dexscreener/".length))
      : "";
    if (url.pathname.startsWith("/api/dexscreener/") && pathPart === null) {
      send(res, 400, { error: "Invalid mint list" });
      return true;
    }
    const raw = url.searchParams.get("mints") || pathPart || "";
    const parts = raw.split(",").filter(Boolean);
    if (parts.length === 0 || parts.length > 8 || parts.some((mint) => !isMint(mint))) {
      send(res, 400, { error: "Invalid mint list" });
      return true;
    }
    try {
      const upstream = await fetchUpstream(`https://api.dexscreener.com/tokens/v1/solana/${parts.join(",")}`, {
        headers: { accept: "application/json" },
      });
      let body = upstream.body;
      try {
        const parsed = JSON.parse(upstream.body);
        if (Array.isArray(parsed)) body = JSON.stringify({ pairs: parsed });
      } catch {
        // Keep upstream text.
      }
      send(res, upstream.status, body, { "content-type": "application/json; charset=utf-8" });
    } catch {
      send(res, 502, { error: "DexScreener unavailable" });
    }
    return true;
  }

  if (req.method === "GET" && (url.pathname === "/api/rugcheck" || url.pathname.startsWith("/api/rugcheck/"))) {
    const pathPart = url.pathname.startsWith("/api/rugcheck/")
      ? safeDecode(url.pathname.slice("/api/rugcheck/".length))
      : "";
    if (url.pathname.startsWith("/api/rugcheck/") && pathPart === null) {
      send(res, 400, { error: "Invalid mint" });
      return true;
    }
    const mint = url.searchParams.get("mint") || pathPart || "";
    if (!isMint(mint)) {
      send(res, 400, { error: "Invalid mint" });
      return true;
    }
    try {
      await proxyGet(res, `https://api.rugcheck.xyz/v1/tokens/${mint}/report`, 12_000_000);
    } catch {
      send(res, 502, { error: "RugCheck unavailable" });
    }
    return true;
  }
  return false;
}

async function serveStatic(req, res, url) {
  const rawPath = url.pathname === "/" ? "/index.html" : url.pathname;
  const safe = normalize(rawPath).replace(/^(\.\.[/\\])+/, "");
  const filePath = join(DIST, safe);
  if (!filePath.startsWith(DIST)) {
    send(res, 403, "Forbidden");
    return;
  }
  try {
    const info = await stat(filePath);
    if (info.isFile()) {
      const body = await readFile(filePath);
      send(res, 200, body, { "content-type": MIME[extname(filePath)] || "application/octet-stream" });
      return;
    }
  } catch {
    // SPA fallback below.
  }
  const index = await readFile(join(DIST, "index.html"));
  send(res, 200, index, { "content-type": "text/html; charset=utf-8" });
}

async function startProd() {
  const server = createServer(async (req, res) => {
    try {
      const url = new URL(req.url || "/", `http://${HOST}:${PORT}`);
      if (url.pathname.startsWith("/api/")) {
        const handled = await handleApi(req, res, url);
        if (!handled) send(res, 404, { error: "Not found" });
        return;
      }
      await serveStatic(req, res, url);
    } catch {
      send(res, 500, { error: "Server error" });
    }
  });
  server.listen(PORT, HOST, () => {
    console.log(`portfolio-scan listening on http://${HOST}:${PORT}`);
  });
}

async function startDev() {
  const { createServer: createViteServer } = await import("vite");
  const vite = await createViteServer({
    server: { middlewareMode: true, host: HOST, port: 5173 },
    appType: "spa",
  });
  const server = createServer(async (req, res) => {
    try {
      const url = new URL(req.url || "/", `http://${HOST}:5173`);
      if (url.pathname.startsWith("/api/")) {
        const handled = await handleApi(req, res, url);
        if (!handled) send(res, 404, { error: "Not found" });
        return;
      }
      vite.middlewares(req, res, () => {
        send(res, 404, "Not found");
      });
    } catch {
      send(res, 500, { error: "Server error" });
    }
  });
  server.listen(5173, HOST, () => {
    console.log(`portfolio-scan dev on http://${HOST}:5173`);
  });
}

if (DEV) {
  await startDev();
} else {
  await startProd();
}
