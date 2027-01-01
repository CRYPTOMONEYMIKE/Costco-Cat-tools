import { describe, expect, it, vi } from "vitest";
import { PASTE_FIXTURES } from "@/lib/demos";
import { fetchRecentTransfers, RpcError } from "@/lib/rpc";
import { validateRpcBody } from "@/lib/rpcValidate";
import { rateLimit, resetRateLimitForTests } from "@/lib/rateLimit";

describe("RPC abort and timeout handling", () => {
  it("times out a hung RPC request", async () => {
    const fetchImpl = vi.fn((_url: string, init?: RequestInit) => {
      return new Promise((_resolve, reject) => {
        const signal = init?.signal;
        if (!signal) return;
        if (signal.aborted) {
          reject(Object.assign(new Error("aborted"), { name: "AbortError" }));
          return;
        }
        signal.addEventListener("abort", () => {
          reject(Object.assign(new Error("aborted"), { name: "AbortError" }));
        });
      });
    });

    await expect(
      fetchRecentTransfers(PASTE_FIXTURES.solanaReal, {
        fetchImpl: fetchImpl as unknown as typeof fetch,
        timeoutMs: 40,
        retries: 1,
      }),
    ).rejects.toMatchObject({ code: "timeout" });
  });

  it("honors an external AbortController", async () => {
    const controller = new AbortController();
    const fetchImpl = vi.fn((_url: string, init?: RequestInit) => {
      return new Promise((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => {
          reject(Object.assign(new Error("aborted"), { name: "AbortError" }));
        });
      });
    });

    const pending = fetchRecentTransfers(PASTE_FIXTURES.solanaReal, {
      fetchImpl: fetchImpl as unknown as typeof fetch,
      timeoutMs: 5_000,
      retries: 1,
      signal: controller.signal,
    });
    controller.abort();
    await expect(pending).rejects.toBeInstanceOf(RpcError);
    await expect(pending).rejects.toMatchObject({ code: "aborted" });
  });
});

describe("RPC whitelist and rate limiting", () => {
  it("allows only getSignaturesForAddress and getTransaction", () => {
    expect(
      validateRpcBody({
        jsonrpc: "2.0",
        id: 1,
        method: "getSignaturesForAddress",
        params: [PASTE_FIXTURES.solanaReal, { limit: 40 }],
      }).ok,
    ).toBe(true);

    expect(
      validateRpcBody({
        jsonrpc: "2.0",
        id: 1,
        method: "sendTransaction",
        params: ["nope"],
      }).ok,
    ).toBe(false);
  });

  it("rate limits a noisy client", () => {
    resetRateLimitForTests();
    const key = "test-client";
    for (let i = 0; i < 40; i += 1) {
      expect(rateLimit(key, 40, 60_000).allowed).toBe(true);
    }
    expect(rateLimit(key, 40, 60_000).allowed).toBe(false);
  });
});
