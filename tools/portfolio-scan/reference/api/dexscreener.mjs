import { fetchUpstream, isMint, jsonResponse } from "./rpc-proxy.mjs";

export async function GET(request) {
  const url = new URL(request.url);
  const mints = (url.searchParams.get("mints") || "").split(",").filter(Boolean);
  if (mints.length === 0 || mints.length > 8 || mints.some((mint) => !isMint(mint))) {
    return jsonResponse({ error: "Invalid mint list" }, 400);
  }
  try {
    const upstream = await fetchUpstream(`https://api.dexscreener.com/tokens/v1/solana/${mints.join(",")}`, {
      headers: { accept: "application/json" },
    });
    let body = upstream.body;
    try {
      const parsed = JSON.parse(upstream.body);
      if (Array.isArray(parsed)) body = JSON.stringify({ pairs: parsed });
    } catch {
      // Keep the upstream body if it is not JSON.
    }
    return jsonResponse(body, upstream.status);
  } catch {
    return jsonResponse({ error: "DexScreener unavailable" }, 502);
  }
}
