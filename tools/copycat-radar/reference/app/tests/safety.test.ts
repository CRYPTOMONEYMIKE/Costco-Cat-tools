import { describe, expect, it } from "vitest";
import { escapeHtml, formatRiskScore, formatTimestamp, safeHttpsUrl } from "../src/lib/format";
import { runScan } from "../src/lib/scan";
import { SECRET_STOP_MESSAGE } from "../src/lib/secrets";
import { buildSerialRuggerDemo } from "../src/lib/demo";
import { summarizeForShare } from "../src/lib/signals";

describe("safety guards and labels", () => {
  it("escapes HTML and rejects unsafe URLs", () => {
    expect(escapeHtml(`<img src=x onerror=alert(1)>`)).toBe("&lt;img src=x onerror=alert(1)&gt;");
    expect(escapeHtml(`"onclick='x'`)).toContain("&quot;");
    expect(safeHttpsUrl("javascript:alert(1)")).toBeNull();
    expect(safeHttpsUrl("http://dexscreener.com/solana/pair")).toBeNull();
    expect(safeHttpsUrl("https://dexscreener.com/solana/pair")).toBe("https://dexscreener.com/solana/pair");
  });

  it("formats readable UTC timestamps and risk scores", () => {
    expect(formatTimestamp(Date.UTC(2026, 11, 23, 5, 24))).toBe("23 Dec 2026, 05:24 UTC");
    expect(formatTimestamp(Date.UTC(2026, 11, 23, 5, 24))).not.toMatch(/T\d{2}:\d{2}/);
    expect(formatRiskScore(7)).toBe("7/100 (lower = safer)");
  });

  it("never fetches when a seed phrase is pasted", async () => {
    let called = 0;
    const fetchImpl: typeof fetch = async () => {
      called += 1;
      throw new Error("network should not run");
    };
    const result = await runScan(
      "abandon ability able about above absent absorb abstract absurd abuse access accident",
      { fetchImpl, now: Date.UTC(2026, 11, 23, 5, 24) },
    );
    expect(called).toBe(0);
    expect(result.ok).toBe(false);
    expect(result.headline).toBe("STOP");
    expect(result.plainEnglish).toBe(SECRET_STOP_MESSAGE);
    expect(JSON.stringify(result)).not.toContain("abandon ability");
  });

  it("labels the fictional cluster lead as the oldest mint", () => {
    const demo = buildSerialRuggerDemo(Date.UTC(2026, 11, 23, 5, 24));
    const summary = summarizeForShare(demo);
    expect(summary).toContain("Oldest mint in cluster");
    expect(summary).not.toContain("Likely original: FAKECAT");
    expect(summary).toContain("RugCheck risk score: 78/100 (lower = safer)");
    expect(summary).toContain("23 Dec 2026, 05:24 UTC");
    expect(summary).not.toMatch(/\d{4}-\d{2}-\d{2}T/);
  });
});
