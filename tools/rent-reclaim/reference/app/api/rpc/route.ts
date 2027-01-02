import { NextResponse } from "next/server";
import { clientKey, forwardRpc, parseProxyBody, rateLimit } from "@/lib/proxy";
import { SECURITY_HEADERS } from "@/lib/security-headers";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function json(body: unknown, status = 200, extra?: Record<string, string>) {
  return NextResponse.json(body, {
    status,
    headers: {
      ...SECURITY_HEADERS,
      "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
      ...extra,
    },
  });
}

export async function POST(request: Request) {
  const limited = rateLimit(clientKey(request.headers));
  if (!limited.ok) {
    return json({ error: "Too many scans. Wait a moment and try again." }, 429, {
      "Retry-After": String(limited.retryAfter),
    });
  }

  const raw = await request.text();
  const parsed = parseProxyBody(raw);
  if ("error" in parsed) {
    return json({ error: parsed.error }, parsed.status);
  }

  try {
    const result = await forwardRpc(parsed, { signal: request.signal });
    return json({ result });
  } catch (error) {
    const message = error instanceof Error ? error.message : "RPC proxy failed";
    return json({ error: message }, 502);
  }
}

export async function GET() {
  return json({ error: "POST only." }, 405);
}
