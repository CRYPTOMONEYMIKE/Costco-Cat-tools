import { describe, expect, it } from "vitest";
import { fetchJson, parseDexPairs, parseRugReport } from "../src/lib/api";
import { runScan } from "../src/lib/scan";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("fallback handling", () => {
  it("returns a clear error when DexScreener fails and no pairs arrive", async () => {
    const fetchImpl: typeof fetch = async () => jsonResponse({ error: "nope" }, 500);
    const result = await runScan("BONK", { fetchImpl, now: 1, timeoutMs: 1000 });
    expect(result.ok).toBe(false);
    expect(result.verdict).toBe("error");
    expect(result.errors[0]).toMatch(/failed|lookup/i);
    expect(result.sources.dexscreener).toBe("failed");
  });

  it("keeps DexScreener ranking when RugCheck is down", async () => {
    const fetchImpl: typeof fetch = async (input) => {
      const url = String(input);
      if (url.includes("rugcheck")) {
        return jsonResponse({ error: "down" }, 503);
      }
      if (url.includes("/tokens/")) {
        return jsonResponse({
          pairs: [
            {
              chainId: "solana",
              url: "https://dexscreener.com/solana/pair",
              baseToken: {
                address: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
                name: "USD Coin",
                symbol: "USDC",
              },
              liquidity: { usd: 2_000_000 },
              volume: { h24: 5_000_000 },
              pairCreatedAt: 1_700_000_000_000,
              info: { websites: [{ url: "https://www.circle.com" }], socials: [{ url: "https://x.com/circle" }] },
            },
          ],
        });
      }
      return jsonResponse({
        pairs: [
          {
            chainId: "solana",
            baseToken: {
              address: "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
              name: "USD Coin",
              symbol: "USDC",
            },
            liquidity: { usd: 2_000_000 },
            volume: { h24: 5_000_000 },
            pairCreatedAt: 1_700_000_000_000,
          },
        ],
      });
    };

    const result = await runScan("USDC", { fetchImpl, now: 1_800_000_000_000, timeoutMs: 1000 });
    expect(result.ok).toBe(true);
    expect(result.sources.rugcheck).toBe("failed");
    expect(result.notices.join(" ")).toMatch(/RugCheck is unavailable/i);
    expect(result.original?.mint).toBe("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v");
  });

  it("handles malformed JSON and empty pair payloads", async () => {
    const fetchImpl: typeof fetch = async () =>
      new Response("not-json", { status: 200, headers: { "Content-Type": "application/json" } });
    await expect(fetchJson("https://example.com", { fetchImpl, timeoutMs: 1000 })).rejects.toThrow(/could not read/i);
    expect(parseDexPairs({ pairs: null })).toEqual([]);
    expect(parseRugReport({}, "MintX").creator).toBeNull();
  });
});
