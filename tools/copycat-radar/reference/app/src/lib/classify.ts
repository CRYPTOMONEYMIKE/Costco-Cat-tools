import type { ClassifiedQuery } from "../types";
import { normalizeTicker } from "./official";
import { looksLikeSecretPaste } from "./secrets";

const BASE58_MINT = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/;
const MINT_SHAPED = /^[1-9A-HJ-NP-Za-km-z0OIl]{32,44}$/;

export function classifyQuery(input: string): ClassifiedQuery {
  const raw = input ?? "";
  const trimmed = raw.trim();
  if (!trimmed) {
    return { kind: "empty", raw: "", normalized: "", display: "" };
  }

  if (looksLikeSecretPaste(trimmed)) {
    return { kind: "blocked", raw: "", normalized: "", display: "" };
  }

  const withoutDollar = trimmed.replace(/^\$+/, "").trim();
  if (BASE58_MINT.test(withoutDollar)) {
    return {
      kind: "mint",
      raw: trimmed,
      normalized: withoutDollar,
      display: withoutDollar,
    };
  }

  if (MINT_SHAPED.test(withoutDollar) && withoutDollar.length >= 32) {
    return { kind: "invalid", raw: trimmed, normalized: "", display: "" };
  }

  const ticker = normalizeTicker(trimmed);
  return {
    kind: "ticker",
    raw: trimmed,
    normalized: ticker,
    display: ticker.startsWith("$") ? ticker : `$${ticker}`,
  };
}

export function isSolanaMint(value: string): boolean {
  return BASE58_MINT.test(value.trim());
}
