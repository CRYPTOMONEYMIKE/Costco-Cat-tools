import { describe, expect, it } from "vitest";
import { inspectWalletInput, isSolanaPublicKey } from "../src/guard";

const PUBLIC_WALLET = "HYbxGkNvEwvZ14RzJHPB9h3dWfXjxwAEhkyzJRHx1hBf";
const SEED_12 =
  "abandon ability able about above absent absorb abstract absurd abuse access accident";
const SEED_24 =
  "abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid acoustic acquire across act action actor actress actual";

describe("Secret-Input Guard", () => {
  it("accepts a public Solana wallet", () => {
    expect(isSolanaPublicKey(PUBLIC_WALLET)).toBe(true);
    expect(inspectWalletInput(PUBLIC_WALLET)).toEqual({ ok: true, wallet: PUBLIC_WALLET });
  });

  it("blocks 12- and 24-word seed phrases before any network request", () => {
    for (const phrase of [SEED_12, SEED_24]) {
      const result = inspectWalletInput(phrase);
      expect(result.ok).toBe(false);
      if (!result.ok) {
        expect(result.blockedSecret).toBe(true);
        expect(result.reason.toLowerCase()).toContain("seed phrase");
      }
    }
  });

  it("blocks numbered seed phrase variants", () => {
    const dashed = SEED_12.split(" ")
      .map((word, index) => `${index + 1}- ${word}`)
      .join(" ");
    const colon = SEED_12.split(" ")
      .map((word, index) => `${index + 1}: ${word}`)
      .join("\n");
    for (const phrase of [dashed, colon]) {
      const result = inspectWalletInput(phrase);
      expect(result.ok).toBe(false);
      if (!result.ok) expect(result.blockedSecret).toBe(true);
    }
  });

  it("blocks 64- and 128-char hex keys with or without 0x", () => {
    const hex64 = "a".repeat(64);
    const hex128 = "b".repeat(128);
    for (const key of [hex64, `0x${hex64}`, hex128, `0x${hex128}`]) {
      const result = inspectWalletInput(key);
      expect(result.ok).toBe(false);
      if (!result.ok) {
        expect(result.blockedSecret).toBe(true);
        expect(result.reason.toLowerCase()).toContain("hex private key");
      }
    }
  });

  it("blocks JSON byte-array keypairs", () => {
    const bytes = Array.from({ length: 64 }, (_, i) => i);
    const result = inspectWalletInput(JSON.stringify(bytes));
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.blockedSecret).toBe(true);
  });

  it("blocks long base58 private keys", () => {
    const secret = "1".repeat(32) + "2".repeat(56);
    const result = inspectWalletInput(secret);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.blockedSecret).toBe(true);
  });
});

