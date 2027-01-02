import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { decodeBase64 } from "../src/lib/bytes";
import { decodeMarinadeState, MSOL_MINT } from "../src/lib/marinade";
import { decodeStakePool, STAKE_POOL_OFFSETS } from "../src/lib/stakePool";

const fixtures = JSON.parse(
  readFileSync(join(dirname(fileURLToPath(import.meta.url)), "../src/fixtures/live-accounts.json"), "utf8"),
) as {
  capturedAtUtc: string;
  accounts: Record<string, { address: string; owner: string; dataBase64: string; dataLen: number }>;
};

describe("SPL stake pool decoding from live fixtures", () => {
  it("uses the verified byte offsets", () => {
    expect(STAKE_POOL_OFFSETS.totalLamports).toBe(258);
    expect(STAKE_POOL_OFFSETS.poolTokenSupply).toBe(266);
    expect(STAKE_POOL_OFFSETS.poolMint).toBe(162);
  });

  it("decodes live JitoSOL, bSOL, and jupSOL accounts", () => {
    const expected = {
      jitosol: {
        mint: "J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn",
        owner: "SPoo1Ku8WFXoNDMHPsrGSTSG1Y47rzgn41SLUNakuHy",
      },
      bsol: {
        mint: "bSo13r4TkiE4KumL71LsHTPpL2euBYLFx6h9HP3piy1",
        owner: "SPoo1Ku8WFXoNDMHPsrGSTSG1Y47rzgn41SLUNakuHy",
      },
      jupsol: {
        mint: "jupSoLaHXQiZZTSfEWMTRRgpnyFm8f6sZdosWBjx93v",
        owner: "SPMBzsVUuoHA4Jm6KunbsotaahvVikZs1JyTW6iJvbn",
      },
    } as const;

    for (const [key, meta] of Object.entries(expected)) {
      const fixture = fixtures.accounts[key]!;
      expect(fixture.owner).toBe(meta.owner);
      expect(fixture.dataLen).toBe(611);
      const decoded = decodeStakePool(decodeBase64(fixture.dataBase64));
      expect(decoded.poolMint).toBe(meta.mint);
      expect(decoded.accountType).toBe(1);
      expect(decoded.totalLamports).toBeGreaterThan(decoded.poolTokenSupply);
      expect(decoded.fairSolPerLst).toBeGreaterThan(1);
      expect(decoded.fairSolPerLst).toBeLessThan(2);
      expect(decoded.lastUpdateEpoch).toBeGreaterThan(1000n);
      expect(decoded.solWithdrawalFee).not.toBeNull();
    }
  });

  it("computes fair value as total_lamports / pool_token_supply", () => {
    const decoded = decodeStakePool(decodeBase64(fixtures.accounts.jitosol!.dataBase64));
    const expected = Number(decoded.totalLamports) / Number(decoded.poolTokenSupply);
    expect(decoded.fairSolPerLst).toBeCloseTo(expected, 8);
  });
});

describe("Marinade state decoding from live fixture", () => {
  it("reads the verified msol_mint and msol_price layout", () => {
    const fixture = fixtures.accounts.marinade!;
    expect(fixture.owner).toBe("MarBmsSgKXdrN1egZf5sqe1TMai9K1rChYNDJgjq7aD");
    const decoded = decodeMarinadeState(decodeBase64(fixture.dataBase64));
    expect(decoded.msolMint).toBe(MSOL_MINT);
    expect(decoded.fairSolPerLst).toBeGreaterThan(1);
    expect(decoded.fairSolPerLst).toBeLessThan(2);
    expect(decoded.msolSupply).toBeGreaterThan(0n);
  });
});


