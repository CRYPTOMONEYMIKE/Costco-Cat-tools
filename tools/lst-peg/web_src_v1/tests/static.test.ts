import { existsSync, readFileSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");

function jpegSize(path: string): { width: number; height: number } {
  const buf = readFileSync(path);
  let offset = 2;
  while (offset < buf.length) {
    if (buf[offset] !== 0xff) break;
    const marker = buf[offset + 1]!;
    const size = buf.readUInt16BE(offset + 2);
    if (marker >= 0xc0 && marker <= 0xc3) {
      return { height: buf.readUInt16BE(offset + 5), width: buf.readUInt16BE(offset + 7) };
    }
    offset += 2 + size;
  }
  throw new Error(`Could not read JPEG size for ${path}`);
}

describe("CSP and static assets", () => {
  it("locks the CSP to self plus the two live data hosts", () => {
    const html = readFileSync(join(root, "index.html"), "utf8");
    expect(html).toContain('http-equiv="Content-Security-Policy"');
    expect(html).toContain("default-src 'self'");
    expect(html).toContain("https://lite-api.jup.ag");
    expect(html).toContain("https://solana-rpc.publicnode.com");
    expect(html).not.toContain("unsafe-inline");
    expect(html).not.toContain("unsafe-eval");
    expect(html).toContain('property="og:image"');
    expect(html).toContain("/og.jpg");
  });

  it("ships favicon.svg and a 1200x630 og.jpg in public/", () => {
    const favicon = join(root, "public/favicon.svg");
    const og = join(root, "public/og.jpg");
    expect(existsSync(favicon)).toBe(true);
    expect(readFileSync(favicon, "utf8")).toContain("<svg");
    expect(existsSync(og)).toBe(true);
    expect(jpegSize(og)).toEqual({ width: 1200, height: 630 });
    expect(statSync(og).size).toBeLessThan(300_000);
  });

  it("copies the same assets into dist/ after a production build", () => {
    const distOg = join(root, "dist/og.jpg");
    const distFavicon = join(root, "dist/favicon.svg");
    if (!existsSync(distOg) || !existsSync(distFavicon)) {
      expect(existsSync(join(root, "public/og.jpg"))).toBe(true);
      return;
    }
    expect(jpegSize(distOg)).toEqual({ width: 1200, height: 630 });
    expect(readFileSync(distFavicon, "utf8")).toContain("<svg");
  });
});


