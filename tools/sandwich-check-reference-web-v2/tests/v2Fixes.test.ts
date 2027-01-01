import { readFileSync } from "node:fs";
import { describe, expect, it, vi } from "vitest";
import { formatHeroLoss, formatUsd } from "../src/lib/lossEstimate";
import { parseRpcTransaction } from "../src/lib/parseBlock";
import { formatCheckRow, shouldLinkExplorer } from "../src/lib/reportFormat";
import { coverageHeadline, coverageSummary, findSandwichInBlock } from "../src/lib/sandwichDetector";
import { loadPoolScanInputs, poolScanTokenFilter } from "../src/lib/scan";
import { ScanSession } from "../src/lib/scanSession";
import {
  DEMO_ATTACKER,
  DEMO_POOL,
  DEMO_TOKEN,
  DEMO_VAULT_QUOTE,
  DEMO_VAULT_TOKEN,
  DEMO_VICTIM,
  makeSellSandwichBlock,
  SIG_VICTIM,
} from "../src/data/fixtures";
import { WSOL_MINT } from "../src/lib/constants";

vi.mock("../src/lib/gecko", () => ({
  fetchSolUsd: vi.fn(async () => 150),
  resolvePoolOrToken: vi.fn(async () => ({
    scanAddress: "PoolResolved111111111111111111111111111111",
    context: {
      name: "Micro Cap",
      symbol: null,
      priceUsd: 0.0004,
      poolAddress: "PoolResolved111111111111111111111111111111",
      poolName: "MICRO / SOL",
    },
  })),
}));

describe("v2 must-fix coverage", () => {
  it("prices pool/token scans with SOL/USD, not the token price", async () => {
    const { resolved, solUsd } = await loadPoolScanInputs(
      "TokenMint111111111111111111111111111111111",
    );
    expect(resolved.context.priceUsd).toBe(0.0004);
    expect(solUsd).toBe(150);
    expect(solUsd).not.toBe(resolved.context.priceUsd);
  });

  it("appends v0 loadedAddresses so ALT account keys and SOL deltas resolve", () => {
    const parsed = parseRpcTransaction(
      {
        meta: {
          err: null,
          fee: 5000,
          preBalances: [2_000_000_000, 10, 20, 30],
          postBalances: [1_000_000_000, 10, 20, 40],
          loadedAddresses: {
            writable: [DEMO_VAULT_TOKEN, DEMO_VAULT_QUOTE],
            readonly: [DEMO_POOL],
          },
          preTokenBalances: [
            {
              accountIndex: 1,
              mint: DEMO_TOKEN,
              owner: DEMO_VICTIM,
              uiTokenAmount: { amount: "0", decimals: 6, uiAmount: 0 },
            },
            {
              accountIndex: 2,
              mint: WSOL_MINT,
              owner: DEMO_POOL,
              uiTokenAmount: { amount: "0", decimals: 9, uiAmount: 0 },
            },
          ],
          postTokenBalances: [
            {
              accountIndex: 1,
              mint: DEMO_TOKEN,
              owner: DEMO_VICTIM,
              uiTokenAmount: { amount: "1000000", decimals: 6, uiAmount: 1 },
            },
            {
              accountIndex: 2,
              mint: WSOL_MINT,
              owner: DEMO_POOL,
              uiTokenAmount: { amount: "1000000000", decimals: 9, uiAmount: 1 },
            },
          ],
        },
        transaction: {
          signatures: ["LiveSig111111111111111111111111111111111111111111111111111111111111"],
          message: { accountKeys: [DEMO_VICTIM] },
        },
      },
      9,
    );

    expect(parsed).not.toBeNull();
    expect(parsed!.accountKeys).toEqual([
      DEMO_VICTIM,
      DEMO_VAULT_TOKEN,
      DEMO_VAULT_QUOTE,
      DEMO_POOL,
    ]);
    expect(parsed!.tokenDeltas.some((delta) => delta.account === DEMO_VAULT_TOKEN)).toBe(true);
    expect(parsed!.tokenDeltas.some((delta) => delta.account.startsWith("idx:"))).toBe(false);
    expect(parsed!.solDeltaLamports[DEMO_VICTIM]).toBe(-1_000_000_000);
    expect(parsed!.solDeltaLamports[DEMO_POOL]).toBe(10);
  });

  it("keeps a sandwiched headline when coverage is partial", () => {
    expect(coverageHeadline("partial", 2)).toContain("sandwiches found");
    expect(coverageHeadline("partial", 2)).toContain("couldn't be checked");
    expect(coverageSummary("partial", 1, 4)).toContain("sandwich pattern");
    expect(
      formatCheckRow({
        status: "unchecked",
        message: "Some recent transactions could not be fetched. Couldn't check (RPC unavailable / rate-limited)",
        slot: null,
        victimSignature: "",
        victimIndex: null,
        hit: null,
      }),
    ).not.toContain("slot ?");
  });

  it("shows a USDC/USD estimate without leading 0 SOL", () => {
    const hero = formatHeroLoss([{ estimatedLossSol: 0, estimatedLossUsd: 12.34 }]);
    expect(hero.amount.startsWith("0 SOL")).toBe(false);
    expect(hero.amount).toContain("12.34");
  });

  it("sums hero loss across every sandwich hit", () => {
    const hero = formatHeroLoss([
      { estimatedLossSol: 0.1, estimatedLossUsd: 15 },
      { estimatedLossSol: 0.05, estimatedLossUsd: 7.5 },
    ]);
    expect(hero.amount).toContain("0.15 SOL");
    expect(hero.amount).toContain("$22.50");
    expect(hero.detail).toContain("Total across 2 sandwiches");
  });

  it("formats micro-cap USD prices below one cent", () => {
    expect(formatUsd(0.0004)).toBe("$0.0004");
    expect(formatUsd(0.0004)).not.toBe("$0.00");
  });
});

describe("v2 polish coverage", () => {
  it("uses sell-side wording when the victim sold", () => {
    const result = findSandwichInBlock(makeSellSandwichBlock(), SIG_VICTIM, 150);
    expect(result.status).toBe("sandwiched");
    expect(result.hit?.victimDirection).toBe("sell");
    expect(result.message).toContain("sold right before");
    expect(result.hit?.heuristics.join(" ")).toContain("sold before and bought back after");
    expect(result.hit?.attacker).toBe(DEMO_ATTACKER);
  });

  it("filters pool scans by token mint even when the token has no symbol", () => {
    expect(poolScanTokenFilter(DEMO_TOKEN, "PoolResolved111111111111111111111111111111")).toBe(
      DEMO_TOKEN,
    );
    expect(poolScanTokenFilter(DEMO_POOL, DEMO_POOL)).toBeUndefined();
  });

  it("labels an empty wallet history as no_swaps rather than unchecked", () => {
    expect(coverageHeadline("no_swaps", 0)).toBe("No recent swaps found");
    expect(coverageSummary("no_swaps", 0, 0)).not.toContain("Couldn't check");
  });

  it("aborts the previous scan when a new mode starts or the session is cancelled", () => {
    const session = new ScanSession();
    const first = session.start();
    session.cancel();
    expect(first.signal.aborted).toBe(true);
    const second = session.start();
    const third = session.start();
    expect(second.signal.aborted).toBe(true);
    expect(session.isCurrent(third)).toBe(true);
  });

  it("does not turn demo identifiers into explorer links", () => {
    expect(shouldLinkExplorer("demo")).toBe(false);
    expect(shouldLinkExplorer("live")).toBe(true);
  });

  it("uses the absolute published OG image URL", () => {
    const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
    expect(html).toContain('property="og:image" content="https://sandwich-check.apps.grok.bot/og.jpg"');
    expect(html).toContain('name="twitter:image" content="https://sandwich-check.apps.grok.bot/og.jpg"');
  });
});

