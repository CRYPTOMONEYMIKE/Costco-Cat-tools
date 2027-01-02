import { describe, expect, it, vi, beforeEach } from "vitest";
import { warningChips } from "../src/lib/sources/dexscreener";
import { CCAT_MINT } from "../src/lib/constants";

vi.mock("../src/lib/http", async (orig) => {
  const real = (await orig()) as Record<string, unknown>;
  return { ...real, fetchJson: vi.fn() };
});
vi.mock("../src/lib/mint", async (orig) => {
  const real = (await orig()) as Record<string, unknown>;
  return { ...real, readMintInfo: vi.fn() };
});
import { fetchJson } from "../src/lib/http";
import { readMintInfo } from "../src/lib/mint";
import { loadTokenCheck } from "../src/lib/sources/load";

const now = Date.parse("2026-12-30T00:00:00.000Z");
const pair = { baseToken: { address: CCAT_MINT, symbol: "X", name: "X" }, pairAddress: "P", dexId: "raydium",
  liquidity: { usd: 50_000 }, pairCreatedAt: now - 10 * 86400_000, volume: { h1: 1000, h24: 24000 } };

describe("full audit 04|0 token check", () => {
  beforeEach(() => { vi.mocked(fetchJson).mockReset(); vi.mocked(readMintInfo).mockReset(); });
  it("missing liquidity / age / volume are warnings", () => {
    expect(warningChips({}, now)).toEqual(expect.arrayContaining(["Liquidity unknown", "Pair age unknown", "Volume unknown"]));
  });
  it("traded token with live authorities is not green", async () => {
    vi.mocked(fetchJson).mockResolvedValue([pair]);
    vi.mocked(readMintInfo).mockResolvedValue({ address: CCAT_MINT, decimals: 6, supplyRaw: "1", supplyUi: 1,
      mintAuthority: "Auth1111111111111111111111111111111111111", freezeAuthority: "Auth1111111111111111111111111111111111111" });
    const r = await loadTokenCheck(CCAT_MINT + "");
    expect(r.ok).toBe(true);
    if (r.ok) expect(r.check.warnings).toEqual(expect.arrayContaining(["Mint authority on", "Freeze authority on"]));
  });
  it("mint lookup failure is a warning", async () => {
    vi.mocked(fetchJson).mockResolvedValue([pair]);
    vi.mocked(readMintInfo).mockRejectedValue(new Error("rpc"));
    const r = await loadTokenCheck("7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU");
    if (r.ok) expect(r.check.warnings.length).toBeGreaterThan(0);
  });
});

describe("full audit 04|1 signature size", () => {
  it("rejects a huge signature fast", async () => {
    const { verifyChallenge } = await import("../src/lib/holder");
    const t0 = Date.now();
    expect(verifyChallenge(CCAT_MINT, "m", "1".repeat(200_000), { domain: "d", userId: 1 })).toBe(false);
    expect(Date.now() - t0).toBeLessThan(200);
  });
});
