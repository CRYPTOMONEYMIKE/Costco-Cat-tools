import { describe, expect, it } from "vitest";
import { CASE_STUDIES } from "../src/data/cases";
import { buildReceiptCardModel, formatShareSummary, NFA_LINE } from "../src/lib/share";

describe("formatShareSummary", () => {
  const study = CASE_STUDIES[0];

  it("builds a plain-text receipt with badge, flags, checks, and NFA", () => {
    expect(study).toBeDefined();
    if (!study) return;
    const text = formatShareSummary(study);
    expect(text).toContain("EDUCATIONAL CASE STUDY");
    expect(text).toContain(study.title);
    expect(text).toContain("Top red flags:");
    expect(text).toContain("How to spot it in 15 seconds:");
    expect(text).toContain(NFA_LINE);
    expect(text).toContain("costcocat.com");
    expect(text).not.toMatch(/[<>]/);
  });

  it("includes at most three red flags in the numbered list", () => {
    expect(study).toBeDefined();
    if (!study) return;
    const text = formatShareSummary(study);
    const flagsBlock = text.split("How to spot it in 15 seconds:")[0] ?? "";
    expect(flagsBlock).toContain("1. ");
    expect(flagsBlock).toContain("3. ");
    expect(flagsBlock).not.toContain("4. ");
    if (study.redFlags[3]) {
      expect(flagsBlock).not.toContain(study.redFlags[3]);
    }
  });
});

describe("buildReceiptCardModel", () => {
  it("locks the export size and required card fields", () => {
    const study = CASE_STUDIES[1];
    expect(study).toBeDefined();
    if (!study) return;
    const model = buildReceiptCardModel(study);
    expect(model.width).toBe(1200);
    expect(model.height).toBe(675);
    expect(model.badge).toBe("EDUCATIONAL CASE STUDY");
    expect(model.title).toBe(study.title);
    expect(model.severity).toBe(study.severity);
    expect(model.flags).toHaveLength(3);
    expect(model.nfa).toBe("NFA · Research aid only");
    expect(model.site).toBe("costcocat.com");
    expect(model.brand).toContain("Costco Cat");
  });
});
