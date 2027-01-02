import { forwardRpc, jsonResponse, sanitizeRpc } from "./rpc-proxy.mjs";

const MAX_BODY = 8192;

export async function POST(request) {
  const buf = await request.arrayBuffer();
  if (buf.byteLength > MAX_BODY) {
    return jsonResponse({ error: "Payload too large" }, 413);
  }
  let payload;
  try {
    payload = JSON.parse(new TextDecoder().decode(buf));
  } catch {
    return jsonResponse({ error: "Invalid JSON body" }, 400);
  }
  if (!sanitizeRpc(payload)) {
    return jsonResponse({ error: "RPC method or params are not allowed" }, 400);
  }
  const result = await forwardRpc(payload);
  return jsonResponse(result.body, result.status);
}
