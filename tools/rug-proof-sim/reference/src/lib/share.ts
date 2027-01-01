import type { CertificateData } from "../types";
import { sanitizeHandle } from "./sanitize";
import { rankForScore } from "./scoring";

export function formatShareText(input: {
  handle: string;
  score: number;
  total?: number;
  rank?: CertificateData["rank"];
}): string {
  const total = input.total ?? 10;
  const handle = sanitizeHandle(input.handle);
  const score = Number.isFinite(input.score) ? Math.max(0, Math.min(total, Math.floor(input.score))) : 0;
  const rank = input.rank ?? rankForScore(score, total);

  return [
    "Costco Cat Certified Rug-Proof",
    `Scout: ${handle}`,
    `Score: ${score}/${total}`,
    `Rank: ${rank}`,
    "EDUCATIONAL SIMULATION",
    "NFA · Research aid only",
    "costcocat.com",
  ].join("\n");
}

export function formatCompletionDate(date: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-US", {
    year: "numeric",
    month: "long",
    day: "numeric",
    timeZone: "UTC",
  }).format(date);
}
