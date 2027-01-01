import { APP_NAME, NFA_FOOTER, REVOKE_OBJECT_URL_DELAY_MS } from "./constants";
import { formatPct } from "./score";
import { formatUtcStamp } from "./summaryText";
import type { PortfolioScanResult } from "./types";

export const CARD_WIDTH = 1200;
export const CARD_HEIGHT = 675;

function gradeColor(grade: PortfolioScanResult["grade"]): string {
  if (grade === "A" || grade === "B") return "#1f8a4c";
  if (grade === "C") return "#c48a12";
  return "#c62828";
}

export function drawLivesCard(canvas: HTMLCanvasElement, result: PortfolioScanResult): void {
  canvas.width = CARD_WIDTH;
  canvas.height = CARD_HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas is not available.");

  ctx.fillStyle = "#0b1f3a";
  ctx.fillRect(0, 0, CARD_WIDTH, CARD_HEIGHT);
  ctx.fillStyle = "#e31837";
  ctx.fillRect(0, 0, 18, CARD_HEIGHT);
  ctx.fillStyle = "#f4efe4";
  ctx.fillRect(18, 0, CARD_WIDTH - 18, CARD_HEIGHT);

  ctx.fillStyle = "#0b1f3a";
  ctx.font = "700 28px Georgia, serif";
  ctx.fillText("COSTCO CAT", 56, 64);
  ctx.font = "600 22px Trebuchet MS, sans-serif";
  ctx.fillText("Portfolio Rug-Exposure Scan", 56, 96);

  ctx.fillStyle = "#5c6b7a";
  ctx.font = "16px Trebuchet MS, sans-serif";
  const who =
    result.source === "demo"
      ? `Demo · ${result.presetName ?? "portfolio"}`
      : `Wallet · ${(result.wallet ?? "").slice(0, 4)}…${(result.wallet ?? "").slice(-4)}`;
  ctx.fillText(who, 56, 128);

  ctx.fillStyle = gradeColor(result.grade);
  ctx.beginPath();
  ctx.arc(1040, 118, 62, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#fff";
  ctx.font = "700 54px Georgia, serif";
  ctx.textAlign = "center";
  ctx.fillText(result.grade, 1040, 136);
  ctx.textAlign = "left";

  ctx.fillStyle = "#0b1f3a";
  ctx.font = "700 64px Georgia, serif";
  ctx.fillText(`${result.livesLeft} / 9 Lives Left`, 56, 230);

  ctx.font = "22px Trebuchet MS, sans-serif";
  ctx.fillStyle = "#24364d";
  ctx.fillText(`Wallet Health Grade ${result.grade}`, 56, 274);
  ctx.fillText(`Value at risk: ${formatPct(result.valueAtRiskPct)}`, 56, 310);
  ctx.fillText(
    `Safe ${formatPct(result.exposure.safePct)}   Caution ${formatPct(result.exposure.cautionPct)}   High-risk ${formatPct(result.exposure.highPct)}`,
    56,
    346,
  );

  ctx.fillStyle = "#0b1f3a";
  ctx.font = "700 22px Trebuchet MS, sans-serif";
  ctx.fillText("Top risk flags", 56, 404);
  ctx.font = "20px Trebuchet MS, sans-serif";
  const flags = result.topFlags.length ? result.topFlags : ["No high-priority flags"];
  flags.slice(0, 3).forEach((flag, index) => {
    ctx.fillText(`• ${flag}`, 56, 440 + index * 32);
  });

  ctx.fillStyle = "#5c6b7a";
  ctx.font = "16px Trebuchet MS, sans-serif";
  ctx.fillText(formatUtcStamp(result.scannedAt), 56, 600);
  ctx.fillText(NFA_FOOTER, 56, 628);
  ctx.fillText(APP_NAME, 56, 656);
}

export async function exportLivesCard(result: PortfolioScanResult): Promise<void> {
  const canvas = document.createElement("canvas");
  drawLivesCard(canvas, result);
  const blob = await new Promise<Blob>((resolve, reject) => {
    canvas.toBlob((value) => {
      if (value) resolve(value);
      else reject(new Error("PNG export failed."));
    }, "image/png");
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  const stamp = formatUtcStamp(result.scannedAt).replace(/[^\d]/g, "").slice(0, 12);
  link.href = url;
  link.download = `lives-left-${result.grade}-${stamp}.png`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), REVOKE_OBJECT_URL_DELAY_MS);
}
