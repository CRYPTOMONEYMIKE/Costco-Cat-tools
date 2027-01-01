import { guardRequest } from "@/lib/api-guard";
import { loadRedFlags } from "@/lib/redflags";

export async function GET(request: Request) {
  const guard = guardRequest(request, { bucket: "redflags", limit: 30 });
  if (!guard.ok) return guard.response;
  return Response.json({ ok: true, data: loadRedFlags() }, { headers: { "cache-control": "no-store" } });
}
