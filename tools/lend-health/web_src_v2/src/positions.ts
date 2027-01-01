import type { BorrowPosition } from "./types";

export function borrowAmountRaw(position: BorrowPosition): bigint {
  return BigInt(position.borrow || "0");
}

export function isActiveBorrowPosition(position: BorrowPosition): boolean {
  return borrowAmountRaw(position) > 0n;
}

export function filterActiveBorrowPositions(positions: BorrowPosition[]): BorrowPosition[] {
  return positions.filter(isActiveBorrowPosition);
}

export const NO_ACTIVE_BORROWS =
  "No active Jupiter Lend borrow positions found for this wallet";

