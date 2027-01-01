import { guardRequest, sourceFail } from "@/lib/api-guard";
import { loadChains } from "@/lib/sources/load";

export async function GET(request: Request) {
  const guard = guardRequest(request, { bucket: "chains", limit: 15 });
  if (!guard.ok) return guard.response;
  try {
    const data = await loadChains();
    return Response.json({ ok: true, data }, { headers: { "cache-control": "no-store" } });
  } catch {
    return sourceFail();
  }
}
