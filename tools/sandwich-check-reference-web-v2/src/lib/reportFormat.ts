import { UNCHECKED_MESSAGE } from "./constants";
import type { VictimCheck } from "./types";

export function formatCheckRow(check: VictimCheck): string {
  if (check.slot == null) return check.message;
  const signature =
    check.victimSignature.length > 12
      ? `${check.victimSignature.slice(0, 4)}…${check.victimSignature.slice(-4)}`
      : check.victimSignature;
  const prefix = check.victimSignature ? `${signature} · ` : "";
  const detail = check.status === "unchecked" ? UNCHECKED_MESSAGE : check.message;
  return `${prefix}slot ${check.slot} · ${detail}`;
}

export function shouldLinkExplorer(source: "live" | "demo"): boolean {
  return source === "live";
}

