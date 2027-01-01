import { describe, expect, it } from "vitest";
import { pickBestPair } from "../src/lib/market";

const MINT = "Mint111111111111111111111111111111111111111";
const OTHER = "Other11111111111111111111111111111111111111";

describe("pickBestPair", () => {
  it("returns null when the mint only appears as a quote token", () => {
    const pairs = [
      {
        baseToken: { address: OTHER, name: "Other Coin", symbol: "OTH" },
        quoteToken: { address: MINT, symbol: "MINT" },
        priceUsd: "1.23",
        liquidity: { usd: 9000 },
      },
    ];
    expect(pickBestPair(pairs, MINT)).toBeNull();
  });

  it("picks the highest-liquidity pair where the mint is the base token", () => {
    const pairs = [
      {
        baseToken: { address: MINT, name: "Trail", symbol: "TRL" },
        quoteToken: { address: OTHER },
        priceUsd: "0.01",
        liquidity: { usd: 10 },
      },
      {
        baseToken: { address: MINT, name: "Trail", symbol: "TRL" },
        quoteToken: { address: OTHER },
        priceUsd: "0.02",
        liquidity: { usd: 500 },
      },
    ];
    expect(pickBestPair(pairs, MINT)?.priceUsd).toBe("0.02");
  });
});
