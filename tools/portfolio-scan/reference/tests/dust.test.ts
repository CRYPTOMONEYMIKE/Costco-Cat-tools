import { describe, expect, it } from "vitest";
import { filterDustAndCap, isDustHolding, isZeroBalance, type PricedHolding } from "../src/lib/dust";
import { USDC_MINT, WRAPPED_SOL_MINT } from "../src/lib/constants";

function holding(partial: Partial<PricedHolding> & Pick<PricedHolding, "mint" | "amount">): PricedHolding {
  return {
    symbol: partial.symbol ?? "TKN",
    name: partial.name ?? "Token",
    decimals: 6,
    program: "spl",
    priceUsd: partial.priceUsd ?? 1,
    valueUsd: partial.valueUsd ?? (partial.priceUsd ?? 1) * partial.amount,
    liquidityUsd: partial.liquidityUsd ?? 50_000,
    ...partial,
  };
}

describe("dust and spam filtering", () => {
  it("treats zero balances as dust", () => {
    expect(isZeroBalance(0)).toBe(true);
    expect(isDustHolding(holding({ mint: "abc", amount: 0, valueUsd: 0 }))).toBe(true);
  });

  it("skips priced holdings worth less than one dollar", () => {
    expect(isDustHolding(holding({ mint: "abc", amount: 0.2, priceUsd: 1, valueUsd: 0.2 }))).toBe(true);
    expect(isDustHolding(holding({ mint: USDC_MINT, amount: 0.4, priceUsd: 1, valueUsd: 0.4 }))).toBe(true);
  });

  it("keeps meaningful SOL and established balances", () => {
    expect(
      isDustHolding(
        holding({
          mint: WRAPPED_SOL_MINT,
          amount: 2,
          program: "native",
          priceUsd: 148,
          valueUsd: 296,
        }),
      ),
    ).toBe(false);
  });

  it("skips URL spam labels and caps the scan set", () => {
    const rows: PricedHolding[] = [
      holding({ mint: WRAPPED_SOL_MINT, amount: 3, program: "native", priceUsd: 100, valueUsd: 300 }),
      holding({ mint: "spam", amount: 10, symbol: "CLAIM", name: "Visit https://spam.test", valueUsd: 40 }),
      holding({ mint: "dust", amount: 1, priceUsd: 0.1, valueUsd: 0.1 }),
      holding({ mint: "zero", amount: 0, valueUsd: 0 }),
    ];
    for (let i = 0; i < 40; i += 1) {
      rows.push(holding({ mint: `keep-${i}`, amount: 10, priceUsd: 2, valueUsd: 20 + i }));
    }
    const result = filterDustAndCap(rows, 28);
    expect(result.accountsSeen).toBe(44);
    expect(result.skippedDust).toBeGreaterThanOrEqual(3);
    expect(result.kept).toHaveLength(28);
    expect(result.skippedOverflow).toBe(13);
    expect(result.kept.some((row) => row.mint === "spam")).toBe(false);
    expect(result.kept[0]?.mint).toBe(WRAPPED_SOL_MINT);
  });
});
