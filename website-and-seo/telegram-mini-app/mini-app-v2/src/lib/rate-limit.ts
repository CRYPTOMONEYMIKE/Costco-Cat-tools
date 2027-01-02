type Bucket = { count: number; reset: number };

const buckets = new Map<string, Bucket>();
const MAX_BUCKETS = 10_000;
const PRUNE_EVERY_MS = 30_000;
let lastPrune = 0;

function singleIp(value: string | null): string | null {
  if (!value) return null;
  const trimmed = value.trim();
  if (!trimmed || trimmed.includes(",")) return null;
  return trimmed.slice(0, 80);
}

export function clientIp(request: Request): string {
  const cf = singleIp(request.headers.get("cf-connecting-ip"));
  if (cf) return cf;
  const real = singleIp(request.headers.get("x-real-ip"));
  if (real) return real;
  const forwarded = request.headers.get("x-forwarded-for");
  if (forwarded) {
    const parts = forwarded.split(",").map((part) => part.trim()).filter(Boolean);
    const rightmost = parts[parts.length - 1];
    if (rightmost) return rightmost.slice(0, 80);
  }
  return "unknown";
}

function pruneRateLimits(now: number): void {
  for (const [key, bucket] of buckets) {
    if (now > bucket.reset) buckets.delete(key);
  }
}

function maybePrune(now: number): void {
  if (now - lastPrune < PRUNE_EVERY_MS && buckets.size < MAX_BUCKETS) return;
  lastPrune = now;
  pruneRateLimits(now);
  while (buckets.size >= MAX_BUCKETS) {
    const oldest = buckets.keys().next().value;
    if (oldest === undefined) break;
    buckets.delete(oldest);
  }
}

export function rateLimit(key: string, limit: number, windowMs: number): { ok: boolean; retryAfter: number } {
  const now = Date.now();
  maybePrune(now);
  const current = buckets.get(key);
  if (!current || now > current.reset) {
    if (!buckets.has(key) && buckets.size >= MAX_BUCKETS) {
      pruneRateLimits(now);
      while (buckets.size >= MAX_BUCKETS) {
        const oldest = buckets.keys().next().value;
        if (oldest === undefined) break;
        buckets.delete(oldest);
      }
    }
    buckets.set(key, { count: 1, reset: now + windowMs });
    return { ok: true, retryAfter: 0 };
  }
  if (current.count >= limit) {
    return { ok: false, retryAfter: Math.max(1, Math.ceil((current.reset - now) / 1000)) };
  }
  current.count += 1;
  return { ok: true, retryAfter: 0 };
}

export function rateLimitBucketCount(): number {
  return buckets.size;
}
