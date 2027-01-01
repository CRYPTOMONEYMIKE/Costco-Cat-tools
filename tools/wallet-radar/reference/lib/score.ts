import type { Finding, Grade, ScanResult } from "./types";

export function gradeForScore(score: number): Grade {
  if (score >= 90) return "A";
  if (score >= 80) return "B";
  if (score >= 70) return "C";
  if (score >= 55) return "D";
  return "F";
}

export function scoreFindings(findings: Finding[]): { score: number; grade: Grade } {
  let score = 100;
  for (const finding of findings) {
    if (finding.severity === "danger") score -= 22;
    else if (finding.severity === "caution") score -= 10;
    else score -= 1;
  }
  score = Math.max(0, Math.min(100, score));
  return { score, grade: gradeForScore(score) };
}

export function countRiskyDelegates(findings: Finding[]): number {
  return findings.filter((finding) => finding.id.startsWith("sol-delegate") || finding.id.startsWith("sol-perm") || finding.id.startsWith("sol-close")).length;
}

export function countRiskyApprovals(findings: Finding[]): number {
  return findings.filter((finding) => finding.id.startsWith("evm-")).length;
}

export function applyScore(result: Omit<ScanResult, "score" | "grade" | "riskyDelegateCount" | "riskyApprovalCount">): ScanResult {
  const { score, grade } = scoreFindings(result.findings);
  return {
    ...result,
    score,
    grade,
    riskyDelegateCount: countRiskyDelegates(result.findings),
    riskyApprovalCount: countRiskyApprovals(result.findings),
  };
}

export function isUnlimitedAmount(amount: string | number | null | undefined): boolean {
  if (amount === null || amount === undefined) return false;
  const raw = String(amount).trim().toLowerCase();
  if (!raw) return false;
  if (raw === "unlimited" || raw === "infinite" || raw.includes("unlimited")) return true;
  if (raw === "max" || raw === "max_uint256") return true;
  try {
    const value = BigInt(raw);
    const maxUint256 = (1n << 256n) - 1n;
    const nearMax = maxUint256 - 10n ** 18n;
    return value >= nearMax;
  } catch {
    const numeric = Number(raw);
    return Number.isFinite(numeric) && numeric >= 1e30;
  }
}
