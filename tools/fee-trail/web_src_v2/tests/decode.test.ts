import { describe, expect, it } from "vitest";
import { decodeBondingCurve, decodeSharingConfig } from "../src/lib/decode";
import { buildBondingCurve, buildSharingConfig, keyFromFill } from "./helpers";

describe("bonding-curve decoding", () => {
  it("decodes a classic 81-byte curve with creator and complete flag", () => {
    const creator = keyFromFill(7);
    const data = buildBondingCurve({ length: 81, complete: true, creator });
    const decoded = decodeBondingCurve(data);
    expect(decoded).not.toBeNull();
    expect(decoded?.layout).toBe("classic-81");
    expect(decoded?.complete).toBe(true);
    expect(decoded?.creator).toBe(creator);
    expect(decoded?.isMayhemMode).toBeNull();
  });

  it("treats an 81-byte all-zero creator as unset", () => {
    const data = buildBondingCurve({ length: 81, complete: false, creator: null });
    const decoded = decodeBondingCurve(data);
    expect(decoded?.layout).toBe("classic-81");
    expect(decoded?.creator).toBeNull();
  });

  it("decodes classic 49-byte curves without inventing a creator", () => {
    const data = buildBondingCurve({ length: 49, complete: false });
    const decoded = decodeBondingCurve(data);
    expect(decoded?.layout).toBe("classic-49");
    expect(decoded?.creator).toBeNull();
    expect(decoded?.complete).toBe(false);
  });

  it("decodes newer 166-byte and 206-byte layouts and flags", () => {
    const creator = keyFromFill(8);
    const v166 = decodeBondingCurve(
      buildBondingCurve({
        length: 166,
        creator,
        mayhem: true,
        cashback: true,
        holderReward: false,
      }),
    );
    expect(v166?.layout).toBe("v166");
    expect(v166?.byteLength).toBe(166);
    expect(v166?.isMayhemMode).toBe(true);
    expect(v166?.isCashbackCoin).toBe(true);
    expect(v166?.isHolderReward).toBe(false);
    expect(v166?.createdAtSlot).toBeNull();

    const v206 = decodeBondingCurve(
      buildBondingCurve({
        length: 206,
        creator,
        complete: true,
        holderReward: true,
      }),
    );
    expect(v206?.layout).toBe("v206");
    expect(v206?.complete).toBe(true);
    expect(v206?.isHolderReward).toBe(true);
    expect(v206?.createdAtSlot).toBe(0n);
  });

  it("returns null for non-curve bytes", () => {
    expect(decodeBondingCurve(new Uint8Array(81))).toBeNull();
    expect(decodeBondingCurve(new Uint8Array(10))).toBeNull();
  });
});

describe("sharing-config decoding", () => {
  it("decodes shareholders, percents, and admin revoked flag", () => {
    const mint = keyFromFill(3);
    const admin = keyFromFill(4);
    const a = keyFromFill(5);
    const b = keyFromFill(6);
    const data = buildSharingConfig({
      mint,
      admin,
      adminRevoked: true,
      shareholders: [
        { address: a, shareBps: 6000 },
        { address: b, shareBps: 4000 },
      ],
    });
    const decoded = decodeSharingConfig(data);
    expect(decoded?.mint).toBe(mint);
    expect(decoded?.admin).toBe(admin);
    expect(decoded?.adminRevoked).toBe(true);
    expect(decoded?.status).toBe("active");
    expect(decoded?.shareholders).toEqual([
      { address: a, shareBps: 6000 },
      { address: b, shareBps: 4000 },
    ]);
  });

  it("reads admin still active", () => {
    const decoded = decodeSharingConfig(
      buildSharingConfig({
        mint: keyFromFill(3),
        admin: keyFromFill(4),
        adminRevoked: false,
        shareholders: [{ address: keyFromFill(5), shareBps: 10_000 }],
      }),
    );
    expect(decoded?.adminRevoked).toBe(false);
  });
});
