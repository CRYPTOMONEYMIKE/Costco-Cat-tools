import { isUnlimitedAmount } from "./score";
import type { Finding } from "./types";

export interface GoPlusApproval {
  tokenAddress: string;
  tokenSymbol: string;
  tokenName: string;
  spender: string;
  spenderName: string;
  amount: string;
  maliciousSpender: boolean;
  maliciousToken: boolean;
  doubtList: boolean;
  trustList: boolean;
  behaviors: string[];
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === "object" ? (value as Record<string, unknown>) : null;
}

function asString(value: unknown): string {
  return typeof value === "string" ? value : value == null ? "" : String(value);
}

function asFlag(value: unknown): boolean {
  return value === 1 || value === "1" || value === true;
}

export function parseGoPlusApprovals(payload: unknown): GoPlusApproval[] {
  const root = asRecord(payload);
  const result = Array.isArray(root?.result) ? root.result : [];
  const approvals: GoPlusApproval[] = [];

  for (const token of result) {
    const tokenRec = asRecord(token);
    if (!tokenRec) continue;
    const list = Array.isArray(tokenRec.approved_list) ? tokenRec.approved_list : [];
    for (const item of list) {
      const approval = asRecord(item);
      if (!approval) continue;
      const info = asRecord(approval.address_info);
      const behaviors = [
        ...(Array.isArray(info?.malicious_behavior) ? info!.malicious_behavior.map(String) : []),
        ...(Array.isArray(tokenRec.malicious_behavior) ? tokenRec.malicious_behavior.map(String) : []),
      ];
      approvals.push({
        tokenAddress: asString(tokenRec.token_address),
        tokenSymbol: asString(tokenRec.token_symbol) || "token",
        tokenName: asString(tokenRec.token_name) || "Unknown token",
        spender: asString(approval.approved_contract),
        spenderName: asString(info?.contract_name) || asString(info?.tag) || "Unknown spender",
        amount: asString(approval.approved_amount),
        maliciousSpender: asFlag(info?.doubt_list) || behaviors.length > 0,
        maliciousToken: asFlag(tokenRec.malicious_address),
        doubtList: asFlag(info?.doubt_list),
        trustList: asFlag(info?.trust_list),
        behaviors,
      });
    }
  }

  return approvals;
}

export function findingsFromEvmApprovals(approvals: GoPlusApproval[]): Finding[] {
  const findings: Finding[] = [];

  for (const approval of approvals) {
    const unlimited = isUnlimitedAmount(approval.amount);
    const risky = unlimited || approval.maliciousSpender || approval.maliciousToken || !approval.trustList;
    if (!risky && !unlimited) {
      continue;
    }

    const symbol = approval.tokenSymbol || "tokens";
    let plainEnglish: string;
    if (unlimited && (approval.maliciousSpender || approval.behaviors.length > 0)) {
      plainEnglish = `This contract is allowed to spend unlimited ${symbol} from your wallet, and public risk data flags the spender as dangerous. Revoke it if you did not mean to give that permission.`;
    } else if (unlimited) {
      plainEnglish = `This contract is allowed to spend unlimited ${symbol} from your wallet. Unlimited approvals are a favorite trick of drainers.`;
    } else if (approval.maliciousSpender || approval.behaviors.length > 0) {
      plainEnglish = `This spender can still move ${approval.amount || "some"} ${symbol} from your wallet, and public risk data flags it as dangerous.`;
    } else {
      plainEnglish = `This contract is allowed to spend ${approval.amount || "some"} ${symbol} from your wallet. If you no longer use that app, revoke the leftover approval.`;
    }

    findings.push({
      id: `evm-${approval.tokenAddress}-${approval.spender}`,
      severity: unlimited || approval.maliciousSpender || approval.maliciousToken ? "danger" : "caution",
      title: unlimited
        ? `Unlimited ${symbol} approval`
        : `${symbol} approval still open`,
      plainEnglish,
      receipts: [
        { label: "Token", value: `${approval.tokenName} (${symbol})` },
        { label: "Token address", value: approval.tokenAddress },
        { label: "Spender", value: approval.spender },
        { label: "Spender name", value: approval.spenderName },
        { label: "Allowance", value: unlimited ? `Unlimited (${approval.amount})` : approval.amount },
        { label: "Risk flags", value: approval.behaviors.join(", ") || (approval.doubtList ? "doubt_list" : "none reported") },
      ],
    });
  }

  return findings;
}
