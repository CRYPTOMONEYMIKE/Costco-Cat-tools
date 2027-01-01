import { AFFILIATION, DISCLAIMER, SITE } from "./copyRules";
import { clipText, formatReceiptTimestamp, shortenCa } from "./format";
import { topMetrics } from "./scoring";
import type { RadarCard, Verdict } from "./types";

export const PNG_WIDTH = 1200;
export const PNG_HEIGHT = 675;
export const REVOKE_OBJECT_URL_DELAY_MS = 5000;

function verdictColor(verdict: Verdict): string {
  if (verdict === "LOW RISK SIGNALS") return "#3fd17a";
  if (verdict === "CAUTION") return "#ffbf3c";
  return "#ff4d5e";
}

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
      while (ctx.measureText(current).width > maxWidth && current.length > 1) {
        let cut = current.length - 1;
        while (cut > 1 && ctx.measureText(current.slice(0, cut)).width > maxWidth) cut -= 1;
        lines.push(current.slice(0, cut));
        current = current.slice(cut);
      }
    }
  }
  if (current) lines.push(current);
  return lines;
}

function fillClipped(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  maxWidth: number,
) {
  ctx.fillText(text, x, y, maxWidth);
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

export async function renderReceiptPng(card: RadarCard): Promise<Blob> {
  if (typeof document !== "undefined" && document.fonts?.ready) {
    await document.fonts.ready;
  }

  const canvas = document.createElement("canvas");
  canvas.width = PNG_WIDTH;
  canvas.height = PNG_HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas is not available in this browser.");

  ctx.fillStyle = "#0b0d12";
  ctx.fillRect(0, 0, PNG_WIDTH, PNG_HEIGHT);
  ctx.fillStyle = "#e31837";
  ctx.fillRect(0, 0, 16, PNG_HEIGHT);
  ctx.fillStyle = "#005daa";
  ctx.fillRect(PNG_WIDTH - 16, 0, 16, PNG_HEIGHT);

  const pad = 48;
  const maxText = PNG_WIDTH - pad * 2 - 280;

  ctx.fillStyle = "#f5c451";
  ctx.font = '700 22px "Segoe UI", sans-serif';
  fillClipped(ctx, "COSTCO CAT  ·  LAUNCH RADAR", pad, 56, maxText);

  ctx.fillStyle = "#eef3f8";
  ctx.font = '700 44px "Segoe UI", sans-serif';
  fillClipped(ctx, `${clipText(card.name, 28)}  $${clipText(card.symbol, 12)}`, pad, 112, maxText);

  ctx.fillStyle = "#9aa6b5";
  ctx.font = '500 22px ui-monospace, monospace';
  fillClipped(ctx, `CA  ${shortenCa(card.mint, 6)}`, pad, 148, maxText);

  ctx.fillStyle = "#9aa6b5";
  ctx.font = '500 18px "Segoe UI", sans-serif';
  fillClipped(ctx, formatReceiptTimestamp(card.fetchedAt), pad, 176, maxText);

  if (card.source === "demo") {
    roundRect(ctx, pad, 190, 210, 36, 16);
    ctx.fillStyle = "#3a2d0d";
    ctx.fill();
    ctx.fillStyle = "#ffbf3c";
    ctx.font = '700 16px "Segoe UI", sans-serif';
    fillClipped(ctx, "FICTIONAL DEMO", pad + 16, 214, 180);
  }

  const badgeX = PNG_WIDTH - 300;
  const badgeY = 48;
  roundRect(ctx, badgeX, badgeY, 236, 168, 20);
  ctx.fillStyle = "#141824";
  ctx.fill();
  ctx.fillStyle = verdictColor(card.verdict);
  ctx.font = '800 64px "Segoe UI", sans-serif';
  fillClipped(ctx, String(card.score), badgeX + 24, badgeY + 84, 120);
  ctx.fillStyle = "#eef3f8";
  ctx.font = '600 22px "Segoe UI", sans-serif';
  fillClipped(ctx, "/100", badgeX + 130, badgeY + 80, 80);
  ctx.fillStyle = verdictColor(card.verdict);
  ctx.font = '700 16px "Segoe UI", sans-serif';
  fillClipped(ctx, card.verdict, badgeX + 24, badgeY + 128, 190);

  const metrics = topMetrics(card);
  metrics.forEach((metric, index) => {
    const x = pad + (index % 4) * 270;
    const y = 250;
    roundRect(ctx, x, y, 254, 110, 16);
    ctx.fillStyle = "#141824";
    ctx.fill();
    ctx.fillStyle = "#9aa6b5";
    ctx.font = '600 16px "Segoe UI", sans-serif';
    fillClipped(ctx, metric.label, x + 16, y + 36, 220);
    ctx.fillStyle = "#eef3f8";
    ctx.font = '700 28px "Segoe UI", sans-serif';
    fillClipped(ctx, metric.value, x + 16, y + 76, 220);
  });

  ctx.fillStyle = "#d5deea";
  ctx.font = '500 22px "Segoe UI", sans-serif';
  wrapText(ctx, card.takeaway, PNG_WIDTH - pad * 2)
    .slice(0, 3)
    .forEach((line, index) => {
      fillClipped(ctx, line, pad, 410 + index * 30, PNG_WIDTH - pad * 2);
    });

  ctx.fillStyle = "#9aa6b5";
  ctx.font = '500 18px "Segoe UI", sans-serif';
  fillClipped(ctx, SITE, pad, PNG_HEIGHT - 78, 400);
  ctx.fillStyle = "#f5c451";
  fillClipped(ctx, DISCLAIMER, pad, PNG_HEIGHT - 50, 520);
  ctx.fillStyle = "#9aa6b5";
  fillClipped(ctx, AFFILIATION, pad, PNG_HEIGHT - 24, 620);

  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
  if (!blob) throw new Error("Could not create the PNG receipt.");
  return blob;
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), REVOKE_OBJECT_URL_DELAY_MS);
}
