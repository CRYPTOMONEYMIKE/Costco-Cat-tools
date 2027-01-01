import http from "node:http";
import https from "node:https";
import { isIP } from "node:net";
import { assertPublicAddresses, assertSafeHttpUrl, isBlockedIp } from "./ssrf";

export interface PinnedResponse {
  status: number;
  headers: http.IncomingHttpHeaders;
  body: Buffer;
  url: string;
}

function headerValue(headers: http.IncomingHttpHeaders, name: string): string | undefined {
  const value = headers[name];
  if (Array.isArray(value)) return value[0];
  return value;
}

export function pinnedRequest(
  url: URL,
  addresses: string[],
  options: {
    method: "GET" | "HEAD";
    timeoutMs: number;
    maxBytes?: number;
    headers?: Record<string, string>;
  },
): Promise<PinnedResponse> {
  const check = assertPublicAddresses(addresses);
  if (!check.ok) {
    return Promise.reject(new Error(check.reason));
  }

  const ip = addresses[0];
  if (!ip || isBlockedIp(ip) || !isIP(ip)) {
    return Promise.reject(new Error("Refusing to connect to a blocked address."));
  }

  const lib = url.protocol === "https:" ? https : http;
  const maxBytes = options.maxBytes ?? 0;
  const port = url.port ? Number(url.port) : url.protocol === "https:" ? 443 : 80;

  return new Promise((resolve, reject) => {
    const req = lib.request(
      {
        protocol: url.protocol,
        host: ip,
        port,
        path: `${url.pathname}${url.search}`,
        method: options.method,
        servername: url.hostname,
        headers: {
          host: url.host,
          ...options.headers,
        },
        timeout: options.timeoutMs,
      },
      (res) => {
        const chunks: Buffer[] = [];
        let size = 0;
        res.on("data", (chunk: Buffer) => {
          if (options.method === "HEAD" || maxBytes <= 0) return;
          size += chunk.length;
          if (size > maxBytes) {
            req.destroy();
            reject(new Error("Response exceeded the safe size limit."));
            return;
          }
          chunks.push(chunk);
        });
        res.on("end", () => {
          resolve({
            status: res.statusCode ?? 0,
            headers: res.headers,
            body: Buffer.concat(chunks),
            url: url.href,
          });
        });
      },
    );

    req.on("timeout", () => {
      req.destroy();
      reject(new Error("Request timed out"));
    });
    req.on("error", reject);
    req.end();
  });
}

export async function pinnedFetchFollow(
  startUrl: string,
  resolvePublic: (hostname: string) => Promise<{ addresses: string[]; error?: string }>,
  options: {
    method: "GET" | "HEAD";
    timeoutMs: number;
    maxBytes?: number;
    maxHops?: number;
    headers?: Record<string, string>;
  },
): Promise<PinnedResponse> {
  let current = startUrl;
  const maxHops = options.maxHops ?? 5;

  for (let i = 0; i < maxHops; i += 1) {
    const safe = assertSafeHttpUrl(current);
    if (!safe.ok) throw new Error(safe.reason);

    const resolved = await resolvePublic(safe.url.hostname);
    if (resolved.error || !resolved.addresses.length) {
      throw new Error(resolved.error || "Hostname did not resolve to a public address.");
    }

    const res = await pinnedRequest(safe.url, resolved.addresses, options);
    const location = headerValue(res.headers, "location");
    if (res.status >= 300 && res.status < 400 && location) {
      current = new URL(location, safe.url).href;
      continue;
    }
    return res;
  }

  throw new Error("Stopped after too many redirects.");
}

export function responseHeader(res: PinnedResponse, name: string): string | undefined {
  return headerValue(res.headers, name);
}
