import { SYSTEM_PROGRAM_ID } from "./constants";
import type { AccountSnapshot, OwnerStatus } from "./types";

export function classifyOwner(account: AccountSnapshot | null): OwnerStatus {
  if (account === null) return "unfunded";
  if (account.owner === SYSTEM_PROGRAM_ID) return "system";
  return "reassigned";
}

export function ownerHeadline(status: OwnerStatus, ownerProgram: string | null): string {
  if (status === "unfunded") {
    return "Unfunded / never used on-chain";
  }
  if (status === "system") {
    return "Owner is the System Program (normal wallet)";
  }
  return `Owner reassigned to ${ownerProgram ?? "an unknown program"}`;
}

export function isTakeover(status: OwnerStatus): boolean {
  return status === "reassigned";
}
