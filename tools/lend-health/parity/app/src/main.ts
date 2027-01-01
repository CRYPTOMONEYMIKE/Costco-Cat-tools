import "./styles.css";
import { fetchPositions, fetchVaults, isAbortError, RequestGate } from "./api";
import { correlatedExplainer } from "./copy";
import { inspectWalletInput } from "./guard";
import { analyzePosition, simulateWhatIf } from "./health";
import { healthBarFillPercent } from "./healthbar";
import { LookupSequence } from "./lookup";
import {
  formatAmount,
  formatAsOf,
  formatPct,
  formatUsd,
  worstBand,
} from "./math";
import { filterActiveBorrowPositions, NO_ACTIVE_BORROWS } from "./positions";
import { solscanAccountUrl, solscanTokenUrl } from "./solscan";
import type { PositionHealth, Vault, WhatIfResult } from "./types";
import { tokenSymbol, vaultLabel, visibleVaults } from "./vault";

const EXAMPLE_WALLET = "HYbxGkNvEwvZ14RzJHPB9h3dWfXjxwAEhkyzJRHx1hBf";
const gate = new RequestGate();
const vaultGate = new RequestGate();
const lookupSeq = new LookupSequence();

let vaults: Vault[] = [];
let vaultsAsOf = "";

const app = document.querySelector<HTMLDivElement>("#app");
if (!app) {
  throw new Error("Missing app root");
}

app.innerHTML = `
  <header class="hero">
    <span class="kicker">Costco Cat community · read-only</span>
    <h1>Liquidation Health Check</h1>
    <p class="subtitle">How Close Am I to Being Liquidated?</p>
    <p class="lede">Paste a public Solana wallet to see live Jupiter Lend borrow positions, the exact liquidation price, how far you are from that line, and what happens if prices slip.</p>
    <div class="kid-box">
      <strong>The 13-year-old version:</strong>
      Imagine you leave a bike at a shop and they lend you cash. If the bike becomes worth too little compared with the cash, the shop can sell the bike. This page checks how close a Jupiter Lend loan is to that moment. It never asks you to connect a wallet, and it never asks you to sign anything. Only paste a public address — the same kind of address you would share to receive funds.
    </div>
  </header>

  <section class="card">
    <form id="wallet-form">
      <label for="wallet">Public Solana wallet</label>
      <div class="row">
        <input id="wallet" name="wallet" autocomplete="off" spellcheck="false" placeholder="Public wallet address only" />
        <button type="submit" id="check-btn">Check health</button>
        <button type="button" class="secondary" id="example-btn">Try a public example</button>
      </div>
    </form>
    <p class="hint">Secret-Input Guard is on. Seed phrases, private keys, hex keys, and keypair files are blocked before any network request.</p>
    <p id="form-status" class="status" hidden></p>
  </section>

  <section id="results" class="card" hidden></section>

  <section class="simulator" id="simulator">
    <h2>What-If Simulator</h2>
    <p class="muted">No loan yet? Pick a real Jupiter Lend vault, type a pretend collateral amount and borrow amount, and see the liquidation price and cushion using live vault rules.</p>
    <form id="sim-form">
      <label for="vault-select">Vault</label>
      <select id="vault-select"></select>
      <div class="row spaced">
        <div class="field">
          <label for="sim-collateral">Collateral amount</label>
          <input id="sim-collateral" inputmode="decimal" placeholder="e.g. 10" />
        </div>
        <div class="field">
          <label for="sim-borrow">Borrow amount</label>
          <input id="sim-borrow" inputmode="decimal" placeholder="e.g. 200" />
        </div>
      </div>
      <div class="row spaced">
        <button type="submit">Run what-if</button>
      </div>
    </form>
    <p id="sim-status" class="status muted">Loading live vault rules…</p>
    <div id="sim-results" hidden></div>
  </section>

  <section class="forensics" id="forensics" hidden>
    <h2>Technical Forensics</h2>
    <p class="note">v1 checks Jupiter Lend positions using Jupiter Lend's live oracle prices.</p>
    <div id="forensics-body"></div>
  </section>

  <p class="footer">This is a community reading tool, not financial advice. Numbers come from Jupiter Lend's public API and can change as prices and interest move. Always double-check on Jupiter before you borrow, repay, or add collateral.</p>
`;

const walletForm = must<HTMLFormElement>("#wallet-form");
const walletInput = must<HTMLInputElement>("#wallet");
const checkBtn = must<HTMLButtonElement>("#check-btn");
const exampleBtn = must<HTMLButtonElement>("#example-btn");
const formStatus = must<HTMLParagraphElement>("#form-status");
const results = must<HTMLElement>("#results");
const simForm = must<HTMLFormElement>("#sim-form");
const vaultSelect = must<HTMLSelectElement>("#vault-select");
const simCollateral = must<HTMLInputElement>("#sim-collateral");
const simBorrow = must<HTMLInputElement>("#sim-borrow");
const simStatus = must<HTMLParagraphElement>("#sim-status");
const simResults = must<HTMLElement>("#sim-results");
const forensics = must<HTMLElement>("#forensics");
const forensicsBody = must<HTMLElement>("#forensics-body");

function must<T extends Element>(selector: string): T {
  const node = document.querySelector<T>(selector);
  if (!node) throw new Error(`Missing ${selector}`);
  return node;
}

function setStatus(node: HTMLElement, message: string, kind: "error" | "ok" | "muted" = "muted"): void {
  node.hidden = !message;
  node.className = `status ${kind === "muted" ? "muted" : kind}`;
  node.textContent = message;
}

function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className?: string,
  text?: string,
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function metric(label: string, value: string): HTMLElement {
  const wrap = el("div", "metric");
  wrap.append(el("span", undefined, label), el("strong", undefined, value));
  return wrap;
}

function healthBar(health: { verdict: { band: string; dropBuffer: number } }): HTMLElement {
  const wrap = el("div", `health-bar band-${health.verdict.band}`);
  const fill = el("div", "health-fill");
  fill.style.width = `${healthBarFillPercent(health.verdict.band, health.verdict.dropBuffer)}%`;
  wrap.append(fill);
  return wrap;
}

function link(href: string | null, label: string): HTMLElement {
  if (!href) return el("span", undefined, label);
  const a = el("a");
  a.href = href;
  a.target = "_blank";
  a.rel = "noopener noreferrer";
  a.textContent = label;
  return a;
}

function stressTable(health: PositionHealth | WhatIfResult): HTMLElement {
  const wrap = el("div");
  wrap.append(
    el(
      "h3",
      undefined,
      health.correlated
        ? "What if the collateral-to-debt ratio drops 1% / 2% / 5%?"
        : "What if collateral drops 10% / 20% / 30%?",
    ),
  );
  const table = el("table");
  const head = el("tr");
  for (const title of ["Scenario", "Projected loan %", "Liquidation line", "Would it cross?"]) {
    head.append(el("th", undefined, title));
  }
  table.append(head);
  for (const row of health.stress) {
    const tr = el("tr");
    const scenario = health.correlated
      ? `Ratio down ${formatPct(row.dropPct, 0)}`
      : `Collateral down ${formatPct(row.dropPct, 0)}`;
    tr.append(
      el("td", undefined, scenario),
      el("td", undefined, formatPct(row.projectedLtvPct)),
      el("td", undefined, formatPct(health.liquidationThresholdPct)),
      el("td", row.crossesLiquidation ? "cross-yes" : "cross-no", row.crossesLiquidation ? "Yes, crosses liquidation" : "No, still below the line"),
    );
    table.append(tr);
  }
  wrap.append(table);
  return wrap;
}

function renderHealthBlock(health: PositionHealth | WhatIfResult, title: string): HTMLElement {
  const block = el("article", "position");
  block.append(el("h3", undefined, title));
  const badge = el("span", `badge ${health.verdict.band}`, health.verdict.label);
  block.append(badge, healthBar(health), el("p", undefined, health.summary));
  if (health.correlated) {
    block.append(el("p", "muted", correlatedExplainer(tokenSymbol(health.vault.supplyToken), tokenSymbol(health.vault.borrowToken))));
  }
  const metrics = el("div", "metrics");
  const liqLabel = health.correlated ? "Liquidation ratio" : "Liquidation price";
  const liqValue = health.correlated
    ? health.liquidationOracle === null
      ? "n/a"
      : `${formatAmount(health.liquidationOracle, 6)} ${tokenSymbol(health.vault.borrowToken)} per ${tokenSymbol(health.vault.supplyToken)}`
    : health.liquidationPriceUsd === null
      ? "n/a"
      : formatUsd(health.liquidationPriceUsd);
  metrics.append(
    metric("Loan vs collateral", formatPct(health.ltvPct)),
    metric(
      "Distance to liquidation",
      health.verdict.band === "liquidatable" ? health.verdict.label : formatPct(Math.max(0, health.dropBuffer * 100)),
    ),
    metric(liqLabel, liqValue),
    metric("Liquidation penalty", formatPct(health.liquidationPenaltyPct)),
    metric("Max borrow line", formatPct(health.collateralFactorPct)),
    metric("Liquidation starts at", formatPct(health.liquidationThresholdPct)),
  );
  block.append(metrics, stressTable(health));
  return block;
}

function renderForensics(items: PositionHealth[], asOf: string): void {
  forensics.hidden = items.length === 0;
  forensicsBody.replaceChildren();
  if (items.length === 0) return;
  forensicsBody.append(el("p", "asof", `as of ${asOf}`));
  for (const item of items) {
    const details = el("details");
    details.open = items.length === 1;
    details.append(el("summary", undefined, `Vault ${item.vault.id} · ${item.collateralSymbol}/${item.debtSymbol} · NFT ${item.position.id}`));
    const list = el("ul");
    const rows: Array<[string, string | HTMLElement]> = [
      ["Vault ID", String(item.vault.id)],
      ["Vault address", link(solscanAccountUrl(item.vault.address), item.vault.address)],
      ["Position NFT", link(solscanAccountUrl(item.position.address), item.position.address)],
      ["Owner", link(solscanAccountUrl(item.position.ownerAddress), item.position.ownerAddress)],
      ["Collateral", `${item.collateralSymbol} · ${item.vault.supplyToken.address}`],
      ["Collateral mint", link(solscanTokenUrl(item.vault.supplyToken.address), item.vault.supplyToken.address)],
      ["Debt", `${item.debtSymbol} · ${item.vault.borrowToken.address}`],
      ["Debt mint", link(solscanTokenUrl(item.vault.borrowToken.address), item.vault.borrowToken.address)],
      ["Raw oracle price", item.vault.oraclePrice],
      ["Raw operate oracle", item.vault.oraclePriceOperate || "n/a"],
      ["Raw liquidation oracle", item.vault.oraclePriceLiquidate || "n/a"],
      ["Oracle UI price", formatAmount(item.oracleUi, 8)],
      ["Exact LTV", formatPct(item.ltvPct, 4)],
      ["Collateral factor", formatPct(item.collateralFactorPct, 2)],
      ["Liquidation threshold", formatPct(item.liquidationThresholdPct, 2)],
      ["Liquidation penalty", formatPct(item.liquidationPenaltyPct, 2)],
      ["isLiquidated", String(item.position.isLiquidated)],
      ["as of", asOf],
    ];
    for (const [label, value] of rows) {
      const li = el("li");
      li.append(el("strong", undefined, `${label}: `));
      if (typeof value === "string") li.append(document.createTextNode(value));
      else li.append(value);
      list.append(li);
    }
    details.append(list);
    forensicsBody.append(details);
  }
}

function renderResults(wallet: string, healths: PositionHealth[], asOf: string, empty: boolean): void {
  results.hidden = false;
  results.replaceChildren();
  results.append(el("p", "asof", `as of ${asOf}`));
  results.append(el("p", "muted", `Wallet ${wallet}`));

  if (empty) {
    results.append(el("p", "empty", `${NO_ACTIVE_BORROWS}. You can still try the What-If Simulator below.`));
    forensics.hidden = true;
    document.querySelector("#simulator")?.scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }

  const worst = worstBand(healths.map((item) => item.verdict.band));
  if (worst) {
    const labels = {
      safe: "Safe Cushion",
      watch: "Watch Closely",
      danger: "Danger Zone",
      liquidatable: "Liquidatable / Liquidated",
    } as const;
    results.append(el("span", `badge ${worst}`, `Overall: ${labels[worst]}`));
  }

  for (const health of healths) {
    results.append(
      renderHealthBlock(
        health,
        `${health.collateralSymbol} collateral · ${health.debtSymbol} loan · vault ${health.vault.id}`,
      ),
    );
  }
  renderForensics(healths, asOf);
}

async function checkWallet(raw: string): Promise<void> {
  const inspected = inspectWalletInput(raw);
  if (!inspected.ok) {
    setStatus(formStatus, inspected.reason, "error");
    results.hidden = true;
    forensics.hidden = true;
    return;
  }

  const seq = lookupSeq.next();
  checkBtn.disabled = true;
  exampleBtn.disabled = true;
  setStatus(formStatus, "Reading live Jupiter Lend positions…", "muted");
  try {
    const asOfDate = new Date();
    const [positions] = await gate.run(async (signal) => {
      const [nextPositions, nextVaults] = await Promise.all([
        fetchPositions(inspected.wallet, signal),
        vaults.length ? Promise.resolve(vaults) : fetchVaults(signal),
      ]);
      if (!vaults.length) {
        vaults = nextVaults;
        vaultsAsOf = formatAsOf(new Date());
        fillVaultSelect();
        setStatus(simStatus, `Live vault rules loaded as of ${vaultsAsOf}.`, "ok");
      }
      return [nextPositions] as const;
    });
    if (!lookupSeq.isCurrent(seq)) return;
    const asOf = formatAsOf(asOfDate);
    const active = filterActiveBorrowPositions(positions);
    const rank = { liquidatable: 0, danger: 1, watch: 2, safe: 3 } as const;
    const healths = active
      .map(analyzePosition)
      .sort((a, b) => rank[a.verdict.band] - rank[b.verdict.band] || b.ltvPct - a.ltvPct);
    renderResults(inspected.wallet, healths, asOf, healths.length === 0);
    setStatus(formStatus, `Live check finished as of ${asOf}.`, "ok");
  } catch (error) {
    if (!lookupSeq.isCurrent(seq)) return;
    if (isAbortError(error)) {
      setStatus(formStatus, "The previous lookup was cancelled or timed out. Try again.", "error");
    } else {
      setStatus(formStatus, error instanceof Error ? error.message : "Could not read Jupiter Lend.", "error");
    }
  } finally {
    if (lookupSeq.isCurrent(seq)) {
      checkBtn.disabled = false;
      exampleBtn.disabled = false;
    }
  }
}

function fillVaultSelect(): void {
  const current = vaultSelect.value;
  vaultSelect.replaceChildren();
  for (const vault of visibleVaults(vaults)) {
    const option = el("option");
    option.value = String(vault.id);
    option.textContent = vaultLabel(vault);
    vaultSelect.append(option);
  }
  if (current) vaultSelect.value = current;
}

function renderSimulator(result: WhatIfResult): void {
  simResults.hidden = false;
  simResults.replaceChildren();
  simResults.append(el("p", "asof", `as of ${vaultsAsOf || formatAsOf(new Date())}`));
  simResults.append(
    renderHealthBlock(
      result,
      `What-if · ${tokenSymbol(result.vault.supplyToken)} / ${tokenSymbol(result.vault.borrowToken)}`,
    ),
  );
  simResults.append(
    el(
      "p",
      "muted",
      `At the vault's max borrow line you could borrow about ${formatAmount(result.maxBorrowUi)} ${tokenSymbol(result.vault.borrowToken)} against this collateral.`,
    ),
  );
}

async function loadVaults(): Promise<void> {
  try {
    vaults = await vaultGate.run((signal) => fetchVaults(signal));
    vaultsAsOf = formatAsOf(new Date());
    fillVaultSelect();
    setStatus(simStatus, `Live vault rules loaded as of ${vaultsAsOf}.`, "ok");
  } catch (error) {
    setStatus(
      simStatus,
      error instanceof Error ? error.message : "Could not load Jupiter Lend vaults.",
      "error",
    );
  }
}

walletForm.addEventListener("submit", (event) => {
  event.preventDefault();
  void checkWallet(walletInput.value);
});

exampleBtn.addEventListener("click", () => {
  walletInput.value = EXAMPLE_WALLET;
  void checkWallet(EXAMPLE_WALLET);
});

simForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const vault = vaults.find((item) => String(item.id) === vaultSelect.value);
  const collateralUi = Number(simCollateral.value);
  const debtUi = Number(simBorrow.value);
  if (!vault) {
    setStatus(simStatus, "Pick a vault after the live rules finish loading.", "error");
    return;
  }
  if (!Number.isFinite(collateralUi) || collateralUi <= 0 || !Number.isFinite(debtUi) || debtUi < 0) {
    setStatus(simStatus, "Enter a collateral amount above zero and a borrow amount of zero or more.", "error");
    return;
  }
  renderSimulator(simulateWhatIf(vault, collateralUi, debtUi));
  setStatus(simStatus, `What-if used live vault rules as of ${vaultsAsOf}.`, "ok");
});

const params = new URLSearchParams(window.location.search);
const preset = params.get("wallet");
if (preset) {
  walletInput.value = preset;
}

void loadVaults();

