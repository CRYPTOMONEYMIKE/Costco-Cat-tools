import { buildReceiptCardModel, type ReceiptCardModel } from "./share";
import type { CaseStudy } from "./types";

function wrapText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
  const words = text.split(/\s+/).filter(Boolean);
  const lines: string[] = [];
  let current = "";

  for (const word of words) {
    const next = current ? `${current} ${word}` : word;
    if (ctx.measureText(next).width <= maxWidth) {
      current = next;
    } else {
      if (current) {
        lines.push(current);
      }
      current = word;
    }
  }

  if (current) {
    lines.push(current);
  }

  return lines.slice(0, 2);
}

function severityColor(severity: string): string {
  if (severity === "Critical") return "#ff4d5e";
  if (severity === "High") return "#ffbf3c";
  return "#79b8ff";
}

export function drawReceiptCard(ctx: CanvasRenderingContext2D, model: ReceiptCardModel): void {
  const { width, height } = model;

  ctx.fillStyle = "#0d1117";
  ctx.fillRect(0, 0, width, height);

  const header = ctx.createLinearGradient(0, 0, width, 0);
  header.addColorStop(0, "#e31837");
  header.addColorStop(0.55, "#8c1024");
  header.addColorStop(1, "#005daa");
  ctx.fillStyle = header;
  ctx.fillRect(0, 0, width, 92);

  ctx.fillStyle = "#ffffff";
  ctx.font = "700 28px system-ui, Segoe UI, sans-serif";
  ctx.fillText(model.brand, 48, 56);

  ctx.fillStyle = "#161b22";
  ctx.fillRect(36, 116, width - 72, height - 168);
  ctx.strokeStyle = "#30363d";
  ctx.lineWidth = 2;
  ctx.strokeRect(36, 116, width - 72, height - 168);

  ctx.fillStyle = "#e31837";
  ctx.font = "700 18px system-ui, Segoe UI, sans-serif";
  ctx.fillText(model.badge, 64, 158);

  ctx.fillStyle = "#e6edf3";
  ctx.font = "800 40px system-ui, Segoe UI, sans-serif";
  const titleLines = wrapText(ctx, model.title, 860);
  titleLines.forEach((line, index) => {
    ctx.fillText(line, 64, 214 + index * 46);
  });

  const metaY = titleLines.length > 1 ? 292 : 258;
  ctx.font = "700 22px system-ui, Segoe UI, sans-serif";
  ctx.fillStyle = severityColor(model.severity);
  ctx.fillText(model.severity.toUpperCase(), 64, metaY);
  ctx.fillStyle = "#9da7b3";
  ctx.fillText(`  ·  ${model.chain}  ·  ${model.ticker}`, 64 + ctx.measureText(model.severity.toUpperCase()).width, metaY);

  ctx.fillStyle = "#e6edf3";
  ctx.font = "700 22px system-ui, Segoe UI, sans-serif";
  ctx.fillText("Top red flags", 64, metaY + 52);

  ctx.font = "500 22px system-ui, Segoe UI, sans-serif";
  model.flags.forEach((flag, index) => {
    const y = metaY + 96 + index * 58;
    ctx.fillStyle = "#e31837";
    ctx.fillRect(64, y - 18, 8, 28);
    ctx.fillStyle = "#e6edf3";
    const lines = wrapText(ctx, flag, 980);
    lines.forEach((line, lineIndex) => {
      ctx.fillText(line, 88, y + lineIndex * 26);
    });
  });

  ctx.fillStyle = "#161b22";
  ctx.fillRect(0, height - 52, width, 52);
  ctx.fillStyle = "#ffbf3c";
  ctx.font = "700 18px system-ui, Segoe UI, sans-serif";
  ctx.fillText(model.nfa, 48, height - 20);
  ctx.fillStyle = "#9da7b3";
  ctx.textAlign = "right";
  ctx.fillText(model.site, width - 48, height - 20);
  ctx.textAlign = "left";
}

export async function exportReceiptPng(study: CaseStudy): Promise<Blob> {
  const model = buildReceiptCardModel(study);
  const canvas = document.createElement("canvas");
  canvas.width = model.width;
  canvas.height = model.height;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    throw new Error("Canvas is unavailable");
  }

  drawReceiptCard(ctx, model);

  const blob = await new Promise<Blob | null>((resolve) => {
    canvas.toBlob(resolve, "image/png");
  });

  if (!blob) {
    throw new Error("PNG export failed");
  }

  return blob;
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.rel = "noopener";
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
