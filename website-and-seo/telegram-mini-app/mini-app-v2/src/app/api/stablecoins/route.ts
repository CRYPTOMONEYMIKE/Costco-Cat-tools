import { guardRequest, sourceFail } from "@/lib/api-guard";
import { loadStablecoins } from "@/lib/sources/load";

export async function GET(request: Request) {
  const guard = guardRequest(request, { bucket: "stables", limit: 20 });
  if (!guard.ok) return guard.response;
  try {
    const data = await loadStablecoins();
    return Response.json({ ok: true, data }, { headers: { "cache-control": "no-store" } });
  } catch {
    return sourceFail();
  }
}
