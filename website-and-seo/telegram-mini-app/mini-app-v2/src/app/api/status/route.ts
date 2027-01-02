import { guardRequest, sourceFail } from "@/lib/api-guard";
import { loadStatus } from "@/lib/sources/load";

export async function GET(request: Request) {
  const guard = guardRequest(request, { bucket: "status", limit: 20 });
  if (!guard.ok) return guard.response;
  try {
    const data = await loadStatus();
    return Response.json({ ok: true, data }, { headers: { "cache-control": "no-store" } });
  } catch {
    return sourceFail();
  }
}
