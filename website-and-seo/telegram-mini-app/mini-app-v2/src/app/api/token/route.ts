import { guardRequest, sourceFail } from "@/lib/api-guard";
import { loadTokenCheck } from "@/lib/sources/load";

export async function POST(request: Request) {
  const guard = guardRequest(request, { bucket: "token", limit: 20 });
  if (!guard.ok) return guard.response;
  let body: { query?: unknown };
  try {
    body = (await request.json()) as { query?: unknown };
  } catch {
    return Response.json({ ok: false, error: "Send a contract address or DexScreener link." }, { status: 400 });
  }
  if (typeof body.query !== "string") {
    return Response.json({ ok: false, error: "Send a contract address or DexScreener link." }, { status: 400 });
  }
  try {
    const result = await loadTokenCheck(body.query);
    if (!result.ok) {
      return Response.json({ ok: false, error: result.error }, { status: result.status });
    }
    return Response.json({ ok: true, check: result.check }, { headers: { "cache-control": "no-store" } });
  } catch {
    return sourceFail();
  }
}
