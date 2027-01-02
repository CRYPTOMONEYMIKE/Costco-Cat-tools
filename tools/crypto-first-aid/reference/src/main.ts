import { checklistAriaLabel } from "./a11y";
import { downloadActionCard, drawActionCard } from "./card";
import { CHAIN_LABEL, INCIDENT_LABEL, SOLANA_TX_NOTE, STOP_WARNING, URL_INVALID_NOTE } from "./copy";
import { formatIncidentReport } from "./report";
import { isSecretPaste, pasteContainsSecret } from "./secrets";
import { sanitizeAddress, sanitizeNotes, sanitizeTxHash, sanitizeUrl } from "./sanitize";
import { getTriagePlan, progressLabel, progressPercent } from "./triage";
import { CHAINS, INCIDENTS, type Chain, type FieldKind, type Incident } from "./types";

const chainTabs = must("#chain-tabs");
const incidentTabs = must("#incident-tabs");
const checklistPanel = must("#checklist-panel");
const planUrgency = must("#plan-urgency");
const stepList = must("#step-list");
const progressLabelEl = must("#progress-label");
const progressBar = must("#progress-bar");
const progressFill = must("#progress-fill");
const stopBanner = must("#stop-banner");
const stopText = must("#stop-text");
const stopDismiss = must<HTMLButtonElement>("#stop-dismiss");
const addressField = must<HTMLInputElement>("#field-address");
const txField = must<HTMLInputElement>("#field-tx");
const urlField = must<HTMLInputElement>("#field-url");
const notesField = must<HTMLTextAreaElement>("#field-notes");
const txNote = must("#tx-solana-note");
const urlFeedback = must("#url-feedback");
const copyBtn = must<HTMLButtonElement>("#copy-report");
const exportBtn = must<HTMLButtonElement>("#export-card");
const statusEl = must("#action-status");
const canvas = must<HTMLCanvasElement>("#card-canvas");
const form = must<HTMLFormElement>("#incident-form");

let chain: Chain = "solana";
let incident: Incident = "clicked";
const checked = new Set<string>();

function must<T extends HTMLElement = HTMLElement>(selector: string): T {
  const el = document.querySelector(selector);
  if (!el) throw new Error(`Missing ${selector}`);
  return el as T;
}

function setStatus(message: string, kind: "ok" | "error" = "ok"): void {
  statusEl.textContent = message;
  statusEl.classList.toggle("error", kind === "error");
}

function showStop(): void {
  stopText.textContent = STOP_WARNING;
  stopBanner.hidden = false;
}

function hideStop(): void {
  stopBanner.hidden = true;
  stopText.textContent = "";
}

function guardField(el: HTMLInputElement | HTMLTextAreaElement, kind: FieldKind): boolean {
  if (!isSecretPaste(el.value, kind, chain)) return false;
  el.value = "";
  showStop();
  el.focus();
  return true;
}

function bindGuard(el: HTMLInputElement | HTMLTextAreaElement, kind: FieldKind): void {
  const run = (): void => {
    guardField(el, kind);
  };
  el.addEventListener("input", run);
  el.addEventListener("paste", (event) => {
    const pasted = (event as ClipboardEvent).clipboardData?.getData("text") ?? "";
    if (pasteContainsSecret(pasted, el.value, kind, chain)) {
      event.preventDefault();
      el.value = "";
      showStop();
    }
  });
  el.addEventListener("blur", () => {
    if (guardField(el, kind)) return;
    if (kind === "address") el.value = sanitizeAddress(el.value);
    if (kind === "txHash") el.value = sanitizeTxHash(el.value);
    if (kind === "url") {
      const before = el.value.trim();
      const cleaned = sanitizeUrl(el.value);
      el.value = cleaned;
      if (before && !cleaned) {
        urlFeedback.hidden = false;
        urlFeedback.textContent = URL_INVALID_NOTE;
      } else {
        urlFeedback.hidden = true;
        urlFeedback.textContent = "";
      }
    }
    if (kind === "notes") el.value = sanitizeNotes(el.value);
  });
}

function renderRadios(
  host: HTMLElement,
  items: readonly string[],
  labels: Record<string, string>,
  selected: string,
  prefix: string,
  onSelect: (id: string) => void,
): void {
  host.replaceChildren();
  items.forEach((id, index) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.role = "radio";
    btn.id = `${prefix}-${id}`;
    btn.textContent = labels[id] ?? id;
    btn.setAttribute("aria-checked", id === selected ? "true" : "false");
    btn.tabIndex = id === selected ? 0 : -1;
    btn.addEventListener("click", () => onSelect(id));
    btn.addEventListener("keydown", (event) => {
      const keys = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End"];
      if (!keys.includes(event.key)) return;
      event.preventDefault();
      let next = index;
      if (event.key === "ArrowRight" || event.key === "ArrowDown") next = (index + 1) % items.length;
      if (event.key === "ArrowLeft" || event.key === "ArrowUp") next = (index - 1 + items.length) % items.length;
      if (event.key === "Home") next = 0;
      if (event.key === "End") next = items.length - 1;
      const nextId = items[next];
      if (!nextId) return;
      onSelect(nextId);
      const nextBtn = host.querySelector<HTMLButtonElement>(`#${prefix}-${nextId}`);
      nextBtn?.focus();
    });
    host.appendChild(btn);
  });
}

function renderChecklist(): void {
  const plan = getTriagePlan(chain, incident);
  checklistPanel.hidden = false;
  planUrgency.textContent = `${plan.headline}. ${plan.urgency}`;
  stepList.replaceChildren();
  plan.steps.forEach((step, index) => {
    const li = document.createElement("li");
    if (checked.has(step.id)) li.classList.add("done");
    const num = document.createElement("div");
    num.className = "step-num";
    num.textContent = String(index + 1);
    const body = document.createElement("div");
    const title = document.createElement("h3");
    title.textContent = step.title;
    const detail = document.createElement("p");
    detail.textContent = step.detail;
    body.append(title, detail);
    if (step.links?.length) {
      const links = document.createElement("div");
      links.className = "step-links";
      for (const link of step.links) {
        const a = document.createElement("a");
        a.href = link.href;
        a.target = "_blank";
        a.rel = "noopener noreferrer";
        a.textContent = link.label;
        links.appendChild(a);
      }
      body.appendChild(links);
    }
    const checkLabel = document.createElement("label");
    checkLabel.className = "check";
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = checked.has(step.id);
    box.setAttribute("aria-label", checklistAriaLabel(index, step.title));
    box.addEventListener("change", () => {
      if (box.checked) checked.add(step.id);
      else checked.delete(step.id);
      updateProgress();
      li.classList.toggle("done", box.checked);
    });
    checkLabel.append(box, document.createTextNode(" Mark done"));
    body.appendChild(checkLabel);
    li.append(num, body);
    stepList.appendChild(li);
  });
  updateProgress();
}

function updateProgress(): void {
  const plan = getTriagePlan(chain, incident);
  const done = plan.steps.filter((step) => checked.has(step.id)).length;
  const total = plan.steps.length;
  progressLabelEl.textContent = progressLabel(done, total);
  const pct = progressPercent(done, total);
  progressBar.setAttribute("aria-valuenow", String(pct));
  progressFill.style.width = `${pct}%`;
}

function updateChainNotes(): void {
  const solana = chain === "solana";
  txNote.hidden = !solana;
  txNote.textContent = solana ? SOLANA_TX_NOTE : "";
}

function selectChain(next: string): void {
  if (!CHAINS.includes(next as Chain)) return;
  chain = next as Chain;
  checked.clear();
  renderAll();
}

function selectIncident(next: string): void {
  if (!INCIDENTS.includes(next as Incident)) return;
  incident = next as Incident;
  checked.clear();
  renderAll();
}

function renderAll(): void {
  renderRadios(chainTabs, CHAINS, CHAIN_LABEL, chain, "chain", selectChain);
  renderRadios(incidentTabs, INCIDENTS, INCIDENT_LABEL, incident, "incident", selectIncident);
  renderChecklist();
  updateChainNotes();
}

function currentLog() {
  return {
    chain,
    incident,
    address: addressField.value,
    txHash: txField.value,
    scammerUrl: urlField.value,
    notes: notesField.value,
  };
}

function fieldsHaveSecret(): boolean {
  return (
    guardField(addressField, "address") ||
    guardField(txField, "txHash") ||
    guardField(urlField, "url") ||
    guardField(notesField, "notes")
  );
}

async function copyReport(): Promise<void> {
  if (fieldsHaveSecret()) {
    setStatus("Report blocked until secret material is removed.", "error");
    return;
  }
  try {
    const plan = getTriagePlan(chain, incident);
    const text = formatIncidentReport(currentLog(), [...checked]);
    try {
      await navigator.clipboard.writeText(text);
      setStatus(`Copied incident report for ${plan.steps.length} checklist steps.`);
    } catch {
      const area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "true");
      document.body.appendChild(area);
      area.select();
      const copied = document.execCommand("copy");
      area.remove();
      if (!copied) {
        setStatus("Could not copy the incident report. Select and copy it manually.", "error");
        return;
      }
      setStatus("Copied incident report.");
    }
  } catch {
    setStatus("Could not build the incident report. Check the log fields and try again.", "error");
  }
}

async function exportCard(): Promise<void> {
  try {
    const plan = getTriagePlan(chain, incident);
    const done = plan.steps.filter((step) => checked.has(step.id)).length;
    drawActionCard(canvas, { chain, incident, completed: done });
    await downloadActionCard(canvas, `costco-cat-first-aid-${chain}-${incident}.png`);
    setStatus("Exported First-Aid Action Card PNG.");
  } catch {
    setStatus("Could not export the action card. Try again in this browser.", "error");
  }
}

form.addEventListener("submit", (event) => event.preventDefault());
bindGuard(addressField, "address");
bindGuard(txField, "txHash");
bindGuard(urlField, "url");
bindGuard(notesField, "notes");
stopDismiss.addEventListener("click", () => hideStop());
copyBtn.addEventListener("click", () => {
  void copyReport();
});
exportBtn.addEventListener("click", () => {
  void exportCard();
});

renderAll();
hideStop();
