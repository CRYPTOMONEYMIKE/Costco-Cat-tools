import {
  AFFILIATION_LINE,
  ANTI_RECOVERY_BANNER,
  APP_NAME,
  CHAIN_LABEL,
  INCIDENT_LABEL,
  NFA_LINE,
  SITE_LINE,
} from "./copy";
import { utcTimestamp } from "./a11y";
import { isSecretPaste } from "./secrets";
import { sanitizeAddress, sanitizeNotes, sanitizeTxHash, sanitizeUrl } from "./sanitize";
import { getTriagePlan } from "./triage";
import type { IncidentLog } from "./types";

export function emptyLog(chain: IncidentLog["chain"], incident: IncidentLog["incident"]): IncidentLog {
  return { chain, incident, address: "", txHash: "", scammerUrl: "", notes: "" };
}

export function sanitizeLog(log: IncidentLog): IncidentLog {
  return {
    chain: log.chain,
    incident: log.incident,
    address: sanitizeAddress(log.address),
    txHash: sanitizeTxHash(log.txHash),
    scammerUrl: sanitizeUrl(log.scammerUrl),
    notes: sanitizeNotes(log.notes),
  };
}

export function logContainsSecret(log: IncidentLog): boolean {
  return (
    isSecretPaste(log.address, "address", log.chain) ||
    isSecretPaste(log.txHash, "txHash", log.chain) ||
    isSecretPaste(log.scammerUrl, "url", log.chain) ||
    isSecretPaste(log.notes, "notes", log.chain)
  );
}

export function formatIncidentReport(log: IncidentLog, checkedIds: readonly string[]): string {
  const clean = sanitizeLog(log);
  if (logContainsSecret(clean) || logContainsSecret(log)) {
    throw new Error("Refusing to format a report that still contains a secret.");
  }
  const plan = getTriagePlan(clean.chain, clean.incident);
  const checked = new Set(checkedIds);
  const lines = [
    APP_NAME,
    NFA_LINE,
    AFFILIATION_LINE,
    "",
    `Chain: ${CHAIN_LABEL[clean.chain]}`,
    `Incident: ${INCIDENT_LABEL[clean.incident]}`,
    `Compromised public address: ${clean.address || "(not provided)"}`,
    `Transaction hash: ${clean.txHash || "(not provided)"}`,
    `Scammer URL: ${clean.scammerUrl || "(not provided)"}`,
    `Notes: ${clean.notes || "(none)"}`,
    `Recorded at: ${utcTimestamp()}`,
    "",
    "Action checklist:",
    ...plan.steps.map((step, index) => {
      const mark = checked.has(step.id) ? "[x]" : "[ ]";
      return `${mark} ${index + 1}. ${step.title}`;
    }),
    "",
    ANTI_RECOVERY_BANNER,
    "This report is for an exchange support ticket, IC3/Chainabuse, or personal records.",
    SITE_LINE,
  ];
  return lines.join("\n");
}
