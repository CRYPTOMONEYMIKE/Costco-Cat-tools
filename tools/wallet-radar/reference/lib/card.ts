import { shortenAddress } from "./detect";
import type { ScanResult } from "./types";

export const CARD_WIDTH = 1200;
export const CARD_HEIGHT = 675;

export function formatScanTimestamp(date: Date = new Date()): string {
  const iso = date.toISOString();
  const offsetMinutes = -date.getTimezoneOffset();
  const sign = offsetMinutes >= 0 ? "+" : "-";
  const abs = Math.abs(offsetMinutes);
  const hours = String(Math.floor(abs / 60)).padStart(2, "0");
  const minutes = String(abs % 60).padStart(2, "0");
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  return `Scanned: ${iso.replace("T", " ").replace(/\.\d+Z$/, "")} UTC${sign}${hours}:${minutes} (${zone})`;
}

export function drawHealthCard(
  canvas: HTMLCanvasElement,
  result: ScanResult,
  scannedAt: Date = new Date(),
): void {
  canvas.width = CARD_WIDTH;
  canvas.height = CARD_HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas is not available");

  ctx.fillStyle = "#0b0d12";
  ctx.fillRect(0, 0, CARD_WIDTH, CARD_HEIGHT);

  ctx.fillStyle = "#e31837";
  ctx.fillRect(0, 0, 18, CARD_HEIGHT);

  ctx.fillStyle = "#f5c518";
  ctx.fillRect(18, 0, 8, CARD_HEIGHT);

  ctx.fillStyle = "#f4f1ea";
  ctx.font = "700 28px sans-serif";
  ctx.fillText("COSTCO CAT  ·  WALLET RADAR", 64, 78);

  ctx.fillStyle = "#9aa3b5";
  ctx.font = "500 22px sans-serif";
  ctx.fillText("Read-only approval & drainer check", 64, 114);

  if (result.source === "demo") {
    ctx.fillStyle = "#f5c518";
    ctx.font = "700 22px sans-serif";
    ctx.fillText("FICTIONAL DEMO", 860, 78);
    ctx.fillStyle = "#9aa3b5";
    ctx.font = "500 18px sans-serif";
    ctx.fillText(formatScanTimestamp(scannedAt), 64, 148);
  }

  ctx.fillStyle = "#ffffff";
  ctx.font = "700 64px sans-serif";
  ctx.fillText(`Grade ${result.grade}`, 64, 230);

  ctx.fillStyle = "#f5c518";
  ctx.font = "700 42px sans-serif";
  ctx.fillText(`${result.score} / 100`, 64, 286);

  ctx.fillStyle = "#d7dbe6";
  ctx.font = "500 28px sans-serif";
  ctx.fillText(`${shortenAddress(result.address)}   ·   ${result.chainLabel}`, 64, 360);

  const riskyLabel =
    result.chainKind === "solana"
      ? `Risky delegates / traps: ${result.riskyDelegateCount}`
      : `Risky approvals: ${result.riskyApprovalCount}`;
  ctx.fillText(riskyLabel, 64, 410);

  ctx.fillStyle = result.findings.length === 0 ? "#7ddea0" : "#ff8a80";
  ctx.font = "600 26px sans-serif";
  ctx.fillText(
    result.findings.length === 0 ? "No risky delegates/approvals found" : "Review the findings before you sign anything",
    64,
    460,
  );

  ctx.fillStyle = "#9aa3b5";
  ctx.font = "500 22px sans-serif";
  ctx.fillText("costcocat.com", 64, 572);
  ctx.fillText("NFA · Read-only research aid", 64, 604);

  ctx.strokeStyle = "#2a3142";
  ctx.lineWidth = 2;
  ctx.strokeRect(40, 40, CARD_WIDTH - 70, CARD_HEIGHT - 80);
}

export function canvasToPngBlob(canvas: HTMLCanvasElement): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) reject(new Error("Could not export PNG"));
      else resolve(blob);
    }, "image/png");
  });
}
