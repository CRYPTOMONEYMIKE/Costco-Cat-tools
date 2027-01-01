import { appDomain } from "@/lib/app-domain";
import { guardRequest } from "@/lib/api-guard";
import { issueChallenge } from "@/lib/holder";
import { isSolanaAddress } from "@/lib/solana-address";

export async function POST(request: Request) {
  const guard = guardRequest(request, { bucket: "challenge", limit: 15 });
  if (!guard.ok) return guard.response;
  if (!guard.preview && !guard.user) {
    return Response.json({ ok: false, error: "Telegram user is missing." }, { status: 401, headers: { "cache-control": "no-store" } });
  }
  let body: { address?: unknown };
  try {
    body = (await request.json()) as { address?: unknown };
  } catch {
    return Response.json({ ok: false, error: "Send a Solana wallet address." }, { status: 400, headers: { "cache-control": "no-store" } });
  }
  if (typeof body.address !== "string" || !isSolanaAddress(body.address)) {
    return Response.json({ ok: false, error: "That Solana address is not valid." }, { status: 400, headers: { "cache-control": "no-store" } });
  }
  const challenge = issueChallenge(body.address, appDomain(request), guard.user?.id ?? 0);
  return Response.json({ ok: true, ...challenge }, { headers: { "cache-control": "no-store" } });
}
