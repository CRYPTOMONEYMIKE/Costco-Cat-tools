import { formatPct, formatPrice, formatTokens, formatUsd, formatUsdExact, utcDateStamp, utcStamp } from "./format";
import { RISK_LABEL, floatSentence, kidSummary } from "./summary";
import type { Analysis, Preset } from "./types";

export const CARD_WIDTH = 1200;
export const CARD_HEIGHT = 675;
export const REVOKE_DELAY_MS = 6000;

const RISK_COLOR: Record<Analysis["riskLevel"], string> = {
  healthy: "#3DDC97",
  caution: "#F5C16C",
  high: "#FF8A4C",
  extreme: "#E31837",
};

export function drawReportCard(
  ctx: CanvasRenderingContext2D,
  analysis: Analysis,
  preset: Preset,
  stamp = utcStamp(),
): void {
  const { valuation, you, whale, insiders, inputs } = analysis;
  ctx.clearRect(0, 0, CARD_WIDTH, CARD_HEIGHT);

  const bg = ctx.createLinearGradient(0, 0, CARD_WIDTH, CARD_HEIGHT);
  bg.addColorStop(0, "#0B1220");
  bg.addColorStop(1, "#152238");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, CARD_WIDTH, CARD_HEIGHT);

  ctx.fillStyle = "#E31837";
  ctx.fillRect(0, 0, 12, CARD_HEIGHT);
  ctx.fillStyle = "#005DAA";
  ctx.fillRect(12, 0, 8, CARD_HEIGHT);

  ctx.fillStyle = "#F5C16C";
  ctx.font = "600 22px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText("COSTCO CAT  ·  TOKENOMICS LAB", 56, 52);

  ctx.fillStyle = "#F4F1EA";
  ctx.font = "700 40px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText("Exit-Liquidity Report Card", 56, 102);

  ctx.fillStyle = "#9AA6B8";
  ctx.font = "500 20px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText(preset.name, 56, 136);
  ctx.fillText(stamp, 56, 164);

  const verdictColor = RISK_COLOR[analysis.riskLevel];
  roundRect(ctx, 56, 188, 1088, 86, 16);
  ctx.fillStyle = "rgba(255,255,255,0.04)";
  ctx.fill();
  ctx.fillStyle = verdictColor;
  ctx.font = "700 28px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText(RISK_LABEL[analysis.riskLevel], 80, 226);
  ctx.fillStyle = "#D5DCE6";
  ctx.font = "500 18px ui-sans-serif, system-ui, sans-serif";
  wrapText(ctx, floatSentence(analysis), 80, 254, 1040, 22, 2);

  const stats: Array<[string, string]> = [
    ["Market cap", formatUsd(valuation.marketCap)],
    ["FDV", formatUsd(valuation.fdv)],
    ["Float", formatPct(valuation.floatRatio * 100, 1)],
    ["Pool LP", formatUsd(inputs.poolLiquidityUsd)],
    ["Your impact", formatPct(you.priceImpactPct, 1)],
    ["You receive", formatUsdExact(you.quoteOut)],
    ["5% whale", formatPct(whale.priceImpactPct, 1)],
    ["Insider 20%", formatPct(insiders.priceImpactPct, 1)],
  ];

  stats.forEach((stat, index) => {
    const col = index % 4;
    const row = Math.floor(index / 4);
    const x = 56 + col * 272;
    const y = 300 + row * 118;
    roundRect(ctx, x, y, 256, 102, 14);
    ctx.fillStyle = "rgba(255,255,255,0.05)";
    ctx.fill();
    ctx.fillStyle = "#9AA6B8";
    ctx.font = "600 16px ui-sans-serif, system-ui, sans-serif";
    ctx.fillText(stat[0].toUpperCase(), x + 18, y + 34);
    ctx.fillStyle = "#F4F1EA";
    ctx.font = "700 28px ui-sans-serif, system-ui, sans-serif";
    ctx.fillText(stat[1], x + 18, y + 72);
  });

  ctx.fillStyle = "#9AA6B8";
  ctx.font = "500 16px ui-sans-serif, system-ui, sans-serif";
  const kid = kidSummary(analysis, preset.name);
  wrapText(ctx, kid.body, 56, 548, 1088, 20, 3);

  ctx.fillStyle = "#F5C16C";
  ctx.font = "600 16px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText("NFA · Research aid only. Not affiliated with Costco Wholesale.", 56, 642);

  ctx.fillStyle = "#6E7C90";
  ctx.font = "500 14px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText(
    `Spot ${formatPrice(inputs.price)}  ·  Circ ${formatTokens(inputs.circulatingSupply)}  ·  Top-10 ${formatPct(inputs.top10HolderPct, 0)}`,
    700,
    642,
  );
}

export function renderReportCardCanvas(analysis: Analysis, preset: Preset, stamp = utcStamp()): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = CARD_WIDTH;
  canvas.height = CARD_HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas 2D is unavailable");
  drawReportCard(ctx, analysis, preset, stamp);
  return canvas;
}

export function canvasToPngBlob(canvas: HTMLCanvasElement): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) reject(new Error("PNG export failed"));
      else resolve(blob);
    }, "image/png");
  });
}

export async function downloadReportCard(analysis: Analysis, preset: Preset): Promise<void> {
  const stamp = utcStamp();
  const canvas = renderReportCardCanvas(analysis, preset, stamp);
  const blob = await canvasToPngBlob(canvas);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `tokenomics-lab-report-${utcDateStamp()}.png`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), REVOKE_DELAY_MS);
}

function roundRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
): void {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

export function wrapLines(
  text: string,
  maxWidth: number,
  measure: (value: string) => number,
  maxLines = 3,
): string[] {
  const words = text.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0 || maxLines <= 0) return [];

  const lines: string[] = [];
  let current = "";

  const pushLast = (value: string) => {
    lines.push(ellipsize(value, maxWidth, measure));
  };

  for (let i = 0; i < words.length; i += 1) {
    const word = words[i];
    const next = current ? `${current} ${word}` : word;
    if (!current || measure(next) <= maxWidth) {
      current = next;
      continue;
    }

    if (lines.length + 1 >= maxLines) {
      pushLast([current, ...words.slice(i)].join(" "));
      return lines;
    }

    lines.push(current);
    current = word;
  }

  if (current) {
    if (lines.length + 1 >= maxLines && measure(current) > maxWidth) {
      pushLast(current);
    } else {
      lines.push(current);
    }
  }

  return lines.slice(0, maxLines);
}

function ellipsize(text: string, maxWidth: number, measure: (value: string) => number): string {
  if (measure(text) <= maxWidth) return text;
  let trimmed = text;
  while (trimmed.length > 0 && measure(`${trimmed}…`) > maxWidth) {
    trimmed = trimmed.slice(0, -1).trimEnd();
  }
  return trimmed ? `${trimmed}…` : "…";
}

function wrapText(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  maxWidth: number,
  lineHeight: number,
  maxLines = 3,
): void {
  const lines = wrapLines(text, maxWidth, (value) => ctx.measureText(value).width, maxLines);
  lines.forEach((line, index) => {
    ctx.fillText(line, x, y + index * lineHeight);
  });
}
