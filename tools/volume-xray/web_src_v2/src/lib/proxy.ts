const buckets = new Map<string, { count: number; resetAt: number }>();

export const PROXY_WINDOW_MS = 60_000;
export const PROXY_MAX_REQUESTS = 40;
export const DEX_MAX_BYTES = 2_000_000;
export const TRADES_MAX_BYTES = 4_000_000;

export function clientKey(request: Request): string {
  const forwarded = request.headers.get("x-forwarded-for");
  if (forwarded) return forwarded.split(",")[0]?.trim() || "unknown";
  return request.headers.get("x-real-ip") || "unknown";
}

export function rateLimit(
  key: string,
  now = Date.now(),
  max = PROXY_MAX_REQUESTS,
  windowMs = PROXY_WINDOW_MS,
): { ok: boolean; remaining: number; retryAfterSec: number } {
  const current = buckets.get(key);
  if (!current || now >= current.resetAt) {
    buckets.set(key, { count: 1, resetAt: now + windowMs });
    return { ok: true, remaining: max - 1, retryAfterSec: Math.ceil(windowMs / 1000) };
  }
  if (current.count >= max) {
    return {
      ok: false,
      remaining: 0,
      retryAfterSec: Math.max(1, Math.ceil((current.resetAt - now) / 1000)),
    };
  }
  current.count += 1;
  return { ok: true, remaining: max - current.count, retryAfterSec: Math.ceil((current.resetAt - now) / 1000) };
}

export function resetRateLimitForTests(): void {
  buckets.clear();
}

export function parseCappedJson(text: string, maxBytes: number): { ok: true; value: unknown } | { ok: false; error: string } {
  if (text.length > maxBytes) return { ok: false, error: "Upstream response too large." };
  try {
    return { ok: true, value: JSON.parse(text) as unknown };
  } catch {
    return { ok: false, error: "Upstream returned malformed JSON." };
  }
}
