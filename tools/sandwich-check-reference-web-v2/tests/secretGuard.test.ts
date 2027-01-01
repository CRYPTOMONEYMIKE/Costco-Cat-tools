import { describe, expect, it } from "vitest";
import nacl from "tweetnacl";
import { encodeBase58 } from "../src/lib/base58";
import { inspectSecretInput } from "../src/lib/secretGuard";
import { validatePublicInput } from "../src/lib/validation";

const SEED =
  "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";

function sampleKeypairBase58(): { secret: string; address: string } {
  const pair = nacl.sign.keyPair.fromSeed(new Uint8Array(32).fill(7));
  const bytes = new Uint8Array(64);
  bytes.set(pair.secretKey);
  return {
    secret: encodeBase58(bytes),
    address: encodeBase58(pair.publicKey),
  };
}

describe("secret-input guard", () => {
  it("rejects a 12-word seed phrase", () => {
    const result = inspectSecretInput(SEED);
    expect(result.blocked).toBe(true);
    if (result.blocked) expect(result.kind).toBe("seed_phrase");
  });

  it("rejects a 24-word seed phrase", () => {
    const phrase = `${SEED} ${SEED}`;
    const result = inspectSecretInput(phrase);
    expect(result.blocked).toBe(true);
  });

  it("rejects a 64-byte JSON keypair", () => {
    const json = JSON.stringify(Array.from({ length: 64 }, (_, i) => i));
    const result = inspectSecretInput(json);
    expect(result.blocked).toBe(true);
    if (result.blocked) expect(result.kind).toBe("json_keypair");
  });

  it("rejects a base58 private key and does not treat it as a public address", () => {
    const { secret } = sampleKeypairBase58();
    const result = inspectSecretInput(secret);
    expect(result.blocked).toBe(true);
    if (result.blocked) expect(result.kind).toBe("private_key");
    const validated = validatePublicInput(secret, "signature");
    expect(validated.ok).toBe(false);
    if (!validated.ok) expect(validated.reason).toBe("secret");
  });

  it("allows a normal public address through the guard", () => {
    const { address } = sampleKeypairBase58();
    expect(inspectSecretInput(address).blocked).toBe(false);
  });
});

