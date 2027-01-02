import { describe, expect, it } from "vitest";
import { detectSecret, guardWalletInput } from "../src/lib/secretGuard";

const VALID = "GDSgESGNYEJFmYpRecA1yuG8t1rcyJnuwUpMqMztGsk9";

describe("Secret Guard", () => {
  it("rejects a 12-word seed phrase before any address parse", () => {
    const seed =
      "abandon ability able about above absent absorb abstract absurd abuse access accident";
    const result = guardWalletInput(seed);
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.kind).toBe("seed");
      expect(result.message.toLowerCase()).toContain("seed phrase");
    }
    expect(detectSecret(seed)).toBe("seed");
  });

  it("rejects a 24-word seed phrase", () => {
    const words =
      "abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid acoustic acquire across act action actor actress actual";
    expect(words.split(" ")).toHaveLength(24);
    const result = guardWalletInput(words);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.kind).toBe("seed");
  });

  it("rejects 15, 18, and 21-word seed phrases", () => {
    const base = [
      "abandon",
      "ability",
      "able",
      "about",
      "above",
      "absent",
      "absorb",
      "abstract",
      "absurd",
      "abuse",
      "access",
      "accident",
      "account",
      "accuse",
      "achieve",
      "acid",
      "acoustic",
      "acquire",
      "across",
      "act",
      "action",
    ];
    for (const length of [15, 18, 21]) {
      const phrase = base.slice(0, length).join(" ");
      const result = guardWalletInput(phrase);
      expect(result.ok).toBe(false);
      if (!result.ok) expect(result.kind).toBe("seed");
    }
  });

  it("rejects hex, PEM, xprv, and nsec1 private keys", () => {
    const hex64 = "a".repeat(64);
    const hex128 = `0x${"b".repeat(128)}`;
    const pem = "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC\n-----END PRIVATE KEY-----";
    const samples = [hex64, hex128, pem, "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi", "nsec1vl029mgpspedva04g90vltkh6fvh240zqtv9k0t9af8935ke9laqsnlfe5"];
    for (const sample of samples) {
      const result = guardWalletInput(sample);
      expect(result.ok).toBe(false);
      if (!result.ok) {
        expect(result.kind).toBe("private-key");
        expect(result.message.toLowerCase()).toContain("private key");
      }
    }
  });

  it("rejects a JSON byte array secret", () => {
    const bytes = `[${Array.from({ length: 64 }, (_, i) => i).join(", ")}]`;
    const result = guardWalletInput(bytes);
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.kind).toBe("json-bytes");
      expect(result.message.toLowerCase()).toContain("json");
    }
  });

  it("accepts a valid 32-byte public key", () => {
    const result = guardWalletInput(VALID);
    expect(result).toEqual({ ok: true, address: VALID });
  });
});
