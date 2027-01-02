import { afterEach, describe, expect, it, vi } from "vitest";
import { NOT_PUMP_MESSAGE, RPC_ERROR_MESSAGE } from "../src/lib/constants";
import { bondingCurvePda, creatorVaultPda, sharingConfigPda } from "../src/lib/pda";
import { scanMint } from "../src/lib/scan";
import {
  accountValue,
  buildBondingCurve,
  buildSharingConfig,
  keyFromFill,
  PUMP_FEES_PROGRAM_ID,
  PUMP_PROGRAM_ID,
} from "./helpers";

const MINT = keyFromFill(11);
const CREATOR = keyFromFill(12);

function jsonResponse(body: unknown, ok = true) {
  return {
    ok,
    json: async () => body,
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("scanMint", () => {
  it("reports a non-pump token when the bonding-curve account is missing", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (String(url).includes("dexscreener") || String(url).includes("coingecko")) {
          return jsonResponse([]);
        }
        return jsonResponse({ jsonrpc: "2.0", result: { value: null }, id: 1 });
      }),
    );

    const outcome = await scanMint(MINT);
    expect(outcome).toEqual({
      status: "not_pump",
      mint: MINT,
      message: NOT_PUMP_MESSAGE,
    });
  });

  it("returns the honest RPC error and never a fake zero vault", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        throw new Error("network down");
      }),
    );

    const outcome = await scanMint(MINT);
    expect(outcome.status).toBe("rpc_error");
    if (outcome.status === "rpc_error") {
      expect(outcome.message).toBe(RPC_ERROR_MESSAGE);
    }
    expect(JSON.stringify(outcome)).not.toContain("$0");
    expect(JSON.stringify(outcome).toLowerCase()).not.toContain("no fees");
  });

  it("reads a single-creator coin and subtracts vault rent", async () => {
    const curvePda = bondingCurvePda(MINT).address;
    const vaultPda = creatorVaultPda(CREATOR).address;
    const sharingPda = sharingConfigPda(MINT).address;
    const curve = buildBondingCurve({ length: 166, creator: CREATOR, complete: false });

    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: { body?: string }) => {
        const href = String(url);
        if (href.includes("dexscreener.com/tokens/v1/solana")) {
          return jsonResponse([
            {
              baseToken: { address: MINT, name: "Trail", symbol: "TRL" },
              quoteToken: { address: "So11111111111111111111111111111111111111112" },
              priceUsd: "0.01",
              priceNative: "0.0001",
              liquidity: { usd: 1000 },
            },
          ]);
        }
        const body = JSON.parse(String(init?.body ?? "{}")) as {
          method?: string;
          params?: [string];
        };
        if (body.method === "getMinimumBalanceForRentExemption") {
          return jsonResponse({ result: 329_600 });
        }
        const address = body.params?.[0];
        if (address === curvePda) {
          return jsonResponse({
            result: { value: accountValue(curve, PUMP_PROGRAM_ID, 2_000_000) },
          });
        }
        if (address === sharingPda) {
          return jsonResponse({ result: { value: null } });
        }
        if (address === vaultPda) {
          return jsonResponse({
            result: {
              value: {
                lamports: 1_284_000_000 + 329_600,
                owner: "11111111111111111111111111111111",
                data: ["", "base64"],
                executable: false,
                space: 0,
              },
            },
          });
        }
        return jsonResponse({ result: { value: null } });
      }),
    );

    const outcome = await scanMint(MINT);
    expect(outcome.status).toBe("ok");
    if (outcome.status !== "ok") return;
    expect(outcome.report.feeMode).toBe("single");
    expect(outcome.report.creator).toBe(CREATOR);
    expect(outcome.report.recipients[0]?.shareBps).toBe(10_000);
    expect(outcome.report.unclaimedLamports).toBe(1_284_000_000);
    expect(outcome.report.tokenSymbol).toBe("TRL");

    const fetchMock = fetch as unknown as ReturnType<typeof vi.fn>;
    const requested = fetchMock.mock.calls
      .map((call) => {
        const init = call[1] as { body?: string } | undefined;
        if (!init?.body) return null;
        const body = JSON.parse(init.body) as { params?: [string] };
        return body.params?.[0] ?? null;
      })
      .filter((value): value is string => Boolean(value));
    expect(requested).not.toContain(sharingPda);
  });

  it("rejects a sharing config whose mint does not match the scanned coin", async () => {
    const sharingPda = sharingConfigPda(MINT).address;
    const curvePda = bondingCurvePda(MINT).address;
    const curve = buildBondingCurve({
      length: 206,
      creator: sharingPda,
      complete: true,
    });
    const sharing = buildSharingConfig({
      mint: keyFromFill(99),
      admin: keyFromFill(33),
      adminRevoked: true,
      shareholders: [{ address: keyFromFill(31), shareBps: 10_000 }],
    });

    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: { body?: string }) => {
        if (String(url).includes("dexscreener") || String(url).includes("coingecko")) {
          return jsonResponse([]);
        }
        const body = JSON.parse(String(init?.body ?? "{}")) as {
          method?: string;
          params?: [string];
        };
        const address = body.params?.[0];
        if (address === curvePda) {
          return jsonResponse({
            result: { value: accountValue(curve, PUMP_PROGRAM_ID, 1) },
          });
        }
        if (address === sharingPda) {
          return jsonResponse({
            result: {
              value: accountValue(sharing, PUMP_FEES_PROGRAM_ID, 1_000_000),
            },
          });
        }
        return jsonResponse({ result: { value: null } });
      }),
    );

    const outcome = await scanMint(MINT);
    expect(outcome.status).toBe("rpc_error");
    if (outcome.status === "rpc_error") {
      expect(outcome.message).toBe(RPC_ERROR_MESSAGE);
    }
  });

  it("decodes a fee-sharing split when the creator is the sharing-config PDA", async () => {
    const sharingPda = sharingConfigPda(MINT).address;
    const curvePda = bondingCurvePda(MINT).address;
    const vaultPda = creatorVaultPda(sharingPda).address;
    const walletA = keyFromFill(31);
    const walletB = keyFromFill(32);
    const curve = buildBondingCurve({
      length: 206,
      creator: sharingPda,
      complete: true,
    });
    const sharing = buildSharingConfig({
      mint: MINT,
      admin: keyFromFill(33),
      adminRevoked: false,
      shareholders: [
        { address: walletA, shareBps: 6000 },
        { address: walletB, shareBps: 4000 },
      ],
    });

    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: { body?: string }) => {
        if (String(url).includes("dexscreener") || String(url).includes("coingecko")) {
          return jsonResponse([]);
        }
        const body = JSON.parse(String(init?.body ?? "{}")) as {
          method?: string;
          params?: [string];
        };
        if (body.method === "getMinimumBalanceForRentExemption") {
          return jsonResponse({ result: 329_600 });
        }
        const address = body.params?.[0];
        if (address === curvePda) {
          return jsonResponse({
            result: { value: accountValue(curve, PUMP_PROGRAM_ID, 1) },
          });
        }
        if (address === sharingPda) {
          return jsonResponse({
            result: {
              value: accountValue(sharing, PUMP_FEES_PROGRAM_ID, 1_000_000),
            },
          });
        }
        if (address === vaultPda) {
          return jsonResponse({
            result: {
              value: {
                lamports: 329_600,
                owner: "11111111111111111111111111111111",
                data: ["", "base64"],
                executable: false,
                space: 0,
              },
            },
          });
        }
        return jsonResponse({ result: { value: null } });
      }),
    );

    const outcome = await scanMint(MINT);
    expect(outcome.status).toBe("ok");
    if (outcome.status !== "ok") return;
    expect(outcome.report.feeMode).toBe("sharing");
    expect(outcome.report.adminRevoked).toBe(false);
    expect(outcome.report.recipients.map((item) => item.shareBps)).toEqual([
      6000, 4000,
    ]);
    expect(outcome.report.complete).toBe(true);
  });
});
