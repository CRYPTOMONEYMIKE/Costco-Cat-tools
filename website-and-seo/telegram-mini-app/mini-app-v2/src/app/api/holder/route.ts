import { appDomain } from "@/lib/app-domain";
import { guardRequest, sourceFail } from "@/lib/api-guard";
import { issueHolderEntitlement, readCcatBalance, verifyChallenge } from "@/lib/holder";
import { isSolanaAddress } from "@/lib/solana-address";

export async function POST(request: Request) {
  const guard = guardRequest(request, { bucket: "holder", limit: 15 });
  if (!guard.ok) return guard.response;
  let body: { address?: unknown; message?: unknown; signature?: unknown };
  try {
    body = (await request.json()) as { address?: unknown; message?: unknown; signature?: unknown };
  } catch {
    return Response.json({ ok: false, error: "Send a Solana wallet address." }, { status: 400, headers: { "cache-control": "no-store" } });
  }
  if (typeof body.address !== "string" || !isSolanaAddress(body.address)) {
    return Response.json({ ok: false, error: "That Solana address is not valid." }, { status: 400, headers: { "cache-control": "no-store" } });
  }

  const hasMessage = typeof body.message === "string";
  const hasSignature = typeof body.signature === "string";
  if (hasMessage !== hasSignature) {
    return Response.json(
      { ok: false, error: "Send both the signed message and the signature." },
      { status: 400, headers: { "cache-control": "no-store" } },
    );
  }

  let proven = false;
  if (hasMessage && hasSignature) {
    if (!guard.preview && !guard.user) {
      return Response.json({ ok: false, error: "Telegram user is missing." }, { status: 401, headers: { "cache-control": "no-store" } });
    }
    proven = verifyChallenge(body.address, body.message as string, body.signature as string, {
      domain: appDomain(request),
      userId: guard.user?.id ?? 0,
    });
    if (!proven) {
      return Response.json({ ok: false, error: "Wallet signature did not match. Try connect again." }, { status: 401, headers: { "cache-control": "no-store" } });
    }
  }

  try {
    const { balance, holds } = await readCcatBalance(body.address);
    const holder = proven && holds;
    const entitlement = holder ? issueHolderEntitlement(guard.user?.id ?? 0, body.address) : null;
    return Response.json(
      {
        ok: true,
        address: body.address,
        balance,
        proven,
        holder,
        entitlement,
        plain: holder
          ? "Holder badge unlocked."
          : proven
            ? "This wallet holds no $CCAT right now."
            : "Balance checked. Sign a message to prove this wallet is yours.",
      },
      { headers: { "cache-control": "no-store" } },
    );
  } catch {
    return sourceFail("Solana RPC did not respond. Holder check is unavailable.");
  }
}
