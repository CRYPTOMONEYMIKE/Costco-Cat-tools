import { guardRequest } from "@/lib/api-guard";
import { telegramConfigured } from "@/lib/telegram";

export async function POST(request: Request) {
  const guard = guardRequest(request, { bucket: "session", limit: 30 });
  if (!guard.ok) return guard.response;
  return Response.json(
    {
      ok: true,
      preview: guard.preview,
      telegramConfigured: telegramConfigured(),
      user: guard.user ? { firstName: guard.user.firstName, username: guard.user.username ?? null } : null,
    },
    { headers: { "cache-control": "no-store" } },
  );
}
