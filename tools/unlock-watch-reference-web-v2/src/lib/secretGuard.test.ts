import { describe, expect, it, vi } from "vitest";
import { analyzeMint } from "./analyze";
import { encodeBase58 } from "./base58";
import { inspectSecretInput } from "./secretGuard";

const SEED =
  "abandon ability able about above absent absorb abstract absurd abuse access accident";

describe("secret-input guard", () => {
  it("rejects a 12-word seed phrase", () => {
    const result = inspectSecretInput(SEED);
    expect(result.secret).toBe(true);
    expect(result.message).toMatch(/never paste/i);
  });

  it("rejects a 24-word seed phrase", () => {
    const words = `${SEED} ${SEED}`;
    expect(inspectSecretInput(words).secret).toBe(true);
  });

  it("rejects a 64-byte JSON keypair array", () => {
    const bytes = Array.from({ length: 64 }, (_, index) => index);
    expect(inspectSecretInput(JSON.stringify(bytes)).secret).toBe(true);
  });

  it("rejects a JSON object that carries a secretKey array", () => {
    const secretKey = Array.from({ length: 64 }, () => 7);
    expect(inspectSecretInput(JSON.stringify({ secretKey })).secret).toBe(true);
  });

  it("rejects a base58 private key that decodes to 64 bytes", () => {
    const secret = encodeBase58(Uint8Array.from({ length: 64 }, (_, i) => i + 1));
    expect(secret.length).toBeGreaterThanOrEqual(80);
    expect(inspectSecretInput(secret).secret).toBe(true);
  });

  it("does not treat a normal mint address as a secret", () => {
    expect(
      inspectSecretInput("JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN").secret,
    ).toBe(false);
  });

  it("makes zero network calls when a secret is submitted", async () => {
    const fetchImpl = vi.fn();
    const result = await analyzeMint(SEED, {
      signal: new AbortController().signal,
      fetchImpl: fetchImpl as unknown as typeof fetch,
    });
    expect(result.status).toBe("blocked");
    expect(fetchImpl).not.toHaveBeenCalled();
  });
});

