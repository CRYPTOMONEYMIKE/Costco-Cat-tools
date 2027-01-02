import { describe, expect, it } from "vitest";
import { DEMO_PHISHING_URL } from "../src/lib/demos";
import { inspectUrl } from "../src/lib/urlcheck";

describe("local URL inspection", () => {
  it("flags the fictional homoglyph phishing demo", () => {
    const result = inspectUrl(DEMO_PHISHING_URL);
    expect(result.verdict).toBe("STOP");
    expect(result.findings.some((finding) => finding.id === "homoglyph")).toBe(true);
    expect(result.technical.some((line) => line.includes("No request was made"))).toBe(true);
  });

  it("flags punycode hosts", () => {
    const result = inspectUrl("https://xn--pple-43d.example/claim");
    expect(result.findings.some((finding) => finding.id === "punycode")).toBe(true);
    expect(result.verdict).toBe("STOP");
  });

  it("flags typosquat brand names", () => {
    const result = inspectUrl("https://phant0m.app.example/login");
    expect(result.findings.some((finding) => finding.id.startsWith("typosquat-"))).toBe(true);
  });

  it("flags a close phantom spelling", () => {
    const result = inspectUrl("https://phanton.app/connect");
    expect(result.verdict).toBe("STOP");
    expect(result.findings.some((finding) => finding.title.includes("Phantom"))).toBe(true);
  });

  it("treats the official Costco Cat host as a known official name", () => {
    const result = inspectUrl("https://www.costcocat.com");
    expect(result.findings.some((finding) => finding.id === "official-host")).toBe(true);
    expect(result.findings.some((finding) => finding.severity === "stop")).toBe(false);
  });
});
