import { describe, expect, it, vi } from "vitest";
import { GUARD_FIXTURES, PASTE_FIXTURES } from "@/lib/demos";
import { fetchRecentTransfers } from "@/lib/rpc";
import { inspectSecretInput } from "@/lib/secretGuard";

const SEED =
  "abandon ability able about above absent absorb abstract absurd abuse access accident";

describe("hardened secret-input guard", () => {
  it("blocks a 12-word seed phrase", () => {
    const result = inspectSecretInput(SEED);
    expect(result.blocked).toBe(true);
    expect(result.kind).toBe("seed");
  });

  it("blocks zero-width, dash, and slash obfuscated seed phrases", () => {
    const zwj = SEED.split(" ").join("\u200d");
    const dashed = SEED.replaceAll(" ", "-");
    const slashed = SEED.replaceAll(" ", "/");
    expect(inspectSecretInput(zwj).blocked).toBe(true);
    expect(inspectSecretInput(dashed).blocked).toBe(true);
    expect(inspectSecretInput(slashed).blocked).toBe(true);
  });

  it("blocks labelled keys and JSON keypair arrays", () => {
    expect(inspectSecretInput(`seed phrase: ${SEED}`).kind).toBe("seed");
    const keypair = `[${Array.from({ length: 64 }, (_, i) => i % 256).join(",")}]`;
    expect(inspectSecretInput(keypair).kind).toBe("keypair");
    expect(inspectSecretInput(`keypair = ${keypair}`).blocked).toBe(true);
  });

  it("blocks a base58 private key", () => {
    const secret =
      "5epYohf3asFm1nTE9Bxqufnz87jwPgHbtFDX7j2btDtUjdgWBTJgzLXxv7mZDkBXPd9ZJgDNbFB1KqFvMQsyGcs";
    const result = inspectSecretInput(secret);
    expect(result.blocked).toBe(true);
    expect(result.kind).toBe("privateKey");
  });

  it("allows valid public addresses, including ones with xprv or yprv substrings", () => {
    expect(inspectSecretInput(PASTE_FIXTURES.solanaReal).blocked).toBe(false);
    expect(inspectSecretInput(PASTE_FIXTURES.evmReal).blocked).toBe(false);
    expect(GUARD_FIXTURES.xprvPubkey.includes("xprv")).toBe(true);
    expect(GUARD_FIXTURES.yprvPubkey.includes("yprv")).toBe(true);
    expect(inspectSecretInput(GUARD_FIXTURES.xprvPubkey).blocked).toBe(false);
    expect(inspectSecretInput(GUARD_FIXTURES.yprvPubkey).blocked).toBe(false);
  });

  it("never sends a blocked secret over the network", async () => {
    const fetchImpl = vi.fn();
    await expect(
      fetchRecentTransfers(SEED, { fetchImpl: fetchImpl as unknown as typeof fetch }),
    ).rejects.toThrow(/secret/i);
    expect(fetchImpl).not.toHaveBeenCalled();
  });
});
