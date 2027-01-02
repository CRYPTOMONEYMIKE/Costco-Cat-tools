import { describe, expect, it } from "vitest";
import { analyze } from "./math";
import { PRESETS } from "./presets";
import { floatSentence, kidSummary, plainTextSummary, technicalLines } from "./summary";
import { utcDateStamp, utcStamp } from "./format";
import { REVOKE_DELAY_MS, wrapLines } from "./exportCard";

describe("plain-English summaries", () => {
  it("explains low float in everyday language", () => {
    const analysis = analyze(PRESETS[1].inputs);
    expect(floatSentence(analysis)).toMatch(/Only 12% of supply is circulating/);
    expect(floatSentence(analysis)).toMatch(/88% overhang/);
  });

  it("drops Only when at least half the supply is circulating", () => {
    const analysis = analyze(PRESETS[0].inputs);
    expect(analysis.valuation.floatRatio).toBeGreaterThanOrEqual(0.5);
    expect(floatSentence(analysis)).toBe("80% of supply is circulating — 20% overhang waiting to unlock.");
    expect(floatSentence(analysis).startsWith("Only ")).toBe(false);
  });

  it("says there is no overhang when everything is circulating", () => {
    const analysis = analyze({
      ...PRESETS[0].inputs,
      circulatingSupply: PRESETS[0].inputs.totalSupply,
    });
    expect(floatSentence(analysis)).toMatch(/no unlock overhang/i);
  });

  it("includes the required footer and UTC stamp in the copy summary", () => {
    const stamp = utcStamp(new Date(Date.UTC(2026, 11, 23, 6, 18)));
    expect(stamp).toBe("Simulated 2026-12-23 06:18 UTC");
    const text = plainTextSummary(analyze(PRESETS[0].inputs), PRESETS[0], stamp);
    expect(text).toContain("NFA · Research aid only. Not affiliated with Costco Wholesale.");
    expect(text).toContain(stamp);
  });

  it("keeps the PNG object URL alive for at least 5 seconds", () => {
    expect(REVOKE_DELAY_MS).toBeGreaterThanOrEqual(5000);
  });

  it("caps wrapped report-card text at maxLines and ellipsizes the last line", () => {
    const measure = (value: string) => value.length;
    const lines = wrapLines(
      "Healthy Fair Launch market cap is large while FDV is larger and unlocks keep arriving every month for a year",
      24,
      measure,
      3,
    );
    expect(lines.length).toBeLessThanOrEqual(3);
    expect(lines).toHaveLength(3);
    expect(lines[2].endsWith("…")).toBe(true);
    expect(lines.join(" ").includes("If…")).toBe(false);
  });

  it("formats the PNG filename date as YYYY-MM-DD in UTC", () => {
    expect(utcDateStamp(new Date(Date.UTC(2026, 11, 23, 6, 18)))).toBe("2026-12-23");
  });

  it("shows the constant-product identity in the technical breakdown", () => {
    const lines = technicalLines(analyze(PRESETS[2].inputs)).join("\n");
    expect(lines).toContain("k = x · y");
    expect(lines).toContain("FDV");
    expect(kidSummary(analyze(PRESETS[2].inputs), PRESETS[2].name).body.length).toBeGreaterThan(40);
  });
});
