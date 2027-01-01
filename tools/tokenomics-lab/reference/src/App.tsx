import { useEffect, useMemo, useState } from "react";
import { Field } from "./components/Field";
import { FloatBar } from "./components/FloatBar";
import { SlippageChart } from "./components/SlippageChart";
import { UnlockChart } from "./components/UnlockChart";
import { downloadReportCard } from "./lib/exportCard";
import { formatPct, formatPrice, formatTokens, formatUsdExact, utcStamp } from "./lib/format";
import {
  analyze,
  clampCirculatingToTotal,
  draftInputs,
  marketCapFromPrice,
  priceFromMarketCap,
} from "./lib/math";
import { getPreset, PRESETS } from "./lib/presets";
import { floatSentence, kidSummary, plainTextSummary, technicalLines } from "./lib/summary";
import type { PresetId, TokenInputs } from "./lib/types";

type Theme = "dark" | "light";

const THEME_KEY = "tokenomics-lab-theme";

function readTheme(): Theme {
  try {
    const stored = localStorage.getItem(THEME_KEY);
    if (stored === "light" || stored === "dark") return stored;
  } catch {
    // Storage can be blocked in private mode or by policy.
  }
  return "dark";
}

function writeTheme(theme: Theme) {
  try {
    localStorage.setItem(THEME_KEY, theme);
  } catch {
    // Ignore quota or access errors; the in-memory theme still applies.
  }
}

export default function App() {
  const [presetId, setPresetId] = useState<PresetId>("healthy-fair-launch");
  const [inputs, setInputs] = useState<TokenInputs>(getPreset("healthy-fair-launch").inputs);
  const [theme, setTheme] = useState<Theme>(() => readTheme());
  const [selectedMonth, setSelectedMonth] = useState(0);
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">("idle");
  const [exportState, setExportState] = useState<"idle" | "working" | "done" | "failed">("idle");

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    writeTheme(theme);
  }, [theme]);

  const analysis = useMemo(() => analyze(inputs), [inputs]);
  const preset = getPreset(presetId);
  const kid = kidSummary(analysis, preset.name);
  const marketCap = marketCapFromPrice(inputs.circulatingSupply, inputs.price);
  const supplyMismatch = inputs.circulatingSupply > inputs.totalSupply;

  function applyPreset(id: PresetId) {
    const next = getPreset(id);
    setPresetId(id);
    setInputs({ ...next.inputs });
    setSelectedMonth(0);
  }

  function update<K extends keyof TokenInputs>(key: K, value: TokenInputs[K]) {
    setPresetId("custom");
    setInputs((current) => draftInputs({ ...current, [key]: value }));
  }

  function clampSupplyFields() {
    setInputs((current) => clampCirculatingToTotal(current));
  }

  async function copySummary() {
    const text = plainTextSummary(analysis, preset, utcStamp());
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
      } else {
        throw new Error("clipboard unavailable");
      }
      setCopyState("copied");
    } catch {
      try {
        const area = document.createElement("textarea");
        area.value = text;
        area.setAttribute("readonly", "");
        area.style.position = "fixed";
        area.style.left = "-9999px";
        document.body.appendChild(area);
        area.select();
        const ok = document.execCommand("copy");
        area.remove();
        setCopyState(ok ? "copied" : "failed");
      } catch {
        setCopyState("failed");
      }
    }
    window.setTimeout(() => setCopyState("idle"), 2000);
  }

  async function exportPng() {
    setExportState("working");
    try {
      await downloadReportCard(analysis, preset);
      setExportState("done");
    } catch {
      setExportState("failed");
    }
    window.setTimeout(() => setExportState("idle"), 2000);
  }

  return (
    <div className="app">
      <header className="hero">
        <div className="brand">
          <CatMark />
          <div>
            <p className="eyebrow">Costco Cat · Tokenomics Lab</p>
            <h1>Exit-liquidity simulator</h1>
            <p className="lede">
              Plug in a token’s supply, pool, unlocks, and holder mix. See FDV overhang, constant-product
              slippage, and 12-month dilution before you buy.
            </p>
          </div>
        </div>
        <button
          type="button"
          className="ghost"
          onClick={() => setTheme((current) => (current === "dark" ? "light" : "dark"))}
          aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
        >
          {theme === "dark" ? "Light theme" : "Dark theme"}
        </button>
      </header>

      <section className="presets" aria-label="Scenario presets">
        {PRESETS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={item.id === presetId ? "preset active" : "preset"}
            aria-pressed={item.id === presetId}
            onClick={() => applyPreset(item.id)}
          >
            <strong>{item.name}</strong>
            <span>{item.blurb}</span>
          </button>
        ))}
      </section>

      <section className={`verdict risk-${analysis.riskLevel}`}>
        <p className="eyebrow">Plain-English verdict</p>
        <h2>{kid.headline}</h2>
        <p>{kid.body}</p>
        <p className="float-callout">{floatSentence(analysis)}</p>
        <ul>
          {kid.tips.map((tip) => (
            <li key={tip}>{tip}</li>
          ))}
        </ul>
      </section>

      <div className="layout">
        <form className="card inputs" onSubmit={(event) => event.preventDefault()}>
          <div className="card-head">
            <h2>Token inputs</h2>
            <p>Edit any field. The lab switches to Custom Token and recalculates instantly.</p>
          </div>
          <Field
            id="circulating"
            label="Circulating supply"
            value={inputs.circulatingSupply}
            onChange={(value) => update("circulatingSupply", value)}
            onBlur={clampSupplyFields}
            min={1}
            max={10_000_000_000}
            slider
            log
          />
          <Field
            id="total"
            label="Total supply"
            value={inputs.totalSupply}
            onChange={(value) => update("totalSupply", value)}
            onBlur={clampSupplyFields}
            min={1}
            max={10_000_000_000}
            slider
            log
          />
          {supplyMismatch ? (
            <p className="supply-note">
              Circulating supply is higher than total supply. Charts use total supply as the cap until you finish
              editing.
            </p>
          ) : null}
          <Field
            id="price"
            label="Current price"
            hint="USD per token"
            value={inputs.price}
            onChange={(value) => update("price", value)}
            min={0.00000001}
            max={10_000}
            slider
            log
            suffix="USD"
          />
          <Field
            id="mcap"
            label="Market cap"
            hint="Updates price from circulating supply"
            value={Number(marketCap.toFixed(6))}
            onChange={(value) =>
              update("price", priceFromMarketCap(analysis.inputs.circulatingSupply, value))
            }
            min={1}
            max={1_000_000_000_000}
            slider
            log
            suffix="USD"
          />
          <Field
            id="lp"
            label="Pool liquidity"
            hint="USD, split 50/50 token and quote"
            value={inputs.poolLiquidityUsd}
            onChange={(value) => update("poolLiquidityUsd", value)}
            min={0}
            max={100_000_000}
            slider
            log
            logMin={100}
            snapZero
            suffix="USD"
          />
          <Field
            id="top10"
            label="Top-10 holder %"
            value={inputs.top10HolderPct}
            onChange={(value) => update("top10HolderPct", value)}
            min={0}
            max={100}
            slider
            suffix="%"
          />
          <Field
            id="unlock"
            label="Monthly unlock %"
            hint="Percent of total supply"
            value={inputs.monthlyUnlockPct}
            onChange={(value) => update("monthlyUnlockPct", value)}
            min={0}
            max={25}
            slider
            suffix="%"
          />
          <Field
            id="cliff"
            label="Next cliff size %"
            hint="Unlocks in month 1"
            value={inputs.nextCliffPct}
            onChange={(value) => update("nextCliffPct", value)}
            min={0}
            max={50}
            slider
            suffix="%"
          />
          <Field
            id="position"
            label="Your position / sell size"
            value={inputs.positionUsd}
            onChange={(value) => update("positionUsd", value)}
            min={1}
            max={1_000_000}
            slider
            log
            suffix="USD"
          />
        </form>

        <div className="stack">
          <FloatBar valuation={analysis.valuation} />

          <section className="card" aria-labelledby="slip-heading">
            <div className="card-head">
              <h2 id="slip-heading">Constant-product exit liquidity</h2>
              <p>
                Pool math uses x · y = k with a 50/50 split. Educational model, fee-free. Spot price{" "}
                {formatPrice(analysis.pool.spotPrice)}.
              </p>
            </div>
            <div className="scenario-grid">
              {analysis.scenarios.map((scenario) => (
                <article key={scenario.id} className="scenario">
                  <h3>{scenario.label}</h3>
                  <dl>
                    <div>
                      <dt>Tokens sold</dt>
                      <dd>{formatTokens(scenario.tokensSold)}</dd>
                    </div>
                    <div>
                      <dt>Price impact</dt>
                      <dd>{formatPct(scenario.sell.priceImpactPct, 2)}</dd>
                    </div>
                    <div>
                      <dt>Effective exit</dt>
                      <dd>{formatPrice(scenario.sell.effectivePrice)}</dd>
                    </div>
                    <div>
                      <dt>USD received</dt>
                      <dd>{formatUsdExact(scenario.sell.quoteOut)}</dd>
                    </div>
                  </dl>
                </article>
              ))}
            </div>
            <SlippageChart analysis={analysis} />
            <p className="meta">
              Token reserve {formatTokens(analysis.pool.tokenReserve)} · quote reserve{" "}
              {formatUsdExact(analysis.pool.quoteReserve)} · LP / market cap{" "}
              {formatPct(analysis.valuation.lpToMcap * 100, 2)}
            </p>
          </section>

          <section className="card" aria-labelledby="unlock-heading">
            <div className="card-head">
              <h2 id="unlock-heading">12-month unlock and dilution</h2>
              <p>
                Bars show circulating supply as cliffs and monthly unlocks hit. Tap a month to see the price
                needed just to keep market cap flat.
              </p>
            </div>
            <UnlockChart points={analysis.unlocks} selectedMonth={selectedMonth} onSelect={setSelectedMonth} />
          </section>

          <details className="card tech">
            <summary>Technical breakdown</summary>
            <ol>
              {technicalLines(analysis).map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ol>
          </details>

          <section className="card share">
            <div className="card-head">
              <h2>Share the report</h2>
              <p>Export a 1200×675 PNG card or copy a plain-text summary. Nothing leaves this browser except the file you save.</p>
            </div>
            <div className="share-row">
              <button type="button" className="primary" onClick={() => void exportPng()}>
                {exportState === "working"
                  ? "Drawing card…"
                  : exportState === "done"
                    ? "PNG saved"
                    : exportState === "failed"
                      ? "Export failed"
                      : "Download PNG report"}
              </button>
              <button type="button" className="ghost" onClick={() => void copySummary()}>
                {copyState === "copied" ? "Copied" : copyState === "failed" ? "Copy failed" : "Copy text summary"}
              </button>
            </div>
            <p className="sr-only" aria-live="polite">
              {exportState === "done"
                ? "PNG report saved"
                : exportState === "failed"
                  ? "PNG export failed"
                  : copyState === "copied"
                    ? "Text summary copied"
                    : copyState === "failed"
                      ? "Copy failed"
                      : ""}
            </p>
          </section>
        </div>
      </div>

      <footer className="footer">
        <p>NFA · Research aid only. Not affiliated with Costco Wholesale.</p>
        <p>Read-only simulator. No wallet connect, no private keys, no live prices.</p>
      </footer>
    </div>
  );
}

function CatMark() {
  return (
    <svg className="mark" viewBox="0 0 64 64" aria-hidden="true">
      <rect width="64" height="64" rx="16" fill="currentColor" opacity="0.12" />
      <path d="M14 40c0-10 8-20 18-20s18 10 18 20" stroke="currentColor" strokeWidth="3" fill="none" />
      <circle cx="24" cy="30" r="3" fill="currentColor" />
      <circle cx="40" cy="30" r="3" fill="currentColor" />
      <path d="M26 38c2 3 10 3 12 0" stroke="#E31837" strokeWidth="2.5" fill="none" />
      <path d="M18 18l6 8M46 18l-6 8" stroke="currentColor" strokeWidth="3" />
    </svg>
  );
}
