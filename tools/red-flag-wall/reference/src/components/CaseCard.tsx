import { sanitizeDisplayText } from "../lib/sanitize";
import type { CaseStudy } from "../lib/types";

type CaseCardProps = {
  study: CaseStudy;
  onOpen: (id: string) => void;
};

export function CaseCard({ study, onOpen }: CaseCardProps) {
  return (
    <article className="case-card">
      <div className="card-topline">
        <span className="edu-badge">EDUCATIONAL CASE STUDY</span>
        <span className={`severity severity-${study.severity.toLowerCase()}`}>{study.severity}</span>
      </div>
      <h2>{sanitizeDisplayText(study.title)}</h2>
      <p className="card-meta">
        {sanitizeDisplayText(study.pattern)} · {sanitizeDisplayText(study.chain)} ·{" "}
        {sanitizeDisplayText(study.fictionalTicker)}
      </p>
      <p className="card-summary">{sanitizeDisplayText(study.summary)}</p>
      <ul className="flag-preview">
        {study.redFlags.slice(0, 3).map((flag) => (
          <li key={flag}>{sanitizeDisplayText(flag)}</li>
        ))}
      </ul>
      <button type="button" className="open-case" onClick={() => onOpen(study.id)}>
        Open case study
      </button>
    </article>
  );
}
