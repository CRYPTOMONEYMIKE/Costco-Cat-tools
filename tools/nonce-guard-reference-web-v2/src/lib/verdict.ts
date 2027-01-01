import type {
  NonceAccountView,
  NonceTransactionHit,
  OwnerStatus,
  ScanSuccess,
  VerdictKind,
} from "./types";

export function decideVerdict(input: {
  ownerStatus: OwnerStatus;
  nonceTransactions: NonceTransactionHit[];
  nonceAccounts: NonceAccountView[];
}): Exclude<VerdictKind, "error"> {
  if (input.ownerStatus === "reassigned") return "compromised";

  const externalAuthority = input.nonceAccounts.some((account) => account.externalAuthority);
  const nonceActivity = input.nonceTransactions.length > 0;
  if (externalAuthority || nonceActivity) return "caution";

  if (input.ownerStatus === "unfunded") return "unfunded";
  return "safe";
}

export function verdictBadge(
  verdict: ScanSuccess["verdict"],
): "Safe" | "Caution" | "Compromised" | "Unfunded" {
  if (verdict === "safe") return "Safe";
  if (verdict === "caution") return "Caution";
  if (verdict === "compromised") return "Compromised";
  return "Unfunded";
}

export function verdictTitle(verdict: ScanSuccess["verdict"]): string {
  if (verdict === "compromised") return "WALLET COMPROMISED / OWNER REASSIGNED";
  if (verdict === "caution") return "Caution: durable nonce activity found";
  if (verdict === "unfunded") return "Unfunded / never used on-chain";
  return "Safe: no takeover and no recent nonce traps found";
}

export function verdictSummary(result: ScanSuccess): string {
  if (result.verdict === "compromised") {
    const warning =
      "Someone else's program now controls this wallet's SOL. This is a wallet takeover. Never send SOL to this address again. Move any remaining assets to a wallet made from a brand-new seed phrase.";
    if (result.historyIncomplete) {
      return `${warning} Recent transaction history was incomplete, but the owner takeover is already confirmed.`;
    }
    return warning;
  }
  if (result.verdict === "caution") {
    const external = result.nonceAccounts.some((account) => account.externalAuthority);
    if (external) {
      return "This wallet is still owned by the System Program, but recent history shows durable nonce activity with an outside authority. A scammer may be holding a signature that does not expire. Do not sign anything else from this wallet until you understand the risk.";
    }
    return "This wallet is still owned by the System Program, but recent history includes durable nonce transactions. Those signatures do not expire in 60–90 seconds like normal Solana signatures. Review the nonce accounts below before you trust this wallet.";
  }
  if (result.verdict === "unfunded") {
    return "This address has no on-chain account yet. That means it is unfunded or never used. It is not a compromise. No recent durable nonce transactions were found in the last 35 signatures.";
  }
  return "The wallet owner is the System Program, and the last 35 transactions show no durable nonce trap. This is not a promise that the wallet is safe forever. Older offline signatures cannot be seen until they are broadcast.";
}

export function canShowSafe(result: { ok: boolean; verdict: string }): boolean {
  return result.ok === true && (result.verdict === "safe" || result.verdict === "unfunded");
}
