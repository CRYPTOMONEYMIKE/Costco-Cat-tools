import { fetchUpstream, isMint, jsonResponse } from "./rpc-proxy.mjs";

export async function GET(request) {
  const url = new URL(request.url);
  const mint = url.searchParams.get("mint") || "";
  if (!isMint(mint)) {
    return jsonResponse({ error: "Invalid mint" }, 400);
  }
  try {
    const upstream = await fetchUpstream(
      `https://api.rugcheck.xyz/v1/tokens/${mint}/report`,
      { headers: { accept: "application/json" } },
      12_000_000,
    );
    return jsonResponse(upstream.body, upstream.status);
  } catch {
    return jsonResponse({ error: "RugCheck unavailable" }, 502);
  }
}
