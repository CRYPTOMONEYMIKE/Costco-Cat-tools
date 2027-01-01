import { describe, expect, it } from "vitest";
import { DEMO_PRESETS, scanDemoPreset } from "../src/lib/presets";
import {
  assembleScanResult,
  computeExposure,
  computeLivesLeft,
  gradeFromLives,
  valueAtRiskPct,
} from "../src/lib/score";
import type { ScoredToken } from "../src/lib/types";

function token(partial: Partial<ScoredToken> & Pick<ScoredToken, "mint" | "bucket" | "valueUsd">): ScoredToken {
  return {
    symbol: partial.symbol ?? partial.mint,
    name: partial.name ?? partial.mint,
    amount: 1,
    decimals: 0,
    program: "spl",
    simulated: true,
    priceUsd: partial.valueUsd,
    liquidityUsd: 1000,
    lpLockedPct: 100,
    flags: partial.flags ?? [],
    reasons: [],
    pairUrl: null,
    rugcheckAvailable: true,
    ...partial,
  };
}

describe("portfolio exposure and health math", () => {
  it("computes safe / caution / high value percentages", () => {
    const exposure = computeExposure([
      token({ mint: "a", bucket: "safe", valueUsd: 70 }),
      token({ mint: "b", bucket: "caution", valueUsd: 20 }),
      token({ mint: "c", bucket: "high", valueUsd: 10 }),
    ]);
    expect(exposure.totalUsd).toBe(100);
    expect(exposure.safePct).toBeCloseTo(70);
    expect(exposure.cautionPct).toBeCloseTo(20);
    expect(exposure.highPct).toBeCloseTo(10);
    expect(valueAtRiskPct(exposure)).toBeCloseTo(10 + 20 * 0.35);
  });

  it("treats an empty or zero-value book as 0% exposure", () => {
    const exposure = computeExposure([]);
    expect(exposure.totalUsd).toBe(0);
    expect(exposure.safePct).toBe(0);
    expect(computeLivesLeft([])).toBe(9);
  });

  it("maps lives to Wallet Health Grades", () => {
    const calm = computeExposure([token({ mint: "a", bucket: "safe", valueUsd: 100 })]);
    expect(gradeFromLives(9, calm)).toBe("A");
    expect(gradeFromLives(8, calm)).toBe("B");
    expect(gradeFromLives(7, calm)).toBe("B");
    expect(gradeFromLives(5, calm)).toBe("C");
    expect(gradeFromLives(3, calm)).toBe("D");
    expect(gradeFromLives(2, calm)).toBe("F");
    expect(gradeFromLives(0, calm)).toBe("F");
  });

  it("drops lives when high-risk flags and value concentration appear", () => {
    const tokens = [
      token({
        mint: "risk",
        bucket: "high",
        valueUsd: 80,
        flags: [
          { id: "mintAuthority", label: "Mint authority active", severity: "high", detail: "" },
          { id: "dead", label: "Dead / no liquidity", severity: "high", detail: "" },
        ],
      }),
      token({ mint: "ok", bucket: "safe", valueUsd: 20 }),
    ];
    const lives = computeLivesLeft(tokens);
    expect(lives).toBeLessThan(9);
    expect(lives).toBeGreaterThanOrEqual(0);
  });

  it("assembles a full scan result with grade, lives, and summary", () => {
    const result = assembleScanResult({
      source: "demo",
      wallet: null,
      presetId: "x",
      presetName: "X",
      tokens: [token({ mint: "a", bucket: "safe", valueUsd: 50 })],
      stats: { accountsSeen: 1, scanned: 1, skippedDust: 0, skippedOverflow: 0 },
    });
    expect(result.grade).toBe("A");
    expect(result.livesLeft).toBe(9);
    expect(result.summary.length).toBeGreaterThan(20);
  });
});

describe("demo preset scoring targets", () => {
  it("scores the three built-in portfolios to the advertised lives and grades", () => {
    const degen = scanDemoPreset("degen-trench-survivor");
    const clean = scanDemoPreset("clean-blue-chip");
    const risky = scanDemoPreset("high-risk-red-flag");

    expect(degen.livesLeft).toBe(5);
    expect(clean.livesLeft).toBe(9);
    expect(clean.grade).toBe("A");
    expect(risky.livesLeft).toBe(2);
    expect(risky.grade).toBe("F");
    expect(DEMO_PRESETS).toHaveLength(3);
  });
});
