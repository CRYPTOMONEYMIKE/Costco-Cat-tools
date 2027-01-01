import { readFileSync, existsSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { jpegSize } from "./helpers";

const root = resolve(__dirname, "..");

describe("CSP and static assets", () => {
  it("ships a strict Content-Security-Policy in index.html", () => {
    const html = readFileSync(resolve(root, "index.html"), "utf8");
    expect(html).toContain('http-equiv="Content-Security-Policy"');
    expect(html).toContain("default-src 'self'");
    expect(html).toContain("connect-src 'self' https://lite-api.jup.ag");
    expect(html).toContain("form-action 'self'");
    expect(html).not.toContain("frame-ancestors");
    expect(html).toContain('property="og:image"');
    expect(html).toContain('content="/og.jpg"');
  });

  it("paints the liquidatable health-bar fill with the danger color", () => {
    const css = readFileSync(resolve(root, "src/styles.css"), "utf8");
    expect(css).toContain(".band-liquidatable .health-fill");
    expect(css).toMatch(/\.band-liquidatable \.health-fill[\s\S]*background:\s*var\(--danger\)/);
  });

  it("includes favicon.svg and a 1200x630 og.jpg in public/", () => {
    const favicon = resolve(root, "public/favicon.svg");
    const og = resolve(root, "public/og.jpg");
    expect(existsSync(favicon)).toBe(true);
    expect(readFileSync(favicon, "utf8")).toContain("<svg");
    expect(existsSync(og)).toBe(true);
    const size = jpegSize(new Uint8Array(readFileSync(og)));
    expect(size).toEqual({ width: 1200, height: 630 });
  });
});

