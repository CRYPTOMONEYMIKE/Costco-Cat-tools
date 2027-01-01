import { describe, expect, it } from "vitest";
import { DEMO_WALLETS, demoReport } from "../lib/demos";
import { buildSummary } from "../lib/summary";

describe("demo scenarios", () => {
  it("active trader has 64 SPL and 18 Token-2022 empty accounts near 0.167 SOL", () => {
    const report = demoReport("trader", 100);
    expect(report.splEmptyCloseable).toBe(64);
    expect(report.token2022EmptyCloseable).toBe(18);
    expect(report.emptyCloseable).toHaveLength(82);
    expect(report.recoverableSol).toBeCloseTo(0.16722096, 8);
    expect(report.dustCount).toBe(2);
    const summary = buildSummary(report, { demoName: DEMO_WALLETS.trader.name });
    expect(summary.headline).toMatch(/82 empty token accounts/);
    expect(summary.headline).toMatch(/0\.1672 SOL/);
  });

  it("clean wallet has nothing to reclaim", () => {
    const report = demoReport("clean", 100);
    expect(report.emptyCloseable).toHaveLength(0);
    expect(report.recoverableLamports).toBe(0);
    expect(report.frozenCount).toBe(0);
    const summary = buildSummary(report);
    expect(summary.headline).toMatch(/0 empty token accounts/);
  });

  it("frozen trap has 12 empty accounts and 5 frozen", () => {
    const report = demoReport("frozen", 100);
    const emptyTotal = report.emptyCloseable.length + report.frozenEmpty.length;
    expect(emptyTotal).toBe(12);
    expect(report.frozenEmpty).toHaveLength(5);
    expect(report.emptyCloseable).toHaveLength(7);
    expect(report.frozenCount).toBe(5);
    expect(report.recoverableLamports).toBe(7 * 2_039_280);
    const summary = buildSummary(report, { demoName: DEMO_WALLETS.frozen.name });
    expect(summary.detail).toMatch(/frozen/i);
  });
});
