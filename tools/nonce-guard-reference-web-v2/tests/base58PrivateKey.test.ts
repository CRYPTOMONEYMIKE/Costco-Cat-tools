import { describe, expect, it } from "vitest";
import { encodeBase58 } from "../src/lib/base58";
import { guardWalletInput } from "../src/lib/secretGuard";

describe("64-byte private key rejection", () => {
  it("rejects a base58 string that decodes to 64 bytes", () => {
    const secret = new Uint8Array(64);
    for (let i = 0; i < 64; i += 1) secret[i] = (i * 7 + 3) & 0xff;
    const encoded = encodeBase58(secret);
    expect(encoded.length).toBeGreaterThanOrEqual(87);
    expect(encoded.length).toBeLessThanOrEqual(88);
    const result = guardWalletInput(encoded);
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.kind).toBe("private-key");
      expect(result.message.toLowerCase()).toContain("private key");
    }
  });
});
