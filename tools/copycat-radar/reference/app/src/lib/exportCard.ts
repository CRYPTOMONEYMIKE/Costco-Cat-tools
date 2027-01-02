import type { ScanResult } from "../types";
import { filenameStamp, formatRiskScore, formatTimestamp, formatUsd, shortAddr } from "./format";

function wrapText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
  const words = text.split(/\s+/);
  const lines: string[] = [];
  let current = "";
  for (const word of words) {
    const next = current ? `${current} ${word}` : word;
    if (ctx.measureText(next).width <= maxWidth) {
      current = next;
    } else {
      if (current) lines.push(current);
      current = word;
    }
  }
  if (current) lines.push(current);
  return lines;
}

export function drawRadarCard(canvas: HTMLCanvasElement, result: ScanResult): void {
  canvas.width = 1200;
  canvas.height = 675;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas is not available in this browser.");

  ctx.fillStyle = "#07090d";
  ctx.fillRect(0, 0, 1200, 675);

  ctx.fillStyle = "#121821";
  roundRect(ctx, 28, 28, 1144, 619, 28);
  ctx.fill();

  ctx.strokeStyle = "#f5c542";
  ctx.lineWidth = 3;
  roundRect(ctx, 28, 28, 1144, 619, 28);
  ctx.stroke();

  ctx.fillStyle = "#f5c542";
  ctx.font = "700 28px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText("COSTCO CAT RADAR", 64, 86);
  ctx.fillStyle = "#9fb0c3";
  ctx.font = "500 20px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText("costcocat.com", 64, 118);

  ctx.fillStyle = "#e8eef6";
  ctx.font = "700 36px ui-sans-serif, system-ui, sans-serif";
  const search = result.query.display || result.query.normalized || "Scan";
  ctx.fillText(search.slice(0, 42), 64, 176);

  ctx.fillStyle = result.verdict === "clean" || result.verdict === "official" ? "#3dd68c" : "#ff8a6a";
  ctx.font = "700 26px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText(result.headline.slice(0, 48), 64, 220);

  ctx.fillStyle = "#d5deea";
  ctx.font = "500 22px ui-sans-serif, system-ui, sans-serif";
  const body = wrapText(ctx, result.plainEnglish, 760).slice(0, 5);
  body.forEach((line, index) => ctx.fillText(line, 64, 268 + index * 32));

  ctx.fillStyle = "#1b2430";
  roundRect(ctx, 860, 150, 270, 300, 20);
  ctx.fill();
  ctx.fillStyle = "#9fb0c3";
  ctx.font = "600 16px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText("CLONE COUNT", 884, 186);
  ctx.fillStyle = "#f5c542";
  ctx.font = "800 64px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText(String(result.cloneCount), 884, 258);
  ctx.fillStyle = "#d5deea";
  ctx.font = "500 15px ui-sans-serif, system-ui, sans-serif";
  const mintLine = result.original ? shortAddr(result.original.mint, 6) : "no mint";
  ctx.fillText(mintLine, 884, 300);
  const liq = result.original ? formatUsd(result.original.liquidityUsd) : "n/a";
  ctx.fillText(`LP ${liq}`, 884, 326);
  const risk = formatRiskScore(result.original?.rug?.scoreNormalised);
  ctx.fillText(`Risk ${risk}`, 884, 352);
  const creator = result.original?.rug?.creator ? shortAddr(result.original.rug.creator, 5) : "unknown";
  ctx.fillText(`Creator ${creator}`, 884, 378);

  ctx.fillStyle = "#9fb0c3";
  ctx.font = "500 18px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText(`Scanned ${formatTimestamp(result.scannedAt)}`, 64, 560);
  if (result.fictional) {
    ctx.fillStyle = "#f5c542";
    ctx.fillText("FICTIONAL DEMO DATA", 64, 590);
  }

  ctx.fillStyle = "#f5c542";
  ctx.font = "700 20px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText("NFA · Paper research aid only", 64, 628);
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

export async function downloadRadarPng(result: ScanResult): Promise<Blob> {
  const canvas = document.createElement("canvas");
  drawRadarCard(canvas, result);
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
  if (!blob) throw new Error("Could not create the PNG card.");
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  const stamp = filenameStamp(result.scannedAt);
  link.href = url;
  link.download = `costcocat-radar-${stamp}.png`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
  return blob;
}
