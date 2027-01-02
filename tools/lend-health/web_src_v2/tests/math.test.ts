import { describe, expect, it } from "vitest";
import { analyzePosition, debtUsdValue, simulateWhatIf } from "../src/health";
import { healthBarFillPercent } from "../src/healthbar";
import { LookupSequence } from "../src/lookup";
import {
  bpsToPercent,
  buildStressTable,
  classifyHealth,
  dropBuffer,
  formatAsOf,
  liquidationOraclePrice,
  loanToValue,
  paramToPercent,
} from "../src/math";
import { filterActiveBorrowPositions } from "../src/positions";
import { isCorrelatedVault } from "../src/vault";
import { makeLoopVault, makePosition, makeVault } from "./helpers";

describe("position filtering", () => {
  it("drops supply-only and zero-borrow rows", () => {
    const active = makePosition({ borrow: "40000000" });
    const supplyOnly = makePosition({ id: 8, borrow: "0", isSupplyPosition: true });
    const zero = makePosition({ id: 9, borrow: "0", supply: "0" });
    expect(filterActiveBorrowPositions([active, supplyOnly, zero])).toEqual([active]);
  });
});

describe("LTV and liquidation price math", () => {
  it("converts Jupiter 1e3 risk params to percents", () => {
    expect(paramToPercent("800")).toBe(80);
    expect(paramToPercent("850")).toBe(85);
    expect(paramToPercent("100")).toBe(10);
    expect(paramToPercent("10")).toBe(1);
  });

  it("converts liquidationPenalty basis points to percents", () => {
    expect(bpsToPercent("10")).toBe(0.1);
    expect(bpsToPercent("100")).toBe(1);
    expect(bpsToPercent("300")).toBe(3);
    expect(bpsToPercent("500")).toBe(5);
    expect(analyzePosition(makePosition()).liquidationPenaltyPct).toBe(1);
    expect(analyzePosition(makePosition({ vault: makeLoopVault() })).liquidationPenaltyPct).toBe(0.1);
  });

  it("computes LTV, liquidation price, and drop buffer for a SOL/USDC loan", () => {
    const health = analyzePosition(makePosition());
    // 1 SOL at oracle 100, borrow 40 USDC => LTV 40%
    expect(health.ltvPct).toBeCloseTo(40, 6);
    expect(health.liquidationThresholdPct).toBe(85);
    // liq oracle = 40 / (1 * 0.85) = 47.0588 USDC per SOL; debt price $1
    expect(health.liquidationOracle).toBeCloseTo(40 / 0.85, 6);
    expect(health.liquidationPriceUsd).toBeCloseTo(40 / 0.85, 6);
    expect(health.dropBuffer).toBeCloseTo(1 - 0.4 / 0.85, 6);
    expect(health.verdict.label).toBe("Safe Cushion");
  });

  it("marks a loan liquidatable when LTV reaches the threshold", () => {
    const health = analyzePosition(makePosition({ borrow: "85000000" }));
    expect(health.ltvPct).toBeCloseTo(85, 6);
    expect(health.verdict.band).toBe("liquidatable");
  });

  it("keeps a liquidated flag even when current LTV is back under the line", () => {
    const health = analyzePosition(makePosition({ isLiquidated: true, borrow: "40000000" }));
    expect(health.verdict.label).toBe("Liquidated");
    expect(health.summary).toContain("marks this position as liquidated");
    expect(health.summary).not.toContain("already at or past the liquidation line");
  });

  it("uses the documented health bands", () => {
    expect(classifyHealth(0.4, 0.85, false).label).toBe("Safe Cushion");
    expect(classifyHealth(0.7, 0.85, false).label).toBe("Watch Closely");
    expect(classifyHealth(0.8, 0.85, false).label).toBe("Danger Zone");
    expect(classifyHealth(0.5, 0.85, true).label).toBe("Liquidated");
    expect(dropBuffer(0.4, 0.85)).toBeGreaterThan(0.3);
    expect(dropBuffer(0, 0.85)).toBe(1);
    expect(dropBuffer(Number.POSITIVE_INFINITY, 0.85)).toBe(0);
    expect(classifyHealth(Number.POSITIVE_INFINITY, 0.85, false).band).toBe("liquidatable");
    expect(loanToValue(1, 40, 100)).toBeCloseTo(0.4);
    expect(liquidationOraclePrice(1, 40, 0.85)).toBeCloseTo(40 / 0.85);
  });

  it("clamps a liquidatable health bar to a 4% danger fill", () => {
    expect(healthBarFillPercent("liquidatable", 0.4)).toBe(4);
    expect(healthBarFillPercent("liquidatable", Number.POSITIVE_INFINITY)).toBe(4);
    expect(healthBarFillPercent("safe", 0.7)).toBe(70);
  });

  it("formats an as-of stamp without a duplicated Z UTC", () => {
    const stamp = formatAsOf(new Date("2026-12-23T11:05:00.000Z"));
    expect(stamp).toBe("2026-12-23 11:05 UTC");
    expect(stamp.includes("Z UTC")).toBe(false);
  });
});

describe("correlated loop vaults", () => {
  it("detects JupSOL/SOL as correlated", () => {
    expect(isCorrelatedVault(makeLoopVault())).toBe(true);
    expect(isCorrelatedVault(makeVault())).toBe(false);
  });

  it("does not describe a JupSOL/SOL loop as a SOL dollar drop", () => {
    const vault = makeLoopVault();
    const health = analyzePosition(
      makePosition({
        vault,
        vaultId: vault.id,
        supply: "1000000000",
        borrow: "900000000",
      }),
    );
    expect(health.correlated).toBe(true);
    expect(health.summary.toLowerCase()).toContain("ratio");
    expect(health.summary.toLowerCase()).not.toContain("sol would have to fall");
    expect(health.summary.toLowerCase()).not.toMatch(/if sol drops/);
    expect(health.summary).toContain("correlated vault");
  });
});

describe("stress-test table", () => {
  it("uses 10/20/30 percent drops for ordinary vaults", () => {
    const rows = buildStressTable(0.4, 0.85, false);
    expect(rows.map((row) => row.dropPct)).toEqual([10, 20, 30]);
    expect(rows[0].projectedLtvPct).toBeCloseTo(0.4 / 0.9 * 100, 6);
    expect(rows[2].crossesLiquidation).toBe(false);
  });

  it("uses 1/2/5 percent ratio drops for correlated vaults", () => {
    const rows = buildStressTable(0.93, 0.95, true);
    expect(rows.map((row) => row.dropPct)).toEqual([1, 2, 5]);
    expect(rows[2].crossesLiquidation).toBe(true);
  });
});

describe("What-If Simulator", () => {
  it("uses live vault rules to price a hypothetical loan", () => {
    const result = simulateWhatIf(makeVault(), 2, 80);
    expect(result.ltvPct).toBeCloseTo(40, 6);
    expect(result.liquidationPriceUsd).toBeCloseTo(80 / (2 * 0.85), 6);
    expect(result.maxBorrowUi).toBeCloseTo(160, 6);
    expect(result.stress).toHaveLength(3);
    expect(result.summary).toContain("You put in 2 SOL");
    expect(result.liquidationPenaltyPct).toBe(1);
  });

  it("says there is no liquidation risk when the simulated borrow is zero", () => {
    const result = simulateWhatIf(makeVault(), 2, 0);
    expect(result.debtUsd).toBe(0);
    expect(result.ltv).toBe(0);
    expect(result.summary).toContain("no liquidation risk");
    expect(result.summary).not.toContain("fall about 100.00%");
    expect(debtUsdValue(0, makeVault(), 100, 200)).toBe(0);
  });
});

describe("lookup sequence", () => {
  it("ignores stale lookup results after a newer request starts", () => {
    const seq = new LookupSequence();
    const first = seq.next();
    const second = seq.next();
    expect(seq.isCurrent(first)).toBe(false);
    expect(seq.isCurrent(second)).toBe(true);
  });
});

