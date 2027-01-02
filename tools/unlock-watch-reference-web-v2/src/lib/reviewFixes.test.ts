import { describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { inspectSecretInput } from "./secretGuard";
import { jupiterNextUnlock } from "./jupiterLock";
import { fetchTokenSupply } from "./rpc";
import { summarizeUnlockWave, buildVerdict } from "./verdict";
import type { AnalysisSuccess, JupiterLockSchedule, VaultFinding } from "./types";
import { noLocksReplay } from "./examples";

function vault(
  address: string,
  timestamp: number,
  amountRaw: bigint,
): VaultFinding {
  return {
    address,
    program: "jupiter-lock",
    programId: "LocpQgucEQHbqNABEYvBvwoxCPsSbG91A1QaQhQQqjn",
    holderRank: 1,
    balanceUi: Number(amountRaw) / 1_000_000,
    decoded: true,
    scheduleNote: "test",
    recipient: null,
    cancelable: false,
    cancelled: false,
    totalLockedRaw: amountRaw,
    claimedRaw: 0n,
    stillTimeLockedRaw: amountRaw,
    claimableNowRaw: 0n,
    nextUnlock: { timestamp, amountRaw, kind: "cliff" },
    upcomingEvents: [],
    rawSchedule: null,
    escrowTokens: null,
    forensicCaveat: null,
    synthetic: true,
  };
}

describe("review fixes", () => {
  it("sums every vault in the first 24-hour unlock wave", () => {
    const start = 1_801_363_887; // 2027-01-31T02:51:27Z
    const vaults = [
      vault("a", start, 10_473_690_968_540n),
      vault("b", start + 40_000, 31_428_536_080_849n),
      vault("c", start + 46_000, 31_428_536_080_849n),
      vault("d", start + 47_000, 10_473_690_968_540n),
      vault("e", start + 83_000, 94_285_608_002_873n),
      vault("f", start + 83_400, 10_476_178_770_178n),
      vault("later", start + 90_000, 31_428_536_493_286n),
    ];
    const wave = summarizeUnlockWave(vaults, 6);
    expect(wave?.vaultCount).toBe(6);
    expect(wave?.timestamp).toBe(start);
    expect(wave?.amountUi).toBeCloseTo(188_566_240.871829, 3);

    const result: AnalysisSuccess = {
      status: "success",
      mint: "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
      replay: false,
      replayLabel: null,
      vaults,
      checkedAt: start - 10,
      coverage: {
        holdersReturned: 100,
        holdersChecked: 100,
        accountsMissing: 0,
        programOwnedHolders: 6,
        supplyRaw: "6861485280605645",
        supplyUi: 6_861_485_280.605645,
        decimals: 6,
        supplySource: "test",
        holdersSource: "test",
      },
    };
    const text = buildVerdict(result).paragraphs.join(" ");
    expect(text).toContain("6 vaults unlock within 24 hours");
    expect(text).toMatch(/188\.57 million/);
    expect(text).toContain("UTC");
  });

  it("describes missing holder accounts as having no on-chain account data", () => {
    const replay = noLocksReplay();
    replay.coverage.accountsMissing = 2;
    replay.coverage.holdersChecked = 98;
    const text = buildVerdict(replay).paragraphs.join(" ");
    expect(text).toContain(
      "had no on-chain account data (such as empty PDAs or closed accounts)",
    );
    expect(text).not.toContain("could not be read");
  });

  it("unlocks remaining periods at the cliff when frequency is zero", () => {
    const schedule: JupiterLockSchedule = {
      recipient: "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
      tokenMint: "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
      creator: "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
      cancelMode: 0,
      cancelable: false,
      cliffTime: 1_800_000_000,
      frequency: 0,
      cliffUnlockAmount: 0n,
      amountPerPeriod: 250_000n,
      numberOfPeriod: 4n,
      totalClaimedAmount: 0n,
      vestingStartTime: 1_700_000_000,
      cancelledAt: 0,
      totalLocked: 1_000_000n,
    };
    expect(jupiterNextUnlock(schedule, 1_799_999_999)).toEqual({
      timestamp: 1_800_000_000,
      amountRaw: 1_000_000n,
      kind: "period",
    });
  });

  it("rejects a numbered seed phrase", () => {
    const numbered =
      "1. abandon 2. ability 3. able 4. about 5. above 6. absent 7. absorb 8. abstract 9. absurd 10. abuse 11. access 12. accident";
    expect(inspectSecretInput(numbered).secret).toBe(true);
  });

  it("reads mint supply with getAccountInfo before getTokenSupply", async () => {
    const methods: string[] = [];
    const mintData = new Uint8Array(82);
    // supply = 1_000_000 at offset 36, decimals = 6 at offset 44
    mintData[36] = 0x40;
    mintData[37] = 0x42;
    mintData[38] = 0x0f;
    mintData[44] = 6;
    const encoded = btoa(String.fromCharCode(...mintData));

    const fetchImpl = vi.fn(async (_url: string, init?: RequestInit) => {
      const payload = JSON.parse(String(init?.body)) as { method: string };
      methods.push(payload.method);
      return new Response(
        JSON.stringify({
          jsonrpc: "2.0",
          result: {
            value: {
              data: [encoded, "base64"],
              owner: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
            },
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    });

    const supply = await fetchTokenSupply(
      "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
      new AbortController().signal,
      fetchImpl as unknown as typeof fetch,
    );
    expect(methods[0]).toBe("getAccountInfo");
    expect(methods).not.toContain("getTokenSupply");
    expect(supply.decimals).toBe(6);
    expect(supply.amountRaw).toBe(1_000_000n);
  });

  it("ships the requested CSP and static icons", () => {
    const html = readFileSync(resolve("index.html"), "utf8");
    expect(html).toContain(
      `content="default-src 'self'; connect-src https://datapi.jup.ag https://solana-rpc.publicnode.com https://solana.api.pocket.network; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'self'"`,
    );
    expect(readFileSync(resolve("public/favicon.svg"), "utf8").length).toBeGreaterThan(0);
    expect(readFileSync(resolve("public/og.jpg")).byteLength).toBeGreaterThan(0);
  });
});

