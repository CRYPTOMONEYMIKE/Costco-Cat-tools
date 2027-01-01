import { NextRequest, NextResponse } from "next/server";
import { isTokenAddress, normalizeAddress } from "@/lib/addresses";
import { DEX_MAX_BYTES, clientKey, parseCappedJson, rateLimit } from "@/lib/proxy";

export const dynamic = "force-dynamic";

const SOLANA_URL = "https://api.dexscreener.com/tokens/v1/solana/";
const ANY_URL = "https://api.dexscreener.com/latest/dex/tokens/";

export async function GET(request: NextRequest) {
  const limited = rateLimit(`dex:${clientKey(request)}`);
  if (!limited.ok) {
    return NextResponse.json(
      { error: "Too many lookups. Try again shortly." },
      { status: 429, headers: { "Retry-After": String(limited.retryAfterSec) } },
    );
  }

  const mint = normalizeAddress(request.nextUrl.searchParams.get("mint") ?? "");
  const src = request.nextUrl.searchParams.get("src") === "solana" ? "solana" : "any";

  if (!isTokenAddress(mint)) {
    return NextResponse.json({ error: "Invalid token address." }, { status: 400 });
  }

  const url = src === "solana" && !mint.startsWith("0x") ? `${SOLANA_URL}${mint}` : `${ANY_URL}${mint}`;

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 12000);
  try {
    const res = await fetch(url, {
      method: "GET",
      signal: controller.signal,
      headers: { Accept: "application/json" },
      cache: "no-store",
    });
    const text = await res.text();
    const parsed = parseCappedJson(text, DEX_MAX_BYTES);
    if (!parsed.ok) {
      return NextResponse.json({ error: parsed.error }, { status: 502 });
    }
    if (!res.ok) {
      return NextResponse.json({ error: "DexScreener lookup failed." }, { status: 502 });
    }
    return NextResponse.json(parsed.value, {
      status: 200,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json({ error: "DexScreener lookup failed." }, { status: 502 });
  } finally {
    clearTimeout(timer);
  }
}
