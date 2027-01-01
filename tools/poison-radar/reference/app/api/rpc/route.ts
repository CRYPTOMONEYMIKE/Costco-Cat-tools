import { NextRequest, NextResponse } from "next/server";
import { rateLimit } from "@/lib/rateLimit";
import { validateRpcBody } from "@/lib/rpcValidate";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const UPSTREAM = "https://solana-rpc.publicnode.com";
const MAX_BODY_BYTES = 12_000;

const SECURITY_HEADERS = {
  "Content-Type": "application/json; charset=utf-8",
  "Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "no-referrer",
  "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
  "Cross-Origin-Resource-Policy": "same-origin",
};

function json(body: unknown, status = 200, extra?: Record<string, string>) {
  return new NextResponse(JSON.stringify(body), {
    status,
    headers: { ...SECURITY_HEADERS, ...extra },
  });
}

function clientKey(request: NextRequest): string {
  const forwarded = request.headers.get("x-forwarded-for");
  if (forwarded) return forwarded.split(",")[0]?.trim() || "unknown";
  return request.headers.get("x-real-ip") || "unknown";
}

export async function OPTIONS() {
  return new NextResponse(null, {
    status: 204,
    headers: {
      ...SECURITY_HEADERS,
      Allow: "POST, OPTIONS",
    },
  });
}

export async function GET() {
  return json({ error: "POST JSON-RPC only" }, 405, { Allow: "POST, OPTIONS" });
}

export async function POST(request: NextRequest) {
  const limited = rateLimit(`rpc:${clientKey(request)}`);
  if (!limited.allowed) {
    return json(
      { error: "Rate limit exceeded. Try again shortly." },
      429,
      { "Retry-After": String(limited.retryAfterSec) },
    );
  }

  const raw = await request.text();
  if (raw.length > MAX_BODY_BYTES) {
    return json({ error: "Request body too large" }, 413);
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return json({ error: "Body must be JSON" }, 400);
  }

  const validated = validateRpcBody(parsed);
  if (!validated.ok) {
    return json({ error: validated.error }, 400);
  }

  const timeout = AbortSignal.timeout(12_000);
  try {
    const upstream = await fetch(UPSTREAM, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(validated.batch ? validated.calls : validated.calls[0]),
      signal: timeout,
    });

    const text = await upstream.text();
    return new NextResponse(text, {
      status: upstream.status,
      headers: SECURITY_HEADERS,
    });
  } catch (error) {
    const timedOut = timeout.aborted;
    return json(
      {
        error: timedOut
          ? "Upstream RPC timed out"
          : error instanceof Error
            ? error.message
            : "Upstream RPC failed",
      },
      timedOut ? 504 : 502,
    );
  }
}
