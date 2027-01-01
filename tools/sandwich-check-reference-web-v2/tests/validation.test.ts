import { describe, expect, it } from "vitest";
import nacl from "tweetnacl";
import { encodeBase58 } from "../src/lib/base58";
import { isSolanaAddress, isSolanaSignature, validatePublicInput } from "../src/lib/validation";

describe("base58 validation", () => {
  it("accepts a 32-byte public address", () => {
    const pair = nacl.sign.keyPair.fromSeed(new Uint8Array(32).fill(3));
    const address = encodeBase58(pair.publicKey);
    expect(isSolanaAddress(address)).toBe(true);
    expect(validatePublicInput(address, "address").ok).toBe(true);
  });

  it("rejects truncated or non-base58 addresses", () => {
    expect(isSolanaAddress("not-an-address")).toBe(false);
    expect(isSolanaAddress("abc")).toBe(false);
    expect(validatePublicInput("0OIl", "address").ok).toBe(false);
  });

  it("accepts a 64-byte transaction signature that is not a keypair", () => {
    const signatureBytes = new Uint8Array(64).fill(9);
    const signature = encodeBase58(signatureBytes);
    expect(isSolanaSignature(signature)).toBe(true);
    expect(validatePublicInput(signature, "signature").ok).toBe(true);
  });

  it("rejects a 32-byte address when a signature is required", () => {
    const pair = nacl.sign.keyPair.fromSeed(new Uint8Array(32).fill(4));
    const address = encodeBase58(pair.publicKey);
    expect(isSolanaSignature(address)).toBe(false);
    expect(validatePublicInput(address, "signature").ok).toBe(false);
  });
});

