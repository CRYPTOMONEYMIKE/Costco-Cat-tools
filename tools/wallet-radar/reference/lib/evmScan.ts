import { fetchWithTimeout } from "./fallback";
import { classifyLookupError } from "./fallback";
import { findingsFromEvmApprovals, parseGoPlusApprovals } from "./evmParse";
import { applyScore } from "./score";
import { chainLabelFor, type EvmChainId, type LookupOutcome, type ScanResult } from "./types";

export function goPlusUrl(chainId: EvmChainId, address: string): string {
  return `https://api.gopluslabs.io/api/v2/token_approval_security/${chainId}?addresses=${encodeURIComponent(address)}`;
}

export async function scanEvmWallet(
  address: string,
  chainId: EvmChainId,
  options?: { fetchImpl?: typeof fetch; timeoutMs?: number },
): Promise<LookupOutcome> {
  const fetchImpl = options?.fetchImpl ?? fetch;
  const timeoutMs = options?.timeoutMs ?? 12000;
  const url = goPlusUrl(chainId, address);

  try {
    const response = await fetchWithTimeout(fetchImpl, url, { method: "GET" }, timeoutMs);
    if (!response.ok) {
      const classified = classifyLookupError(new Error(`HTTP ${response.status}`), response.status);
      return { ok: false, status: classified.status, message: classified.message };
    }

    const payload = (await response.json()) as { code?: number; message?: string };
    if (payload.code !== 1) {
      return {
        ok: false,
        status: "upstream",
        message: payload.message
          ? `GoPlus approval lookup did not succeed: ${payload.message}`
          : "GoPlus approval lookup did not succeed.",
      };
    }

    const approvals = parseGoPlusApprovals(payload);
    const findings = findingsFromEvmApprovals(approvals);
    const notes: string[] = [];
    if (approvals.length === 0) {
      notes.push("No token approvals were reported for this public address on the selected chain.");
    } else if (findings.length === 0) {
      notes.push("Approvals were found, but none looked unlimited or flagged as risky.");
    }

    const result: ScanResult = applyScore({
      address,
      chainKind: "evm",
      chainLabel: chainLabelFor("evm", chainId),
      chainId,
      emptyReclaimableCount: 0,
      findings,
      notes,
      source: "live",
      provider: "GoPlus Approval Security API",
      status: "ok",
      statusMessage: "Live EVM approval lookup finished.",
    });
    return { ok: true, result };
  } catch (error) {
    const classified = classifyLookupError(error);
    return { ok: false, status: classified.status, message: classified.message };
  }
}
