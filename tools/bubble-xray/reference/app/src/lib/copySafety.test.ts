import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const ROOT = join(process.cwd(), "src");
const FORBIDDEN = [
  ["dox", "xed"].join(""),
  ["dox", "ed"].join(""),
  ["zero", "minimum"].join(" "),
  ["$", "CCAT"].join(""),
];

function walk(dir: string): string[] {
  const out: string[] = [];
  for (const entry of readdirSync(dir)) {
    const path = join(dir, entry);
    if (statSync(path).isDirectory()) out.push(...walk(path));
    else out.push(path);
  }
  return out;
}

describe("copy safety", () => {
  it("never uses forbidden phrases in source or UI copy", () => {
    const files = walk(ROOT).filter((file) => /\.(ts|tsx|css|html)$/.test(file) && !file.endsWith(".test.ts"));
    for (const file of files) {
      const text = readFileSync(file, "utf8").toLowerCase();
      for (const phrase of FORBIDDEN) {
        expect(text.includes(phrase.toLowerCase()), `${file} contains ${phrase}`).toBe(false);
      }
    }
  });

  it("does not present Costco Cat as a scam or rug example", () => {
    const files = walk(ROOT).filter((file) => /\.(ts|tsx)$/.test(file) && !file.endsWith(".test.ts"));
    for (const file of files) {
      const text = readFileSync(file, "utf8");
      expect(/costco cat.{0,40}(scam|rug pull|rugged)/i.test(text)).toBe(false);
    }
  });
});
