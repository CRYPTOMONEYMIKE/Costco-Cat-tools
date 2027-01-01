export function borrowAmountRaw(position) {
    return BigInt(position.borrow || "0");
}
export function isActiveBorrowPosition(position) {
    return borrowAmountRaw(position) > 0n;
}
export function filterActiveBorrowPositions(positions) {
    return positions.filter(isActiveBorrowPosition);
}
export const NO_ACTIVE_BORROWS = "No active Jupiter Lend borrow positions found for this wallet";
