import { useEffect, useMemo, useState } from "react";
import { CASE_STUDIES } from "./data/cases";
import { CaseCard } from "./components/CaseCard";
import { CaseDrawer } from "./components/CaseDrawer";
import { FilterBar } from "./components/FilterBar";
import { Footer } from "./components/Footer";
import { Header } from "./components/Header";
import { sanitizeId, sanitizeSearchInput } from "./lib/sanitize";
import { filterCases, findCaseById } from "./lib/search";
import type { CategoryFilter, SeverityFilter } from "./lib/types";

type CaseHistoryState = {
  redFlagCase?: string;
};

function readCaseFromLocation(): string {
  const params = new URLSearchParams(window.location.search);
  return sanitizeId(params.get("case") ?? "");
}

function caseHref(caseId: string | null): string {
  const url = new URL(window.location.href);
  if (caseId) {
    url.searchParams.set("case", caseId);
  } else {
    url.searchParams.delete("case");
  }
  return `${url.pathname}${url.search}${url.hash}`;
}

function historyHasCaseEntry(): boolean {
  const state = window.history.state as CaseHistoryState | null;
  return Boolean(state && typeof state === "object" && state.redFlagCase);
}

export function App() {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState<CategoryFilter>("All");
  const [severity, setSeverity] = useState<SeverityFilter>("All");
  const [openId, setOpenId] = useState(readCaseFromLocation);

  const results = useMemo(
    () => filterCases(CASE_STUDIES, query, category, severity),
    [query, category, severity],
  );

  const openCase = openId ? findCaseById(CASE_STUDIES, openId) : undefined;

  useEffect(() => {
    const onPop = () => setOpenId(readCaseFromLocation());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  function handleQuery(value: string) {
    setQuery(sanitizeSearchInput(value));
  }

  function openStudy(id: string) {
    const nextId = sanitizeId(id);
    if (!nextId || nextId === openId) {
      return;
    }
    window.history.pushState({ redFlagCase: nextId } satisfies CaseHistoryState, "", caseHref(nextId));
    setOpenId(nextId);
  }

  function closeStudy() {
    if (historyHasCaseEntry()) {
      window.history.back();
      return;
    }
    window.history.replaceState({}, "", caseHref(null));
    setOpenId("");
  }

  return (
    <div className="app-shell">
      <Header />
      <main className="page" id="main">
        <section className="hero">
          <p className="eyebrow">EDUCATIONAL CASE STUDY ARCHIVE</p>
          <h1>Red-Flag &amp; Rug-Pull Case-Study Wall</h1>
          <p className="lede">
            Search fictionalized, anonymized breakdowns of real crypto scam patterns. Learn the setup,
            the bait, the on-chain tells, and the exit before you buy.
          </p>
          <p className="nfa-banner" role="note">
            NFA · Research aid only
          </p>
        </section>

        <FilterBar
          query={query}
          category={category}
          severity={severity}
          resultCount={results.length}
          totalCount={CASE_STUDIES.length}
          onQuery={handleQuery}
          onCategory={setCategory}
          onSeverity={setSeverity}
        />

        {results.length === 0 ? (
          <p className="empty" role="status">
            No case studies match that search. Try a pattern, red flag, or chain name.
          </p>
        ) : (
          <ul className="case-grid">
            {results.map((study) => (
              <li key={study.id}>
                <CaseCard study={study} onOpen={openStudy} />
              </li>
            ))}
          </ul>
        )}
      </main>
      <Footer />
      {openCase ? <CaseDrawer study={openCase} onClose={closeStudy} /> : null}
    </div>
  );
}
