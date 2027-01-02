import { formatPct, formatUsd } from "../lib/format";
import type { Valuation } from "../lib/types";

export function FloatBar({ valuation }: { valuation: Valuation }) {
  const floatPct = valuation.floatRatio * 100;
  const overhangPct = valuation.overhangRatio * 100;
  return (
    <section className="card" aria-labelledby="float-heading">
      <div className="card-head">
        <h2 id="float-heading">FDV vs market cap</h2>
        <p>Float is the share of supply that can trade today.</p>
      </div>
      <div className="stat-grid">
        <div>
          <span>Market cap</span>
          <strong>{formatUsd(valuation.marketCap)}</strong>
        </div>
        <div>
          <span>FDV</span>
          <strong>{formatUsd(valuation.fdv)}</strong>
        </div>
        <div>
          <span>Float</span>
          <strong>{formatPct(floatPct, 1)}</strong>
        </div>
        <div>
          <span>Overhang</span>
          <strong>{formatPct(overhangPct, 1)}</strong>
        </div>
      </div>
      <div
        className="float-track"
        role="img"
        aria-label={`Circulating ${formatPct(floatPct, 1)}, locked ${formatPct(overhangPct, 1)}`}
      >
        <div className="float-live" style={{ width: `${Math.max(0, Math.min(100, floatPct))}%` }} />
      </div>
      <div className="legend">
        <span>
          <i className="swatch live" /> Circulating
        </span>
        <span>
          <i className="swatch locked" /> Locked / unissued overhang
        </span>
      </div>
    </section>
  );
}
