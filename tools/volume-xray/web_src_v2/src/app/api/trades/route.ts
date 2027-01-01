import { NextRequest, NextResponse } from "next/server";
import { isNetworkId, isPoolAddress, normalizeAddress } from "@/lib/addresses";
import { TRADES_MAX_BYTES, clientKey, parseCappedJson, rateLimit } from "@/lib/proxy";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const limited = rateLimit(`trades:${clientKey(request)}`);
  if (!limited.ok) {
    return NextResponse.json(
      { error: "Too many lookups. Try again shortly." },
      { status: 429, headers: { "Retry-After": String(limited.retryAfterSec) } },
    );
  }

  const network = normalizeAddress(request.nextUrl.searchParams.get("network") ?? "").toLowerCase();
  const pool = normalizeAddress(request.nextUrl.searchParams.get("pool") ?? "");

  if (!isNetworkId(network) || !isPoolAddress(pool)) {
    return NextResponse.json({ error: "Invalid pool lookup." }, { status: 400 });
  }

  const url = `https://api.geckoterminal.com/api/v2/networks/${encodeURIComponent(network)}/pools/${encodeURIComponent(pool)}/trades?trade_volume_in_usd_greater_than=0`;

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
    const parsed = parseCappedJson(text, TRADES_MAX_BYTES);
    if (!parsed.ok) {
      return NextResponse.json({ error: parsed.error }, { status: 502 });
    }
    if (!res.ok) {
      return NextResponse.json({ error: "GeckoTerminal lookup failed." }, { status: 502 });
    }
    return NextResponse.json(parsed.value, {
      status: 200,
      headers: { "Cache-Control": "no-store" },
    });
  } catch {
    return NextResponse.json({ error: "GeckoTerminal lookup failed." }, { status: 502 });
  } finally {
    clearTimeout(timer);
  }
}
