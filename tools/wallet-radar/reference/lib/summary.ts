import { shortenAddress } from "./detect";
import type { ScanResult } from "./types";

export function buildSummary(result: ScanResult): string {
  const risky =
    result.chainKind === "solana"
      ? `${result.riskyDelegateCount} risky delegate/trap${result.riskyDelegateCount === 1 ? "" : "s"}`
      : `${result.riskyApprovalCount} risky approval${result.riskyApprovalCount === 1 ? "" : "s"}`;

  const lines = [
    "Costco Cat Wallet Radar",
    `Wallet: ${shortenAddress(result.address)} (${result.chainLabel})`,
    `Grade ${result.grade} · Score ${result.score}/100`,
    risky,
    result.findings.length === 0
      ? "No risky delegates/approvals found"
      : result.findings.map((finding) => `- ${finding.plainEnglish}`).join("\n"),
    "NFA · Read-only research aid",
    "costcocat.com",
  ];
  return lines.join("\n");
}

export function revokePlaybook(result: ScanResult): { title: string; steps: string[] } {
  if (result.chainKind === "solana") {
    return {
      title: "How to revoke safely on Solana",
      steps: [
        "Open Phantom or Solflare by typing the official site or using the official app you already installed. Do not use a link from a DM, email, or ad.",
        "Open the wallet settings and look for token approvals, active approvals, or connected apps.",
        "Revoke any delegate you do not recognize. Only approve the exact amount a trusted app needs.",
        "If a Token-2022 mint has a permanent delegate, you usually cannot switch that off yourself. Treat unknown tokens with that setting as unsafe.",
        "Empty token accounts can often be closed in the wallet to reclaim a little SOL. Closing is optional housekeeping.",
        "Never paste a seed phrase or private key into a revoke page. A real revoke asks your wallet to sign a transaction you can read.",
      ],
    };
  }

  const explorer =
    result.chainId === "8453"
      ? "https://basescan.org/tokenapprovalchecker"
      : result.chainId === "42161"
        ? "https://arbiscan.io/tokenapprovalchecker"
        : result.chainId === "56"
          ? "https://bscscan.com/tokenapprovalchecker"
          : result.chainId === "137"
            ? "https://polygonscan.com/tokenapprovalchecker"
            : "https://etherscan.io/tokenapprovalchecker";

  return {
    title: "How to revoke safely on EVM",
    steps: [
      "Type revoke.cash yourself, or open the official token approval checker for this chain. Do not use a random DM link.",
      `Official checker for ${result.chainLabel}: ${explorer}`,
      "Check the URL twice. A revoke site should never ask for a seed phrase or private key.",
      "Revoke unlimited approvals you no longer need, starting with unknown spenders.",
      "After revoking, scan the same public address again to confirm the allowance is gone.",
    ],
  };
}
