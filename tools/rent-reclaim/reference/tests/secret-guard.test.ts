import { describe, expect, it } from "vitest";
import { detectSecret } from "../lib/secret-guard";

const SEED =
  "abandon ability able about above absent absorb abstract absurd abuse access accident";

describe("secret-input guard", () => {
  it("flags a 12-word seed phrase", () => {
    expect(detectSecret(SEED)).toEqual({ secret: true, kind: "seed-phrase" });
  });

  it("flags a 24-word seed phrase", () => {
    const words = `${SEED} ${SEED}`;
    expect(detectSecret(words).kind).toBe("seed-phrase");
  });

  it("flags a JSON keypair array", () => {
    const keypair = JSON.stringify(Array.from({ length: 64 }, (_, i) => i));
    expect(detectSecret(keypair)).toEqual({ secret: true, kind: "json-keypair" });
  });

  it("flags a base58 private key", () => {
    const longKey = "1GMkH3brNXiNNs1tiFZHu4yZSRrzJwxi5wB9bHFtMinfCXNnR1adh8Vo8NTheK4evneedH4qmvjeqcBBNAefgS";
    expect(detectSecret(longKey)).toEqual({ secret: true, kind: "private-key" });
  });

  it("allows a public wallet address", () => {
    expect(detectSecret("4ob5vsWSvoA8CVJX7V5TjZXT9HeHyTeBVTCgtnjVQQrS")).toEqual({
      secret: false,
      kind: null,
    });
  });

  it("allows ordinary sentences", () => {
    expect(detectSecret("please scan my public wallet for empty accounts").secret).toBe(false);
  });
});
