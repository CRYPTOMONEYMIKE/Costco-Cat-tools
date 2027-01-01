export const CATEGORIES = [
  "Serial Ruggers",
  "Fake LP Locks",
  "Copycat Tickers",
  "Bundled Launches",
  "Wallet Drainers",
  "Honeypots",
] as const;

export type Category = (typeof CATEGORIES)[number];

export const SEVERITIES = ["Critical", "High", "Medium"] as const;

export type Severity = (typeof SEVERITIES)[number];

export const CHAINS = ["Solana", "Ethereum", "Base", "BNB Chain"] as const;

export type Chain = (typeof CHAINS)[number];

export type TimelineStep = {
  title: string;
  detail: string;
};

export type CaseStudy = {
  id: string;
  title: string;
  pattern: string;
  category: Category;
  severity: Severity;
  chain: Chain;
  fictionalTicker: string;
  summary: string;
  redFlags: string[];
  timeline: TimelineStep[];
  spotChecks: string[];
  lesson: string;
};

export type CategoryFilter = "All" | Category;
export type SeverityFilter = "All" | Severity;
