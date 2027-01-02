import { readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { DEMO_PRESETS, scanDemoPreset } from "../src/lib/presets";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const BANNED = [
  ["$", "CCAT"].join(""),
  ["dox", "xed"].join(""),
  ["dox", "ed"].join(""),
  ["zero", "minimum"].join(" "),
];

function walk(dir: string, files: string[] = []): string[] {
  for (const entry of readdirSync(dir)) {
    if (entry === "node_modules" || entry === "dist" || entry === ".git") continue;
    const full = resolve(dir, entry);
    if (statSync(full).isDirectory()) walk(full, files);
    else if (/\.(ts|tsx|css|html|mjs|json|md)$/.test(entry)) files.push(full);
  }
  return files;
}

describe("preset integrity", () => {
  it("exposes exactly three named demo portfolios", () => {
    expect(DEMO_PRESETS.map((preset) => preset.name)).toEqual([
      "Degen Trench Survivor",
      "Clean Blue-Chip Portfolio",
      "High-Risk Red-Flag Bag",
    ]);
  });

  it("keeps demo tokens simulated and internally consistent", () => {
    for (const preset of DEMO_PRESETS) {
      const scan = scanDemoPreset(preset.id);
      expect(scan.source).toBe("demo");
      expect(scan.tokens.every((token) => token.simulated)).toBe(true);
      expect(scan.livesLeft).toBe(preset.expectedLives);
      expect(scan.grade).toBe(preset.expectedGrade);
      expect(scan.tokens.length).toBe(preset.tokens.length);
    }
  });

  it("includes the advertised risk mix", () => {
    const degen = scanDemoPreset("degen-trench-survivor");
    expect(
      degen.tokens.filter((token) => token.flags.some((flag) => flag.id === "dead" || flag.id === "rugged")).length,
    ).toBeGreaterThanOrEqual(2);
    expect(degen.tokens.some((token) => token.flags.some((flag) => flag.id === "thinLp"))).toBe(true);

    const clean = scanDemoPreset("clean-blue-chip");
    expect(clean.tokens.every((token) => token.bucket === "safe")).toBe(true);

    const risky = scanDemoPreset("high-risk-red-flag");
    const ids = new Set(risky.tokens.flatMap((token) => token.flags.map((flag) => flag.id)));
    expect(ids.has("unlockedLp") || ids.has("pulledLp")).toBe(true);
    expect(ids.has("mintAuthority")).toBe(true);
    expect(ids.has("freezeAuthority")).toBe(true);
    expect(ids.has("transferFee")).toBe(true);
    expect(ids.has("permanentDelegate")).toBe(true);
    expect(ids.has("insiderConcentration")).toBe(true);
  });

  it("never uses forbidden copy in source, UI, or tests", () => {
    const files = walk(ROOT);
    const hits: string[] = [];
    for (const file of files) {
      const text = readFileSync(file, "utf8").toLowerCase();
      for (const phrase of BANNED) {
        if (text.includes(phrase.toLowerCase())) hits.push(`${file}: banned phrase`);
      }
    }
    expect(hits).toEqual([]);
  });
});
