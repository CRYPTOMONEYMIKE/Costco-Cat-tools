import { describe, expect, it, vi } from "vitest";
import { analyzeMint } from "./analyze";
import { decodeBase58, encodeBase58, isSolanaPubkey } from "./base58";

describe("base58 mint validation", () => {
  it("accepts the live JUP mint", () => {
    const mint = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN";
    expect(isSolanaPubkey(mint)).toBe(true);
    expect(decodeBase58(mint)?.length).toBe(32);
  });

  it("round-trips a 32-byte key", () => {
    const bytes = Uint8Array.from({ length: 32 }, (_, index) => index + 3);
    const encoded = encodeBase58(bytes);
    expect(isSolanaPubkey(encoded)).toBe(true);
    expect(Array.from(decodeBase58(encoded) ?? [])).toEqual(Array.from(bytes));
  });

  it("rejects strings that are not 32-byte public keys", () => {
    expect(isSolanaPubkey("")).toBe(false);
    expect(isSolanaPubkey("not-a-mint")).toBe(false);
    expect(isSolanaPubkey("0OIl")).toBe(false);
    expect(isSolanaPubkey("JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvC")).toBe(
      false,
    );
  });

  it("does not fetch when the mint is invalid", async () => {
    const fetchImpl = vi.fn();
    const result = await analyzeMint("definitely-not-a-mint", {
      signal: new AbortController().signal,
      fetchImpl: fetchImpl as unknown as typeof fetch,
    });
    expect(result.status).toBe("invalid");
    expect(fetchImpl).not.toHaveBeenCalled();
  });
});

