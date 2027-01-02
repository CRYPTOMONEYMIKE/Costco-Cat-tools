import { describe, expect, it } from "vitest";
import { parseTransactionTransfers } from "@/lib/parseTx";

const WALLET = "H2WdrcbEjxXrk63ABQB3Sm1aMKR3kmD3zZmAusSkBSnz";
const FRIEND = "5JqcXRFTvUUa5LKiQMRGaKJ7Rm6MT63UrV3d2J8Cv6BM";

describe("jsonParsed transaction parsing", () => {
  it("extracts a SOL transfer counterparty and marks dust", () => {
    const transfers = parseTransactionTransfers(WALLET, "sig1", {
      slot: 1,
      blockTime: 1,
      transaction: {
        message: {
          accountKeys: [FRIEND, WALLET],
          instructions: [
            {
              program: "system",
              parsed: {
                type: "transfer",
                info: {
                  source: FRIEND,
                  destination: WALLET,
                  lamports: 1000,
                },
              },
            },
          ],
        },
      },
      meta: { err: null },
    });

    expect(transfers).toHaveLength(1);
    expect(transfers[0].counterparty).toBe(FRIEND);
    expect(transfers[0].amount).toBe(0.000001);
    expect(transfers[0].dust).toBe(true);
  });
});
