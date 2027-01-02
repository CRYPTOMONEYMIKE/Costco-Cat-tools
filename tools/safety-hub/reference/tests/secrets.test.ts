import { describe, expect, it } from "vitest";
import { encodeBase58 } from "../src/lib/base58";
import { detectSecret } from "../src/lib/secrets";
import { DEMO_EVM_WALLET, DEMO_SOLANA_MINT } from "../src/lib/demos";

const TWELVE =
  "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about";
const TWENTY_FOUR =
  "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon art";

describe("STOP guard secret formats", () => {
  it("flags a 12-word BIP39 phrase", () => {
    expect(detectSecret(TWELVE)?.kind).toBe("bip39");
  });

  it("flags a 24-word BIP39 phrase", () => {
    expect(detectSecret(TWENTY_FOUR)?.kind).toBe("bip39");
  });

  it("flags a 0x + 64 hex private key", () => {
    expect(
      detectSecret("0x0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef")?.kind,
    ).toBe("evm-privkey");
  });

  it("flags a base58 Solana secret key", () => {
    const secret = encodeBase58(Uint8Array.from({ length: 64 }, (_, i) => (i * 11 + 7) % 256));
    expect(detectSecret(secret)?.kind).toBe("solana-secret");
  });

  it("flags a JSON keypair array", () => {
    const keypair = JSON.stringify(Array.from({ length: 64 }, (_, i) => i));
    expect(detectSecret(keypair)?.kind).toBe("json-keypair");
  });

  it("does not flag public demo addresses", () => {
    expect(detectSecret(DEMO_SOLANA_MINT)).toBeNull();
    expect(detectSecret(DEMO_EVM_WALLET)).toBeNull();
    expect(detectSecret("$MOONPAW")).toBeNull();
  });

  it("flags a WIF private key", () => {
    expect(detectSecret("5HueCGU8rMjxEXxiPuD5BDku4MkFqeZyd4dZ1jvhTVqvbTLvyTJ")?.kind).toBe("wif");
  });

  it("flags an embedded bare 64-hex key", () => {
    expect(
      detectSecret("please check 0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef now")
        ?.kind,
    ).toBe("evm-privkey");
  });

  it("flags an embedded JSON keypair array", () => {
    const keypair = JSON.stringify(Array.from({ length: 64 }, (_, i) => i));
    expect(detectSecret(`backup ${keypair} end`)?.kind).toBe("json-keypair");
  });

  it("flags a base58 secret embedded in a URL", () => {
    const secret = encodeBase58(Uint8Array.from({ length: 64 }, (_, i) => (i * 11 + 7) % 256));
    expect(detectSecret(`https://example.com/wallet/${secret}`)?.kind).toBe("solana-secret");
  });

  it("allows a known explorer transaction URL", () => {
    expect(
      detectSecret(
        "https://etherscan.io/tx/0x0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
      ),
    ).toBeNull();
  });
});
