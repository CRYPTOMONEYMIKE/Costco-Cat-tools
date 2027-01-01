import { describe, expect, it } from "vitest";
import { demoCard, highRiskSnapshot, thinSnapshot } from "../src/lib/demos";
import { scoreSnapshot, verdictFromScore } from "../src/lib/scoring";

const NOW = Date.parse("2026-12-23T06:00:00.000Z");

describe("scoring math", () => {
  it("maps Safety Score bands to the three verdicts", () => {
    expect(verdictFromScore(90)).toBe("LOW RISK SIGNALS");
    expect(verdictFromScore(72)).toBe("LOW RISK SIGNALS");
    expect(verdictFromScore(71)).toBe("CAUTION");
    expect(verdictFromScore(42)).toBe("CAUTION");
    expect(verdictFromScore(41)).toBe("HIGH RISK");
  });

  it("scores the healthy fictional demo as low risk signals", () => {
    const card = demoCard("healthy", NOW);
    expect(card.verdict).toBe("LOW RISK SIGNALS");
    expect(card.score).toBeGreaterThanOrEqual(72);
    expect(card.checks).toHaveLength(7);
    expect(card.checks.reduce((sum, check) => sum + check.score, 0)).toBe(card.score);
  });

  it("scores the thin-liquidity fictional demo as caution or high risk", () => {
    const card = demoCard("thin", NOW);
    expect(["CAUTION", "HIGH RISK"]).toContain(card.verdict);
    expect(card.score).toBeLessThan(72);
    expect(card.snapshot.liquidityUsd).toBeLessThan(10_000);
  });

  it("scores the wash/rug fictional demo as high risk", () => {
    const card = demoCard("high", NOW);
    expect(card.verdict).toBe("HIGH RISK");
    expect(card.score).toBeLessThan(42);
    expect(card.symbol).toBe("WASHL");
  });

  it("flags first-5-minutes pair age and critical liquidity", () => {
    const card = scoreSnapshot(highRiskSnapshot(NOW), NOW);
    const age = card.checks.find((check) => check.id === "age");
    const liq = card.checks.find((check) => check.id === "liquidity");
    expect(age?.score).toBe(1);
    expect(liq?.score).toBe(2);
    expect(age?.plain).toMatch(/first 5 minutes/i);
  });

  it("treats many deep-liquidity pools more gently than thin copycat pools", () => {
    const deep = demoCard("healthy", NOW).snapshot;
    deep.pairCount = 12;
    deep.liquidityUsd = 1_850_000;
    const thin = highRiskSnapshot(NOW);
    thin.pairCount = 12;
    const deepScore = scoreSnapshot(deep, NOW).checks.find((check) => check.id === "pairs")?.score ?? 0;
    const thinScore = scoreSnapshot(thin, NOW).checks.find((check) => check.id === "pairs")?.score ?? 0;
    expect(deepScore).toBeGreaterThan(thinScore);
  });

  it("does not treat missing metrics as a perfect pass", () => {
    const snapshot = thinSnapshot(NOW);
    snapshot.liquidityUsd = null;
    snapshot.fdvUsd = null;
    snapshot.volumeH24 = null;
    snapshot.volumeH1 = null;
    const card = scoreSnapshot(snapshot, NOW);
    expect(card.checks.find((check) => check.id === "liquidity")?.status).toBe("unknown");
    expect(card.score).toBeLessThan(100);
  });
});
