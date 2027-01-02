import { formatPct, formatUsd } from "../lib/format";
import type { Analysis } from "../lib/types";

type Marker = {
  usd: number;
  label: string;
  color: string;
};

function placeMarkers(
  markers: Marker[],
  xOf: (usd: number) => number,
  maxX: number,
  width: number,
  pad: { l: number; r: number },
) {
  const placed: Array<Marker & { x: number; labelX: number; row: number }> = [];
  for (const marker of markers) {
    const x = xOf(Math.min(marker.usd, maxX));
    const labelX = Math.min(width - pad.r - 34, Math.max(pad.l + 22, x));
    let row = 0;
    while (placed.some((item) => item.row === row && Math.abs(item.labelX - labelX) < 58)) {
      row += 1;
    }
    placed.push({ ...marker, x, labelX, row });
  }
  return placed;
}

export function SlippageChart({ analysis }: { analysis: Analysis }) {
  const width = 640;
  const height = 268;
  const pad = { l: 44, r: 16, t: 42, b: 40 };
  const innerW = width - pad.l - pad.r;
  const innerH = height - pad.t - pad.b;
  const maxX = Math.max(...analysis.curve.map((point) => point.sellUsd), 1);
  const maxY = Math.max(10, ...analysis.curve.map((point) => point.impactPct), analysis.insiders.priceImpactPct);
  const yCap = Math.min(100, Math.ceil(maxY / 10) * 10);

  const xOf = (usd: number) => pad.l + (usd / maxX) * innerW;
  const yOf = (pct: number) => pad.t + innerH - (Math.min(pct, yCap) / yCap) * innerH;

  const path = analysis.curve
    .map((point, index) => `${index === 0 ? "M" : "L"} ${xOf(point.sellUsd).toFixed(2)} ${yOf(point.impactPct).toFixed(2)}`)
    .join(" ");

  const markers = placeMarkers(
    [
      { usd: analysis.inputs.positionUsd, label: "You", color: "#3DDC97" },
      { usd: analysis.whale.sellUsdAtSpot, label: "Whale", color: "#F5C16C" },
      { usd: analysis.insiders.sellUsdAtSpot, label: "Insiders", color: "#E31837" },
    ],
    xOf,
    maxX,
    width,
    pad,
  );

  return (
    <svg
      className="chart"
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label="Price impact versus sell size on a constant-product curve"
    >
      <rect x="0" y="0" width={width} height={height} rx="12" className="chart-bg" />
      {[0, 0.25, 0.5, 0.75, 1].map((tick) => {
        const y = pad.t + innerH - tick * innerH;
        return (
          <g key={tick}>
            <line x1={pad.l} x2={width - pad.r} y1={y} y2={y} className="grid-line" />
            <text x={pad.l - 8} y={y + 4} textAnchor="end" className="axis-label">
              {formatPct(tick * yCap, 0)}
            </text>
          </g>
        );
      })}
      <path d={path} className="curve-line" fill="none" />
      {markers.map((marker) => (
        <g key={marker.label}>
          <line
            x1={marker.x}
            x2={marker.x}
            y1={pad.t}
            y2={pad.t + innerH}
            stroke={marker.color}
            strokeDasharray="4 4"
          />
          <text
            x={marker.labelX}
            y={16 + marker.row * 13}
            textAnchor="middle"
            fill={marker.color}
            className="axis-label"
          >
            {marker.label}
          </text>
        </g>
      ))}
      <text x={width / 2} y={height - 12} textAnchor="middle" className="axis-caption">
        Sell size at spot · max {formatUsd(maxX)}
      </text>
    </svg>
  );
}
