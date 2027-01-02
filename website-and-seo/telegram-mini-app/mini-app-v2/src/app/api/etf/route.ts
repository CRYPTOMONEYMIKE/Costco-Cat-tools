import { guardRequest, sourceFail } from "@/lib/api-guard";
import { loadEtf } from "@/lib/sources/load";

export async function GET(request: Request) {
  const guard = guardRequest(request, { bucket: "etf", limit: 15 });
  if (!guard.ok) return guard.response;
  try {
    const data = await loadEtf();
    return Response.json({ ok: true, data }, { headers: { "cache-control": "no-store" } });
  } catch {
    return sourceFail("Farside Investors did not respond. ETF flows are hidden until the source is back.");
  }
}
