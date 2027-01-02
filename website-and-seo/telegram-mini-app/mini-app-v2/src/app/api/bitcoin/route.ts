import { guardRequest, sourceFail } from "@/lib/api-guard";
import { loadBitcoin } from "@/lib/sources/load";

export async function GET(request: Request) {
  const guard = guardRequest(request, { bucket: "bitcoin", limit: 30 });
  if (!guard.ok) return guard.response;
  try {
    const data = await loadBitcoin();
    return Response.json({ ok: true, data }, { headers: { "cache-control": "no-store" } });
  } catch {
    return sourceFail();
  }
}
