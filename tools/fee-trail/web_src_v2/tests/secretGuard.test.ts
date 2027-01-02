import { describe, expect, it, vi } from "vitest";
import { decodeBase58, decodePublicKey, encodeBase58 } from "../src/lib/base58";
import { extractMintCandidate } from "../src/lib/parseInput";
import { detectSecret, guardUserInput } from "../src/lib/secretGuard";
import { scanUserInput } from "../src/lib/scan";
import { DEFAULT_PUBKEY } from "../src/lib/constants";
import { keyFromFill } from "./helpers";

const MINT = "4dZiccXcNN3NJ9kCMb9vdccntHQYDPibGYCowXvKpump";

describe("base58", () => {
  it("round-trips a 32-byte public key", () => {
    const bytes = Uint8Array.from({ length: 32 }, (_, i) => i + 3);
    const encoded = encodeBase58(bytes);
    expect(decodeBase58(encoded)).toEqual(bytes);
    expect(decodePublicKey(encoded)?.length).toBe(32);
  });

  it("rejects non-base58 and wrong-length keys", () => {
    expect(decodePublicKey("not-a-key")).toBeNull();
    expect(decodePublicKey("abc")).toBeNull();
    expect(decodeBase58("0OIl")).toBeNull();
  });

  it("round-trips the all-zero default public key", () => {
    const zeros = new Uint8Array(32);
    expect(encodeBase58(zeros)).toBe(DEFAULT_PUBKEY);
    expect(decodeBase58(DEFAULT_PUBKEY)).toEqual(zeros);
    expect(decodePublicKey(DEFAULT_PUBKEY)).toEqual(zeros);
    expect(DEFAULT_PUBKEY).toHaveLength(32);
  });
});

describe("URL parsing", () => {
  it("accepts a raw mint", () => {
    expect(extractMintCandidate(MINT)).toBe(MINT);
    expect(guardUserInput(MINT)).toEqual({ ok: true, mint: MINT });
  });

  it("parses Solscan /token/ URLs", () => {
    const url = `https://solscan.io/token/${MINT}`;
    expect(extractMintCandidate(url)).toBe(MINT);
    expect(guardUserInput(url).ok).toBe(true);
  });

  it("parses DexScreener token URLs", () => {
    const url = `https://dexscreener.com/solana/${MINT}`;
    expect(extractMintCandidate(url)).toBe(MINT);
  });

  it("parses Pump.fun coin URLs", () => {
    expect(extractMintCandidate(`https://pump.fun/coin/${MINT}`)).toBe(MINT);
    expect(extractMintCandidate(`https://pump.fun/${MINT}`)).toBe(MINT);
  });
});

describe("Secret Guard", () => {
  it("rejects 12-word and 24-word seed phrases", () => {
    const twelve =
      "abandon ability able about above absent absorb abstract absurd abuse access accident";
    const twentyFour = `${twelve} ${twelve}`;
    expect(detectSecret(twelve)).toBe(true);
    expect(detectSecret(twentyFour)).toBe(true);
    expect(guardUserInput(twelve).ok).toBe(false);
    expect(guardUserInput(twelve)).toMatchObject({ kind: "secret" });
  });

  it("rejects 15, 18, and 21-word seed phrases and numbered lists", () => {
    const words = [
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
    expect(detectSecret(words.slice(0, 15).join(" "))).toBe(true);
    expect(detectSecret(words.slice(0, 18).join(" "))).toBe(true);
    expect(detectSecret(words.slice(0, 21).join(" "))).toBe(true);
    const numbered = words
      .slice(0, 12)
      .map((word, index) => `${index + 1}. ${word}`)
      .join("\n");
    expect(detectSecret(numbered)).toBe(true);
    expect(guardUserInput(numbered)).toMatchObject({ kind: "secret" });
  });

  it("rejects base58 private keys of 64 bytes / 87-88 chars", () => {
    const secret = encodeBase58(Uint8Array.from({ length: 64 }, (_, i) => i + 1));
    expect(secret.length === 87 || secret.length === 88).toBe(true);
    expect(detectSecret(secret)).toBe(true);
    expect(guardUserInput(secret)).toMatchObject({ ok: false, kind: "secret" });
  });

  it("rejects 64-hex private keys", () => {
    const hex = "a".repeat(64);
    expect(detectSecret(hex)).toBe(true);
    expect(detectSecret(`0x${hex}`)).toBe(true);
    expect(guardUserInput(hex)).toMatchObject({ kind: "secret" });
  });

  it("rejects PEM, xprv, and nsec1 prefixes", () => {
    const pem = ["-----", "BEGIN", " ", "PRIVATE", " ", "KEY", "-----", "\nabc\n"].join("");
    const extended = ["xp", "rv", "9s21ZrQH143K3sample"].join("");
    const nostr = ["ns", "ec1", "vl029mgpspedva04gsample"].join("");
    expect(detectSecret(pem)).toBe(true);
    expect(detectSecret(extended)).toBe(true);
    expect(detectSecret(nostr)).toBe(true);
  });

  it("rejects JSON byte arrays", () => {
    const bytes = `[${Array.from({ length: 64 }, (_, i) => i).join(",")}]`;
    expect(detectSecret(bytes)).toBe(true);
    expect(guardUserInput(bytes)).toMatchObject({ kind: "secret" });
  });

  it("does not treat a normal mint as a secret", () => {
    expect(detectSecret(MINT)).toBe(false);
    expect(detectSecret(keyFromFill(9))).toBe(false);
  });

  it("rejects secrets before any network call", async () => {
    const fetchSpy = vi.fn();
    vi.stubGlobal("fetch", fetchSpy);
    const result = await scanUserInput("a".repeat(64));
    expect(result.status).toBe("secret");
    expect(fetchSpy).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });
});
