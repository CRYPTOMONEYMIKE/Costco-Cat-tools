import { describe, expect, it } from "vitest";
import { analyzeTape, MIXED_THRESHOLD, ORGANIC_THRESHOLD, verdictFromScore } from "@/lib/score";
import { getScenario, SCENARIOS } from "@/lib/scenarios";
import { repeatTrades, sampleMarket, trade } from "./helpers";

describe("scoring boundaries", () => {
  it("maps score thresholds onto the three verdicts", () => {
    expect(verdictFromScore(ORGANIC_THRESHOLD, 40)).toBe("organic");
    expect(verdictFromScore(ORGANIC_THRESHOLD - 0.01, 40)).toBe("mixed");
    expect(verdictFromScore(MIXED_THRESHOLD, 40)).toBe("mixed");
    expect(verdictFromScore(MIXED_THRESHOLD - 0.01, 40)).toBe("wash");
  });

  it("holds the verdict when there are too few trades", () => {
    expect(verdictFromScore(99, 0)).toBe("insufficient");
    expect(verdictFromScore(99, 1)).toBe("insufficient");
    expect(verdictFromScore(10, 7)).toBe("insufficient");
    expect(verdictFromScore(10, 8)).toBe("wash");
  });
});

describe("edge cases", () => {
  it("handles 0 trades", () => {
    const result = analyzeTape({ trades: [], market: sampleMarket(), source: "live", limitedTape: true });
    expect(result.tradeCount).toBe(0);
    expect(result.verdict).toBe("insufficient");
    expect(result.uniqueWallets).toBe(0);
    expect(result.plainEnglish.toLowerCase()).toContain("no recent trades");
  });

  it("handles 1 trade", () => {
    const result = analyzeTape({
      trades: [trade({ wallet: "Solo", side: "buy", volumeUsd: 19.5, timestamp: 1 })],
      market: sampleMarket(),
      source: "live",
    });
    expect(result.tradeCount).toBe(1);
    expect(result.verdict).toBe("insufficient");
    expect(result.plainEnglish).toContain("Only 1 recent trade");
  });

  it("handles zero liquidity without throwing", () => {
    const trades = repeatTrades(40, (i) =>
      trade({ wallet: `W${i}`, side: i % 2 ? "buy" : "sell", volumeUsd: 10 + i, timestamp: i * 20_000 }),
    );
    const result = analyzeTape({
      trades,
      market: sampleMarket({ liquidityUsd: 0, volume: { m5: 10, h1: 20, h6: 30, h24: 90000 } }),
      source: "live",
    });
    expect(result.volLiqRatio).toBeNull();
    expect(result.signals.find((s) => s.id === "volliq")?.organicScore).toBeLessThan(20);
    expect(Number.isFinite(result.organicScore)).toBe(true);
  });
});

describe("built-in scenarios", () => {
  it("includes three realistic scenarios with the expected verdicts", () => {
    expect(SCENARIOS).toHaveLength(3);
    for (const scenario of SCENARIOS) {
      const result = analyzeTape({
        trades: scenario.trades,
        market: scenario.market,
        source: "scenario",
        scenarioId: scenario.id,
        tokenLabel: scenario.tokenSymbol,
        tokenAddress: scenario.tokenAddress,
      });
      expect(scenario.trades.length).toBe(300);
      expect(result.verdict).toBe(scenario.expectedVerdict);
    }
  });

  it("marks the classic wash loop as likely wash-traded", () => {
    const scenario = getScenario("wash-loop")!;
    const result = analyzeTape({
      trades: scenario.trades,
      market: scenario.market,
      source: "scenario",
      tokenLabel: scenario.tokenSymbol,
    });
    expect(result.verdict).toBe("wash");
    expect(result.verdictLabel).toBe("LIKELY WASH-TRADED");
    expect(result.uniqueWallets).toBe(6);
    expect(result.pingPongTradeShare).toBeGreaterThan(0.75);
    expect(result.identicalClusterCount).toBeGreaterThanOrEqual(40);
    expect(result.plainEnglish).toMatch(/of the last 300 trades/);
  });

  it("marks mixed launch hype as mixed", () => {
    const scenario = getScenario("mixed-hype")!;
    const result = analyzeTape({
      trades: scenario.trades,
      market: scenario.market,
      source: "scenario",
    });
    expect(result.verdict).toBe("mixed");
    expect(result.verdictLabel).toBe("MIXED / WATCH CLOSELY");
  });

  it("marks healthy organic tape as organic volume", () => {
    const scenario = getScenario("organic-tape")!;
    const result = analyzeTape({
      trades: scenario.trades,
      market: scenario.market,
      source: "scenario",
    });
    expect(result.verdict).toBe("organic");
    expect(result.verdictLabel).toBe("ORGANIC VOLUME");
    expect(result.uniqueWallets).toBeGreaterThan(150);
  });

  it("never uses Costco Cat tickers as a wash example", () => {
    const blob = JSON.stringify(SCENARIOS).toLowerCase();
    expect(blob).not.toContain("ccat");
    expect(blob).not.toContain("costco cat");
    expect(blob).not.toContain("doxxed");
    expect(blob).not.toContain("doxed");
    expect(blob).not.toContain("zero minimum");
  });
});
