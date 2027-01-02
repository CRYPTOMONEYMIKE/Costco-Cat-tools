import { describe, expect, it } from "vitest";
import { extractMint, isLikelyMint } from "./mint";
import { detectSecret, guardIncomingText, looksLikeJsonKeypair } from "./stopGuard";

const seed12 =
  "abandon ability able about above absent absorb abstract absurd abuse access accident";
const seed24 =
  "abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid acoustic acquire across act action actor actress actual";
const seedWords = seed24.split(" ");
const hex64 = "a".repeat(64);
const hex128 = "b".repeat(128);
const mint = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN";

describe("STOP guard", () => {
  it("blocks 12-, 15-, 18-, 21-, and 24-word seed phrases", () => {
    expect(detectSecret(seed12)).toBe("seed");
    expect(detectSecret(seedWords.slice(0, 15).join(" "))).toBe("seed");
    expect(detectSecret(seedWords.slice(0, 18).join(" "))).toBe("seed");
    expect(detectSecret(seedWords.slice(0, 21).join(" "))).toBe("seed");
    expect(detectSecret(seed24)).toBe("seed");
    expect(guardIncomingText(seed12).blocked).toBe(true);
  });

  it("blocks xprv, yprv, and zprv extended keys", () => {
    expect(detectSecret("xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi")).toBe(
      "xprv",
    );
    expect(detectSecret("yprvAJexampleExtendedKeyMaterialThatShouldBeBlocked")).toBe("xprv");
    expect(detectSecret("zprvAJexampleExtendedKeyMaterialThatShouldBeBlocked")).toBe("xprv");
  });

  it("blocks 64-hex and 128-hex private keys", () => {
    expect(detectSecret(hex64)).toBe("hex-key");
    expect(detectSecret(`0x${hex64}`)).toBe("hex-key");
    expect(detectSecret(hex128)).toBe("hex-key");
  });

  it("blocks 85-90 character base58 Solana private keys", () => {
    for (const length of [85, 86, 87, 88, 89, 90]) {
      expect(detectSecret("1".repeat(length))).toBe("base58-secret");
    }
    expect(detectSecret("1".repeat(84))).toBeNull();
  });

  it("blocks Solana JSON keypair arrays, 32-byte seeds, and wrapped secret keys", () => {
    const keypair = JSON.stringify(Array.from({ length: 64 }, (_, i) => i));
    const seed = JSON.stringify(Array.from({ length: 32 }, (_, i) => i));
    const wrapped = JSON.stringify({ secretKey: Array.from({ length: 64 }, (_, i) => i % 256) });
    expect(looksLikeJsonKeypair(keypair)).toBe(true);
    expect(detectSecret(keypair)).toBe("json-keypair");
    expect(detectSecret(seed)).toBe("json-keypair");
    expect(detectSecret(wrapped)).toBe("json-keypair");
  });

  it("does not treat unrelated JSON as a keypair", () => {
    expect(detectSecret(JSON.stringify([1, 2, 3, 4]))).toBeNull();
    expect(detectSecret(JSON.stringify({ mint: "abc", amount: 12 }))).toBeNull();
    expect(detectSecret(JSON.stringify(Array.from({ length: 16 }, (_, i) => i)))).toBeNull();
  });

  it("allows a normal mint address", () => {
    expect(detectSecret(mint)).toBeNull();
    expect(isLikelyMint(mint)).toBe(true);
    expect(extractMint(mint)).toBe(mint);
    expect(extractMint(`https://solscan.io/token/${mint}`)).toBe(mint);
  });

  it("does not treat an 11-word phrase as a seed", () => {
    expect(detectSecret("one two three four five six seven eight nine ten eleven")).toBeNull();
  });
});
