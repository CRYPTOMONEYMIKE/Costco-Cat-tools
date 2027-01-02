import { useEffect, useMemo, useRef, useState } from "react";
import {
  compareVenues,
  recommendedSwitchVenue,
  savingsVsCheapestAnnualUsd,
  venueById,
  type FrequencyMode,
  type TradeInputs,
  type VenueId,
} from "./lib/fees";
import {
  formatBreakEvenLabel,
  formatInputDraft,
  formatPct,
  formatPctPoints,
  formatUsd,
  parseInputNumber,
} from "./lib/format";
import { buildHeadline } from "./lib/headline";
import {
  DEFAULT_CUSTOM,
  inputsFromPreset,
  PRESETS,
  type TraderPreset,
} from "./lib/presets";
import {
  FALLBACK_SOL_PRICE_USD,
  fetchSolPriceUsd,
} from "./lib/solPrice";
import { downloadVerdictCard } from "./lib/verdictCard";

const VENUE_CHOICES: { id: VenueId; label: string }[] = [
  { id: "jupiter", label: "Jupiter Direct" },
  { id: "phantom", label: "Phantom" },
  { id: "metamask", label: "MetaMask" },
  { id: "bots", label: "Trading bots" },
  { id: "custom", label: "Custom venue" },
];

export default function App() {
  const [presetId, setPresetId] = useState<TraderPreset["id"] | null>("small-bag");
  const [venueId, setVenueId] = useState<VenueId>("bots");
  const [tradeSizeUsd, setTradeSizeUsd] = useState(25);
  const [frequencyMode, setFrequencyMode] = useState<FrequencyMode>("day");
  const [tradesPerPeriod, setTradesPerPeriod] = useState(5);
  const [solPriceUsd, setSolPriceUsd] = useState(FALLBACK_SOL_PRICE_USD);
  const solPriceLockedRef = useRef(false);
  const [solPriceStatus, setSolPriceStatus] = useState(
    "Using a safe fallback SOL price until the live quote loads.",
  );
  const [priorityFeeSol, setPriorityFeeSol] = useState(0.0001);
  const [jitoTipSol, setJitoTipSol] = useState(0.002);
  const [slippagePct, setSlippagePct] = useState(1.5);
  const [custom, setCustom] = useState({ ...DEFAULT_CUSTOM });

  useEffect(() => {
    let cancelled = false;
    fetchSolPriceUsd()
      .then((price) => {
        if (cancelled) {
          return;
        }
        if (solPriceLockedRef.current) {
          return;
        }
        if (price) {
          setSolPriceUsd(price);
          setSolPriceStatus(`Live SOL price from DexScreener: ${formatUsd(price)}.`);
        } else {
          setSolPriceStatus(
            `Live SOL price unavailable. Using fallback ${formatUsd(FALLBACK_SOL_PRICE_USD)}.`,
          );
        }
      })
      .catch(() => {
        if (!cancelled && !solPriceLockedRef.current) {
          setSolPriceStatus(
            `Offline or blocked quote. Using fallback ${formatUsd(FALLBACK_SOL_PRICE_USD)}.`,
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const inputs: TradeInputs = useMemo(
    () => ({
      tradeSizeUsd,
      frequencyMode,
      tradesPerPeriod,
      solPriceUsd,
      priorityFeeSol,
      jitoTipSol,
      slippagePct,
      custom,
    }),
    [
      tradeSizeUsd,
      frequencyMode,
      tradesPerPeriod,
      solPriceUsd,
      priorityFeeSol,
      jitoTipSol,
      slippagePct,
      custom,
    ],
  );

  const comparison = useMemo(() => compareVenues(inputs), [inputs]);
  const current = venueById(comparison, venueId);
  const switchTarget = recommendedSwitchVenue(comparison, venueId);
  const switchSavingsAnnualUsd = savingsVsCheapestAnnualUsd(
    current.annualBurnUsd,
    switchTarget.annualBurnUsd,
  );
  const headline = buildHeadline({
    tradeSizeUsd,
    frequencyMode,
    tradesPerPeriod,
    current: {
      ...current,
      savingsVsCheapestAnnualUsd: switchSavingsAnnualUsd,
    },
    cheapest: switchTarget,
  });
  const maxAnnual = Math.max(
    ...comparison.venues.map((venue) => venue.annualBurnUsd),
    0.0001,
  );

  function applyPreset(preset: TraderPreset) {
    const next = inputsFromPreset(preset, solPriceUsd);
    setPresetId(preset.id);
    setVenueId(preset.venueId);
    setTradeSizeUsd(next.tradeSizeUsd);
    setFrequencyMode(next.frequencyMode);
    setTradesPerPeriod(next.tradesPerPeriod);
    setPriorityFeeSol(next.priorityFeeSol);
    setJitoTipSol(next.jitoTipSol);
    setSlippagePct(next.slippagePct);
    setCustom({
      ...DEFAULT_CUSTOM,
      priorityFeeSol: preset.priorityFeeSol,
      slippagePct: preset.slippagePct,
    });
  }

  function markCustomized() {
    setPresetId(null);
  }

  return (
    <div className="page">
      <header className="hero">
        <p className="eyebrow">Costco Cat tools</p>
        <h1>Swap Fee & Hidden Cost Comparator</h1>
        <p className="lede">
          See how platform fees, priority fees, Jito tips, and slippage quietly
          eat a trading bankroll. Built for everyday Solana traders.
        </p>
        <p className="badge" role="status">
          100% Read-Only • Runs Offline • No Wallet Needed
        </p>
      </header>

      <section className="panel" aria-labelledby="presets-heading">
        <h2 id="presets-heading">Try a realistic trader</h2>
        <div className="preset-row">
          {PRESETS.map((preset) => (
            <button
              key={preset.id}
              type="button"
              className="preset"
              aria-pressed={presetId === preset.id}
              onClick={() => applyPreset(preset)}
            >
              <strong>{preset.label}</strong>
              <span>{preset.blurb}</span>
            </button>
          ))}
        </div>
      </section>

      <section className="panel" aria-labelledby="inputs-heading">
        <h2 id="inputs-heading">Your trading pattern</h2>
        <div className="grid">
          <NumberField
            id="trade-size"
            label="Average trade size ($)"
            value={tradeSizeUsd}
            min={0}
            onChange={(value) => {
              markCustomized();
              setTradeSizeUsd(value);
            }}
          />
          <div className="field">
            <span className="label" id="frequency-label">
              How often you swap
            </span>
            <div className="toggle" role="group" aria-labelledby="frequency-label">
              <button
                type="button"
                aria-pressed={frequencyMode === "day"}
                onClick={() => {
                  markCustomized();
                  setFrequencyMode("day");
                }}
              >
                Per day
              </button>
              <button
                type="button"
                aria-pressed={frequencyMode === "week"}
                onClick={() => {
                  markCustomized();
                  setFrequencyMode("week");
                }}
              >
                Per week
              </button>
            </div>
          </div>
          <NumberField
            id="trade-count"
            label={frequencyMode === "day" ? "Trades per day" : "Trades per week"}
            value={tradesPerPeriod}
            min={0}
            onChange={(value) => {
              markCustomized();
              setTradesPerPeriod(value);
            }}
          />
          <NumberField
            id="sol-price"
            label="SOL price ($)"
            value={solPriceUsd}
            min={0}
            onChange={(value) => {
              solPriceLockedRef.current = true;
              setSolPriceUsd(value);
              setSolPriceStatus("Using the SOL price you typed. Live quotes will not overwrite it.");
            }}
            onInteract={() => {
              solPriceLockedRef.current = true;
              setSolPriceStatus("Using the SOL price you typed. Live quotes will not overwrite it.");
            }}
          />
          <NumberField
            id="priority-fee"
            label="Priority fee (SOL)"
            value={priorityFeeSol}
            min={0}
            onChange={(value) => {
              markCustomized();
              setPriorityFeeSol(value);
            }}
          />
          <NumberField
            id="jito-tip"
            label="Jito tip for trading bots (SOL)"
            value={jitoTipSol}
            min={0}
            onChange={(value) => {
              markCustomized();
              setJitoTipSol(value);
            }}
          />
          <NumberField
            id="slippage"
            label="Estimated DEX slippage (%)"
            value={slippagePct}
            min={0}
            onChange={(value) => {
              markCustomized();
              setSlippagePct(value);
            }}
          />
        </div>
        <p className="hint" role="status">
          {solPriceStatus}
        </p>
      </section>

      <section className="panel" aria-labelledby="venue-heading">
        <h2 id="venue-heading">Where you swap today</h2>
        <div className="chip-row">
          {VENUE_CHOICES.map((choice) => (
            <button
              key={choice.id}
              type="button"
              className="chip"
              aria-pressed={venueId === choice.id}
              onClick={() => {
                markCustomized();
                setVenueId(choice.id);
              }}
            >
              {choice.label}
            </button>
          ))}
        </div>
        {venueId === "custom" ? (
          <div className="grid custom-grid">
            <NumberField
              id="custom-platform"
              label="Custom platform fee (%)"
              value={custom.platformFeePct}
              min={0}
              onChange={(value) =>
                setCustom((prev) => ({ ...prev, platformFeePct: value }))
              }
            />
            <NumberField
              id="custom-priority"
              label="Custom priority fee (SOL)"
              value={custom.priorityFeeSol}
              min={0}
              onChange={(value) =>
                setCustom((prev) => ({ ...prev, priorityFeeSol: value }))
              }
            />
            <NumberField
              id="custom-jito"
              label="Custom Jito tip (SOL)"
              value={custom.jitoTipSol}
              min={0}
              onChange={(value) =>
                setCustom((prev) => ({ ...prev, jitoTipSol: value }))
              }
            />
            <NumberField
              id="custom-slippage"
              label="Custom estimated slippage (%)"
              value={custom.slippagePct}
              min={0}
              onChange={(value) =>
                setCustom((prev) => ({ ...prev, slippagePct: value }))
              }
            />
          </div>
        ) : null}
      </section>

      <section className="summary panel" aria-labelledby="summary-heading">
        <h2 id="summary-heading">Plain-English summary</h2>
        <p className="headline" role="status">
          {headline}
        </p>
        <div className="stat-grid">
          <Stat label="Round-trip cost" value={`${formatUsd(current.roundTripUsd)} · ${formatPct(current.roundTripRate)}`} />
          <Stat
            label="Break-even gain needed"
            value={formatBreakEvenLabel(
              current.roundTripRate,
              current.breakEvenGainRate,
            )}
          />
          <Stat label="Monthly burn" value={formatUsd(current.monthlyBurnUsd)} />
          <Stat label="Annual burn" value={formatUsd(current.annualBurnUsd)} />
          <Stat
            label="Savings vs recommended route"
            value={`${formatUsd(switchSavingsAnnualUsd)} / year`}
          />
        </div>
        <p className="hint">
          Break-even uses round-trip fee ÷ (1 − round-trip fee). A 15% round-trip
          cost needs about a 17.6% pump just to get back to even. Each trade is
          one swap. Round-trip means a buy plus a matching sell. Monthly and
          yearly burn count every swap you entered.
        </p>
        <button
          type="button"
          className="download"
          onClick={() =>
            downloadVerdictCard({
              venueName: current.name,
              monthlyBurnUsd: current.monthlyBurnUsd,
              annualBurnUsd: current.annualBurnUsd,
              roundTripRate: current.roundTripRate,
              breakEvenGainRate: current.breakEvenGainRate,
              annualSavingsUsd: switchSavingsAnnualUsd,
              cheapestName: switchTarget.shortName,
            })
          }
        >
          Download verdict card PNG
        </button>
      </section>

      <section className="panel" aria-labelledby="compare-heading">
        <h2 id="compare-heading">Side-by-side venue comparison</h2>
        <p className="hint">
          True round-trip cost is a buy plus a sell of the same average size.
          Jupiter Direct is modeled at 0% platform fee. Phantom is 0.85%.
          MetaMask / wallet swap is 0.875%. Trading bots are 1% plus the Jito
          tip you entered. Every Solana swap also includes a tiny base network
          fee plus your priority fee.
        </p>
        <div className="cards">
          {comparison.venues.map((venue) => (
            <article
              key={venue.id}
              className={venue.id === comparison.cheapest.id ? "venue cheapest" : "venue"}
            >
              <header>
                <h3>{venue.name}</h3>
                <span>#{venue.rank}</span>
              </header>
              <dl>
                <div>
                  <dt>Platform fee</dt>
                  <dd>{formatPctPoints(venue.platformFeePct)}</dd>
                </div>
                <div>
                  <dt>Round-trip</dt>
                  <dd>
                    {formatUsd(venue.roundTripUsd)} · {formatPct(venue.roundTripRate)}
                  </dd>
                </div>
                <div>
                  <dt>Break-even gain</dt>
                  <dd>
                    {formatBreakEvenLabel(
                      venue.roundTripRate,
                      venue.breakEvenGainRate,
                    )}
                  </dd>
                </div>
                <div>
                  <dt>Monthly burn</dt>
                  <dd>{formatUsd(venue.monthlyBurnUsd)}</dd>
                </div>
                <div>
                  <dt>Annual burn</dt>
                  <dd>{formatUsd(venue.annualBurnUsd)}</dd>
                </div>
                <div>
                  <dt>Savings vs cheapest</dt>
                  <dd>{formatUsd(venue.savingsVsCheapestAnnualUsd)} / year</dd>
                </div>
              </dl>
            </article>
          ))}
        </div>
      </section>

      <section className="panel" aria-labelledby="chart-heading">
        <h2 id="chart-heading">Annual fee burn by venue</h2>
        <div className="chart" role="img" aria-label="Horizontal bar chart of annual fee burn across venues">
          {comparison.venues.map((venue) => (
            <div className="bar-row" key={venue.id}>
              <div className="bar-label">{venue.shortName}</div>
              <div className="bar-track">
                <div
                  className="bar-fill"
                  style={{ width: `${Math.max(2, (venue.annualBurnUsd / maxAnnual) * 100)}%` }}
                />
              </div>
              <div className="bar-value">{formatUsd(venue.annualBurnUsd)}</div>
            </div>
          ))}
        </div>
      </section>

      <footer className="footer">
        <p>
          Estimates only. Not financial advice. Costco Cat is not affiliated with
          Costco Wholesale, Jupiter, Phantom, MetaMask, Axiom, Photon, BullX, or
          Trojan. Always check live fees before you trade.
        </p>
        <p>
          <a href="https://costcocat.com" target="_blank" rel="noopener noreferrer">
            costcocat.com
          </a>
          {" · "}
          fee-meter.apps.grok.bot
        </p>
      </footer>
    </div>
  );
}

function NumberField(props: {
  id: string;
  label: string;
  value: number;
  min: number;
  onChange: (value: number) => void;
  onInteract?: () => void;
}) {
  const [draft, setDraft] = useState(() => formatInputDraft(props.value));
  const editingRef = useRef(false);

  useEffect(() => {
    if (!editingRef.current) {
      setDraft(formatInputDraft(props.value));
    }
  }, [props.value]);

  function commitDraft(raw: string) {
    const parsed = parseInputNumber(raw);
    const next = parsed < props.min ? props.min : parsed;
    props.onChange(next);
    setDraft(formatInputDraft(next));
  }

  return (
    <label className="field" htmlFor={props.id}>
      <span className="label">{props.label}</span>
      <input
        id={props.id}
        type="text"
        inputMode="decimal"
        value={draft}
        onFocus={() => {
          editingRef.current = true;
          props.onInteract?.();
        }}
        onChange={(event) => {
          const raw = event.target.value;
          setDraft(raw);
          props.onInteract?.();
          if (raw.trim() === "" || raw === "." || raw.endsWith(".")) {
            return;
          }
          const parsed = Number(raw);
          if (Number.isFinite(parsed)) {
            props.onChange(parsed < props.min ? props.min : parsed);
          }
        }}
        onBlur={() => {
          editingRef.current = false;
          commitDraft(draft);
        }}
      />
    </label>
  );
}

function Stat(props: { label: string; value: string }) {
  return (
    <div className="stat">
      <span>{props.label}</span>
      <strong>{props.value}</strong>
    </div>
  );
}
