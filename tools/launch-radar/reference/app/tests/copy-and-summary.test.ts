import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { AFFILIATION, DISCLAIMER, findForbiddenCopy } from "../src/lib/copyRules";
import { demoCard } from "../src/lib/demos";
import { buildShareSummary } from "../src/lib/summary";

const ROOT = new URL("..", import.meta.url);

function walk(dir: string, files: string[] = []): string[] {
  for (const entry of readdirSync(dir)) {
    if (entry === "node_modules" || entry === "dist" || entry === ".git") continue;
    const path = join(dir, entry);
    if (statSync(path).isDirectory()) walk(path, files);
    else if (/\.(ts|tsx|css|html|md|json|svg)$/.test(entry)) files.push(path);
  }
  return files;
}

describe("copy rules and summary formatting", () => {
  it("keeps forbidden phrases out of shipped source", () => {
    const files = walk(ROOT.pathname);
    for (const file of files) {
      if (file.endsWith("copyRules.ts") || file.endsWith("copy-and-summary.test.ts")) continue;
      const text = readFileSync(file, "utf8");
      expect(findForbiddenCopy(text), file).toEqual([]);
    }
  });

  it("never uses Costco Cat as a fictional rug example", () => {
    const high = demoCard("high");
    const thin = demoCard("thin");
    expect(high.name).toBe("Wash Lantern");
    expect(thin.symbol).toBe("POND");
    expect(JSON.stringify(high)).not.toMatch(/CCAT|Costco Cat/i);
    expect(JSON.stringify(thin)).not.toMatch(/CCAT|Costco Cat/i);
  });

  it("formats a share summary with NFA, affiliation, and demo labeling", () => {
    const card = demoCard("high", Date.parse("2026-12-23T06:00:00.000Z"));
    const summary = buildShareSummary(card);
    expect(summary).toContain("Costco Cat Launch Radar");
    expect(summary).toContain("Safety Score:");
    expect(summary).toContain(card.verdict);
    expect(summary).toContain("FICTIONAL DEMO");
    expect(summary).toContain(DISCLAIMER);
    expect(summary).toContain(AFFILIATION);
    expect(summary).toContain("costcocat.com");
    expect(summary).toContain("Wash Lantern");
    expect(findForbiddenCopy(summary)).toEqual([]);
  });

  it("includes the required CSP directives and Safari revoke delay", () => {
    const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
    expect(html).toContain("default-src 'self'");
    expect(html).toContain("connect-src https://api.dexscreener.com");
    expect(html).toContain("base-uri 'none'");
    expect(html).toContain("img-src 'self' data: blob:");
    const png = readFileSync(new URL("../src/lib/exportPng.ts", import.meta.url), "utf8");
    expect(png).toContain("REVOKE_OBJECT_URL_DELAY_MS = 5000");
    expect(png).toContain("setTimeout(() => URL.revokeObjectURL(url), REVOKE_OBJECT_URL_DELAY_MS)");
    expect(png).toContain("formatReceiptTimestamp");
    expect(png).toContain("maxWidth");
    const app = readFileSync(new URL("../src/App.tsx", import.meta.url), "utf8");
    expect(app).toContain('target="_blank"');
    expect(app).toContain('rel="noopener noreferrer"');
    expect(app).toContain("https://safety-hub.apps.grok.bot");
    expect(app).toContain("https://rug-check.apps.grok.bot");
    expect(app).toContain("https://red-flag-wall.apps.grok.bot");
  });
});
