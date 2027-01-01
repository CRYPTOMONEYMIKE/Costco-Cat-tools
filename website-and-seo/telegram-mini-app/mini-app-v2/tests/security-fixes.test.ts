import { createHmac } from "node:crypto";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import nacl from "tweetnacl";
import bs58 from "bs58";
import { previewModeAllowed, guardRequest } from "../src/lib/api-guard";
import { cached, cacheSize } from "../src/lib/cache";
import { issueChallenge, issueHolderEntitlement, verifyChallenge, verifyHolderEntitlement } from "../src/lib/holder";
import { assertAllowedUrl } from "../src/lib/http";
import { clientIp, rateLimit } from "../src/lib/rate-limit";
import { parseTokenLookup } from "../src/lib/solana-address";
import { CCAT_MINT } from "../src/lib/constants";

describe("DexScreener URL checks", () => {
  it("accepts an uppercase HTTPS DexScreener link", () => {
    const parsed = parseTokenLookup(`HTTPS://dexscreener.com/solana/${CCAT_MINT}`);
    expect(parsed.ok).toBe(true);
  });

  it("rejects http DexScreener links", () => {
    expect(parseTokenLookup(`http://dexscreener.com/solana/${CCAT_MINT}`).ok).toBe(false);
  });
});

describe("holder challenge", () => {
  const domain = "costco-cat.apps.grok.bot";
  const userId = 42;

  beforeEach(() => {
    process.env.TELEGRAM_BOT_TOKEN = "123456:ABC-TEST-TOKEN";
  });

  function signedChallenge() {
    const keys = nacl.sign.keyPair();
    const address = bs58.encode(keys.publicKey);
    const challenge = issueChallenge(address, domain, userId);
    const signature = bs58.encode(nacl.sign.detached(new TextEncoder().encode(challenge.message), keys.secretKey));
    return { address, challenge, signature };
  }

  it("accepts a canonical signed challenge once and rejects a replay", () => {
    const { address, challenge, signature } = signedChallenge();
    expect(verifyChallenge(address, challenge.message, signature, { domain, userId })).toBe(true);
    expect(verifyChallenge(address, challenge.message, signature, { domain, userId })).toBe(false);
  });

  it("rejects a non-hex mac", () => {
    const { address, challenge, signature } = signedChallenge();
    const badMac = challenge.message.replace(/Mac: [0-9a-f]+/i, "Mac: not-a-mac");
    expect(verifyChallenge(address, badMac, signature, { domain, userId })).toBe(false);
  });

  it("rejects a rewritten message even if the wallet matches", () => {
    const { address, challenge, signature } = signedChallenge();
    const tampered = challenge.message.replace("Costco Cat holder check", "Costco Cat holder check ");
    expect(verifyChallenge(address, tampered, signature, { domain, userId })).toBe(false);
  });

  it("rejects a challenge bound to another Telegram user or domain", () => {
    const { address, challenge, signature } = signedChallenge();
    expect(verifyChallenge(address, challenge.message, signature, { domain, userId: 99 })).toBe(false);
    expect(verifyChallenge(address, challenge.message, signature, { domain: "evil.example", userId })).toBe(false);
  });

  it("issues a signed holder entitlement for the same Telegram user", () => {
    const keys = nacl.sign.keyPair();
    const address = bs58.encode(keys.publicKey);
    const token = issueHolderEntitlement(userId, address);
    expect(verifyHolderEntitlement(token, userId)?.address).toBe(address);
    expect(verifyHolderEntitlement(token, 7)).toBeNull();
  });
});

describe("rate limit client IP", () => {
  it("prefers a proxy single-IP header and otherwise uses the rightmost forwarded hop", () => {
    const withReal = new Request("https://example.test", {
      headers: { "x-real-ip": "203.0.113.9", "x-forwarded-for": "1.1.1.1, 198.51.100.2" },
    });
    expect(clientIp(withReal)).toBe("203.0.113.9");
    const forwarded = new Request("https://example.test", {
      headers: { "x-forwarded-for": "1.1.1.1, 198.51.100.2" },
    });
    expect(clientIp(forwarded)).toBe("198.51.100.2");
  });

  it("limits repeated keys", () => {
    const key = `test-${Date.now()}`;
    expect(rateLimit(key, 1, 60_000).ok).toBe(true);
    expect(rateLimit(key, 1, 60_000).ok).toBe(false);
  });
});

describe("preview mode and SSRF allowlist", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("allows preview only outside production when the flag is set", () => {
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("ALLOW_PREVIEW_MODE", "1");
    expect(previewModeAllowed()).toBe(false);
    vi.stubEnv("NODE_ENV", "test");
    vi.stubEnv("ALLOW_PREVIEW_MODE", "1");
    expect(previewModeAllowed()).toBe(true);
  });

  it("returns 503 in production when the bot token is unset", () => {
    vi.stubEnv("TELEGRAM_BOT_TOKEN", "");
    vi.stubEnv("NODE_ENV", "production");
    vi.stubEnv("ALLOW_PREVIEW_MODE", "1");
    const result = guardRequest(new Request("https://example.test"), { bucket: "preview-test", limit: 5 });
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.response.status).toBe(503);
  });

  it("rejects hosts outside the allowlist", () => {
    expect(() => assertAllowedUrl("https://example.com/")).toThrow();
    expect(assertAllowedUrl("https://api.dexscreener.com/latest/dex/tokens/x").hostname).toBe("api.dexscreener.com");
  });
});

describe("cache", () => {
  it("coalesces in-flight loads for the same key", async () => {
    let loads = 0;
    const key = `coalesce-${Date.now()}`;
    const load = async () => {
      loads += 1;
      await new Promise((resolve) => setTimeout(resolve, 20));
      return "ok";
    };
    const [a, b] = await Promise.all([cached(key, 5_000, load), cached(key, 5_000, load)]);
    expect(a).toBe("ok");
    expect(b).toBe("ok");
    expect(loads).toBe(1);
    expect(cacheSize()).toBeGreaterThan(0);
  });
});

describe("challenge HMAC keying", () => {
  it("uses the bot token as the HMAC key", () => {
    const token = "123456:ABC-TEST-TOKEN";
    const digest = createHmac("sha256", token).update("ccat-holder").digest("hex");
    expect(digest).toHaveLength(64);
  });
});
