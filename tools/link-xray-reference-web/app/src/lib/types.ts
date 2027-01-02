export type Grade = "A" | "B" | "C" | "D" | "F";

export type SignalKind = "red" | "green";

export interface Signal {
  id: string;
  kind: SignalKind;
  title: string;
  detail: string;
}

export interface ParsedLink {
  input: string;
  href: string;
  protocol: string;
  hostname: string;
  unicodeHostname: string;
  port: string;
  pathname: string;
  search: string;
  hash: string;
  username: string;
  password: string;
  registrableDomain: string;
  subdomain: string;
  tld: string;
  labels: string[];
}

export interface BackendMetadata {
  attempted: boolean;
  ok: boolean;
  skippedReason?: string;
  dns?: {
    resolved: boolean;
    addresses: string[];
    error?: string;
  };
  rdap?: {
    available: boolean;
    createdAt?: string;
    ageDays?: number;
    registrar?: string;
    error?: string;
  };
  redirects?: {
    hops: Array<{
      url: string;
      status: number;
      location?: string;
    }>;
    finalUrl?: string;
    error?: string;
    blocked?: boolean;
  };
}

export interface XrayReport {
  input: string;
  defanged: string;
  parsed: ParsedLink | null;
  parseError?: string;
  score: number;
  grade: Grade;
  verdict: string;
  kidSummary: string;
  advice: string[];
  redFlags: Signal[];
  greenSignals: Signal[];
  technical: Record<string, unknown>;
  backend?: BackendMetadata;
  scannedAt: string;
  fictionalDemo: boolean;
}

export interface SecretHit {
  kind: "seed" | "private-key";
  reason: string;
}
