import { createHmac, timingSafeEqual } from "node:crypto";

export type TelegramUser = {
  id: number;
  firstName: string;
  username?: string;
};

export type InitDataResult =
  | { ok: true; user: TelegramUser | null; authDate: number }
  | { ok: false; error: string };

const MAX_AGE_SEC = 60 * 60 * 24;

export function botToken(): string {
  return process.env.TELEGRAM_BOT_TOKEN?.trim() ?? "";
}

export function telegramConfigured(): boolean {
  return botToken().length > 0;
}

export function validateInitData(initData: string, token: string, nowSec = Math.floor(Date.now() / 1000)): InitDataResult {
  if (!token) return { ok: false, error: "Telegram check is not configured." };
  if (!initData || initData.length > 4096) return { ok: false, error: "Open this app from Telegram." };

  const params = new URLSearchParams(initData);
  const hash = params.get("hash");
  if (!hash || !/^[0-9a-f]{64}$/i.test(hash)) return { ok: false, error: "Telegram data is missing a valid hash." };

  const pairs: string[] = [];
  for (const [key, value] of params.entries()) {
    if (key === "hash") continue;
    pairs.push(`${key}=${value}`);
  }
  pairs.sort();
  const dataCheckString = pairs.join("\n");
  const secret = createHmac("sha256", "WebAppData").update(token).digest();
  const expected = createHmac("sha256", secret).update(dataCheckString).digest("hex");

  const a = Buffer.from(expected, "hex");
  const b = Buffer.from(hash, "hex");
  if (a.length !== b.length || !timingSafeEqual(a, b)) {
    return { ok: false, error: "Telegram data could not be verified." };
  }

  const authDate = Number(params.get("auth_date"));
  if (!Number.isFinite(authDate) || authDate <= 0) {
    return { ok: false, error: "Telegram data is missing a time." };
  }
  if (authDate > nowSec + 60) return { ok: false, error: "Telegram data is dated in the future." };
  if (nowSec - authDate > MAX_AGE_SEC) return { ok: false, error: "Telegram data is too old. Reopen the app." };

  let user: TelegramUser | null = null;
  const rawUser = params.get("user");
  if (rawUser) {
    try {
      const parsed = JSON.parse(rawUser) as { id?: unknown; first_name?: unknown; username?: unknown };
      if (typeof parsed.id === "number" && typeof parsed.first_name === "string") {
        user = {
          id: parsed.id,
          firstName: parsed.first_name.slice(0, 64),
          username: typeof parsed.username === "string" ? parsed.username.slice(0, 64) : undefined,
        };
      }
    } catch {
      return { ok: false, error: "Telegram user data is not valid." };
    }
  }

  return { ok: true, user, authDate };
}

export function readInitData(request: Request): string {
  const header = request.headers.get("authorization") ?? "";
  if (header.toLowerCase().startsWith("tma ")) return header.slice(4).trim();
  return request.headers.get("x-telegram-init-data")?.trim() ?? "";
}
