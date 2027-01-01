import { afterEach, describe, expect, it, vi } from "vitest";
import { RPC_FALLBACK, RPC_PRIMARY } from "../src/lib/constants";
import { getAccountInfo } from "../src/lib/rpc";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("RPC round-robin", () => {
  it("alternates primary and fallback across attempts", async () => {
    const seen: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        seen.push(String(url));
        throw new Error("down");
      }),
    );

    await expect(getAccountInfo("11111111111111111111111111111111")).rejects.toThrow();
    expect(seen).toEqual([RPC_PRIMARY, RPC_FALLBACK, RPC_PRIMARY, RPC_FALLBACK]);
  });
});
