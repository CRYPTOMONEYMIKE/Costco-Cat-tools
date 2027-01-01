import { describe, expect, it } from "vitest";
import {
  detectCadence,
  detectConcentration,
  detectIdenticalSizes,
  detectPingPong,
  detectUniqueTraders,
  detectVolLiq,
} from "@/lib/detectors";
import { repeatTrades, sampleMarket, trade } from "./helpers";

describe("unique traders vs trade count", () => {
  it("scores a crowd of unique wallets as organic", () => {
    const trades = repeatTrades(100, (i) =>
      trade({ wallet: `W${i}`, side: i % 2 ? "buy" : "sell", volumeUsd: 10 + i, timestamp: i * 1000 }),
    );
    const signal = detectUniqueTraders(trades);
    expect(signal.uniqueWallets).toBe(100);
    expect(signal.uniqueRatio).toBe(1);
    expect(signal.organicScore).toBeGreaterThanOrEqual(90);
  });

  it("flags 12 wallets making 300 trades as heavy bot activity", () => {
    const trades = repeatTrades(300, (i) =>
      trade({
        wallet: `Bot${i % 12}`,
        side: i % 2 ? "buy" : "sell",
        volumeUsd: 25,
        timestamp: i * 1000,
      }),
    );
    const signal = detectUniqueTraders(trades);
    expect(signal.uniqueWallets).toBe(12);
    expect(signal.uniqueRatio).toBeCloseTo(0.04);
    expect(signal.organicScore).toBeLessThan(20);
  });

  it("handles 0 trades and 1 trade", () => {
    expect(detectUniqueTraders([]).tradeCount).toBe(0);
    const one = detectUniqueTraders([
      trade({ wallet: "A", side: "buy", volumeUsd: 12, timestamp: 1 }),
    ]);
    expect(one.uniqueWallets).toBe(1);
    expect(one.uniqueRatio).toBe(1);
  });
});

describe("top wallet concentration", () => {
  it("flags a single wallet dominating the tape", () => {
    const trades = [
      ...repeatTrades(80, (i) =>
        trade({ wallet: "WHALE", side: i % 2 ? "buy" : "sell", volumeUsd: 50, timestamp: i * 1000 }),
      ),
      ...repeatTrades(20, (i) =>
        trade({ wallet: `R${i}`, side: "buy", volumeUsd: 20, timestamp: 100000 + i * 1000 }),
      ),
    ];
    const signal = detectConcentration(trades);
    expect(signal.topWallet).toBe("WHALE");
    expect(signal.topWalletTradeShare).toBeCloseTo(0.8);
    expect(signal.organicScore).toBeLessThan(25);
  });

  it("scores a flat crowd as healthy", () => {
    const trades = repeatTrades(90, (i) =>
      trade({ wallet: `W${i}`, side: "buy", volumeUsd: 15 + (i % 7), timestamp: i * 1000 }),
    );
    const signal = detectConcentration(trades);
    expect(signal.top3TradeShare).toBeLessThan(0.1);
    expect(signal.organicScore).toBeGreaterThan(75);
  });
});

describe("ping-pong / round-trip wash detection", () => {
  it("detects buy and sell within 5 minutes for similar USD amounts", () => {
    const trades = [
      trade({ wallet: "BOT", side: "buy", volumeUsd: 50, timestamp: 0 }),
      trade({ wallet: "BOT", side: "sell", volumeUsd: 52, timestamp: 90_000 }),
      trade({ wallet: "HUMAN", side: "buy", volumeUsd: 18, timestamp: 10_000 }),
    ];
    const signal = detectPingPong(trades);
    expect(signal.pairCount).toBe(1);
    expect(signal.pingPongWallets).toContain("BOT");
    expect(signal.pingPongTradeShare).toBeCloseTo(2 / 3);
  });

  it("ignores round trips outside the 5 minute window or 15% size band", () => {
    const late = detectPingPong([
      trade({ wallet: "BOT", side: "buy", volumeUsd: 50, timestamp: 0 }),
      trade({ wallet: "BOT", side: "sell", volumeUsd: 50, timestamp: 6 * 60_000 }),
    ]);
    expect(late.pairCount).toBe(0);

    const skewed = detectPingPong([
      trade({ wallet: "BOT", side: "buy", volumeUsd: 50, timestamp: 0 }),
      trade({ wallet: "BOT", side: "sell", volumeUsd: 80, timestamp: 30_000 }),
    ]);
    expect(skewed.pairCount).toBe(0);
  });
});

describe("repeated identical trade sizes", () => {
  it("flags 40+ trades within 1% of the same USD amount", () => {
    const trades = repeatTrades(50, (i) =>
      trade({
        wallet: `W${i % 5}`,
        side: i % 2 ? "buy" : "sell",
        volumeUsd: 25 * (1 + ((i % 3) - 1) * 0.004),
        timestamp: i * 1000,
      }),
    );
    const signal = detectIdenticalSizes(trades);
    expect(signal.clusterCount).toBeGreaterThanOrEqual(40);
    expect(signal.clusterUsd).toBeGreaterThan(24);
    expect(signal.organicScore).toBeLessThan(20);
  });

  it("does not flag varied organic sizes", () => {
    const trades = repeatTrades(60, (i) =>
      trade({
        wallet: `W${i}`,
        side: "buy",
        volumeUsd: 10 + i * 3.7,
        timestamp: i * 1000,
      }),
    );
    const signal = detectIdenticalSizes(trades);
    expect(signal.clusterCount).toBeLessThan(8);
    expect(signal.organicScore).toBeGreaterThan(70);
  });
});

describe("buy/sell imbalance and cadence", () => {
  it("flags robotic 50/50 cadence from a tiny wallet set", () => {
    const trades = repeatTrades(80, (i) =>
      trade({
        wallet: `Bot${i % 4}`,
        side: i % 2 ? "buy" : "sell",
        volumeUsd: 25,
        timestamp: i * 20_000,
      }),
    );
    const signal = detectCadence(trades);
    expect(signal.roboticFiftyFifty).toBe(true);
    expect(signal.organicScore).toBeLessThan(20);
  });

  it("flags extreme 95%+ buy-only tape", () => {
    const trades = repeatTrades(40, (i) =>
      trade({
        wallet: `W${i}`,
        side: i === 0 ? "sell" : "buy",
        volumeUsd: 12 + i,
        timestamp: i * 1000,
      }),
    );
    const signal = detectCadence(trades);
    expect(signal.buyShare).toBeGreaterThanOrEqual(0.95);
    expect(signal.honeypotTape).toBe(true);
    expect(signal.organicScore).toBeLessThan(20);
  });
});

describe("volume-to-liquidity ratio", () => {
  it("flags extreme 24h volume versus liquidity with few unique wallets", () => {
    const signal = detectVolLiq(sampleMarket({ liquidityUsd: 4000, volume: { m5: 1, h1: 1, h6: 1, h24: 180000 } }), 0.04, 300);
    expect(signal.ratio).toBeGreaterThan(20);
    expect(signal.organicScore).toBeLessThan(20);
  });

  it("scores a normal ratio as healthy", () => {
    const signal = detectVolLiq(sampleMarket({ liquidityUsd: 200000, volume: { m5: 1, h1: 1, h6: 1, h24: 400000 } }), 0.6, 300);
    expect(signal.ratio).toBeCloseTo(2);
    expect(signal.organicScore).toBeGreaterThan(85);
  });

  it("handles zero liquidity", () => {
    const signal = detectVolLiq(sampleMarket({ liquidityUsd: 0, volume: { m5: 1, h1: 1, h6: 1, h24: 50000 } }), 0.2, 40);
    expect(signal.organicScore).toBeLessThan(15);
    expect(signal.ratio).toBe(Number.POSITIVE_INFINITY);
  });
});
