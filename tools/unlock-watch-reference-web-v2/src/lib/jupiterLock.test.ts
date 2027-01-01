import { describe, expect, it } from "vitest";
import { decodeBase58, encodeBase58 } from "./base58";
import {
  decodeJupiterLock,
  jupiterNextUnlock,
  jupiterUnlockedAt,
  VESTING_ESCROW_DISCRIMINATOR,
} from "./jupiterLock";

function writeU64(target: Uint8Array, offset: number, value: bigint) {
  let rest = value;
  for (let i = 0; i < 8; i += 1) {
    target[offset + i] = Number(rest & 0xffn);
    rest >>= 8n;
  }
}

function writeKey(target: Uint8Array, offset: number, key: string) {
  const bytes = decodeBase58(key);
  if (!bytes || bytes.length !== 32) throw new Error("bad test key");
  target.set(bytes, offset);
}

function sampleEscrow(): Uint8Array {
  const data = new Uint8Array(296);
  data.set(VESTING_ESCROW_DISCRIMINATOR, 0);
  writeKey(data, 8, "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN");
  writeKey(data, 40, "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN");
  writeKey(data, 72, "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN");
  data[138] = 1;
  writeU64(data, 144, 1_800_000_000n);
  writeU64(data, 152, 86_400n);
  writeU64(data, 160, 1_000_000n);
  writeU64(data, 168, 250_000n);
  writeU64(data, 176, 4n);
  writeU64(data, 184, 100_000n);
  writeU64(data, 192, 1_700_000_000n);
  writeU64(data, 200, 0n);
  return data;
}

describe("Jupiter Lock schedule decoding", () => {
  it("decodes cliff, frequency, amounts, claimed total, and cancelable flag", () => {
    const schedule = decodeJupiterLock(sampleEscrow());
    expect(schedule).not.toBeNull();
    expect(schedule?.tokenMint).toBe(
      "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
    );
    expect(schedule?.cliffTime).toBe(1_800_000_000);
    expect(schedule?.frequency).toBe(86_400);
    expect(schedule?.cliffUnlockAmount).toBe(1_000_000n);
    expect(schedule?.amountPerPeriod).toBe(250_000n);
    expect(schedule?.numberOfPeriod).toBe(4n);
    expect(schedule?.totalClaimedAmount).toBe(100_000n);
    expect(schedule?.totalLocked).toBe(2_000_000n);
    expect(schedule?.cancelable).toBe(true);
    expect(schedule?.recipient).toBe(
      encodeBase58(decodeBase58("JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN")!),
    );
  });

  it("rejects bytes with the wrong discriminator", () => {
    const data = sampleEscrow();
    data[0] = 0;
    expect(decodeJupiterLock(data)).toBeNull();
  });

  it("reports the cliff as the next unlock before the cliff time", () => {
    const schedule = decodeJupiterLock(sampleEscrow());
    expect(schedule).not.toBeNull();
    if (!schedule) return;
    expect(jupiterUnlockedAt(schedule, 1_799_999_999)).toBe(0n);
    expect(jupiterNextUnlock(schedule, 1_799_999_999)).toEqual({
      timestamp: 1_800_000_000,
      amountRaw: 1_000_000n,
      kind: "cliff",
    });
  });

  it("advances to the next vesting period after the cliff", () => {
    const schedule = decodeJupiterLock(sampleEscrow());
    expect(schedule).not.toBeNull();
    if (!schedule) return;
    const now = 1_800_000_000 + 10;
    expect(jupiterUnlockedAt(schedule, now)).toBe(1_000_000n);
    expect(jupiterNextUnlock(schedule, now)).toEqual({
      timestamp: 1_800_000_000 + 86_400,
      amountRaw: 250_000n,
      kind: "period",
    });
  });
});

