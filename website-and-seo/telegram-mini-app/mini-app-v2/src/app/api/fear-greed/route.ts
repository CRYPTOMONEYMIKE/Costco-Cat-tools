import { guardRequest, sourceFail } from "@/lib/api-guard";
import { loadFearGreed } from "@/lib/sources/load";

export async function GET(request: Request) {
  const guard = guardRequest(request, { bucket: "fear", limit: 30 });
  if (!guard.ok) return guard.response;
  try {
    const data = await loadFearGreed();
    return Response.json({ ok: true, data }, { headers: { "cache-control": "no-store" } });
  } catch {
    return sourceFail();
  }
}
