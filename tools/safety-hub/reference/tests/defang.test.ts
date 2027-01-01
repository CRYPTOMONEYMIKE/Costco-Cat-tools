import { describe, expect, it } from "vitest";
import { defangForDisplay, defangUrl } from "../src/lib/defang";
import { formatUtc } from "../src/lib/time";
import { DEMO_PHISHING_URL } from "../src/lib/demos";
import { runQuickCheck, summarizeCheck } from "../src/lib/quickcheck";

describe("defanging and summaries", () => {
  it("defangs http and https URLs", () => {
    expect(defangUrl("https://phish.example/claim")).toBe("hxxps://phish.example/claim");
    expect(defangUrl("http://phish.example/claim")).toBe("hxxp://phish.example/claim");
  });

  it("defangs bare domains for display", () => {
    expect(defangForDisplay("claim.moonwhisker.example")).toBe("hxxps://claim.moonwhisker.example");
  });

  it("puts a defanged fictional demo URL on the copied summary", () => {
    const result = runQuickCheck(DEMO_PHISHING_URL, true);
    expect(result).not.toBeNull();
    const summary = summarizeCheck(result!);
    expect(summary).toContain("FICTIONAL DEMO");
    expect(summary).toContain("hxxps://");
    expect(summary).not.toContain("https://ph");
    expect(summary).toContain("NFA · Research aid only");
    expect(summary).toContain("UTC");
  });

  it("formats timestamps with a UTC label", () => {
    expect(formatUtc(new Date("2026-12-23T05:31:00Z"))).toBe("23 Dec 2026, 05:31:00 UTC");
  });
});
