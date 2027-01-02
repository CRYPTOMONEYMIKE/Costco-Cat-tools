import { sanitizeDisplayText } from "./sanitize";
import type { CaseStudy } from "./types";

export const NFA_LINE = "NFA · Research aid only";
export const CASE_BADGE = "EDUCATIONAL CASE STUDY";
export const SITE_MARK = "costcocat.com";

export function formatShareSummary(study: CaseStudy): string {
  const flags = study.redFlags.slice(0, 3).map((flag, index) => `${index + 1}. ${sanitizeDisplayText(flag)}`);
  const checks = study.spotChecks.slice(0, 4).map((check, index) => `${index + 1}. ${sanitizeDisplayText(check)}`);

  return [
    `${CASE_BADGE}`,
    `${sanitizeDisplayText(study.title)} (${sanitizeDisplayText(study.fictionalTicker)})`,
    `Pattern: ${sanitizeDisplayText(study.pattern)}`,
    `Severity: ${sanitizeDisplayText(study.severity)} · Chain: ${sanitizeDisplayText(study.chain)}`,
    "",
    sanitizeDisplayText(study.summary),
    "",
    "Top red flags:",
    ...flags,
    "",
    "How to spot it in 15 seconds:",
    ...checks,
    "",
    NFA_LINE,
    SITE_MARK,
  ].join("\n");
}

export type ReceiptCardModel = {
  width: 1200;
  height: 675;
  badge: string;
  title: string;
  severity: string;
  chain: string;
  ticker: string;
  flags: string[];
  nfa: string;
  site: string;
  brand: string;
};

export function buildReceiptCardModel(study: CaseStudy): ReceiptCardModel {
  return {
    width: 1200,
    height: 675,
    badge: CASE_BADGE,
    title: sanitizeDisplayText(study.title, 80),
    severity: sanitizeDisplayText(study.severity, 16),
    chain: sanitizeDisplayText(study.chain, 24),
    ticker: sanitizeDisplayText(study.fictionalTicker, 16),
    flags: study.redFlags.slice(0, 3).map((flag) => sanitizeDisplayText(flag, 90)),
    nfa: NFA_LINE,
    site: SITE_MARK,
    brand: "Costco Cat Red-Flag Wall",
  };
}
