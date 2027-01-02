import { describe, expect, it } from "vitest";
import { decodeBase58, encodeBase58 } from "../src/lib/base58";
import {
  extractCandidateAddress,
  guardWalletInput,
  isValidPublicKey,
} from "../src/lib/secretGuard";

const VALID = "GDSgESGNYEJFmYpRecA1yuG8t1rcyJnuwUpMqMztGsk9";

describe("base58 and Solscan URL parsing", () => {
  it("round-trips a 32-byte public key", () => {
    const decoded = decodeBase58(VALID);
    expect(decoded).not.toBeNull();
    expect(decoded?.length).toBe(32);
    expect(encodeBase58(decoded!)).toBe(VALID);
    expect(isValidPublicKey(VALID)).toBe(true);
  });

  it("rejects non-base58 and wrong decoded length", () => {
    expect(isValidPublicKey("not a key")).toBe(false);
    expect(isValidPublicKey("0OIl")).toBe(false);
    expect(isValidPublicKey("11111111111111111111111111111111")).toBe(true);
    expect(isValidPublicKey("abc")).toBe(false);
  });

  it("encodes an all-zero key without an extra leading 1", () => {
    const zeros = new Uint8Array(32);
    expect(encodeBase58(zeros)).toBe("1".repeat(32));
    expect(encodeBase58(zeros)).toHaveLength(32);
    expect(decodeBase58(encodeBase58(zeros))).toEqual(zeros);
  });

  it("extracts a wallet address from a Solscan account URL", () => {
    const url = `https://solscan.io/account/${VALID}`;
    expect(extractCandidateAddress(url)).toBe(VALID);
    const result = guardWalletInput(url);
    expect(result).toEqual({ ok: true, address: VALID });
  });

  it("extracts a wallet address from a Solscan URL with query and www", () => {
    const url = `https://www.solscan.io/account/${VALID}?cluster=mainnet`;
    expect(extractCandidateAddress(url)).toBe(VALID);
    expect(guardWalletInput(url).ok).toBe(true);
  });

  it("does not treat a Solscan transaction URL as a wallet address", () => {
    const result = guardWalletInput(
      "https://solscan.io/tx/67CGCYKTsfz7RHwixLAPS8uTuEKoGpnuR8eCYih6a6bmwA42uDAdVKeXHAfbqt6X4bHKHB8v9VbQtLKFPBHxZYpV",
    );
    expect(result.ok).toBe(false);
  });
});
