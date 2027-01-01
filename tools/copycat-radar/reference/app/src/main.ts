import "./styles.css";
import { classifyQuery, isSolanaMint } from "./lib/classify";
import { DEMO_PRESETS } from "./lib/demo";
import { downloadRadarPng, drawRadarCard } from "./lib/exportCard";
import { escapeHtml, formatAge, formatRiskScore, formatTimestamp, formatUsd, safeHttpsUrl } from "./lib/format";
import { runScan } from "./lib/scan";
import { SECRET_STOP_MESSAGE } from "./lib/secrets";
import { summarizeForShare } from "./lib/signals";
import type { RankedToken, ScanResult } from "./types";

const app = document.querySelector<HTMLDivElement>("#app");
if (!app) {
  throw new Error("App root missing");
}

let current: ScanResult | null = null;
let busy = false;
let abort: AbortController | null = null;

app.innerHTML = `
  <header class="topbar">
    <div class="brand">
      <img src="/favicon.svg" width="48" height="48" alt="" />
      <div>
        <h1>Costco Cat Copycat &amp; Serial-Rugger Radar</h1>
        <p>Read-only Solana checker · costcocat.com</p>
      </div>
    </div>
    <span class="pill pill-gold">No wallet connect · No signing</span>
  </header>

  <main id="main">
    <section class="hero" aria-labelledby="search-title">
      <h2 id="search-title">Paste a ticker or contract. See the real one.</h2>
      <p class="lede">
        Anyone can copy a coin’s name. This radar looks up public Solana data and shows which mint looks original,
        which ones look like copycats, and whether the same creator wallet launched more than one.
      </p>
      <form class="search-form" id="scan-form">
        <label for="query">Solana contract address or ticker</label>
        <div class="search-row">
          <input
            id="query"
            name="query"
            type="search"
            inputmode="text"
            autocomplete="off"
            spellcheck="false"
            maxlength="400"
            placeholder="Paste a mint, or try $BONK / USDC"
            aria-describedby="query-help"
          />
          <button class="btn-primary" type="submit" id="scan-btn">Scan</button>
        </div>
        <p id="query-help" class="muted">This app never asks for a wallet, private key, or seed phrase.</p>
      </form>
      <div class="demo-row" role="group" aria-label="Demo scans">
        <button type="button" data-demo="bonk">${escapeHtml(DEMO_PRESETS.bonk.label)}</button>
        <button type="button" data-demo="serial">${escapeHtml(DEMO_PRESETS.serial.label)}</button>
        <button type="button" data-demo="usdc">${escapeHtml(DEMO_PRESETS.usdc.label)}</button>
      </div>
      <p class="status" id="status" role="status" aria-live="polite"></p>
    </section>

    <aside class="disclaimer" role="note">
      <strong>NFA · Paper research aid only.</strong>
      This radar reads public websites. It is not financial advice, not a buy or sell signal, and not a guarantee that a token is safe.
    </aside>

    <div id="results"></div>
  </main>

  <footer class="footer">
    Built for paper research on Solana lookalikes. Always compare the full mint address yourself.
    Official Costco Cat info lives at <a href="https://costcocat.com" rel="noopener noreferrer">costcocat.com</a>.
    Not affiliated with Costco Wholesale.
    NFA · Paper research aid only.
  </footer>
  <canvas class="hidden-canvas" id="export-canvas" width="1200" height="675" aria-hidden="true"></canvas>
`;

const form = document.querySelector<HTMLFormElement>("#scan-form")!;
const input = document.querySelector<HTMLInputElement>("#query")!;
const statusEl = document.querySelector<HTMLParagraphElement>("#status")!;
const resultsEl = document.querySelector<HTMLDivElement>("#results")!;
const scanBtn = document.querySelector<HTMLButtonElement>("#scan-btn")!;

form.addEventListener("submit", (event) => {
  event.preventDefault();
  void startScan(input.value);
});

document.querySelectorAll<HTMLButtonElement>("[data-demo]").forEach((button) => {
  button.addEventListener("click", () => {
    const demo = button.dataset.demo;
    if (demo === "serial") {
      input.value = "$FAKECAT";
      void startScan("$FAKECAT", "serial");
      return;
    }
    if (demo === "bonk") {
      input.value = "BONK";
      void startScan("BONK");
      return;
    }
    if (demo === "usdc") {
      input.value = "USDC";
      void startScan("USDC");
    }
  });
});

async function startScan(raw: string, demo: "serial" | null = null): Promise<void> {
  const classified = classifyQuery(raw);
  if (!demo && classified.kind === "blocked") {
    input.value = "";
    current = null;
    resultsEl.innerHTML = `<section class="panel" role="alert"><h2>STOP</h2><p class="plain">${escapeHtml(SECRET_STOP_MESSAGE)}</p></section>`;
    statusEl.textContent = SECRET_STOP_MESSAGE;
    input.focus();
    return;
  }
  if (!demo && classified.kind === "invalid") {
    statusEl.textContent = "That does not look like a valid Solana mint. Check every character and try again.";
    input.focus();
    return;
  }
  if (!demo && classified.kind === "empty") {
    statusEl.textContent = "Paste a Solana mint or a ticker first.";
    input.focus();
    return;
  }

  abort?.abort();
  abort = new AbortController();
  busy = true;
  scanBtn.disabled = true;
  statusEl.textContent = demo === "serial" ? "Loading the fictional serial-rugger demo…" : "Scanning public Solana data…";
  resultsEl.innerHTML = "";

  try {
    const result = await runScan(raw, { demo, signal: abort.signal });
    current = result;
    renderResult(result);
    if (!result.ok) {
      statusEl.textContent = result.errors[0] ?? "Scan could not finish.";
    } else if (result.fictional) {
      statusEl.textContent = "Fictional demo loaded. These tokens are made up for teaching.";
    } else {
      statusEl.textContent = `Scan finished. ${result.cloneCount} lookalike${result.cloneCount === 1 ? "" : "s"} found.`;
    }
  } catch (error) {
    current = null;
    const message = error instanceof Error ? error.message : "Scan failed.";
    statusEl.textContent = message;
    resultsEl.innerHTML = `<section class="panel" role="alert"><p class="error">${escapeHtml(message)}</p></section>`;
  } finally {
    busy = false;
    scanBtn.disabled = false;
  }
}

function renderResult(result: ScanResult): void {
  const official = result.officialReference
    ? `<section class="panel official-banner" aria-labelledby="official-title">
        <h2 id="official-title">Official Verified Reference</h2>
        <p class="plain">Costco Cat’s official Solana mint is the address below. Tickers can be copied. Compare every character on costcocat.com.</p>
        <p class="addr">${escapeHtml(result.officialMint ?? "")}</p>
      </section>`
    : "";

  const notices = [...result.notices, ...result.errors]
    .map((item) => `<li>${escapeHtml(item)}</li>`)
    .join("");

  resultsEl.innerHTML = `
    ${official}
    <section class="panel verdict" aria-labelledby="verdict-title">
      <div class="token-head">
        <h2 id="verdict-title">${escapeHtml(result.headline)}</h2>
        <span class="verdict-pill">${escapeHtml(result.verdict)}</span>
      </div>
      <p class="plain">${escapeHtml(result.plainEnglish)}</p>
      <p class="muted">Scanned ${escapeHtml(formatTimestamp(result.scannedAt))}</p>
      ${result.fictional ? `<p class="notice">Fictional demo data only. Not a live token.</p>` : ""}
      ${notices ? `<ul class="notice-list">${notices}</ul>` : ""}
    </section>

    <section class="signal-grid" aria-label="Radar signals">
      <article class="signal"><span class="muted">Clone count</span><b>${result.cloneCount}</b></article>
      <article class="signal"><span class="muted">Liquidity gap</span><b>${escapeHtml(formatGap(result))}</b></article>
      <article class="signal"><span class="muted">Shared creators</span><b>${result.creatorGroups.filter((g) => g.serial).length}</b></article>
    </section>

    <section class="panel" aria-labelledby="tokens-title">
      <h2 id="tokens-title">${result.fictional ? "Oldest mint in cluster vs lookalikes" : "Likely original vs lookalikes"}</h2>
      <div class="token-list">
        ${result.tokens.map((token) => renderToken(token, result.scannedAt, result.fictional)).join("") || `<p class="muted">No tokens to show.</p>`}
      </div>
    </section>

    <section class="panel" aria-labelledby="creator-title">
      <h2 id="creator-title">Creator / deployer wallets</h2>
      <div class="creator-list">
        ${renderCreators(result)}
      </div>
    </section>

    <section class="panel" aria-labelledby="spoof-title">
      <h2 id="spoof-title">Spoof warnings</h2>
      ${
        result.spoofWarnings.length
          ? `<ul class="warn-list">${result.spoofWarnings.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`
          : `<p class="muted">No spoof warnings in this scan.</p>`
      }
    </section>

    <section class="panel" aria-labelledby="share-title">
      <h2 id="share-title">Share the radar card</h2>
      <div class="action-row">
        <button class="btn-primary" type="button" id="png-btn">Download PNG warning card</button>
        <button class="btn-secondary" type="button" id="copy-btn">Copy X / Telegram summary</button>
      </div>
      <p class="status" id="share-status" role="status" aria-live="polite"></p>
      <div class="preview-wrap">
        <canvas id="preview-canvas" width="1200" height="675" role="img" aria-label="Radar card preview"></canvas>
      </div>
    </section>
  `;

  const preview = document.querySelector<HTMLCanvasElement>("#preview-canvas");
  if (preview) drawRadarCard(preview, result);

  document.querySelector("#png-btn")?.addEventListener("click", () => {
    void exportPng();
  });
  document.querySelector("#copy-btn")?.addEventListener("click", () => {
    void copySummary();
  });
}

function explorerLinks(mint: string, dexUrl: string | null): string {
  const dex = safeHttpsUrl(dexUrl);
  if (!isSolanaMint(mint)) {
    return dex ? `<a href="${escapeHtml(dex)}" rel="noopener noreferrer">DexScreener</a>` : "";
  }
  const safeMint = encodeURIComponent(mint);
  const rugcheck = `https://rugcheck.xyz/tokens/${safeMint}`;
  const solscan = `https://solscan.io/token/${safeMint}`;
  return `
          <a href="${solscan}" rel="noopener noreferrer">Solscan</a>
          · <a href="${rugcheck}" rel="noopener noreferrer">RugCheck</a>
          ${dex ? `· <a href="${escapeHtml(dex)}" rel="noopener noreferrer">DexScreener</a>` : ""}
  `;
}

function renderToken(token: RankedToken, now: number, fictional: boolean): string {
  const roleLabel =
    fictional && token.role === "original"
      ? "Oldest mint in cluster"
      : token.role === "original"
        ? "Likely original"
        : token.role === "clone"
          ? "Lookalike clone"
          : "Related";
  const links = explorerLinks(token.mint, token.dexUrl);
  return `
    <article class="token-card ${escapeHtml(token.role)}">
      <div class="token-head">
        <h3>${escapeHtml(token.name)} <span class="muted">$${escapeHtml(token.symbol)}</span></h3>
        <span class="chip">${escapeHtml(roleLabel)}</span>
      </div>
      <p class="plain">${escapeHtml(plainTokenLine(token, now, fictional))}</p>
      <div class="meta">
        <span class="chip">LP ${escapeHtml(formatUsd(token.liquidityUsd))}</span>
        <span class="chip">Vol ${escapeHtml(formatUsd(token.volume24h))}</span>
        <span class="chip">${escapeHtml(formatAge(token.pairCreatedAt, now))}</span>
        <span class="chip">Risk score ${escapeHtml(formatRiskScore(token.rug?.scoreNormalised))}</span>
      </div>
      ${
        token.warnings.length
          ? `<ul class="warn-list">${token.warnings.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>`
          : ""
      }
      <details class="receipts">
        <summary>Technical receipts</summary>
        <p class="addr">Mint: ${escapeHtml(token.mint)}</p>
        <p class="addr">Creator: ${escapeHtml(token.rug?.creator ?? "unavailable")}</p>
        <p>Pairs seen: ${token.pairCount}</p>
        <p>Socials: ${token.hasSocials ? "yes" : "missing"} · Website: ${token.hasWebsite ? "yes" : "missing"}</p>
        <p>Mint authority: ${token.rug ? (token.rug.mintAuthorityActive ? "on" : "off / unknown") : "unavailable"}</p>
        <p>Freeze authority: ${token.rug ? (token.rug.freezeAuthorityActive ? "on" : "off / unknown") : "unavailable"}</p>
        <p>RugCheck risk score: ${escapeHtml(formatRiskScore(token.rug?.scoreNormalised))}${
          token.rug?.score != null ? ` · raw ${escapeHtml(String(token.rug.score))}` : ""
        }</p>
        ${
          token.rug?.risks.length
            ? `<ul class="warn-list">${token.rug.risks
                .map((risk) => `<li>${escapeHtml(risk.level)}: ${escapeHtml(risk.name)} — ${escapeHtml(risk.description)}</li>`)
                .join("")}</ul>`
            : `<p class="muted">${escapeHtml(token.rugError ?? "No RugCheck flags loaded.")}</p>`
        }
        <p>${links}</p>
      </details>
    </article>
  `;
}

function renderCreators(result: ScanResult): string {
  if (!result.creatorGroups.length) {
    return `<p class="muted">Creator addresses were unavailable for this scan.</p>`;
  }
  return result.creatorGroups
    .map((group) => {
      const label = group.serial ? "Serial creator: same wallet, multiple tokens" : "Single token creator";
      return `
        <article class="creator-card">
          <strong>${escapeHtml(label)}</strong>
          <p class="addr">${escapeHtml(group.creator)}</p>
          <p class="muted">${escapeHtml(group.symbols.join(", "))} · ${group.mints.length} mint${group.mints.length === 1 ? "" : "s"}</p>
          ${group.danger ? `<p class="notice">Danger or insider flags showed up on at least one token from this wallet.</p>` : ""}
        </article>
      `;
    })
    .join("");
}

function plainTokenLine(token: RankedToken, now: number, fictional = false): string {
  if (token.role === "original" && fictional) {
    return `This is the oldest mint in the fictional cluster. It is ${formatAge(token.pairCreatedAt, now)}.`;
  }
  if (token.role === "original") {
    return `This mint has the strongest mix of trading, age, and public info in this scan. It is ${formatAge(token.pairCreatedAt, now)}.`;
  }
  if (token.role === "clone") {
    return `This token uses a similar name or ticker, but it is a different mint. Check the full address before you trust it.`;
  }
  return `This mint showed up in the search. Compare its address with the likely original.`;
}

function formatGap(result: ScanResult): string {
  if (!result.gap) return "n/a";
  const original = formatUsd(result.gap.originalLiquidity);
  const clone = formatUsd(result.gap.cloneLiquidity);
  const age =
    result.gap.ageGapDays == null
      ? "age unknown"
      : result.gap.ageGapDays >= 0
        ? `${result.fictional ? "oldest mint" : "real"} is ${Math.round(result.gap.ageGapDays)}d older`
        : `lookalike is ${Math.round(Math.abs(result.gap.ageGapDays))}d older`;
  return `${original} vs ${clone} · ${age}`;
}

function setShareStatus(message: string): void {
  statusEl.textContent = message;
  const shareStatus = document.querySelector<HTMLParagraphElement>("#share-status");
  if (shareStatus) shareStatus.textContent = message;
}

async function exportPng(): Promise<void> {
  if (!current || busy) return;
  try {
    await downloadRadarPng(current);
    setShareStatus("PNG card downloaded. NFA · Paper research aid only.");
  } catch (error) {
    setShareStatus(error instanceof Error ? error.message : "PNG export failed.");
  }
}

async function copySummary(): Promise<void> {
  if (!current) return;
  const text = summarizeForShare(current);
  try {
    await navigator.clipboard.writeText(text);
    setShareStatus("Summary copied. NFA · Paper research aid only.");
  } catch {
    setShareStatus("Could not copy automatically. Select the summary from the card text and copy it yourself.");
  }
}
