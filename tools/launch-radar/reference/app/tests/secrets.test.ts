import { describe, expect, it, vi } from "vitest";
import { scanContract } from "../src/lib/dexscreener";
import { looksLikeWalletSecret, STOP_MESSAGE } from "../src/lib/secrets";
import { validateScanInput } from "../src/lib/validate";

const SEED =
  "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const HEX_KEY = "a".repeat(64);
const HEX_128_KEY = "b".repeat(128);
const JSON_KEYPAIR = `[${Array.from({ length: 64 }, (_, i) => i).join(",")}]`;
const WIF = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ";

describe("STOP guard", () => {
  it("detects 12-word seed phrases, 64-hex keys, JSON keypairs, and WIF keys", () => {
    expect(looksLikeWalletSecret(SEED)).toBe(true);
    expect(looksLikeWalletSecret(HEX_KEY)).toBe(true);
    expect(looksLikeWalletSecret(`0x${HEX_KEY}`)).toBe(true);
    expect(looksLikeWalletSecret(JSON_KEYPAIR)).toBe(true);
    expect(looksLikeWalletSecret("[12,34,56]")).toBe(false);
    expect(looksLikeWalletSecret(WIF)).toBe(true);
  });

  it("detects 128-hex 64-byte Solana secret keys and ignores shorter hex", () => {
    expect(looksLikeWalletSecret(HEX_128_KEY)).toBe(true);
    expect(looksLikeWalletSecret(`0x${HEX_128_KEY}`)).toBe(true);
    expect(looksLikeWalletSecret(`prefix ${HEX_128_KEY} suffix`)).toBe(true);
    expect(looksLikeWalletSecret("c".repeat(63))).toBe(false);
    expect(looksLikeWalletSecret("d".repeat(127))).toBe(false);
    expect(looksLikeWalletSecret("e".repeat(129))).toBe(false);
    const stopped = validateScanInput(HEX_128_KEY);
    expect(stopped.ok).toBe(false);
    if (!stopped.ok) expect(stopped.stopped).toBe(true);
  });

  it("returns the STOP message and never treats secrets as a contract", () => {
    expect(validateScanInput(SEED)).toEqual({ ok: false, error: STOP_MESSAGE, stopped: true });
    const hex = validateScanInput(HEX_KEY);
    const json = validateScanInput(JSON_KEYPAIR);
    expect(hex.ok).toBe(false);
    expect(json.ok).toBe(false);
    if (!hex.ok) expect(hex.stopped).toBe(true);
    if (!json.ok) expect(json.stopped).toBe(true);
  });

  it("sends zero network requests when a secret is pasted", async () => {
    const fetchImpl = vi.fn();
    const result = await scanContract(SEED, { fetchImpl: fetchImpl as unknown as typeof fetch });
    expect(fetchImpl).not.toHaveBeenCalled();
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.stopped).toBe(true);
      expect(result.error).toBe(STOP_MESSAGE);
    }
  });

  it("sends zero network requests when a 128-hex secret is pasted", async () => {
    const fetchImpl = vi.fn();
    const result = await scanContract(HEX_128_KEY, { fetchImpl: fetchImpl as unknown as typeof fetch });
    expect(fetchImpl).not.toHaveBeenCalled();
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.stopped).toBe(true);
  });
});
