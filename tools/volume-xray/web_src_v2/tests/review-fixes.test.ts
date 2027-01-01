import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";
import { detectConcentration } from "@/lib/detectors";
import { buildPlainEnglish } from "@/lib/explain";
import { parseCappedJson, rateLimit, resetRateLimitForTests } from "@/lib/proxy";
import { createRequestGuard } from "@/lib/requestGuard";
import { analyzeTape } from "@/lib/score";
import { getScenario } from "@/lib/scenarios";
import { softenMajorMarketScores } from "@/lib/soften";
import { repeatTrades, sampleMarket, trade } from "./helpers";

describe("review must-fix scoring", () => {
  it("does not heavily penalize deep-liquidity majors for MM concentration", () => {
    const trades = [
      ...repeatTrades(90, (i) =>
        trade({
          wallet: "MarketMaker111111111111111111111111111111",
          side: i < 70 ? "buy" : "sell",
          volumeUsd: 900 + i * 35,
          timestamp: i * 90_000,
        }),
      ),
      ...repeatTrades(210, (i) =>
        trade({
          wallet: `Retail${i % 55}`,
          side: i % 3 ? "buy" : "sell",
          volumeUsd: 20 + (i % 17) * 11,
          timestamp: 9_000_000 + i * 9_000,
        }),
      ),
    ];
    const result = analyzeTape({
      trades,
      market: sampleMarket({
        liquidityUsd: 1_400_000,
        volume: { m5: 2000, h1: 18000, h6: 90000, h24: 620000 },
      }),
      source: "live",
    });
    expect(result.uniqueWallets).toBeGreaterThanOrEqual(40);
    expect(result.verdict).toBe("organic");
    expect(result.organicScore).toBeGreaterThanOrEqual(72);
  });

  it("softens round-size penalties when unique-wallet diversity is high", () => {
    const trades = repeatTrades(300, (i) =>
      trade({
        wallet: `W${i % 90}`,
        side: i % 2 ? "buy" : "sell",
        volumeUsd: i < 50 ? 200 : 15 + (i % 40) * 3.3,
        timestamp: i * 8_000,
      }),
    );
    const softened = softenMajorMarketScores({
      market: sampleMarket({ liquidityUsd: 2_000_000 }),
      uniqueWallets: 90,
      uniqueRatio: 0.3,
      tradeCount: 300,
      pingPongTradeShare: 0.02,
      uniqueScore: 60,
      concentrationScore: 60,
      identicalScore: 12,
      pingPongScore: 90,
    });
    expect(softened.appliedRoundSizeSoftening).toBe(true);
    expect(softened.identicalScore).toBeGreaterThanOrEqual(80);

    const result = analyzeTape({
      trades,
      market: sampleMarket({
        liquidityUsd: 2_000_000,
        volume: { m5: 4000, h1: 30000, h6: 180000, h24: 3_400_000 },
      }),
      source: "live",
    });
    expect(result.identicalClusterCount).toBeGreaterThanOrEqual(40);
    expect(result.verdict).toBe("organic");
  });

  it("still flags a wash loop on a thin pool", () => {
    const scenario = getScenario("wash-loop")!;
    const result = analyzeTape({
      trades: scenario.trades,
      market: scenario.market,
      source: "scenario",
    });
    expect(result.verdict).toBe("wash");
  });
});

describe("review should-fix items", () => {
  it("computes top-wallet volume share from the USD-volume leader", () => {
    const trades = [
      ...repeatTrades(20, (i) =>
        trade({ wallet: "BusySmall", side: "buy", volumeUsd: 10, timestamp: i * 1000 }),
      ),
      trade({ wallet: "QuietWhale", side: "sell", volumeUsd: 5000, timestamp: 50_000 }),
    ];
    const signal = detectConcentration(trades);
    expect(signal.topWallet).toBe("BusySmall");
    expect(signal.topWalletTradeShare).toBeCloseTo(20 / 21);
    expect(signal.topWalletVolumeShare).toBeCloseTo(5000 / 5200);
  });

  it("uses top-3 wallet copy instead of a 4-wallet mismatch", () => {
    const text = buildPlainEnglish({
      verdict: "wash",
      tradeCount: 300,
      uniqueWallets: 6,
      pingPongTrades: 40,
      pingPongWalletCount: 2,
      topWalletCountForShare: 3,
      topShareTrades: 240,
      identicalCount: 10,
      identicalUsd: 25,
      buyShare: 0.5,
      volLiqRatio: 12,
      limitedTape: false,
    });
    expect(text).toContain("top 3 wallets");
    expect(text).not.toContain("just 4 wallets");
  });

  it("does not call a thin buy-only tape organic", () => {
    const trades = repeatTrades(12, (i) =>
      trade({ wallet: `W${i}`, side: "buy", volumeUsd: 18 + i, timestamp: i * 1000 }),
    );
    const result = analyzeTape({ trades, market: sampleMarket(), source: "live" });
    expect(result.verdict).not.toBe("organic");
    expect(result.plainEnglish.toLowerCase()).not.toContain("real crowd");
  });

  it("does not mark a normal organic histogram as a robotic spike", () => {
    const scenario = getScenario("organic-tape")!;
    const result = analyzeTape({
      trades: scenario.trades,
      market: scenario.market,
      source: "scenario",
    });
    expect(result.histogram.some((bin) => bin.spike)).toBe(false);
  });

  it("marks limited tape when fewer than 25 trades return", () => {
    const trades = repeatTrades(18, (i) =>
      trade({
        wallet: `W${i}`,
        side: i % 2 ? "buy" : "sell",
        volumeUsd: 12 + i,
        timestamp: i * 20_000,
      }),
    );
    const result = analyzeTape({ trades, market: sampleMarket(), source: "live" });
    expect(result.limitedTape).toBe(true);
  });

  it("ignores stale request ids after a newer scan starts", () => {
    const guard = createRequestGuard();
    const first = guard.begin();
    const second = guard.begin();
    expect(first.signal.aborted).toBe(true);
    expect(guard.isCurrent(first.id)).toBe(false);
    expect(guard.isCurrent(second.id)).toBe(true);
  });

  it("caps and parses proxy JSON instead of forwarding raw bodies", () => {
    expect(parseCappedJson("{nope", 100).ok).toBe(false);
    expect(parseCappedJson("{\"ok\":true}", 100)).toEqual({ ok: true, value: { ok: true } });
    expect(parseCappedJson("x".repeat(12), 8).ok).toBe(false);
  });

  it("rate-limits repeated proxy lookups", () => {
    resetRateLimitForTests();
    const key = "test-client";
    for (let i = 0; i < 40; i += 1) {
      expect(rateLimit(key, 1_000).ok).toBe(true);
    }
    expect(rateLimit(key, 1_000).ok).toBe(false);
  });

  it("ships a 1200x630 og.jpg", () => {
    const file = readFileSync(path.resolve("public/og.jpg"));
    expect(file.subarray(0, 3).equals(Buffer.from([0xff, 0xd8, 0xff]))).toBe(true);
    let offset = 2;
    let width = 0;
    let height = 0;
    while (offset < file.length - 8) {
      if (file[offset] !== 0xff) {
        offset += 1;
        continue;
      }
      const marker = file[offset + 1];
      if (marker === 0xc0 || marker === 0xc1 || marker === 0xc2) {
        height = file.readUInt16BE(offset + 5);
        width = file.readUInt16BE(offset + 7);
        break;
      }
      const size = file.readUInt16BE(offset + 2);
      offset += 2 + size;
    }
    expect(width).toBe(1200);
    expect(height).toBe(630);
  });
});
