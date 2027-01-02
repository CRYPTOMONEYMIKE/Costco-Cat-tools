import { describe, expect, it, vi } from "vitest";
import { chunkAccounts } from "./chunk";
import { getMultipleAccountsChunked } from "./rpc";

function jsonResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

describe("getMultipleAccounts chunking", () => {
  it("splits addresses into groups of 10", () => {
    const addresses = Array.from({ length: 25 }, (_, index) => `addr-${index}`);
    const chunks = chunkAccounts(addresses);
    expect(chunks).toHaveLength(3);
    expect(chunks.map((chunk) => chunk.length)).toEqual([10, 10, 5]);
    expect(chunks.every((chunk) => chunk.length <= 10)).toBe(true);
  });

  it("refuses a chunk size above the public RPC limit", () => {
    expect(() => chunkAccounts(["a"], 11)).toThrow(/10/);
  });

  it("requests accounts in chunks of 10", async () => {
    const addresses = Array.from({ length: 21 }, (_, index) => `addr-${index}`);
    const seen: number[] = [];

    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      const payload = JSON.parse(String(init?.body)) as {
        method: string;
        params: [string[]];
      };
      expect(payload.method).toBe("getMultipleAccounts");
      seen.push(payload.params[0].length);
      return jsonResponse({
        jsonrpc: "2.0",
        result: {
          value: payload.params[0].map(() => ({
            owner: "11111111111111111111111111111111",
            lamports: 1,
            executable: false,
            data: ["", "base64"],
          })),
        },
      });
    });

    const accounts = await getMultipleAccountsChunked(
      addresses,
      new AbortController().signal,
      undefined,
      fetchImpl as unknown as typeof fetch,
    );

    expect(seen).toEqual([10, 10, 1]);
    expect(accounts).toHaveLength(21);
  });

  it("stops with AbortController and does not start the next chunk", async () => {
    const addresses = Array.from({ length: 20 }, (_, index) => `addr-${index}`);
    const controller = new AbortController();
    let calls = 0;

    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      calls += 1;
      if (calls === 1) {
        controller.abort();
        const error = new DOMException("The check was cancelled.", "AbortError");
        throw error;
      }
      const payload = JSON.parse(String(init?.body)) as { params: [string[]] };
      return jsonResponse({
        jsonrpc: "2.0",
        result: { value: payload.params[0].map(() => null) },
      });
    });

    await expect(
      getMultipleAccountsChunked(
        addresses,
        controller.signal,
        undefined,
        fetchImpl as unknown as typeof fetch,
      ),
    ).rejects.toMatchObject({ name: "AbortError" });

    expect(calls).toBe(1);
  });
});

