import type { ScanReport } from "./types";

function verdictColor(verdict: ScanReport["verdict"]): string {
  if (verdict === "HIGH RISK") return "#ff4d6d";
  if (verdict === "CAUTION") return "#f5c451";
  return "#3dd68c";
}

export async function renderVerdictCard(report: ScanReport): Promise<Blob> {
  const canvas = document.createElement("canvas");
  canvas.width = 1200;
  canvas.height = 675;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas is not available");

  const gradient = ctx.createLinearGradient(0, 0, 1200, 675);
  gradient.addColorStop(0, "#0b0e14");
  gradient.addColorStop(1, "#171c27");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 1200, 675);

  ctx.fillStyle = "#e31837";
  ctx.fillRect(0, 0, 18, 675);
  ctx.fillStyle = "#005daa";
  ctx.fillRect(18, 0, 10, 675);

  ctx.fillStyle = "#f4efe6";
  ctx.font = "700 28px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText("COSTCO CAT  ·  POISON RADAR", 64, 72);

  ctx.fillStyle = "#9aa6b8";
  ctx.font = "500 20px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText("100% Read-Only  •  Never Connects Your Wallet", 64, 108);

  ctx.fillStyle = verdictColor(report.verdict);
  roundRect(ctx, 64, 140, 280, 64, 16);
  ctx.fill();
  ctx.fillStyle = "#0b0e14";
  ctx.font = "800 28px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText(report.verdict, 88, 182);

  ctx.fillStyle = "#f4efe6";
  ctx.font = "600 26px ui-sans-serif, system-ui, sans-serif";
  wrapText(ctx, report.headline, 64, 250, 1070, 34);

  ctx.fillStyle = "#c9d2e0";
  ctx.font = "500 22px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText(`Spoofed lookalikes: ${report.spoofPairs.length}`, 64, 430);
  ctx.fillText(`Dust pings: ${report.dustPingCount}`, 64, 468);
  ctx.fillText(`Transfers scanned: ${report.scannedCount}`, 64, 506);
  ctx.fillText(
    `Wallet: ${report.wallet.slice(0, 8)}…${report.wallet.slice(-8)}`,
    64,
    544,
  );

  ctx.fillStyle = "#8b95a7";
  ctx.font = "500 18px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText("costcocat.com   ·   poison-radar.apps.grok.bot", 64, 628);
  ctx.fillText("Compare every character. Never copy a destination from wallet history.", 64, 654);

  return await new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) reject(new Error("Could not export PNG"));
      else resolve(blob);
    }, "image/png");
  });
}

export function downloadVerdictPng(blob: Blob, filename = "poison-radar-verdict.png") {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

function roundRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function wrapText(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  maxWidth: number,
  lineHeight: number,
) {
  const words = text.split(" ");
  let line = "";
  let cursor = y;
  for (const word of words) {
    const test = line ? `${line} ${word}` : word;
    if (ctx.measureText(test).width > maxWidth) {
      ctx.fillText(line, x, cursor);
      line = word;
      cursor += lineHeight;
    } else {
      line = test;
    }
  }
  if (line) ctx.fillText(line, x, cursor);
}
