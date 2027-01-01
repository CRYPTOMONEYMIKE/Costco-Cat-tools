import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { detectSecretMaterial, detectWalletInput } from "../lib/detect";

describe("address detection", () => {
  it("detects a 0x EVM address", () => {
    const result = detectWalletInput("0xD8dA6BF26964aF9D7eEd9e03E53415D37aA96045");
    assert.equal(result.blocked, false);
    if (!result.blocked) {
      assert.equal(result.kind, "evm");
      assert.equal(result.address, "0xd8da6bf26964af9d7eed9e03e53415d37aa96045");
    }
  });

  it("detects a Solana base58 public key", () => {
    const result = detectWalletInput("BF89zRH4MsVxuiagUFMHwxPiMzUn2qqwAqMGaS3a1iHE");
    assert.equal(result.blocked, false);
    if (!result.blocked) assert.equal(result.kind, "solana");
  });

  it("rejects junk input", () => {
    const result = detectWalletInput("not-a-wallet");
    assert.equal(result.blocked, false);
    if (!result.blocked) assert.equal(result.kind, "invalid");
  });
});

describe("seed-phrase local STOP guard", () => {
  const twelve =
    "abandon ability able about above absent absorb abstract absurd abuse access accident";
  const twentyFour =
    "abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid acoustic acquire across act action actor actress actual";

  it("blocks a 12-word seed phrase", () => {
    const secret = detectSecretMaterial(twelve);
    assert.ok(secret);
    assert.equal(secret?.kind, "seed_phrase");
    const detected = detectWalletInput(twelve);
    assert.equal(detected.blocked, true);
  });

  it("blocks a 24-word seed phrase", () => {
    const detected = detectWalletInput(twentyFour);
    assert.equal(detected.blocked, true);
    if (detected.blocked) {
      assert.match(detected.message, /STOP/);
      assert.match(detected.message, /never paste a seed phrase/i);
    }
  });

  it("blocks a 64-byte hex private key and does not treat it as an address", () => {
    const key = "0x" + "ab".repeat(32);
    const detected = detectWalletInput(key);
    assert.equal(detected.blocked, true);
    if (detected.blocked) assert.equal(detected.kind, "private_key");
  });

  it("blocks a base58 Solana secret key", () => {
    const secret = "1".repeat(8) + "2".repeat(80);
    const detected = detectWalletInput(secret);
    assert.equal(detected.blocked, true);
    if (detected.blocked) assert.equal(detected.kind, "private_key");
  });

  it("blocks a JSON keypair array of 64 numbers", () => {
    const keypair = `[${Array.from({ length: 64 }, (_, i) => i % 256).join(",")}]`;
    const detected = detectWalletInput(keypair);
    assert.equal(detected.blocked, true);
    if (detected.blocked) assert.equal(detected.kind, "private_key");
  });
});
