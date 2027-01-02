import { describe, expect, it } from "vitest";
import { analyzeHolders } from "./clusters";
import { buildDemoScan } from "./presets";
import { buildPlainSummary } from "./summary";
import { buildVerdict, HONEST_LIMIT } from "./verdict";
import type { RugReport } from "./types";

describe("plain-English verdict", () => {
  it("says when no linked clusters are found", () => {
    const report: RugReport = {
      topHolders: [
        { address: "a", owner: "a", pct: 10 },
        { address: "b", owner: "b", pct: 8 },
      ],
    };
    const analysis = analyzeHolders(report, []);
    expect(buildVerdict(analysis)).toBe("No linked insider clusters found in top holders.");
  });

  it("summarizes cluster count, wallets, and top cluster share", () => {
    const demo = buildDemoScan("2026-12-23T07:00:00.000Z");
    const verdict = buildVerdict(demo.analysis);
    expect(verdict).toContain("2 linked clusters control");
    expect(verdict).toContain("across 6 wallets");
    expect(verdict).toContain("top cluster alone holds");
    expect(HONEST_LIMIT.toLowerCase()).toContain("cex");
  });

  it("does not claim there are no clusters when the insider graph failed", () => {
    const report: RugReport = {
      topHolders: [
        { address: "a", owner: "a", pct: 10 },
        { address: "b", owner: "b", pct: 8 },
      ],
    };
    const analysis = analyzeHolders(report, []);
    expect(buildVerdict(analysis, { graphFailed: true })).toBe(
      "Insider-cluster data could not be loaded, so linked wallets cannot be judged from this scan.",
    );
    expect(buildVerdict(analysis, { graphFailed: true })).not.toContain(
      "No linked insider clusters found in top holders.",
    );
  });

  it("explains a missing holder list", () => {
    const analysis = analyzeHolders({ topHolders: [] }, []);
    expect(buildVerdict(analysis, { holdersMissing: true })).toMatch(/cannot judge concentration/i);
  });

  it("builds a copyable summary with the required footer", () => {
    const demo = buildDemoScan("2026-12-23T07:00:00.000Z");
    const summary = buildPlainSummary(demo);
    expect(summary).toContain("NFA · Research aid only. Not affiliated with Costco Wholesale.");
    expect(summary).toContain("Top-10 excluding labeled pools/lockers");
    expect(summary).toContain("Scanned 2026-12-23 07:00 UTC");
  });
});
