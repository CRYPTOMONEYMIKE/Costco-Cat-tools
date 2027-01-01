import { formatSol, formatUsd, type RentReport } from "./rent";

export interface CardInput {
  report: RentReport;
  walletLabel: string;
}

export function drawVerdictCard(canvas: HTMLCanvasElement, input: CardInput): void {
  const width = 1200;
  const height = 675;
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  ctx.fillStyle = "#0d1117";
  ctx.fillRect(0, 0, width, height);

  const gradient = ctx.createLinearGradient(0, 0, width, 0);
  gradient.addColorStop(0, "#e31837");
  gradient.addColorStop(0.55, "#8c1024");
  gradient.addColorStop(1, "#005daa");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, width, 118);

  ctx.fillStyle = "#ffffff";
  ctx.font = "700 42px sans-serif";
  ctx.fillText("Costco Cat Rent Reclaim", 48, 72);
  ctx.font = "500 22px sans-serif";
  ctx.fillText("100% Read-Only  •  Never Connects Your Wallet", 48, 102);

  ctx.fillStyle = "#161b22";
  roundRect(ctx, 40, 150, 1120, 400, 24);
  ctx.fill();

  const empty = input.report.emptyCloseable.length;
  const rows: Array<[string, string]> = [
    ["Wallet", input.walletLabel],
    ["Empty accounts ready to close", String(empty)],
    ["SPL Token / Token-2022", `${input.report.splEmptyCloseable} / ${input.report.token2022EmptyCloseable}`],
    ["Recoverable rent", `${formatSol(input.report.recoverableLamports, 6)} SOL`],
    ["Estimated value", formatUsd(input.report.recoverableUsd)],
    ["Frozen accounts", String(input.report.frozenCount)],
    ["Dust accounts (burn first)", String(input.report.dustCount)],
  ];

  ctx.font = "600 26px sans-serif";
  rows.forEach((row, index) => {
    const y = 200 + index * 46;
    ctx.fillStyle = "#9da7b3";
    ctx.fillText(row[0], 72, y);
    ctx.fillStyle = "#e6edf3";
    ctx.fillText(row[1], 620, y);
  });

  ctx.fillStyle = "#9da7b3";
  ctx.font = "500 22px sans-serif";
  ctx.fillText("costcocat.com   ·   rent-reclaim.apps.grok.bot", 48, 620);
  ctx.fillStyle = "#ffbf3c";
  ctx.font = "500 18px sans-serif";
  ctx.fillText("Estimate only. A real close sends SOL into your wallet. Never paste a seed phrase.", 48, 650);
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

export function downloadVerdictPng(canvas: HTMLCanvasElement, filename = "costco-cat-rent-reclaim.png"): void {
  canvas.toBlob((blob) => {
    if (!blob) return;
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  }, "image/png");
}
