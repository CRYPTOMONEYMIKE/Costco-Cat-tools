import { describe, expect, it } from "vitest";
import { formatIncidentReport, sanitizeLog } from "../src/report";
import { sanitizeUrl } from "../src/sanitize";
import { wrapCanvasText, fitLine } from "../src/canvasText";

describe("incident report formatting", () => {
  it("builds a plain-text report with chain, incident, and checklist marks", () => {
    const text = formatIncidentReport(
      {
        chain: "ethereum",
        incident: "signed",
        address: "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
        txHash: "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
        scammerUrl: "https://example-phish.test/claim",
        notes: "Signed a permit after a Discord DM.",
      },
      ["s1", "s2"],
    );
    expect(text).toContain("Chain: Ethereum");
    expect(text).toContain("I signed an unknown approval or transaction");
    expect(text).toContain("[x] 1.");
    expect(text).toContain("[x] 2.");
    expect(text).toContain("[ ] 3.");
    expect(text).toContain("NFA · Research aid only");
    expect(text).toContain("Not affiliated with Costco Wholesale.");
    expect(text).toContain("costcocat.com");
    expect(text).toMatch(/Recorded at: \d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z/);
    expect(text).not.toMatch(/seed phrase or private key:/i);
  });

  it("refuses to format a report that still holds a secret", () => {
    expect(() =>
      formatIncidentReport(
        {
          chain: "solana",
          incident: "seed",
          address: "",
          txHash: "",
          scammerUrl: "",
          notes:
            "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about",
        },
        [],
      ),
    ).toThrow(/secret/i);
  });

  it("strips javascript URLs and control characters", () => {
    expect(sanitizeUrl("javascript:alert(1)")).toBe("");
    expect(sanitizeUrl("evil.example/path")).toBe("https://evil.example/path");
    const clean = sanitizeLog({
      chain: "base",
      incident: "clicked",
      address: "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48\u202E",
      txHash: "",
      scammerUrl: "https://example-phish.test",
      notes: "hello\u0000world",
    });
    expect(clean.address).toBe("0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48");
    expect(clean.notes).toBe("helloworld");
  });
});

describe("canvas maxWidth guards", () => {
  const measure = (text: string): number => text.length * 10;

  it("wraps and ellipsizes text that exceeds maxWidth", () => {
    const wrapped = wrapCanvasText(measure, "one two three four five", 80, 3);
    expect(wrapped.lines.length).toBeGreaterThan(1);
    for (const line of wrapped.lines) {
      expect(measure(line)).toBeLessThanOrEqual(80);
    }
    expect(measure(fitLine(measure, "abcdefghijklmnop", 50))).toBeLessThanOrEqual(50);
  });
});
