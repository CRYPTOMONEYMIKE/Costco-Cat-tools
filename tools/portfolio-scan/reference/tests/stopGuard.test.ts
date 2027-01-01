import { describe, expect, it } from "vitest";
import { isSolanaPublicKey } from "../src/lib/base58";
import { guardIncomingText, inspectSecretInput } from "../src/lib/stopGuard";

const XPRV_111 =
  "xprv9s21ZrQH143K25QhxbucbDDuYPr9s21ZrQH143K25QhxbucbDDuYPr9s21ZrQH143K25QhxbucbDDuYPr9s21ZrQH143K25QhxbucbDDuYP";
const PUBKEY_WITH_XPRV = "88SVmFhJArxprvgmdQk1NzfFzBZFe2oW3iypLzPrESWS";

const PHRASE_12 = "abandon ability able about above absent absorb abstract absurd abuse access accident";
const PHRASE_15 = "abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve";
const PHRASE_18 =
  "abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid acoustic acquire";
const PHRASE_21 =
  "abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid acoustic acquire across act action";
const PHRASE_24 =
  "abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid acoustic acquire across act action actor actress actual";

describe("STOP guard", () => {
  it.each([
    [12, PHRASE_12],
    [15, PHRASE_15],
    [18, PHRASE_18],
    [21, PHRASE_21],
    [24, PHRASE_24],
  ])("blocks a %s-word seed phrase", (_count, phrase) => {
    const match = inspectSecretInput(phrase);
    expect(match.blocked).toBe(true);
    expect(match.reason).toBe("seed-phrase");
  });

  it.each(["xprv", "yprv", "zprv", "tprv", "uprv", "vprv"])("blocks %s extended keys", (prefix) => {
    const match = inspectSecretInput(`${prefix}${XPRV_111.slice(4)}`);
    expect(match.blocked).toBe(true);
    expect(match.reason).toBe("extended-key");
  });

  it("does not block a valid Solana public address that merely contains xprv", () => {
    expect(isSolanaPublicKey(PUBKEY_WITH_XPRV)).toBe(true);
    expect(PUBKEY_WITH_XPRV.includes("xprv")).toBe(true);
    expect(inspectSecretInput(PUBKEY_WITH_XPRV).blocked).toBe(false);
  });

  it("blocks 64-hex and 128-hex private keys", () => {
    expect(inspectSecretInput("a".repeat(64)).reason).toBe("hex-private-key");
    expect(inspectSecretInput(`0x${"b".repeat(64)}`).reason).toBe("hex-private-key");
    expect(inspectSecretInput("c".repeat(128)).reason).toBe("hex-private-key");
  });

  it("blocks 85-90 character base58 Solana private keys", () => {
    expect(inspectSecretInput("1".repeat(85)).reason).toBe("base58-private-key");
    expect(inspectSecretInput("2".repeat(88)).reason).toBe("base58-private-key");
    expect(inspectSecretInput("3".repeat(90)).reason).toBe("base58-private-key");
  });

  it("blocks JSON keypair arrays and secretKey objects", () => {
    const bytes = Array.from({ length: 64 }, (_, i) => i);
    expect(inspectSecretInput(JSON.stringify(bytes)).reason).toBe("json-keypair");
    expect(inspectSecretInput(JSON.stringify({ secretKey: bytes })).reason).toBe("json-keypair");
  });

  it("blocks secrets on paste before they combine with the current field", () => {
    const match = guardIncomingText("So1111", PHRASE_12);
    expect(match.blocked).toBe(true);
  });

  it("allows a normal public wallet address", () => {
    const match = inspectSecretInput("So11111111111111111111111111111111111111112");
    expect(match.blocked).toBe(false);
  });

  it("blocks 13-word and separator-obfuscated seed phrases", () => {
    const thirteen = `${PHRASE_12} account`;
    expect(inspectSecretInput(thirteen).reason).toBe("seed-phrase");
    expect(inspectSecretInput(PHRASE_12.replace(/ /g, "-")).reason).toBe("seed-phrase");
    expect(inspectSecretInput(PHRASE_12.replace(/ /g, "/")).reason).toBe("seed-phrase");
    expect(inspectSecretInput(PHRASE_12.replace(/ /g, "\u200d")).reason).toBe("seed-phrase");
    expect(inspectSecretInput(PHRASE_12.replace(/ /g, "\u3000")).reason).toBe("seed-phrase");
    const zwjInsideWords = PHRASE_12.split(" ")
      .map((word) => `${word.slice(0, 2)}\u200d${word.slice(2)}`)
      .join(" ");
    expect(inspectSecretInput(zwjInsideWords).reason).toBe("seed-phrase");
  });

  it("blocks base64 and labeled private keys", () => {
    const secret = Buffer.alloc(64, 7).toString("base64");
    expect(inspectSecretInput(secret).reason).toBe("base64-private-key");
    expect(inspectSecretInput(`privateKey: ${secret}`).reason).toBe("base64-private-key");
    expect(inspectSecretInput(`privateKey: ${secret.slice(0, 20)} ${secret.slice(20)}`).reason).toBe(
      "base64-private-key",
    );
  });

  it("blocks colon-hex, labelled hex, quoted base58, and labelled base58 keys", () => {
    const hex = "ab".repeat(32);
    const colonHex = hex.match(/.{2}/g)!.join(":");
    const base58 = "2".repeat(88);
    expect(inspectSecretInput(colonHex).reason).toBe("hex-private-key");
    expect(inspectSecretInput(`privkey=${hex}`).reason).toBe("hex-private-key");
    expect(inspectSecretInput(`"${base58}"`).reason).toBe("base58-private-key");
    expect(inspectSecretInput(`privateKey: ${base58}`).reason).toBe("base58-private-key");
  });

  it("blocks prefixed secretKey JSON, numeric objects, and numeric-string arrays", () => {
    const bytes = Array.from({ length: 64 }, (_, i) => i);
    const numericObject = Object.fromEntries(bytes.map((value, index) => [String(index), value]));
    expect(inspectSecretInput(`exported ${JSON.stringify({ secretKey: bytes })}`).reason).toBe("json-keypair");
    expect(inspectSecretInput(JSON.stringify(numericObject)).reason).toBe("json-keypair");
    expect(inspectSecretInput(JSON.stringify(bytes.map(String))).reason).toBe("json-keypair");
  });

  it("does not treat a partial seed phrase as a base64 private key", () => {
    const partial = "abandon ability able about above absent absorb abs";
    expect(inspectSecretInput(partial).blocked).toBe(false);
    expect(inspectSecretInput(PHRASE_12).reason).toBe("seed-phrase");
  });

  it("does not treat extended public keys as secrets", () => {
    const xpub =
      "xpub6CUGRUonZSQ4TWtTMmzXdrXDtypWKiKrhko4egpiMZbpiaQL2jkwSB1icqYh2cfDfVxdx4df189oLKnC5fSwqPfgyP3hooxujYzAu3fDVmz";
    expect(inspectSecretInput(xpub).blocked).toBe(false);
  });
});
