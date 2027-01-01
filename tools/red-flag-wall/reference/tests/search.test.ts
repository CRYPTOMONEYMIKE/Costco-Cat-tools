import { describe, expect, it } from "vitest";
import { CASE_STUDIES } from "../src/data/cases";
import { filterCases, findCaseById, matchesQuery } from "../src/lib/search";

describe("matchesQuery", () => {
  const freeze = CASE_STUDIES.find((study) => study.id === "freeze-authority-honeypots");

  it("matches title, pattern, red flag, and chain", () => {
    expect(freeze).toBeDefined();
    if (!freeze) return;
    expect(matchesQuery(freeze, "Freeze-Authority")).toBe(true);
    expect(matchesQuery(freeze, "honeypot")).toBe(true);
    expect(matchesQuery(freeze, "freeze authority")).toBe(true);
    expect(matchesQuery(freeze, "Solana")).toBe(true);
  });

  it("requires every token to match", () => {
    expect(freeze).toBeDefined();
    if (!freeze) return;
    expect(matchesQuery(freeze, "freeze ethereum")).toBe(false);
  });

  it("treats a blank or sanitized-empty query as match-all", () => {
    expect(freeze).toBeDefined();
    if (!freeze) return;
    expect(matchesQuery(freeze, "   ")).toBe(true);
    expect(matchesQuery(freeze, "<<<>>>")).toBe(true);
  });
});

describe("filterCases", () => {
  it("returns the full archive when filters are All and query is empty", () => {
    expect(filterCases(CASE_STUDIES, "", "All", "All")).toHaveLength(CASE_STUDIES.length);
  });

  it("filters by category pill", () => {
    const honeypots = filterCases(CASE_STUDIES, "", "Honeypots", "All");
    expect(honeypots.length).toBeGreaterThan(0);
    expect(honeypots.every((study) => study.category === "Honeypots")).toBe(true);
  });

  it("filters by severity", () => {
    const medium = filterCases(CASE_STUDIES, "", "All", "Medium");
    expect(medium.length).toBeGreaterThan(0);
    expect(medium.every((study) => study.severity === "Medium")).toBe(true);
  });

  it("combines search, category, and severity", () => {
    const results = filterCases(CASE_STUDIES, "solana", "Honeypots", "Critical");
    expect(results.length).toBeGreaterThan(0);
    expect(
      results.every(
        (study) =>
          study.category === "Honeypots" &&
          study.severity === "Critical" &&
          study.chain === "Solana",
      ),
    ).toBe(true);
  });

  it("returns no rows for a nonsense query", () => {
    expect(filterCases(CASE_STUDIES, "zzzz-not-a-pattern", "All", "All")).toHaveLength(0);
  });

  it("sanitizes XSS payloads before matching", () => {
    const injected = filterCases(CASE_STUDIES, "<freeze>", "All", "All");
    const clean = filterCases(CASE_STUDIES, "freeze", "All", "All");
    expect(injected.map((study) => study.id)).toEqual(clean.map((study) => study.id));
    expect(injected.length).toBeGreaterThan(0);
  });
});

describe("findCaseById", () => {
  it("finds a known case and ignores unknown ids", () => {
    expect(findCaseById(CASE_STUDIES, "serial-ruggers")?.title).toBe("Serial Ruggers on Repeat");
    expect(findCaseById(CASE_STUDIES, "missing-case")).toBeUndefined();
  });
});
