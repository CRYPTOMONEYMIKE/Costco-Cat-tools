import { describe, expect, it, vi } from "vitest";
import { RpcError, rpcCall } from "../src/lib/rpc";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("RPC fallback and error handling", () => {
  it("falls back to the second public RPC when the first fails", async () => {
    const fetchImpl = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("publicnode")) {
        return jsonResponse({ error: "nope" }, 503);
      }
      return jsonResponse({ jsonrpc: "2.0", id: 1, result: "ok" });
    }) as unknown as typeof fetch;

    const result = await rpcCall<string>("getHealth", [], {
      fetchImpl,
      endpoints: [
        "https://solana-rpc.publicnode.com",
        "https://solana.api.pocket.network",
      ],
    });
    expect(result).toBe("ok");
    expect(fetchImpl).toHaveBeenCalledTimes(2);
  });

  it("surfaces rate limits after both endpoints fail", async () => {
    const fetchImpl = vi.fn(async () => jsonResponse({ error: "slow down" }, 429)) as unknown as typeof fetch;
    await expect(
      rpcCall("getHealth", [], {
        fetchImpl,
        endpoints: [
          "https://solana-rpc.publicnode.com",
          "https://solana.api.pocket.network",
        ],
      }),
    ).rejects.toMatchObject({ kind: "rate_limited" } satisfies Partial<RpcError>);
  });

  it("honors abort signals", async () => {
    const controller = new AbortController();
    controller.abort();
    const fetchImpl = vi.fn(async () => {
      throw new DOMException("Aborted", "AbortError");
    }) as unknown as typeof fetch;

    await expect(
      rpcCall("getHealth", [], {
        fetchImpl,
        signal: controller.signal,
        endpoints: ["https://solana-rpc.publicnode.com"],
      }),
    ).rejects.toMatchObject({ kind: "aborted" });
  });
});

