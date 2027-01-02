import { readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");

function walk(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return walk(path);
    return [path];
  });
}

describe("copy rules", () => {
  it("never uses banned words or treats the community token as a bad example", () => {
    const files = [
      join(root, "index.html"),
      join(root, "README.md"),
      ...walk(join(root, "src")).filter((path) => /\.(ts|tsx|css|html|json)$/.test(path)),
    ];
    const banned = ["doxxed", "doxed", "zero minimum"];
    for (const file of files) {
      const text = readFileSync(file, "utf8").toLowerCase();
      for (const word of banned) {
        expect(text, `${file} contains ${word}`).not.toContain(word);
      }
    }
    const app = readFileSync(join(root, "src/App.tsx"), "utf8");
    expect(app).toContain("Costco Cat community");
    expect(app.toLowerCase()).not.toMatch(/\$ccat.{0,40}(scam|depeg|bad)/);
  });
});


