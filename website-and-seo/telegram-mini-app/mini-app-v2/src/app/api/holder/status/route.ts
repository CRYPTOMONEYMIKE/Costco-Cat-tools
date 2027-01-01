import { guardRequest, sourceFail } from "@/lib/api-guard";
import { readCcatBalance, verifyHolderEntitlement } from "@/lib/holder";

export async function POST(request: Request) {
  const guard = guardRequest(request, { bucket: "holder-status", limit: 20 });
  if (!guard.ok) return guard.response;
  let body: { entitlement?: unknown };
  try {
    body = (await request.json()) as { entitlement?: unknown };
  } catch {
    return Response.json({ ok: false, error: "Send a holder entitlement." }, { status: 400, headers: { "cache-control": "no-store" } });
  }
  if (typeof body.entitlement !== "string" || !body.entitlement) {
    return Response.json({ ok: false, holder: false }, { headers: { "cache-control": "no-store" } });
  }
  const verified = verifyHolderEntitlement(body.entitlement, guard.user?.id ?? 0);
  if (!verified) {
    return Response.json({ ok: true, holder: false }, { headers: { "cache-control": "no-store" } });
  }
  try {
    const { holds } = await readCcatBalance(verified.address);
    return Response.json({ ok: true, holder: holds }, { headers: { "cache-control": "no-store" } });
  } catch {
    return sourceFail("Solana RPC did not respond. Holder check is unavailable.");
  }
}
