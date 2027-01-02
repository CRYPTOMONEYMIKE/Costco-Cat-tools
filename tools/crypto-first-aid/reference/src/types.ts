export const CHAINS = ["solana", "ethereum", "base"] as const;
export type Chain = (typeof CHAINS)[number];

export const INCIDENTS = ["clicked", "signed", "draining", "seed"] as const;
export type Incident = (typeof INCIDENTS)[number];

export type FieldKind = "address" | "txHash" | "url" | "notes";

export interface StepLink {
  label: string;
  href: string;
}

export interface ChecklistStep {
  id: string;
  title: string;
  detail: string;
  links?: StepLink[];
}

export interface TriagePlan {
  chain: Chain;
  incident: Incident;
  headline: string;
  urgency: string;
  steps: ChecklistStep[];
}

export interface IncidentLog {
  chain: Chain;
  incident: Incident;
  address: string;
  txHash: string;
  scammerUrl: string;
  notes: string;
}

export interface SecretHit {
  kind: "seed" | "wif" | "hex64" | "keypair" | "solana-secret" | "xprv" | "pem";
}
