import { describe, expect, it } from "vitest";
import { compareSellVsUnstake } from "../src/lib/exitCalc";
import { computeSpread, verdictFromSpread } from "../src/lib/verdict";

describe("spread and bps math", () => {
  it("computes percent and basis points from market vs fair", () => {
    const spread = computeSpread(1.31, 1.32);
    expect(spread.spreadPct).toBeCloseTo(((1.31 - 1.32) / 1.32) * 100, 10);
    expect(spread.spreadBps).toBeCloseTo(spread.spreadPct * 100, 10);
  });
});

describe("verdict thresholds", () => {
  it("marks values within ±0.50% as healthy", () => {
    expect(verdictFromSpread(0).kind).toBe("healthy");
    expect(verdictFromSpread(0.5).kind).toBe("healthy");
    expect(verdictFromSpread(-0.5).kind).toBe("healthy");
  });

  it("marks 0.50% to 1.50% as slight discount or premium", () => {
    expect(verdictFromSpread(-0.51).kind).toBe("slight-discount");
    expect(verdictFromSpread(-1.5).kind).toBe("slight-discount");
    expect(verdictFromSpread(0.51).kind).toBe("slight-premium");
    expect(verdictFromSpread(1.5).kind).toBe("slight-premium");
  });

  it("marks a drop worse than 1.50% as a depeg warning", () => {
    const verdict = verdictFromSpread(-1.51);
    expect(verdict.kind).toBe("depeg-warning");
    expect(verdict.badge).toBe("Depeg Warning");
    expect(verdict.kidExplain.toLowerCase()).toContain("panic-sell");
  });
});

describe("sell vs unstake math", () => {
  it("estimates instant sale, delayed unstake, and the fair-value gap", () => {
    const result = compareSellVsUnstake({
      amount: 10,
      marketSolPerLst: 1.3,
      fairSolPerLst: 1.32,
      solUsd: 60,
      withdrawalFeeFraction: 0.001,
    });
    expect(result.sellSol).toBeCloseTo(13, 10);
    expect(result.fairSolGross).toBeCloseTo(13.2, 10);
    expect(result.unstakeSol).toBeCloseTo(13.2 * 0.999, 10);
    expect(result.sellMinusFairSol).toBeCloseTo(-0.2, 10);
    expect(result.sellMinusFairUsd).toBeCloseTo(-12, 10);
    expect(result.takeaway.toLowerCase()).toContain("discount");
  });
});


