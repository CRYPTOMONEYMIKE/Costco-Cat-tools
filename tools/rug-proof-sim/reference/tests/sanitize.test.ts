import { describe, expect, it } from "vitest";
import { clampHandleInput, sanitizeHandle } from "../src/lib/sanitize";
import { DEFAULT_HANDLE, HANDLE_MAX_LENGTH } from "../src/types";

describe("handle sanitization", () => {
  it("defaults empty or non-string input to Costco Cat Scout", () => {
    expect(sanitizeHandle("")).toBe(DEFAULT_HANDLE);
    expect(sanitizeHandle("   ")).toBe(DEFAULT_HANDLE);
    expect(sanitizeHandle(null)).toBe(DEFAULT_HANDLE);
    expect(sanitizeHandle(12)).toBe(DEFAULT_HANDLE);
  });

  it("strips HTML tags, entities, and markup characters", () => {
    expect(sanitizeHandle('<img src=x onerror=alert(1)>Scout')).toBe("Scout");
    expect(sanitizeHandle("Cat<script>alert(1)</script>")).toBe("Catalert1");
    expect(sanitizeHandle("A&lt;B&gt;C")).toBe("ABC");
    expect(sanitizeHandle('Scout<>"\'`')).toBe("Scout");
  });

  it("strips control characters and clamps length to 24", () => {
    expect(sanitizeHandle("Ru\u0000g\nProof")).toBe("RugProof");
    const long = "WarehouseScoutHandleNameTooLong";
    expect(sanitizeHandle(long)).toHaveLength(HANDLE_MAX_LENGTH);
    expect(sanitizeHandle(long)).toBe(long.slice(0, HANDLE_MAX_LENGTH));
  });

  it("keeps a clean handle and collapses whitespace", () => {
    expect(sanitizeHandle("  Dock   Scout_7  ")).toBe("Dock Scout_7");
    expect(sanitizeHandle("@pallet.scout")).toBe("@pallet.scout");
  });

  it("clamps live typing without applying the default yet", () => {
    expect(clampHandleInput("a".repeat(80)).length).toBe(HANDLE_MAX_LENGTH * 2);
    expect(clampHandleInput("Hi\u0007There")).toBe("HiThere");
  });
});
