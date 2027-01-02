import { describe, expect, it } from "vitest";
import { detectSecret, isSecretPaste, pasteContainsSecret } from "../src/secrets";

const SEED =
  "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const WIF = "5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ";
const HEX_KEY = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";
const KEYPAIR = `[${Array.from({ length: 64 }, (_, i) => i).join(",")}]`;
const EVM_TX = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
const SOL_ADDR = "11111111111111111111111111111111";
const SOL_SECRET_B58 = "2AXDGYSE4f2sz7tvMMzyHvUfcoJmxudvdhBcmiUSo6ijwfYmfZYsKRxboQMPh3R4kUhXRVdtSXFXMheka4Rc4P2";
const XPRV =
  "xprv9s21ZrQH143K3QTDL4LXw2F7HEK3wJUD2nW2nRk4stbPy6cq3jPPqjiChkVvvNKmPGJxWUtg6LnF5kejMRNNU3TGtRBeJgk33yuGBxrMPHi";

describe("STOP guard", () => {
  it("flags seed phrases, WIF keys, 64-hex keys, and JSON keypairs", () => {
    expect(detectSecret(SEED, "notes")?.kind).toBe("seed");
    expect(detectSecret(WIF, "address")?.kind).toBe("wif");
    expect(detectSecret(HEX_KEY, "notes")?.kind).toBe("hex64");
    expect(detectSecret(`0x${HEX_KEY}`, "address")?.kind).toBe("hex64");
    expect(detectSecret(KEYPAIR, "notes")?.kind).toBe("keypair");
  });

  it("clears the threat model: public addresses and chain-correct tx hashes are allowed", () => {
    expect(isSecretPaste(SOL_ADDR, "address", "solana")).toBe(false);
    expect(isSecretPaste("0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48", "address", "ethereum")).toBe(
      false,
    );
    expect(isSecretPaste(EVM_TX, "txHash", "ethereum")).toBe(false);
    expect(isSecretPaste(EVM_TX, "txHash", "base")).toBe(false);
    expect(isSecretPaste(HEX_KEY, "txHash", "ethereum")).toBe(true);
    expect(isSecretPaste(SEED, "txHash", "solana")).toBe(true);
  });

  it("does not treat ordinary incident notes as a seed phrase", () => {
    expect(
      isSecretPaste("I clicked a fake mint link and connected Phantom on Base.", "notes"),
    ).toBe(false);
  });
});

describe("paste guard before maxlength truncation", () => {
  it("detects a full clipboard paste even when an 88-char slice would hide the seed", () => {
    expect(SEED.length).toBeGreaterThan(88);
    const truncated = SEED.slice(0, 88);
    expect(isSecretPaste(truncated, "address", "solana")).toBe(false);
    expect(pasteContainsSecret(SEED, "", "address", "solana")).toBe(true);
  });

  it("detects xprv and JSON keypairs from the full pasted text", () => {
    expect(XPRV.length).toBeGreaterThan(88);
    expect(isSecretPaste(XPRV.slice(0, 88), "address", "ethereum")).toBe(false);
    expect(pasteContainsSecret(XPRV, "", "address", "ethereum")).toBe(true);
    expect(KEYPAIR.length).toBeGreaterThan(90);
    expect(pasteContainsSecret(KEYPAIR, "", "txHash", "base")).toBe(true);
  });
});

describe("cross-chain txHash detection", () => {
  it("blocks 86-90 char base58 keys on EVM chains and 0x+64 hex keys on Solana", () => {
    expect(SOL_SECRET_B58.length).toBeGreaterThanOrEqual(86);
    expect(SOL_SECRET_B58.length).toBeLessThanOrEqual(90);
    expect(detectSecret(SOL_SECRET_B58, "txHash", "ethereum")?.kind).toBe("solana-secret");
    expect(detectSecret(SOL_SECRET_B58, "txHash", "base")?.kind).toBe("solana-secret");
    expect(detectSecret(EVM_TX, "txHash", "solana")?.kind).toBe("hex64");
    expect(isSecretPaste(SOL_SECRET_B58, "txHash", "solana")).toBe(false);
    expect(isSecretPaste(EVM_TX, "txHash", "ethereum")).toBe(false);
  });
});
