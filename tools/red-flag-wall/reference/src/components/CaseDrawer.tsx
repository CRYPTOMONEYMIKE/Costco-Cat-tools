import { useEffect, useId, useRef, useState } from "react";
import { downloadBlob, exportReceiptPng } from "../lib/receiptCard";
import { sanitizeDisplayText } from "../lib/sanitize";
import { formatShareSummary } from "../lib/share";
import type { CaseStudy } from "../lib/types";

type CaseDrawerProps = {
  study: CaseStudy;
  onClose: () => void;
};

export function CaseDrawer({ study, onClose }: CaseDrawerProps) {
  const titleId = useId();
  const closeRef = useRef<HTMLButtonElement>(null);
  const [copyState, setCopyState] = useState<"idle" | "copied" | "error">("idle");
  const [exportState, setExportState] = useState<"idle" | "working" | "done" | "error">("idle");

  useEffect(() => {
    setCopyState("idle");
    setExportState("idle");
  }, [study.id]);

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    document.addEventListener("keydown", onKey);
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = previous;
    };
  }, [onClose]);

  async function copySummary() {
    const text = formatShareSummary(study);
    try {
      await navigator.clipboard.writeText(text);
      setCopyState("copied");
    } catch {
      setCopyState("error");
    }
  }

  async function exportCard() {
    setExportState("working");
    try {
      const blob = await exportReceiptPng(study);
      downloadBlob(blob, `${study.id}-receipt.png`);
      setExportState("done");
    } catch {
      setExportState("error");
    }
  }

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <aside
        className="drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onClick={(event) => event.stopPropagation()}
      >
        <div className="drawer-head">
          <span className="edu-badge">EDUCATIONAL CASE STUDY</span>
          <button ref={closeRef} type="button" className="close-drawer" onClick={onClose}>
            Close
          </button>
        </div>

        <p className="drawer-nfa">NFA · Research aid only</p>
        <h2 id={titleId}>{sanitizeDisplayText(study.title)}</h2>
        <p className="card-meta">
          {sanitizeDisplayText(study.pattern)} · {sanitizeDisplayText(study.chain)} ·{" "}
          {sanitizeDisplayText(study.fictionalTicker)} · {sanitizeDisplayText(study.severity)}
        </p>
        <p>{sanitizeDisplayText(study.summary)}</p>

        <section>
          <h3>How This Rug Worked</h3>
          <ol className="timeline">
            {study.timeline.map((step) => (
              <li key={step.title}>
                <strong>{sanitizeDisplayText(step.title)}</strong>
                <p>{sanitizeDisplayText(step.detail)}</p>
              </li>
            ))}
          </ol>
        </section>

        <section>
          <h3>How to Spot It in 15 Seconds</h3>
          <ul className="checklist">
            {study.spotChecks.map((check) => (
              <li key={check}>{sanitizeDisplayText(check)}</li>
            ))}
          </ul>
        </section>

        <section>
          <h3>Red flags</h3>
          <ul className="flag-preview">
            {study.redFlags.map((flag) => (
              <li key={flag}>{sanitizeDisplayText(flag)}</li>
            ))}
          </ul>
        </section>

        <p className="lesson">{sanitizeDisplayText(study.lesson)}</p>

        <div className="share-row">
          <button type="button" className="share-btn" onClick={() => void copySummary()}>
            Copy X / Telegram Summary
          </button>
          <button type="button" className="share-btn secondary" onClick={() => void exportCard()}>
            Export 1200×675 PNG Receipt Card
          </button>
        </div>
        <p className="share-status" role="status">
          {copyState === "copied" ? "Summary copied. NFA · Research aid only." : null}
          {copyState === "error" ? "Copy failed. Select the case text and copy it manually." : null}
          {exportState === "working" ? "Rendering receipt card…" : null}
          {exportState === "done" ? "PNG receipt downloaded." : null}
          {exportState === "error" ? "PNG export failed in this browser." : null}
        </p>
      </aside>
    </div>
  );
}
