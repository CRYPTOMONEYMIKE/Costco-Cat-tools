import { describe, expect, it } from "vitest";
import { isDustAmount, isLookalikeAddress, lookalikeMatch } from "@/lib/addresses";
import { scanDemoWallet } from "@/lib/demos";
import { analyzeTransfers, findDustFloods, findSpoofPairs } from "@/lib/poison";
import type { WalletTransfer } from "@/lib/types";

const REAL = "5JqcXRFTvUUa5LKiQMRGaKJ7Rm6MT63UrV3d2J8Cv6BM";
const SPOOF = "5JqcXZ3oQVwBHHkoUzXta7Vf2RsJsUKKpCxPeaVCv6BM";
const OTHER = "VSBo4bF9umaztusQRvdzsGMGRW9wCQe9QYS4B1YMA9T";

function tx(
  counterparty: string,
  amount: number,
  asset: WalletTransfer["asset"] = "SOL",
): WalletTransfer {
  return {
    signature: `${counterparty}-${amount}-${asset}`,
    counterparty,
    direction: "in",
    asset,
    amount,
    rawAmount: String(amount),
    dust: isDustAmount(asset, amount),
  };
}

describe("vanity lookalike detection", () => {
  it("flags addresses that share >= 3 leading and >= 3 trailing characters", () => {
    expect(isLookalikeAddress(REAL, SPOOF)).toBe(true);
    const match = lookalikeMatch(REAL, SPOOF);
    expect(match?.prefixLength).toBeGreaterThanOrEqual(3);
    expect(match?.suffixLength).toBeGreaterThanOrEqual(3);
  });

  it("does not flag unrelated addresses or exact matches", () => {
    expect(isLookalikeAddress(REAL, OTHER)).toBe(false);
    expect(isLookalikeAddress(REAL, REAL)).toBe(false);
  });

  it("detects a dust spoof of a real higher-value counterparty", () => {
    const pairs = findSpoofPairs([
      tx(REAL, 2.5),
      tx(SPOOF, 0.000001),
      tx(OTHER, 0.000001),
    ]);
    expect(pairs).toHaveLength(1);
    expect(pairs[0].realAddress).toBe(REAL);
    expect(pairs[0].spoofAddress).toBe(SPOOF);
  });
});

describe("dust threshold detection", () => {
  it("treats sub-0.001 SOL and sub-0.01 USDC as dust, including zero", () => {
    expect(isDustAmount("SOL", 0)).toBe(true);
    expect(isDustAmount("SOL", 0.000999)).toBe(true);
    expect(isDustAmount("SOL", 0.001)).toBe(false);
    expect(isDustAmount("USDC", 0.009)).toBe(true);
    expect(isDustAmount("USDC", 0.01)).toBe(false);
  });

  it("groups repeated dust pings from unknown senders", () => {
    const floods = findDustFloods([
      tx(OTHER, 0.000001),
      tx(OTHER, 0),
      tx(REAL, 1.2),
    ]);
    expect(floods).toHaveLength(1);
    expect(floods[0].count).toBe(2);
  });
});

describe("demo scenarios", () => {
  it("marks the poisoned active wallet as HIGH RISK with 3 spoofs", () => {
    const report = scanDemoWallet("poisoned");
    expect(report.verdict).toBe("HIGH RISK");
    expect(report.spoofPairs).toHaveLength(3);
    expect(report.headline).toMatch(/3 spoofed lookalike addresses/i);
    expect(report.headline).toMatch(/do NOT copy addresses from your wallet history/i);
  });

  it("marks the dust-spammed wallet as CAUTION with 8 tiny pings and no vanity match", () => {
    const report = scanDemoWallet("dust");
    expect(report.verdict).toBe("CAUTION");
    expect(report.spoofPairs).toHaveLength(0);
    expect(report.dustPingCount).toBe(8);
  });

  it("marks the clean wallet as CLEAN with zero spoofs", () => {
    const report = scanDemoWallet("clean");
    expect(report.verdict).toBe("CLEAN");
    expect(report.spoofPairs).toHaveLength(0);
    expect(report.dustPingCount).toBe(0);
  });

  it("never uses banned phrasing in demo headlines", () => {
    for (const id of ["poisoned", "dust", "clean"] as const) {
      const report = analyzeTransfers(
        scanDemoWallet(id).wallet,
        scanDemoWallet(id).transfers,
        { source: "demo", demoId: id },
      );
      const blob = `${report.headline} ${report.technical.join(" ")}`.toLowerCase();
      expect(blob).not.toMatch(/doxxed|doxed|zero minimum/);
    }
  });
});
