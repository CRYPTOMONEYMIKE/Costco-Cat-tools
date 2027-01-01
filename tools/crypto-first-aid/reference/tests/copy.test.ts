import { readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import {
  AFFILIATION_LINE,
  ANTI_RECOVERY_BANNER,
  FOOTER_LINKS,
  NFA_LINE,
} from "../src/copy";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");

function walk(dir: string, files: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    if (name === "node_modules" || name === "dist" || name === ".git") continue;
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path, files);
    else if (/\.(ts|css|html|md|json)$/.test(name)) files.push(path);
  }
  return files;
}

describe("copy rules", () => {
  const files = walk(ROOT).filter((path) => !path.includes("/tests/"));
  const corpus = files.map((path) => readFileSync(path, "utf8")).join("\n");

  it("always includes the required disclaimer lines", () => {
    expect(NFA_LINE).toBe("NFA · Research aid only");
    expect(AFFILIATION_LINE).toBe("Not affiliated with Costco Wholesale.");
    expect(corpus).toContain("NFA · Research aid only");
    expect(corpus).toContain("Not affiliated with Costco Wholesale.");
    expect(ANTI_RECOVERY_BANNER).toMatch(/Nobody in DMs can reverse/);
  });

  it("never uses banned phrases or Costco Cat as a scam example", () => {
    expect(corpus.toLowerCase()).not.toMatch(/doxxed|doxed/);
    expect(corpus.toLowerCase()).not.toMatch(/zero minimum/);
    expect(corpus).not.toMatch(/\$CCAT/);
    expect(corpus.toLowerCase()).not.toMatch(/costco cat.{0,40}(scam|rug|fake|phish)/);
    expect(corpus.toLowerCase()).not.toMatch(/(scam|rug|fake|phish).{0,40}costco cat/);
  });

  it("keeps footer destinations on the official safety set", () => {
    expect(FOOTER_LINKS.map((link) => link.href)).toEqual([
      "https://costcocat.com",
      "https://safety-hub.apps.grok.bot",
      "https://rug-check.apps.grok.bot",
      "https://launch-radar.apps.grok.bot",
    ]);
    const html = readFileSync(join(ROOT, "index.html"), "utf8");
    expect(html).toContain('rel="noopener noreferrer"');
    expect(html).toContain("connect-src 'none'");
    expect(html).toContain("base-uri 'none'");
  });
});
