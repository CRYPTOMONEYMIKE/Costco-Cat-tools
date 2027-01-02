import { clientIp, rateLimit } from "./rate-limit";
import { readInitData, telegramConfigured, validateInitData, type TelegramUser } from "./telegram";

export type GuardOk = {
  ok: true;
  user: TelegramUser | null;
  preview: boolean;
};

export type GuardFail = {
  ok: false;
  response: Response;
};

export function jsonError(status: number, error: string, extra?: Record<string, unknown>): Response {
  return Response.json({ ok: false, error, ...extra }, { status, headers: { "cache-control": "no-store" } });
}

export function previewModeAllowed(): boolean {
  return process.env.NODE_ENV !== "production" && process.env.ALLOW_PREVIEW_MODE === "1";
}

export function guardRequest(
  request: Request,
  opts: { limit?: number; windowMs?: number; bucket: string },
): GuardOk | GuardFail {
  const ip = clientIp(request);
  const limit = opts.limit ?? 40;
  const windowMs = opts.windowMs ?? 60_000;
  const limited = rateLimit(`${opts.bucket}:${ip}`, limit, windowMs);
  if (!limited.ok) {
    return {
      ok: false,
      response: jsonError(429, "Too many requests. Wait a moment and try again.", { retryAfter: limited.retryAfter }),
    };
  }

  if (!telegramConfigured()) {
    if (!previewModeAllowed()) {
      return { ok: false, response: jsonError(503, "Telegram check is not configured.") };
    }
    return { ok: true, user: null, preview: true };
  }

  const initData = readInitData(request);
  const checked = validateInitData(initData, process.env.TELEGRAM_BOT_TOKEN!.trim());
  if (!checked.ok) {
    return { ok: false, response: jsonError(401, checked.error) };
  }
  if (checked.user?.id) {
    const userLimited = rateLimit(`user:${opts.bucket}:${checked.user.id}`, limit, windowMs);
    if (!userLimited.ok) {
      return {
        ok: false,
        response: jsonError(429, "Too many requests. Wait a moment and try again.", { retryAfter: userLimited.retryAfter }),
      };
    }
  }
  return { ok: true, user: checked.user, preview: false };
}

export function sourceFail(detail?: string): Response {
  return Response.json(
    {
      ok: false,
      error: "Source unavailable",
      detail: detail ?? "This public data source did not respond. Try again in a minute.",
    },
    { status: 502, headers: { "cache-control": "no-store" } },
  );
}
