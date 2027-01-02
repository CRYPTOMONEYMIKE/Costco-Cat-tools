import type { ParsedInstruction, RiskFlag, VerdictLevel, V1Config } from "./types";

export const VERDICT_TITLES: Record<VerdictLevel, string> = {
  stop: "STOP — DRAINER / TAKEOVER RISK",
  caution: "CAUTION — HIGH-RISK PERMISSION",
  standard: "LOOKS STANDARD — VERIFY AMOUNTS",
};

export function analyzeRisk(
  instructions: ParsedInstruction[],
  v1Config: V1Config | null,
): { verdict: VerdictLevel; flags: RiskFlag[]; kidSummary: string; technicalSummary: string } {
  const flags: RiskFlag[] = [];

  for (const ix of instructions) {
    if (ix.kind === "system.assign" || ix.kind === "system.assignWithSeed") {
      flags.push({
        id: `assign-${ix.index}-${ix.inner ? "inner" : "top"}`,
        severity: "critical",
        title: "Wallet ownership takeover",
        detail: ix.explanation,
        instructionIndex: ix.index,
      });
    }
    if (ix.kind === "system.authorizeNonce") {
      flags.push({
        id: `nonce-${ix.index}-${ix.inner ? "inner" : "top"}`,
        severity: "critical",
        title: "Durable nonce trap",
        detail: ix.explanation,
        instructionIndex: ix.index,
      });
    }
    if (ix.kind === "token.setAuthority") {
      flags.push({
        id: `setauth-${ix.index}-${ix.inner ? "inner" : "top"}`,
        severity: "critical",
        title: "Token account or mint takeover",
        detail: ix.explanation,
        instructionIndex: ix.index,
      });
    }
    if (ix.kind === "token.approve" || ix.kind === "token.approveChecked") {
      flags.push({
        id: `approve-${ix.index}-${ix.inner ? "inner" : "top"}`,
        severity: "high",
        title: ix.fields.unlimited === "yes" ? "Unlimited token delegate" : "Token delegate approval",
        detail: ix.explanation,
        instructionIndex: ix.index,
      });
    }
    if (ix.kind === "token.closeAccount") {
      flags.push({
        id: `close-${ix.index}-${ix.inner ? "inner" : "top"}`,
        severity: "high",
        title: "Token account close",
        detail: ix.explanation,
        instructionIndex: ix.index,
      });
    }
    if (ix.kind === "stake.authorize" || ix.kind === "stake.withdraw") {
      flags.push({
        id: `stake-${ix.index}-${ix.inner ? "inner" : "top"}`,
        severity: "high",
        title: ix.title,
        detail: ix.explanation,
        instructionIndex: ix.index,
      });
    }
    if (ix.kind === "compute.unitPrice" && ix.risk === "high") {
      flags.push({
        id: `fee-${ix.index}`,
        severity: "high",
        title: "Extreme priority fee",
        detail: ix.explanation,
        instructionIndex: ix.index,
      });
    }
    if (ix.kind === "token.burn") {
      flags.push({
        id: `burn-${ix.index}`,
        severity: "high",
        title: "Token burn",
        detail: ix.explanation,
        instructionIndex: ix.index,
      });
    }
  }

  const memo = instructions.find((ix) => ix.kind === "memo")?.fields.memo?.toLowerCase() ?? "";
  const looksLikeClaim = /\b(claim|airdrop|reward|free mint)\b/.test(memo);
  const hasTransfer = instructions.some(
    (ix) => ix.kind === "system.transfer" || ix.kind === "token.transfer" || ix.kind === "token.transferChecked",
  );
  if (looksLikeClaim && (hasTransfer || flags.some((flag) => flag.severity === "critical"))) {
    flags.push({
      id: "claim-disguise",
      severity: flags.some((flag) => flag.severity === "critical") ? "critical" : "high",
      title: "Friendly claim memo with hidden movement",
      detail:
        "The memo talks about a claim or airdrop, but the transaction also moves funds or changes permissions. Real claims do not need to take over your wallet.",
    });
  }

  if (v1Config?.priorityFeeLamports != null && v1Config.priorityFeeLamports >= 10_000_000n) {
    flags.push({
      id: "v1-priority",
      severity: "high",
      title: "Extreme v1 priority fee",
      detail: `This v1 transaction sets a priority fee of ${v1Config.priorityFeeLamports.toString()} lamports.`,
    });
  }

  const critical = flags.filter((flag) => flag.severity === "critical");
  const high = flags.filter((flag) => flag.severity === "high");
  const verdict: VerdictLevel = critical.length ? "stop" : high.length ? "caution" : "standard";

  const kidSummary =
    verdict === "stop"
      ? "Do not sign this. It can empty your wallet or give someone else control of your accounts."
      : verdict === "caution"
        ? "This asks for a powerful permission or a risky action. Only sign if you trust the app and you understand every amount."
        : "This looks like a normal transaction. Still check the amounts, the token, and the addresses before you sign.";

  const technicalSummary =
    verdict === "stop"
      ? `${critical.length} critical takeover or drain flag${critical.length === 1 ? "" : "s"} found across ${instructions.length} instruction${instructions.length === 1 ? "" : "s"}.`
      : verdict === "caution"
        ? `${high.length} high-risk permission or fee flag${high.length === 1 ? "" : "s"} found. No wallet-takeover instruction was decoded.`
        : `No takeover, delegate, close-account, or extreme-fee flags were decoded in ${instructions.length} instruction${instructions.length === 1 ? "" : "s"}.`;

  return { verdict, flags, kidSummary, technicalSummary };
}
