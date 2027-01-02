import {
  ACCOUNT_STORAGE_OVERHEAD,
  LAMPORTS_PER_BYTE_YEAR,
  RENT_EXEMPTION_THRESHOLD,
} from "./constants";

export function rentExemptLamports(dataLength: number): number {
  const space = Math.max(0, dataLength);
  return (
    (ACCOUNT_STORAGE_OVERHEAD + space) *
    LAMPORTS_PER_BYTE_YEAR *
    RENT_EXEMPTION_THRESHOLD
  );
}

export function unclaimedLamports(
  lamports: number,
  dataLength: number,
): number {
  const rent = rentExemptLamports(dataLength);
  return Math.max(0, lamports - rent);
}
