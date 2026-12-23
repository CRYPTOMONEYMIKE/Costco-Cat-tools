// Popup UI v2.0.9. Talks only to the extension's own service worker; never touches page keys/wallets.
import { BADGE, loadDatabase } from "../lib/checker.js";
import { pasteCheck } from "../lib/paste_checker.js";

const $ = (id) => document.getElementById(id);

function send(msg) {
  return new Promise((resolve) => {
    try {
      chrome.runtime.sendMessage(msg, (resp) => {
        if (chrome.runtime.lastError) resolve({ ok: false, error: chrome.runtime.lastError.message });
        else resolve(resp || { ok: false, error: "No response" });
      });
    } catch (e) {
      resolve({ ok: false, error: String(e) });
    }
  });
}

const TITLES = { SAFE: "SAFE", NOT_LISTED: "NOT LISTED", WARN: "WARN - be careful", SCAM: "SCAM - do not connect", NA: "Not checked" };

function render(prefix, card, result) {
  const v = (result && result.verdict) || "NA";
  $(prefix + "-domain").textContent = result && result.host ? result.host : "—";
  const pill = $(prefix + "-badge");
  const known = Object.prototype.hasOwnProperty.call(TITLES, v) ? v : "NA";
  pill.textContent = TITLES[known];
  pill.className = "pill pill-" + known.toLowerCase();
  $(prefix + "-reason").textContent = (result && result.reason) || "";
  if (card) card.className = card.classList.contains("manual") ? "manual verdict-" + known.toLowerCase() : "card verdict-" + known.toLowerCase();
}

async function loadCurrent() {
  const resp = await send({ type: "checkActiveTab" });
  if (!resp.ok) {
    render("current", $("current"), { verdict: "NA", reason: "Could not check this tab: " + resp.error });
    return;
  }
  render("current", $("current"), resp.result);
  const hs = $("hijack-status");
  if (resp.hijack && resp.hijack.watched) {
    hs.classList.remove("hidden");
    if (resp.hijack.status === "HIJACK_SUSPECTED") {
      hs.textContent = "🚨 Front-End Hijack Alert on " + resp.hijack.siteName + "!";
      hs.style.color = "#d93025";
    } else if (resp.hijack.status === "WARN") {
      hs.textContent = "⚠️ Front-End Guard (" + resp.hijack.siteName + "): Warning";
      hs.style.color = "#b7791f";
    } else {
      hs.textContent = "🛡️ Front-End Guard (" + resp.hijack.siteName + "): Clean";
      hs.style.color = "#1e8e3e";
    }
  } else {
    hs.classList.add("hidden");
  }
}

async function loadFirewallStatus() {
  const resp = await send({ type: "getFirewallStatus" });
  if (!resp.ok) return;
  const toggle = $("fw-toggle");
  if (toggle) toggle.checked = Boolean(resp.firewallEnabled);
  const fwSummary = $("fw-summary");
  if (fwSummary) {
    const stateLabel = resp.firewallEnabled ? "Active" : "Paused";
    fwSummary.textContent = "";
    fwSummary.append(document.createTextNode(stateLabel + " · Blocked: "));
    const span = document.createElement("span");
    span.id = "fw-blocked";
    span.textContent = String(resp.blockedCount || 0);
    fwSummary.append(span);
  } else {
    const blockedEl = $("fw-blocked");
    if (blockedEl) blockedEl.textContent = String(resp.blockedCount || 0);
  }
  const ts = $("threat-status");
  if (ts && resp.threat) {
    const srcLabel = resp.threat.source === "remote" ? "Daily Sync" : "Bundled Offline";
    ts.textContent = resp.threat.verified
      ? `Threat list: Ed25519 verified (${srcLabel} v${resp.threat.version})`
      : "Threat list: Local rules active";
  }
}

$("fw-toggle").addEventListener("change", async (e) => {
  await send({ type: "toggleFirewall", enabled: Boolean(e.target.checked) });
  void loadFirewallStatus();
});

$("threat-refresh").addEventListener("click", async () => {
  const btn = $("threat-refresh");
  btn.disabled = true;
  btn.textContent = "…";
  await send({ type: "refreshThreatList" });
  await loadFirewallStatus();
  btn.textContent = "Sync";
  btn.disabled = false;
});

$("manual-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const value = $("manual-input").value.trim();
  const box = $("manual-result");
  if (!value) { box.classList.add("hidden"); return; }
  const resp = await send({ type: "checkInput", value });
  box.classList.remove("hidden");
  if (!resp.ok) {
    render("manual", box, { verdict: "NA", reason: "Could not check: " + resp.error });
    return;
  }
  render("manual", box, resp.result);
});

async function showDbInfo() {
  try {
    const r = await fetch(chrome.runtime.getURL("data/rules.json"));
    const rules = await r.json();
    const meta = rules.metadata || {};
    const n = Number(meta.totalDomainsIndexed) || 0;
    const p = Number(meta.totalPathsIndexed) || 0;
    if (n) $("db-info").textContent = "Local list: " + n.toLocaleString() + " scam domains + " + p.toLocaleString() + " scam pages. ";
  } catch { /* optional */ }
}

void BADGE;
loadCurrent();
loadFirewallStatus();
showDbInfo();

// ---- v1.1.0 Paste to Check (preserved) ----
let pasteDbPromise = null;
function getPasteDb() {
  if (!pasteDbPromise) {
    pasteDbPromise = loadDatabase((p) => chrome.runtime.getURL(p)).catch((e) => { pasteDbPromise = null; throw e; });
  }
  return pasteDbPromise;
}

const PASTE_TITLES = { STOP: "STOP", SCAM: "SCAM - do not sign or open", WARN: "WARN - be careful", INFO: "INFO - unknown", SAFE: "SAFE", OK: "OK" };

function clearChildren(el) { while (el.firstChild) el.removeChild(el.firstChild); }

function renderPaste(result) {
  const box = $("paste-result");
  box.classList.remove("hidden");
  const lvl = Object.prototype.hasOwnProperty.call(PASTE_TITLES, result.level) ? result.level : "INFO";
  const pill = $("paste-badge");
  pill.textContent = PASTE_TITLES[lvl];
  pill.className = "pill pill-" + (lvl === "STOP" ? "stop" : lvl.toLowerCase());
  box.className = "manual verdict-" + (lvl === "STOP" ? "stop" : lvl.toLowerCase());
  $("paste-title").textContent = result.title || "";
  $("paste-plain").textContent = result.plain || "";
  const items = $("paste-items");
  clearChildren(items);
  for (const it of result.items || []) {
    const li = document.createElement("li");
    const head = document.createElement("div");
    head.className = "paste-link";
    head.textContent = (it.level === "INFO" ? "NOT LISTED" : it.level) + ": " + it.link;
    li.appendChild(head);
    for (const n of it.notes || []) {
      const d = document.createElement("div");
      d.className = "small";
      d.textContent = n;
      li.appendChild(d);
    }
    items.appendChild(li);
  }
  const det = $("paste-details");
  clearChildren(det);
  for (const d of result.details || []) {
    const li = document.createElement("li");
    li.textContent = d;
    det.appendChild(li);
  }
  $("paste-details-box").classList.toggle("hidden", !(result.details || []).length);
}

async function runPasteCheck() {
  const input = $("paste-input");
  const value = input.value;
  if (!value.trim()) { $("paste-result").classList.add("hidden"); return; }
  let db = null;
  try { db = await getPasteDb(); } catch { db = { phishing: null, paths: null, rules: {} }; }
  let result;
  try {
    result = await pasteCheck(value, db);
  } catch {
    result = { level: "INFO", title: "Could not check", plain: "Something went wrong while checking. Nothing was sent anywhere.", details: [], items: [] };
  }
  if (result.kind === "secret") input.value = "";
  renderPaste(result);
}

$("paste-check").addEventListener("click", () => { void runPasteCheck(); });
$("paste-input").addEventListener("paste", () => { setTimeout(() => { void runPasteCheck(); }, 0); });
$("paste-clear").addEventListener("click", () => {
  $("paste-input").value = "";
  $("paste-result").classList.add("hidden");
});
