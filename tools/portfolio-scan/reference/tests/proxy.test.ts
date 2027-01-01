import { describe, expect, it } from "vitest";
import { sanitizeRpc } from "../api/rpc-proxy.mjs";
import { tokenAmountToUi } from "../src/lib/rpc";

describe("RPC proxy sanitization and token amounts", () => {
  it("rebuilds allowed RPC params and drops extras", () => {
    const sanitized = sanitizeRpc({
      jsonrpc: "2.0",
      id: 7,
      method: "getTokenAccountsByOwner",
      params: [
        "So11111111111111111111111111111111111111112",
        { programId: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", extra: true },
        { encoding: "base64", dataSlice: { offset: 0, length: 0 } },
        { commitment: "processed" },
      ],
    });
    expect(sanitized).toEqual({
      jsonrpc: "2.0",
      id: 7,
      method: "getTokenAccountsByOwner",
      params: [
        "So11111111111111111111111111111111111111112",
        { programId: "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA" },
        { encoding: "jsonParsed" },
      ],
    });
    expect(sanitizeRpc({ method: "getProgramAccounts", params: [] })).toBeNull();
  });

  it("computes UI amounts from amount/decimals or uiAmountString", () => {
    expect(tokenAmountToUi({ amount: "1500000", decimals: 6, uiAmount: 99 })).toBe(1.5);
    expect(tokenAmountToUi({ uiAmountString: "2.25", amount: "0", decimals: 6 })).toBe(2.25);
  });
});
