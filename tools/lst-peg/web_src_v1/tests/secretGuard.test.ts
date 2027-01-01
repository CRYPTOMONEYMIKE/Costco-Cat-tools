import { describe, expect, it } from "vitest";
import { encodeBase58 } from "../src/lib/base58";
import { inspectSecretInput } from "../src/lib/secretGuard";
import { inspectCustomAddress } from "../src/lib/inspect";

const TWELVE =
  "abandon ability able about above absent absorb abstract absurd abuse access accident";
const NUMBERED_DASH = Array.from({ length: 12 }, (_, i) => `${i + 1}- abandon`).join(" ");
const NUMBERED_COLON = Array.from({ length: 12 }, (_, i) => `${i + 1}: abandon`).join("\n");

describe("Secret-Input Guard", () => {
  it("rejects 12 to 24 word seed phrases", () => {
    expect(inspectSecretInput(TWELVE).blocked).toBe(true);
    const twentyFour = `${TWELVE} ${TWELVE}`;
    expect(inspectSecretInput(twentyFour).blocked).toBe(true);
  });

  it("rejects numbered seed phrase variants", () => {
    expect(inspectSecretInput(NUMBERED_DASH).blocked).toBe(true);
    expect(inspectSecretInput(NUMBERED_COLON).blocked).toBe(true);
  });

  it("rejects private keys before any lookup", async () => {
    const secret = encodeBase58(new Uint8Array(64).fill(7));
    expect(inspectSecretInput(secret).blocked).toBe(true);
    expect(inspectSecretInput("11".repeat(32)).blocked).toBe(true);
    expect(inspectSecretInput(JSON.stringify(Array.from({ length: 64 }, () => 1))).blocked).toBe(true);
    await expect(inspectCustomAddress(TWELVE)).rejects.toThrow(/seed phrase/i);
  });

  it("allows a public mint or pool address", () => {
    expect(inspectSecretInput("J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn").blocked).toBe(false);
    expect(inspectSecretInput("Jito4APyf642JPZPx3hGc6WWJ8zPKtRbRs4P815Awbb").blocked).toBe(false);
  });
});


