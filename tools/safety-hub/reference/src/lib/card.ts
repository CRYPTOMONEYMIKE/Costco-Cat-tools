import type { QuickCheckResult } from "./quickcheck";
import { ellipsize, wrapCardLines } from "./cardtext";

export function drawSafetyCard(result: QuickCheckResult): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = 1200;
  canvas.height = 675;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas is not available");

  ctx.fillStyle = "#0b0d12";
  ctx.fillRect(0, 0, 1200, 675);
  ctx.fillStyle = "#e31837";
  ctx.fillRect(0, 0, 1200, 12);
  ctx.fillStyle = "#005daa";
  ctx.fillRect(0, 663, 1200, 12);

  ctx.fillStyle = "#f5c451";
  ctx.font = "700 28px system-ui, sans-serif";
  ctx.fillText("COSTCO CAT SAFETY HUB", 56, 64);

  if (result.fictionalDemo) {
    ctx.fillStyle = "#3b2a08";
    roundRect(ctx, 860, 36, 284, 40, 20);
    ctx.fill();
    ctx.fillStyle = "#ffbf3c";
    ctx.font = "700 18px system-ui, sans-serif";
    ctx.fillText("FICTIONAL DEMO", 910, 63);
  }

  const verdictColor =
    result.verdict === "STOP" ? "#ff4d5e" : result.verdict === "CAUTION" ? "#ffbf3c" : "#3fd17a";
  ctx.fillStyle = verdictColor;
  ctx.font = "800 54px system-ui, sans-serif";
  ctx.fillText(result.verdict, 56, 140);

  ctx.fillStyle = "#9da7b3";
  ctx.font = "500 22px system-ui, sans-serif";
  ctx.fillText(result.checkedAt, 56, 178);
  ctx.fillText(result.detected.label, 56, 210);

  ctx.fillStyle = "#e6edf3";
  ctx.font = "600 26px ui-monospace, monospace";
  const shown = ellipsize(result.displayValue, 64);
  ctx.fillText(shown, 56, 262);

  ctx.font = "500 26px system-ui, sans-serif";
  const summaryLines = wrapCardLines(result.kidSummary, 78, 3);
  summaryLines.forEach((line, index) => {
    ctx.fillText(line, 56, 320 + index * 36);
  });

  ctx.fillStyle = "#c9d1d9";
  ctx.font = "500 22px system-ui, sans-serif";
  result.bullets.slice(0, 4).forEach((bullet, index) => {
    const line = wrapCardLines(bullet, 88, 1)[0] ?? ellipsize(bullet, 88);
    ctx.fillText(`• ${line}`, 56, 450 + index * 32);
  });

  ctx.fillStyle = "#9da7b3";
  ctx.font = "600 20px system-ui, sans-serif";
  ctx.fillText("NFA · Research aid only", 56, 630);
  ctx.fillText("Local check · no wallet connect", 760, 630);

  return canvas;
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

export async function exportSafetyCardPng(result: QuickCheckResult): Promise<Blob> {
  const canvas = drawSafetyCard(result);
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
  if (!blob) throw new Error("PNG export failed");
  return blob;
}
