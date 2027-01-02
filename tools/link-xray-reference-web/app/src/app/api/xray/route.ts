import { NextResponse } from "next/server";
import { analyzeUrl } from "@/lib/analyze";
import { runBackendMetadata } from "@/lib/backend-check";
import { parseLink } from "@/lib/parse-url";
import { detectSecret } from "@/lib/secret-guard";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const MAX_URL_LENGTH = 2048;
const WINDOW_MS = 60_000;
const MAX_HITS = 20;
const MAX_GLOBAL_HITS = 120;
const MAX_INFLIGHT = 8;
const MAX_KEYS = 2000;
const hits = new Map<string, number[]>();
let globalHits: number[] = [];
let inflight = 0;

function clientKey(request: Request): string {
  const forwarded = request.headers.get("x-forwarded-for")?.split(",")[0]?.trim();
  const realIp = request.headers.get("x-real-ip")?.trim();
  return forwarded || realIp || "local";
}

function prune(now: number) {
  globalHits = globalHits.filter((t) => now - t < WINDOW_MS);
  if (hits.size > MAX_KEYS) {
    for (const [key, times] of hits) {
      const recent = times.filter((t) => now - t < WINDOW_MS);
      if (!recent.length) hits.delete(key);
      else hits.set(key, recent);
      if (hits.size <= MAX_KEYS) break;
    }
  }
}

function rateLimited(key: string): boolean {
  const now = Date.now();
  prune(now);
  const recent = (hits.get(key) ?? []).filter((t) => now - t < WINDOW_MS);
  recent.push(now);
  hits.set(key, recent);
  globalHits.push(now);
  return recent.length > MAX_HITS || globalHits.length > MAX_GLOBAL_HITS || inflight >= MAX_INFLIGHT;
}

export async function POST(request: Request) {
  if (rateLimited(clientKey(request))) {
    return NextResponse.json({ error: "Too many checks. Wait a minute and try again." }, { status: 429 });
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ error: "Send JSON with a url field." }, { status: 400 });
  }

  const url = typeof body === "object" && body && "url" in body ? String((body as { url: unknown }).url ?? "") : "";
  if (!url.trim()) {
    return NextResponse.json({ error: "Paste a URL to inspect." }, { status: 400 });
  }
  if (url.length > MAX_URL_LENGTH) {
    return NextResponse.json({ error: "That input is too long to inspect." }, { status: 400 });
  }

  if (detectSecret(url)) {
    return NextResponse.json(
      {
        error: "STOP",
        secret: true,
        message: "Seed phrases and private keys are never accepted.",
      },
      { status: 400 },
    );
  }

  const parsed = parseLink(url);
  if (!parsed.ok) {
    const report = analyzeUrl(url);
    return NextResponse.json({ report });
  }

  let backend;
  inflight += 1;
  try {
    backend = await runBackendMetadata(parsed.parsed.href);
  } catch {
    backend = {
      attempted: true,
      ok: false,
      skippedReason: "Live metadata check failed. Showing the local X-Ray only.",
    };
  } finally {
    inflight = Math.max(0, inflight - 1);
  }

  const report = analyzeUrl(url, backend);
  return NextResponse.json({ report });
}
