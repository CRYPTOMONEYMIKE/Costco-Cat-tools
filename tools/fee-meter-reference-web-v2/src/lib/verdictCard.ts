import { formatBreakEvenLabel, formatUsd } from "./format";

export interface VerdictCardData {
  venueName: string;
  monthlyBurnUsd: number;
  annualBurnUsd: number;
  roundTripRate: number;
  breakEvenGainRate: number;
  annualSavingsUsd: number;
  cheapestName: string;
}

const WIDTH = 1200;
const HEIGHT = 630;

export function downloadVerdictCard(data: VerdictCardData): void {
  const canvas = document.createElement("canvas");
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    return;
  }

  drawVerdictCard(ctx, data);

  canvas.toBlob((blob) => {
    if (!blob) {
      return;
    }
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "costco-cat-fee-burn-card.png";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => {
      URL.revokeObjectURL(url);
    }, 1500);
  }, "image/png");
}

export function drawVerdictCard(
  ctx: CanvasRenderingContext2D,
  data: VerdictCardData,
): void {
  ctx.fillStyle = "#0c0d10";
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  ctx.fillStyle = "#e31837";
  ctx.fillRect(0, 0, 18, HEIGHT);
  ctx.fillStyle = "#f5c518";
  ctx.fillRect(18, 0, 8, HEIGHT);

  ctx.fillStyle = "#f5c518";
  ctx.font = "700 28px Trebuchet MS, Segoe UI, sans-serif";
  ctx.fillText("COSTCO CAT FEE METER", 64, 72);

  ctx.fillStyle = "#f4f1ea";
  fitText(ctx, "Fee-Burn Verdict", 64, 128, 1040, 52, 32, "700");

  ctx.fillStyle = "#c8c2b4";
  fitText(ctx, data.venueName, 64, 172, 1040, 26, 16, "600");

  drawStat(ctx, 64, 230, "Monthly burn", formatUsd(data.monthlyBurnUsd), "#ff6b6b");
  drawStat(ctx, 430, 230, "Annual burn", formatUsd(data.annualBurnUsd), "#ffb347");
  drawStat(
    ctx,
    796,
    230,
    "Break-even gain needed",
    formatBreakEvenLabel(data.roundTripRate, data.breakEvenGainRate),
    "#f5c518",
  );

  ctx.fillStyle = "#16181f";
  roundRect(ctx, 64, 430, 1072, 110, 18);
  ctx.fill();

  ctx.fillStyle = "#c8c2b4";
  ctx.font = "600 22px Trebuchet MS, Segoe UI, sans-serif";
  ctx.fillText("Annual savings by switching", 92, 472);

  const savingsLine =
    data.annualSavingsUsd > 0
      ? `${formatUsd(data.annualSavingsUsd)} / year vs ${data.cheapestName}`
      : "Already on the cheapest route in this comparison";
  ctx.fillStyle = "#3dd68c";
  fitText(ctx, savingsLine, 92, 514, 1000, 32, 18, "700");

  ctx.fillStyle = "#9a9488";
  ctx.font = "600 20px Trebuchet MS, Segoe UI, sans-serif";
  ctx.fillText("costcocat.com  ·  fee-meter.apps.grok.bot", 64, 590);
}

function drawStat(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  label: string,
  value: string,
  color: string,
): void {
  ctx.fillStyle = "#16181f";
  roundRect(ctx, x, y, 340, 160, 18);
  ctx.fill();
  ctx.fillStyle = "#c8c2b4";
  fitText(ctx, label, x + 24, y + 48, 292, 22, 14, "600");
  ctx.fillStyle = color;
  fitText(ctx, value, x + 24, y + 112, 292, 40, 18, "700");
}

function fitText(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  maxWidth: number,
  startSize: number,
  minSize: number,
  weight: string,
): void {
  let size = startSize;
  let output = text;
  while (size > minSize) {
    ctx.font = `${weight} ${size}px Trebuchet MS, Segoe UI, sans-serif`;
    if (ctx.measureText(output).width <= maxWidth) {
      ctx.fillText(output, x, y);
      return;
    }
    size -= 2;
  }
  ctx.font = `${weight} ${minSize}px Trebuchet MS, Segoe UI, sans-serif`;
  while (output.length > 1 && ctx.measureText(`${output}…`).width > maxWidth) {
    output = output.slice(0, -1);
  }
  ctx.fillText(output.length < text.length ? `${output}…` : output, x, y);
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
