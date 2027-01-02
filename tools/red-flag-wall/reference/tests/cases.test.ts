import { describe, expect, it } from "vitest";
import { CASE_STUDIES } from "../src/data/cases";
import { CATEGORIES, SEVERITIES } from "../src/lib/types";

const FORBIDDEN = [/\$ccat\b/i, /\bccat\b/i, /costco cat/i, /costcocat/i, /\bdoxx?ed?\b/i];

function flatten(study: (typeof CASE_STUDIES)[number]): string {
  return [
    study.id,
    study.title,
    study.pattern,
    study.category,
    study.severity,
    study.chain,
    study.fictionalTicker,
    study.summary,
    study.lesson,
    ...study.redFlags,
    ...study.spotChecks,
    ...study.timeline.flatMap((step) => [step.title, step.detail]),
  ].join("\n");
}

describe("case study archive", () => {
  it("contains 8 to 10 rich educational cases", () => {
    expect(CASE_STUDIES.length).toBeGreaterThanOrEqual(8);
    expect(CASE_STUDIES.length).toBeLessThanOrEqual(10);
  });

  it("covers the required scam archetypes", () => {
    const blob = CASE_STUDIES.map((study) => `${study.pattern} ${study.title}`).join(" | ");
    expect(blob).toMatch(/Copy-Paste Dev Rings/i);
    expect(blob).toMatch(/Serial Ruggers/i);
    expect(blob).toMatch(/Fake Liquidity Lock/i);
    expect(blob).toMatch(/Bundled Launch/i);
    expect(blob).toMatch(/Copycat Tickers/i);
    expect(blob).toMatch(/Wallet Drainer/i);
    expect(blob).toMatch(/Freeze-Authority/i);
    expect(blob).toMatch(/Fake Airdrop/i);
  });

  it("gives every case a timeline, checklist, and red flags", () => {
    for (const study of CASE_STUDIES) {
      expect(study.timeline.length).toBeGreaterThanOrEqual(4);
      expect(study.timeline.length).toBeLessThanOrEqual(5);
      expect(study.spotChecks.length).toBeGreaterThanOrEqual(3);
      expect(study.spotChecks.length).toBeLessThanOrEqual(4);
      expect(study.redFlags.length).toBeGreaterThanOrEqual(3);
      expect(CATEGORIES).toContain(study.category);
      expect(SEVERITIES).toContain(study.severity);
    }
  });

  it("never uses Costco Cat or $CCAT as a scam example", () => {
    for (const study of CASE_STUDIES) {
      const text = flatten(study);
      for (const pattern of FORBIDDEN) {
        expect(text).not.toMatch(pattern);
      }
    }
  });

  it("uses unique ids", () => {
    const ids = CASE_STUDIES.map((study) => study.id);
    expect(new Set(ids).size).toBe(ids.length);
  });
});
