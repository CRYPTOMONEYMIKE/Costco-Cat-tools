import { formatPct, formatPrice, formatTokens } from "../lib/format";
import type { UnlockPoint } from "../lib/types";

type Props = {
  points: UnlockPoint[];
  selectedMonth: number;
  onSelect: (month: number) => void;
};

export function UnlockChart({ points, selectedMonth, onSelect }: Props) {
  const width = 640;
  const height = 240;
  const pad = { l: 44, r: 16, t: 16, b: 36 };
  const innerW = width - pad.l - pad.r;
  const innerH = height - pad.t - pad.b;
  const maxCirc = Math.max(...points.map((point) => point.circulating), 1);
  const barW = innerW / points.length - 6;

  return (
    <div>
      <svg
        className="chart"
        viewBox={`0 0 ${width} ${height}`}
        role="group"
        aria-label="Twelve month circulating supply and unlock timeline"
      >
        <rect x="0" y="0" width={width} height={height} rx="12" className="chart-bg" />
        {points.map((point, index) => {
          const h = (point.circulating / maxCirc) * innerH;
          const x = pad.l + index * (innerW / points.length) + 3;
          const y = pad.t + innerH - h;
          const selected = point.month === selectedMonth;
          return (
            <g key={point.month}>
              <rect
                x={x}
                y={y}
                width={Math.max(barW, 8)}
                height={h}
                rx="4"
                className={selected ? "bar selected" : "bar"}
                tabIndex={0}
                role="button"
                aria-pressed={selected}
                aria-label={`Month ${point.month}, circulating ${formatTokens(point.circulating)}`}
                onClick={() => onSelect(point.month)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    onSelect(point.month);
                  }
                }}
              />
              <text x={x + barW / 2} y={height - 12} textAnchor="middle" className="axis-label">
                {point.month}
              </text>
            </g>
          );
        })}
      </svg>
      <p className="chart-readout">
        Month {selectedMonth}: {formatTokens(points[selectedMonth]?.circulating ?? 0)} circulating · float{" "}
        {formatPct((points[selectedMonth]?.floatRatio ?? 0) * 100, 1)} · price to hold market cap{" "}
        {formatPrice(points[selectedMonth]?.priceToHoldMcap ?? 0)}
      </p>
    </div>
  );
}
