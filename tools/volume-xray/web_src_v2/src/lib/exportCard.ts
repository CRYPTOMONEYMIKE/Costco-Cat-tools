import { formatPct, formatRatio, formatScore } from "./format";
import type { AnalysisResult } from "./types";

function verdictColors(verdict: AnalysisResult["verdict"]): { fill: string; text: string } {
  if (verdict === "organic") return { fill: "#1f8a4c", text: "#eafff2" };
  if (verdict === "mixed") return { fill: "#c98412", text: "#fff6e0" };
  if (verdict === "wash") return { fill: "#c81e3a", text: "#ffe8ec" };
  return { fill: "#3d4a63", text: "#e8eefc" };
}

export async function renderVerdictCard(result: AnalysisResult): Promise<Blob> {
  const canvas = document.createElement("canvas");
  canvas.width = 1200;
  canvas.height = 630;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas is not available.");

  ctx.fillStyle = "#0b0d12";
  ctx.fillRect(0, 0, 1200, 630);

  ctx.fillStyle = "#e31837";
  ctx.fillRect(0, 0, 1200, 18);
  ctx.fillStyle = "#005daa";
  ctx.fillRect(0, 612, 1200, 18);

  ctx.fillStyle = "#f4a261";
  ctx.beginPath();
  ctx.arc(78, 78, 34, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#0b0d12";
  ctx.beginPath();
  ctx.arc(66, 72, 5, 0, Math.PI * 2);
  ctx.arc(90, 72, 5, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#e31837";
  ctx.beginPath();
  ctx.moveTo(48, 58);
  ctx.lineTo(58, 32);
  ctx.lineTo(72, 56);
  ctx.closePath();
  ctx.moveTo(108, 58);
  ctx.lineTo(98, 32);
  ctx.lineTo(84, 56);
  ctx.closePath();
  ctx.fill();

  ctx.fillStyle = "#f4f1ea";
  ctx.font = "700 28px Georgia, serif";
  ctx.fillText("Costco Cat Volume X-Ray", 130, 72);
  ctx.font = "500 18px ui-sans-serif, system-ui, sans-serif";
  ctx.fillStyle = "#c9d2e3";
  ctx.fillText("100% Read-Only  •  No Wallet Needed", 130, 100);

  ctx.fillStyle = "#f4f1ea";
  ctx.font = "800 64px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText(result.tokenLabel.slice(0, 12), 56, 200);

  ctx.font = "600 22px ui-sans-serif, system-ui, sans-serif";
  ctx.fillStyle = "#9fb0c9";
  const addr = result.source === "scenario"
    ? "Built-in scenario tape"
    : result.tokenAddress
      ? `${result.tokenAddress.slice(0, 8)}…${result.tokenAddress.slice(-6)}`
      : "Live scan";
  ctx.fillText(addr, 56, 234);

  const colors = verdictColors(result.verdict);
  ctx.fillStyle = colors.fill;
  roundRect(ctx, 56, 262, 520, 64, 14);
  ctx.fill();
  ctx.fillStyle = colors.text;
  ctx.font = "800 28px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText(result.verdictLabel, 78, 304);

  ctx.fillStyle = "#141824";
  roundRect(ctx, 760, 150, 380, 220, 18);
  ctx.fill();
  ctx.fillStyle = "#9fb0c9";
  ctx.font = "600 18px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText("ORGANIC SCORE", 792, 196);
  ctx.fillStyle = "#f4f1ea";
  ctx.font = "800 92px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText(result.verdict === "insufficient" ? "—" : formatScore(result.organicScore), 792, 292);
  ctx.font = "600 22px ui-sans-serif, system-ui, sans-serif";
  ctx.fillStyle = "#c9d2e3";
  ctx.fillText("/ 100", 980, 292);

  ctx.fillStyle = "#f4f1ea";
  ctx.font = "600 22px ui-sans-serif, system-ui, sans-serif";
  wrapText(ctx, result.plainEnglish, 56, 368, 1088, 28, 4);

  ctx.font = "500 18px ui-sans-serif, system-ui, sans-serif";
  ctx.fillStyle = "#c9d2e3";
  const findings = result.findings.slice(0, 3);
  findings.forEach((finding, i) => {
    ctx.fillText(`• ${finding}`.slice(0, 108), 56, 500 + i * 26);
  });

  ctx.fillStyle = "#9fb0c9";
  ctx.font = "600 16px ui-sans-serif, system-ui, sans-serif";
  ctx.fillText("costcocat.com   ·   volume-xray.apps.grok.bot", 56, 592);
  ctx.fillText(
    `${result.uniqueWallets} wallets  ·  ${formatPct(result.topWalletTradeShare)} top wallet  ·  ${formatRatio(result.volLiqRatio)} vol/liq`,
    620,
    592,
  );

  return await new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) reject(new Error("Could not export PNG."));
      else resolve(blob);
    }, "image/png");
  });
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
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

function wrapText(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  maxWidth: number,
  lineHeight: number,
  maxLines: number,
): void {
  const words = text.split(/\s+/);
  let line = "";
  let lineCount = 0;
  for (const word of words) {
    const test = line ? `${line} ${word}` : word;
    if (ctx.measureText(test).width > maxWidth) {
      ctx.fillText(line, x, y + lineCount * lineHeight);
      line = word;
      lineCount += 1;
      if (lineCount >= maxLines - 1) break;
    } else {
      line = test;
    }
  }
  if (lineCount < maxLines) {
    const clipped = lineCount === maxLines - 1 && words.length > 0 && ctx.measureText(line).width > maxWidth
      ? `${line.slice(0, Math.max(0, line.length - 1))}…`
      : line;
    ctx.fillText(clipped, x, y + lineCount * lineHeight);
  }
}
