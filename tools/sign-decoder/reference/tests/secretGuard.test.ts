import nacl from "tweetnacl";
import { describe, expect, it } from "vitest";
import { encodeBase58 } from "../src/lib/base58";
import { encodeBase64 } from "../src/lib/base64";
import { classifyUserInput } from "../src/lib/input";
import {
  inspectSecretInput,
  isSolanaSecretKey,
  SECRET_WARNING,
} from "../src/lib/secretGuard";

const SEED_12 =
  "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const SEED_24 =
  "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon art";

describe("secret-input guard", () => {
  it("blocks a 12-word seed phrase", () => {
    const hit = inspectSecretInput(SEED_12);
    expect(hit.blocked).toBe(true);
    if (hit.blocked) {
      expect(hit.kind).toBe("seed-phrase");
      expect(hit.warning).toBe(SECRET_WARNING);
    }
    expect(classifyUserInput(SEED_12).type).toBe("secret");
  });

  it("blocks a 24-word seed phrase", () => {
    const hit = inspectSecretInput(SEED_24);
    expect(hit.blocked).toBe(true);
    if (hit.blocked) expect(hit.kind).toBe("seed-phrase");
  });

  it("blocks a 64-byte JSON keypair array", () => {
    const pair = nacl.sign.keyPair();
    const json = JSON.stringify(Array.from(pair.secretKey));
    const hit = inspectSecretInput(json);
    expect(hit.blocked).toBe(true);
    if (hit.blocked) expect(hit.kind).toBe("json-keypair");
    expect(classifyUserInput(json).type).toBe("secret");
  });

  it("blocks a base58 Solana secret key and does not treat it as a signature", () => {
    const pair = nacl.sign.keyPair();
    expect(isSolanaSecretKey(pair.secretKey)).toBe(true);
    const encoded = encodeBase58(pair.secretKey);
    expect(encoded.length).toBeGreaterThan(80);
    const hit = inspectSecretInput(encoded);
    expect(hit.blocked).toBe(true);
    if (hit.blocked) expect(hit.kind).toBe("base58-secret");
    expect(classifyUserInput(encoded).type).toBe("secret");
  });

  it("blocks a base64 secret key", () => {
    const pair = nacl.sign.keyPair();
    const encoded = encodeBase64(pair.secretKey);
    const hit = inspectSecretInput(encoded);
    expect(hit.blocked).toBe(true);
    if (hit.blocked) expect(hit.kind).toBe("base64-secret");
  });

  it("allows a 64-byte transaction signature that is not a secret key", () => {
    const signature = new Uint8Array(64);
    signature[0] = 9;
    signature[63] = 7;
    expect(isSolanaSecretKey(signature)).toBe(false);
    const encoded = encodeBase58(signature);
    expect(inspectSecretInput(encoded).blocked).toBe(false);
    expect(classifyUserInput(encoded)).toEqual({ type: "signature", signature: encoded });
  });
});
