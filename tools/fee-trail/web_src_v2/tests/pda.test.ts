import { describe, expect, it } from "vitest";
import {
  bondingCurvePda,
  creatorVaultPda,
  sharingConfigPda,
} from "../src/lib/pda";
import { keyFromFill } from "./helpers";

const MINT = "4dZiccXcNN3NJ9kCMb9vdccntHQYDPibGYCowXvKpump";

describe("PDA derivation", () => {
  it("derives a stable bonding-curve PDA from the mint", () => {
    const first = bondingCurvePda(MINT);
    const second = bondingCurvePda(MINT);
    expect(first.address).toBe(second.address);
    expect(first.address).not.toBe(MINT);
    expect(first.bump).toBeGreaterThanOrEqual(0);
    expect(first.bump).toBeLessThanOrEqual(255);
  });

  it("derives creator-vault and sharing-config PDAs from different seeds", () => {
    const creator = keyFromFill(42);
    const vault = creatorVaultPda(creator);
    const sharing = sharingConfigPda(MINT);
    const curve = bondingCurvePda(MINT);
    expect(vault.address).not.toBe(curve.address);
    expect(sharing.address).not.toBe(curve.address);
    expect(vault.address).not.toBe(sharing.address);
    expect(creatorVaultPda(creator).address).toBe(vault.address);
    expect(sharingConfigPda(MINT).address).toBe(sharing.address);
  });

  it("changes the bonding-curve PDA when the mint changes", () => {
    expect(bondingCurvePda(keyFromFill(1)).address).not.toBe(
      bondingCurvePda(keyFromFill(2)).address,
    );
  });
});
