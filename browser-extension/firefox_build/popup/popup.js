// Popup UI. Talks only to the extension's own service worker; never touches the page.
import { BADGE } from "../lib/checker.js";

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
  // Unknown verdict strings fall back to the neutral style, never green.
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
}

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

// v1.0.3: count the entries actually bundled (8 bytes per entry) so the footer always
// matches the shipped list; fall back to metadata only if a file cannot be read.
async function bundledCount(file, fallback) {
  try {
    const buf = await (await fetch(chrome.runtime.getURL(file))).arrayBuffer();
    if (buf.byteLength % 8 === 0) return buf.byteLength / 8;
  } catch { /* fall back */ }
  return fallback || 0;
}

async function showDbInfo() {
  try {
    const r = await fetch(chrome.runtime.getURL("data/rules.json"));
    const rules = await r.json();
    const meta = rules.metadata || {};
    const n = await bundledCount("data/phishing_hashes.bin", meta.totalDomainsIndexed);
    const p = await bundledCount("data/path_hashes.bin", meta.totalPathsIndexed);
    if (n) $("db-info").textContent = "Local list: " + n.toLocaleString() + " scam domains + " + (p || 0).toLocaleString() + " scam pages. ";
  } catch { /* optional */ }
}

void BADGE;
loadCurrent();
showDbInfo();
