import { describe, expect, it } from "vitest";
import { buildDemoReport } from "../src/lib/demos";
import { bpsToPercent, formatShareLine, formatSol } from "../src/lib/format";
import {
  buildVerdictCardModel,
  formatCurveWaiting,
  verdictHeadline,
} from "../src/lib/verdict";
import { sanitizeDownloadSymbol } from "../src/lib/verdictCard";

describe("verdict card formatting", () => {
  it("formats the single-creator demo card", () => {
    const report = buildDemoReport("single");
    const model = buildVerdictCardModel(report);
    expect(verdictHeadline(report)).toBe("100% of creator fees go to one wallet");
    expect(model.eyebrow).toContain("DEMO");
    expect(model.headline).toContain("one wallet");
    expect(model.detailLines[0]).toContain("100%");
    expect(model.vaultLine).toContain("1.284 SOL");
    expect(model.warning).toBeNull();
    expect(model.footer).toContain("costcocat.com");
    expect(model.footer).toContain("Not affiliated with Costco Wholesale.");
  });

  it("warns when a 60/40 split can still change", () => {
    const report = buildDemoReport("sharing-open");
    const model = buildVerdictCardModel(report);
    expect(report.recipients.map((item) => item.shareBps)).toEqual([6000, 4000]);
    expect(model.headline).toContain("can still change");
    expect(model.warning).toMatch(/can still be changed/i);
    expect(model.detailLines.join(" ")).toContain("60%");
    expect(model.detailLines.join(" ")).toContain("40%");
  });

  it("marks a revoked admin split as locked", () => {
    const report = buildDemoReport("sharing-locked");
    const model = buildVerdictCardModel(report);
    expect(report.adminRevoked).toBe(true);
    expect(model.headline).toContain("locked");
    expect(model.warning).toMatch(/locked/i);
    const total = report.recipients.reduce((sum, item) => sum + item.shareBps, 0);
    expect(total).toBe(10_000);
  });

  it("formats percents and SOL amounts", () => {
    expect(bpsToPercent(6000)).toBe("60%");
    expect(bpsToPercent(10_000)).toBe("100%");
    expect(formatSol(1_284_000_000)).toBe("1.284 SOL");
    expect(formatShareLine(buildDemoReport("single").creator!, 10_000)).toContain(
      "100%",
    );
  });

  it("does not label a non-SOL quote fee as SOL", () => {
    const report = buildDemoReport("single");
    report.curveCreatorFeeLamports = 7356953;
    report.flags.quoteMint = "A7bdiYdS5GjqGFtxf17ppRHtDKPkkRqbKtR27dxvQXaS";
    expect(formatCurveWaiting(report)).toBe("7356953 quote-token units");
  });

  it("sanitizes verdict card download names", () => {
    expect(sanitizeDownloadSymbol("TRAIL")).toBe("trail");
    expect(sanitizeDownloadSymbol("Weird Coin!")).toBe("weird-coin");
    expect(sanitizeDownloadSymbol("$$$")).toBe("coin");
    expect(sanitizeDownloadSymbol(null)).toBe("coin");
  });
});
