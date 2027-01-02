import { describe, expect, it } from "vitest";
import { decodeBase58, MAX_BASE58_LENGTH } from "../src/lib/base58";
import { inspectUrl, levenshtein } from "../src/lib/urlcheck";

describe("length bounds", () => {
  it("rejects oversized base58 pastes", () => {
    expect(decodeBase58("1".repeat(MAX_BASE58_LENGTH + 1))).toBeNull();
    expect(decodeBase58("1".repeat(4000))).toBeNull();
  });

  it("exits levenshtein early when lengths differ a lot", () => {
    expect(levenshtein("phantom", "x".repeat(40))).toBe(33);
  });
});

describe("typosquat dedupe and short brand tokens", () => {
  it("emits one Phantom finding even when two official hosts exist", () => {
    const result = inspectUrl("https://phanton.app/connect");
    const phantomHits = result.findings.filter((finding) => finding.id.startsWith("typosquat-"));
    expect(phantomHits).toHaveLength(1);
  });

  it("does not false-flag myjup.example as Jupiter", () => {
    const result = inspectUrl("https://myjup.example/docs");
    expect(result.findings.some((finding) => finding.title.includes("Jupiter"))).toBe(false);
    expect(result.verdict).not.toBe("STOP");
  });
});
