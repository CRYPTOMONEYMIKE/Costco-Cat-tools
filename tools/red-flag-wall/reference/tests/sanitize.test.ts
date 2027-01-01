import { describe, expect, it } from "vitest";
import {
  isSafeHttpUrl,
  sanitizeDisplayText,
  sanitizeId,
  sanitizeSearchInput,
  sanitizeSearchQuery,
} from "../src/lib/sanitize";

describe("sanitizeSearchQuery", () => {
  it("returns an empty string for non-strings", () => {
    expect(sanitizeSearchQuery(null)).toBe("");
    expect(sanitizeSearchQuery(12)).toBe("");
    expect(sanitizeSearchQuery(undefined)).toBe("");
  });

  it("strips markup, quotes, and control characters", () => {
    expect(sanitizeSearchQuery('<script>alert(1)</script>')).toBe("scriptalert(1)/script");
    expect(sanitizeSearchQuery("freeze\u0000authority")).toBe("freezeauthority");
    expect(sanitizeSearchQuery('  fake   "lock"  ')).toBe("fake lock");
  });

  it("removes dangerous URL schemes", () => {
    expect(sanitizeSearchQuery("javascript:alert(1)")).toBe("alert(1)");
    expect(sanitizeSearchQuery("data:text/html,hi")).toBe("text/html,hi");
  });

  it("caps query length at 80 characters", () => {
    const long = "a".repeat(120);
    expect(sanitizeSearchQuery(long)).toHaveLength(80);
  });

  it("keeps a trailing space in the live input so multi-word search works", () => {
    expect(sanitizeSearchInput("freeze ")).toBe("freeze ");
    expect(sanitizeSearchQuery("freeze ")).toBe("freeze");
  });
});

describe("sanitizeDisplayText", () => {
  it("strips angle brackets and control characters", () => {
    expect(sanitizeDisplayText("<b>Critical</b>\u0007")).toBe("bCritical/b");
  });

  it("returns empty for non-strings", () => {
    expect(sanitizeDisplayText({ title: "x" })).toBe("");
  });
});

describe("sanitizeId", () => {
  it("keeps slug characters only", () => {
    expect(sanitizeId("Fake-LP<script>")).toBe("fake-lpscript");
    expect(sanitizeId("../etc/passwd")).toBe("etcpasswd");
  });
});

describe("isSafeHttpUrl", () => {
  it("allows http and https only", () => {
    expect(isSafeHttpUrl("https://costcocat.com")).toBe(true);
    expect(isSafeHttpUrl("javascript:alert(1)")).toBe(false);
    expect(isSafeHttpUrl("data:text/html,hi")).toBe(false);
  });
});
