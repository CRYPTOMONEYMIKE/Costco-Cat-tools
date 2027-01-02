import { sanitizeDisplayText, sanitizeSearchQuery } from "./sanitize";
import type { CaseStudy, CategoryFilter, SeverityFilter } from "./types";

function haystackFor(study: CaseStudy): string {
  const parts = [
    study.title,
    study.pattern,
    study.category,
    study.chain,
    study.fictionalTicker,
    study.summary,
    study.lesson,
    study.severity,
    ...study.redFlags,
    ...study.spotChecks,
    ...study.timeline.flatMap((step) => [step.title, step.detail]),
  ];

  return parts.map((part) => sanitizeDisplayText(part).toLowerCase()).join(" ");
}

export function matchesQuery(study: CaseStudy, rawQuery: string): boolean {
  const query = sanitizeSearchQuery(rawQuery).toLowerCase();
  if (!query) {
    return true;
  }

  const haystack = haystackFor(study);
  return query.split(" ").every((token) => haystack.includes(token));
}

export function filterCases(
  studies: readonly CaseStudy[],
  rawQuery: string,
  category: CategoryFilter,
  severity: SeverityFilter,
): CaseStudy[] {
  return studies.filter((study) => {
    if (category !== "All" && study.category !== category) {
      return false;
    }
    if (severity !== "All" && study.severity !== severity) {
      return false;
    }
    return matchesQuery(study, rawQuery);
  });
}

export function findCaseById(studies: readonly CaseStudy[], rawId: string): CaseStudy | undefined {
  const id = rawId.trim().toLowerCase();
  return studies.find((study) => study.id === id);
}
