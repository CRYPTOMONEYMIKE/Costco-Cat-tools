import { CATEGORIES, SEVERITIES, type CategoryFilter, type SeverityFilter } from "../lib/types";

type FilterBarProps = {
  query: string;
  category: CategoryFilter;
  severity: SeverityFilter;
  resultCount: number;
  totalCount: number;
  onQuery: (value: string) => void;
  onCategory: (value: CategoryFilter) => void;
  onSeverity: (value: SeverityFilter) => void;
};

const CATEGORY_PILLS: CategoryFilter[] = ["All", ...CATEGORIES];
const SEVERITY_PILLS: SeverityFilter[] = ["All", ...SEVERITIES];

export function FilterBar({
  query,
  category,
  severity,
  resultCount,
  totalCount,
  onQuery,
  onCategory,
  onSeverity,
}: FilterBarProps) {
  return (
    <section className="filters" aria-label="Search and filters">
      <label className="search-label" htmlFor="case-search">
        Search by title, pattern, red flag, or chain
      </label>
      <input
        id="case-search"
        className="search-input"
        type="search"
        inputMode="search"
        autoComplete="off"
        spellCheck={false}
        maxLength={80}
        placeholder="Try freeze authority, Solana, or fake lock"
        value={query}
        onChange={(event) => onQuery(event.target.value)}
      />

      <div className="pill-group" role="group" aria-label="Category">
        {CATEGORY_PILLS.map((pill) => (
          <button
            key={pill}
            type="button"
            className={pill === category ? "pill is-active" : "pill"}
            aria-pressed={pill === category}
            onClick={() => onCategory(pill)}
          >
            {pill}
          </button>
        ))}
      </div>

      <div className="pill-group" role="group" aria-label="Severity">
        {SEVERITY_PILLS.map((pill) => (
          <button
            key={pill}
            type="button"
            className={pill === severity ? "pill is-active" : "pill"}
            aria-pressed={pill === severity}
            onClick={() => onSeverity(pill)}
          >
            {pill}
          </button>
        ))}
      </div>

      <p className="result-count" role="status">
        Showing {resultCount} of {totalCount} educational case studies
      </p>
    </section>
  );
}
