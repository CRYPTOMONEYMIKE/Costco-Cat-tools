import { describe, expect, it, vi } from "vitest";
import { parseProxyBody, rateLimit, resetRateLimit } from "../lib/proxy";
import { backoffMs, rpcRequest } from "../lib/rpc";
import { SPL_TOKEN_PROGRAM } from "../lib/constants";

describe("RPC retry and abort handling", () => {
  it("retries a retryable failure and then succeeds", async () => {
    const fetchImpl = vi
      .fn()
      .mockResolvedValueOnce(new Response("nope", { status: 503 }))
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ jsonrpc: "2.0", id: 1, result: { value: 7 } }), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
      );
    const sleeps: number[] = [];
    const result = await rpcRequest("https://example.test", "getBalance", ["11111111111111111111111111111111"], {
      fetchImpl: fetchImpl as unknown as typeof fetch,
      retries: 2,
      sleep: async (ms) => {
        sleeps.push(ms);
      },
    });
    expect(result).toEqual({ value: 7 });
    expect(fetchImpl).toHaveBeenCalledTimes(2);
    expect(sleeps).toEqual([backoffMs(0)]);
  });

  it("stops retrying when the caller aborts", async () => {
    const controller = new AbortController();
    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      controller.abort();
      const error = new DOMException("Aborted", "AbortError");
      if (init?.signal?.aborted) throw error;
      throw error;
    });
    await expect(
      rpcRequest("https://example.test", "getBalance", ["11111111111111111111111111111111"], {
        fetchImpl: fetchImpl as unknown as typeof fetch,
        signal: controller.signal,
        retries: 3,
        sleep: async () => undefined,
      }),
    ).rejects.toMatchObject({ name: "AbortError" });
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });

  it("passes an abort signal that includes a timeout", async () => {
    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      expect(init?.signal).toBeInstanceOf(AbortSignal);
      return new Response(JSON.stringify({ result: { value: 1 } }), { status: 200 });
    });
    await rpcRequest("https://example.test", "getBalance", ["11111111111111111111111111111111"], {
      fetchImpl: fetchImpl as unknown as typeof fetch,
      timeoutMs: 5000,
      retries: 0,
    });
    expect(fetchImpl).toHaveBeenCalledTimes(1);
  });
});

describe("RPC proxy whitelist", () => {
  it("rebuilds getTokenAccountsByOwner params and rejects other programs", () => {
    const ok = parseProxyBody(
      JSON.stringify({
        method: "getTokenAccountsByOwner",
        owner: "4ob5vsWSvoA8CVJX7V5TjZXT9HeHyTeBVTCgtnjVQQrS",
        programId: SPL_TOKEN_PROGRAM,
        params: ["ignored"],
      }),
    );
    expect("params" in ok && ok.params[2]).toEqual({ encoding: "jsonParsed" });

    const bad = parseProxyBody(
      JSON.stringify({
        method: "getTokenAccountsByOwner",
        owner: "4ob5vsWSvoA8CVJX7V5TjZXT9HeHyTeBVTCgtnjVQQrS",
        programId: "11111111111111111111111111111111",
      }),
    );
    expect(bad).toMatchObject({ status: 400 });
  });

  it("rejects methods outside the whitelist", () => {
    const bad = parseProxyBody(JSON.stringify({ method: "sendTransaction", pubkey: "4ob5vsWSvoA8CVJX7V5TjZXT9HeHyTeBVTCgtnjVQQrS" }));
    expect(bad).toMatchObject({ status: 400 });
  });

  it("rate-limits a noisy client", () => {
    resetRateLimit();
    let blocked = false;
    for (let i = 0; i < 45; i++) {
      const result = rateLimit("test-client", 1_000);
      if (!result.ok) blocked = true;
    }
    expect(blocked).toBe(true);
  });
});
