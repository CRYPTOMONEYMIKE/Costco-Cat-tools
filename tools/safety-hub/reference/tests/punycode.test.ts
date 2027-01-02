import { describe, expect, it } from "vitest";
import { domainToUnicode } from "node:url";
import { decodePunycode, decodePunycodeLabel } from "../src/lib/punycode";
import { inspectUrl } from "../src/lib/urlcheck";

describe("RFC 3492 punycode decoding", () => {
  it("decodes known xn-- labels the same way as the platform decoder", () => {
    expect(decodePunycodeLabel("xn--bcher-kva")).toBe("bücher");
    expect(decodePunycodeLabel("xn--pple-43d")).toBe("аpple");
    expect(decodePunycode("bcher-kva")).toBe("bücher");
    expect(domainToUnicode("xn--pple-43d.example")).toBe("аpple.example");
  });

  it("uses decoded punycode during homoglyph analysis", () => {
    const result = inspectUrl("https://xn--pple-43d.example/claim");
    expect(result.findings.some((finding) => finding.id === "punycode")).toBe(true);
    expect(result.findings.some((finding) => finding.id === "homoglyph")).toBe(true);
    expect(result.technical.some((line) => line.includes("аpple"))).toBe(true);
  });
});
