import { buildVerdictCardModel } from "./verdict";
import type { FeeReport } from "./scan";

function wrapText(
  ctx: CanvasRenderingContext2D,
  text: string,
  maxWidth: number,
): string[] {
  const words = text.split(" ");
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

export function drawVerdictCard(
  canvas: HTMLCanvasElement,
  report: FeeReport,
): void {
  const model = buildVerdictCardModel(report);
  canvas.width = 1200;
  canvas.height = 630;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    throw new Error("Could not draw the verdict card.");
  }

  ctx.fillStyle = "#1a120c";
  ctx.fillRect(0, 0, 1200, 630);

  ctx.fillStyle = "#2a1c12";
  ctx.fillRect(36, 36, 1128, 558);

  ctx.fillStyle = "#e8b86d";
  ctx.fillRect(36, 36, 12, 558);

  ctx.fillStyle = "#e8b86d";
  ctx.font = "600 22px Georgia, serif";
  ctx.fillText(model.eyebrow, 78, 88);

  ctx.fillStyle = "#f6efe4";
  ctx.font = "700 42px Georgia, serif";
  ctx.fillText(model.title, 78, 146);

  ctx.fillStyle = "#d9c4a4";
  ctx.font = "500 26px Georgia, serif";
  ctx.fillText(model.tokenLine, 78, 190, 1040);
  ctx.fillText(model.mintLine, 78, 222, 1040);

  ctx.fillStyle = "#f3d7a1";
  ctx.font = "700 32px Georgia, serif";
  const headlineLines = wrapText(ctx, model.headline, 1040);
  let y = 250;
  for (const line of headlineLines) {
    ctx.fillText(line, 78, y);
    y += 40;
  }

  ctx.fillStyle = "#f6efe4";
  ctx.font = "500 26px ui-monospace, SFMono-Regular, Menlo, monospace";
  const visibleLines = model.detailLines.slice(0, 4);
  for (const line of visibleLines) {
    ctx.fillText(line, 78, y, 1040);
    y += 36;
  }
  if (model.detailLines.length > 4) {
    ctx.fillText(`+${model.detailLines.length - 4} more`, 78, y, 1040);
    y += 36;
  }

  ctx.fillStyle = "#d9c4a4";
  ctx.font = "500 24px Georgia, serif";
  ctx.fillText(model.vaultLine, 78, Math.min(y + 16, 500), 1040);

  if (model.warning) {
    ctx.fillStyle = report.adminRevoked ? "#9dce86" : "#e0a14a";
    ctx.font = "600 22px Georgia, serif";
    ctx.fillText(model.warning, 78, 536, 1040);
  }

  ctx.fillStyle = "#b89a74";
  ctx.font = "500 18px Georgia, serif";
  ctx.fillText(model.footer, 78, 568, 1040);
}

export function sanitizeDownloadSymbol(symbol: string | null): string {
  const cleaned = (symbol ?? "coin")
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/gi, "-")
    .replace(/^-+|-+$/g, "");
  return cleaned || "coin";
}

export function downloadVerdictCard(report: FeeReport): Promise<void> {
  const canvas = document.createElement("canvas");
  drawVerdictCard(canvas, report);

  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) {
        reject(new Error("Could not make the verdict card PNG."));
        return;
      }
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      const symbol = sanitizeDownloadSymbol(report.tokenSymbol);
      link.href = url;
      link.download = `fee-trail-${symbol}-verdict.png`;
      link.rel = "noopener";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      resolve();
    }, "image/png");
  });
}
