import { describe, expect, it } from "vitest";
import {
  BASE58_REGEX,
  CA_REGEX,
  isSolanaSecretKey,
  isValidSolanaCa,
  isWifPrivateKey,
  SOLANA_SECRET_KEY_REGEX,
  WIF_REGEX,
} from "../src/lib/base58";
import { HEALTHY_DEMO_MINT, HIGH_RISK_DEMO_MINT, THIN_DEMO_MINT } from "../src/lib/demos";
import { validateScanInput } from "../src/lib/validate";

const USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v";

describe("base58 contract validation", () => {
  it("accepts a real 32-byte Solana mint and the fictional demo mints", () => {
    expect(CA_REGEX.test(USDC)).toBe(true);
    expect(isValidSolanaCa(USDC)).toBe(true);
    expect(isValidSolanaCa(HEALTHY_DEMO_MINT)).toBe(true);
    expect(isValidSolanaCa(THIN_DEMO_MINT)).toBe(true);
    expect(isValidSolanaCa(HIGH_RISK_DEMO_MINT)).toBe(true);
  });

  it("rejects empty, short, long, and non-base58 values before any lookup", () => {
    expect(isValidSolanaCa("")).toBe(false);
    expect(isValidSolanaCa("not-a-mint")).toBe(false);
    expect(isValidSolanaCa("0OIl1111111111111111111111111111111")).toBe(false);
    expect(isValidSolanaCa(`${USDC}Z`)).toBe(false);
    expect(validateScanInput("hello").ok).toBe(false);
    expect(validateScanInput("").ok).toBe(false);
  });

  it("enforces the strict 32-44 character base58 regex", () => {
    expect(CA_REGEX.test("1".repeat(31))).toBe(false);
    expect(CA_REGEX.test("1".repeat(45))).toBe(false);
    expect(validateScanInput("1".repeat(31)).ok).toBe(false);
  });

  it("uses cleaned base58 regexes for WIF and 64-byte secret keys", () => {
    const wif = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ";
    expect(WIF_REGEX.test(wif)).toBe(true);
    expect(isWifPrivateKey(wif)).toBe(true);
    expect(BASE58_REGEX.test(USDC)).toBe(true);
    expect(BASE58_REGEX.test("0OIl")).toBe(false);
    expect(SOLANA_SECRET_KEY_REGEX.test("1".repeat(79))).toBe(false);
    expect(SOLANA_SECRET_KEY_REGEX.test("1".repeat(80))).toBe(true);
    expect(SOLANA_SECRET_KEY_REGEX.test("1".repeat(91))).toBe(false);
    expect(isSolanaSecretKey("1".repeat(80))).toBe(false);
    expect(CA_REGEX.test("1".repeat(80))).toBe(false);
  });
});
