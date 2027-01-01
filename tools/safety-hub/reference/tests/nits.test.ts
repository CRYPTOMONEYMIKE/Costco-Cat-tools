import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { defangUrl } from "../src/lib/defang";
import { splicePaste } from "../src/lib/paste";
import { ellipsize, wrapCardLines } from "../src/lib/cardtext";
import { STOP_MESSAGE } from "../src/lib/secrets";

describe("low and nit polish", () => {
  it("defangs javascript, data, vbscript, and protocol-relative URLs", () => {
    expect(defangUrl("javascript:alert(1)")).toBe("javascript[:]alert(1)");
    expect(defangUrl("data:text/html,hi")).toBe("data[:]text/html,hi");
    expect(defangUrl("vbscript:msgbox")).toBe("vbscript[:]msgbox");
    expect(defangUrl("//evil.example/claim")).toBe("hxxp://evil.example/claim");
  });

  it("splices pasted text at the cursor", () => {
    expect(splicePaste("abcd", "XY", 1, 3)).toBe("aXYd");
    expect(splicePaste("abcd", "Z", 4, 4)).toBe("abcdZ");
  });

  it("wraps and truncates long card text", () => {
    expect(ellipsize("abcdefghijklmnopqrstuvwxyz", 10)).toBe("abcdefg...");
    const lines = wrapCardLines("one two three four five six seven eight nine ten", 12, 2);
    expect(lines).toHaveLength(2);
    expect(lines[1]?.endsWith("...")).toBe(true);
  });

  it("documents the 64-hex explorer workaround on the STOP message", () => {
    expect(STOP_MESSAGE).toContain("64-hex");
    expect(STOP_MESSAGE).toContain("explorer URL");
  });

  it("ships a strict CSP meta tag", () => {
    const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
    expect(html).toContain("Content-Security-Policy");
    expect(html).toContain("connect-src 'none'");
    expect(html).toContain("default-src 'self'");
    expect(html).toContain("img-src 'self' data: blob:");
    expect(html).toContain("style-src 'self' 'unsafe-inline'");
    expect(html).toContain("script-src 'self'");
  });
});
