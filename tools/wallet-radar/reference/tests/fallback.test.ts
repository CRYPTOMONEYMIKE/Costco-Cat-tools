import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { scanEvmWallet } from "../lib/evmScan";
import { classifyLookupError, tryEndpoints } from "../lib/fallback";
import { scanPublicWallet } from "../lib/scan";
import { scanSolanaWallet } from "../lib/solanaScan";

describe("fallback handling", () => {
  it("classifies timeouts, rate limits, and blocks", () => {
    assert.equal(classifyLookupError(new Error("timeout")).status, "timeout");
    assert.equal(classifyLookupError(new Error("nope"), 429).status, "rate_limit");
    assert.equal(classifyLookupError(new Error("blocked"), 403).status, "forbidden");
  });

  it("tries the next public endpoint after a failure", async () => {
    const seen: string[] = [];
    const result = await tryEndpoints(["https://one.example", "https://two.example"], async (endpoint) => {
      seen.push(endpoint);
      if (endpoint.includes("one")) throw new Error("timeout");
      return "ok";
    });
    assert.equal(result.value, "ok");
    assert.equal(result.endpoint, "https://two.example");
    assert.deepEqual(seen, ["https://one.example", "https://two.example"]);
  });

  it("returns a clear Solana failure when every RPC times out", async () => {
    const fetchImpl: typeof fetch = async () => {
      throw new Error("timeout");
    };
    const outcome = await scanSolanaWallet("BF89zRH4MsVxuiagUFMHwxPiMzUn2qqwAqMGaS3a1iHE", {
      fetchImpl,
      endpoints: ["https://rpc-a.example", "https://rpc-b.example"],
      timeoutMs: 20,
    });
    assert.equal(outcome.ok, false);
    if (!outcome.ok) {
      assert.equal(outcome.status, "timeout");
      assert.match(outcome.message, /timed out/i);
    }
  });

  it("returns a clear EVM failure when GoPlus rate-limits", async () => {
    const fetchImpl: typeof fetch = async () =>
      new Response("slow down", { status: 429, headers: { "Content-Type": "text/plain" } });
    const outcome = await scanEvmWallet("0xf1c71000000000000000000000000000000000a1", "1", { fetchImpl });
    assert.equal(outcome.ok, false);
    if (!outcome.ok) assert.equal(outcome.status, "rate_limit");
  });

  it("never sends a seed phrase to the network", async () => {
    let called = false;
    const fetchImpl: typeof fetch = async () => {
      called = true;
      return new Response("{}", { status: 200 });
    };
    const outcome = await scanPublicWallet({
      address: "abandon ability able about above absent absorb abstract absurd abuse access accident",
      fetchImpl,
    });
    assert.equal(called, false);
    assert.equal(outcome.ok, false);
    if (!outcome.ok) assert.match(outcome.message, /STOP/);
  });
});
