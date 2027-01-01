import { describe, expect, it } from "vitest";
import { SPL_TOKEN_PROGRAM, STANDARD_ATA_LAMPORTS, TOKEN_2022_PROGRAM } from "../lib/constants";
import { buildRentReport, parseRpcTokenAccounts, type TokenAccountInput } from "../lib/rent";

function acct(partial: Partial<TokenAccountInput> & Pick<TokenAccountInput, "pubkey" | "programId" | "amount">): TokenAccountInput {
  return {
    mint: partial.mint ?? "Mint1111111111111111111111111111111111111",
    decimals: 6,
    uiAmount: partial.uiAmount ?? (partial.amount === "0" ? 0 : 1),
    state: partial.state ?? "initialized",
    lamports: partial.lamports ?? STANDARD_ATA_LAMPORTS,
    isNative: false,
    ...partial,
  };
}

describe("rent math", () => {
  it("sums exact lamports for empty SPL and Token-2022 accounts", () => {
    const report = buildRentReport(
      [
        acct({ pubkey: "A", programId: SPL_TOKEN_PROGRAM, amount: "0", lamports: 2_039_280 }),
        acct({ pubkey: "B", programId: TOKEN_2022_PROGRAM, amount: "0", lamports: 2_074_080 }),
      ],
      100,
    );
    expect(report.splEmptyCloseable).toBe(1);
    expect(report.token2022EmptyCloseable).toBe(1);
    expect(report.recoverableLamports).toBe(2_039_280 + 2_074_080);
    expect(report.recoverableUsd).toBeCloseTo(((2_039_280 + 2_074_080) / 1_000_000_000) * 100, 8);
  });

  it("falls back to the standard ATA rent when lamports are missing", () => {
    const report = buildRentReport(
      [acct({ pubkey: "A", programId: SPL_TOKEN_PROGRAM, amount: "0", lamports: null })],
      50,
    );
    expect(report.recoverableLamports).toBe(STANDARD_ATA_LAMPORTS);
  });

  it("excludes frozen empty accounts from recoverable rent", () => {
    const report = buildRentReport(
      [
        acct({ pubkey: "A", programId: SPL_TOKEN_PROGRAM, amount: "0", state: "frozen" }),
        acct({ pubkey: "B", programId: SPL_TOKEN_PROGRAM, amount: "0" }),
      ],
      100,
    );
    expect(report.frozenEmpty).toHaveLength(1);
    expect(report.emptyCloseable).toHaveLength(1);
    expect(report.recoverableLamports).toBe(STANDARD_ATA_LAMPORTS);
    expect(report.frozenCount).toBe(1);
  });

  it("separates dust from empty accounts", () => {
    const report = buildRentReport(
      [
        acct({ pubkey: "empty", programId: SPL_TOKEN_PROGRAM, amount: "0", uiAmount: 0 }),
        acct({
          pubkey: "dust",
          programId: SPL_TOKEN_PROGRAM,
          amount: "1000",
          uiAmount: 0.001,
          mint: "DustMint",
        }),
        acct({
          pubkey: "held",
          programId: TOKEN_2022_PROGRAM,
          amount: "5000000",
          uiAmount: 5,
          mint: "HeldMint",
        }),
      ],
      100,
      { DustMint: 10, HeldMint: 2 },
    );
    expect(report.emptyCloseable.map((row) => row.pubkey)).toEqual(["empty"]);
    expect(report.dust.map((row) => row.pubkey)).toEqual(["dust"]);
    expect(report.held.map((row) => row.pubkey)).toEqual(["held"]);
  });

  it("parses jsonParsed RPC accounts including lamports", () => {
    const parsed = parseRpcTokenAccounts(
      [
        {
          pubkey: "Acc111",
          account: {
            lamports: 2039280,
            data: {
              parsed: {
                info: {
                  mint: "Mint111",
                  state: "initialized",
                  tokenAmount: { amount: "0", decimals: 6, uiAmount: 0 },
                },
              },
            },
          },
        },
      ],
      SPL_TOKEN_PROGRAM,
    );
    expect(parsed).toHaveLength(1);
    expect(parsed[0].lamports).toBe(2039280);
    expect(parsed[0].amount).toBe("0");
  });
});
