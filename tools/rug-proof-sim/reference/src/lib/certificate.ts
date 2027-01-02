import type { CertificateData } from "../types";
import { CERT_HEIGHT, CERT_WIDTH } from "../types";
import { sanitizeHandle } from "./sanitize";
import { rankForScore } from "./scoring";

export function normalizeCertificateData(input: CertificateData): CertificateData {
  const score = Number.isFinite(input.score) ? Math.max(0, Math.min(input.total, Math.floor(input.score))) : 0;
  return {
    handle: sanitizeHandle(input.handle),
    score,
    total: input.total,
    rank: input.rank || rankForScore(score, input.total),
    completedOn: input.completedOn,
  };
}

function rankColor(rank: CertificateData["rank"]): string {
  if (rank === "Rug-Proof Legend") return "#3fd17a";
  if (rank === "Sharp Scout") return "#ffbf3c";
  return "#ff4d5e";
}

export function drawCertificate(
  ctx: CanvasRenderingContext2D,
  raw: CertificateData,
): void {
  const data = normalizeCertificateData(raw);
  const { width, height } = ctx.canvas;

  ctx.clearRect(0, 0, width, height);

  const bg = ctx.createLinearGradient(0, 0, width, height);
  bg.addColorStop(0, "#0d1117");
  bg.addColorStop(1, "#121820");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, width, height);

  const header = ctx.createLinearGradient(0, 0, width, 0);
  header.addColorStop(0, "#e31837");
  header.addColorStop(0.55, "#8c1024");
  header.addColorStop(1, "#005daa");
  ctx.fillStyle = header;
  ctx.fillRect(0, 0, width, 92);

  ctx.fillStyle = "#ffffff";
  ctx.font = "700 28px system-ui, sans-serif";
  ctx.fillText("COSTCO CAT  ·  RUG-PROOF SIMULATOR", 48, 56);

  ctx.strokeStyle = "#30363d";
  ctx.lineWidth = 3;
  ctx.strokeRect(24, 116, width - 48, height - 148);

  ctx.fillStyle = "#9da7b3";
  ctx.font = "600 18px system-ui, sans-serif";
  ctx.fillText("CERTIFICATE OF COMPLETION", 56, 156);

  ctx.fillStyle = "#e6edf3";
  ctx.font = "800 40px system-ui, sans-serif";
  ctx.fillText("Costco Cat Certified Rug-Proof", 56, 214);

  ctx.fillStyle = "#9da7b3";
  ctx.font = "500 22px system-ui, sans-serif";
  ctx.fillText("Awarded to", 56, 268);

  ctx.fillStyle = "#ffffff";
  ctx.font = "800 40px system-ui, sans-serif";
  ctx.fillText(data.handle, 56, 318, 880);

  ctx.fillStyle = "#161b22";
  roundRect(ctx, 56, 352, 250, 118, 16);
  ctx.fill();
  ctx.strokeStyle = "#30363d";
  ctx.lineWidth = 2;
  roundRect(ctx, 56, 352, 250, 118, 16);
  ctx.stroke();

  ctx.fillStyle = "#9da7b3";
  ctx.font = "600 16px system-ui, sans-serif";
  ctx.fillText("FIRST-TRY SCORE", 76, 386);
  ctx.fillStyle = "#e6edf3";
  ctx.font = "800 42px system-ui, sans-serif";
  ctx.fillText(`${data.score} / ${data.total}`, 76, 440);

  ctx.fillStyle = "#161b22";
  roundRect(ctx, 328, 352, 420, 118, 16);
  ctx.fill();
  ctx.strokeStyle = rankColor(data.rank);
  ctx.lineWidth = 2;
  roundRect(ctx, 328, 352, 420, 118, 16);
  ctx.stroke();

  ctx.fillStyle = "#9da7b3";
  ctx.font = "600 16px system-ui, sans-serif";
  ctx.fillText("RANK", 348, 386);
  ctx.fillStyle = rankColor(data.rank);
  ctx.font = "800 32px system-ui, sans-serif";
  ctx.fillText(data.rank, 348, 436);

  ctx.fillStyle = "#9da7b3";
  ctx.font = "500 20px system-ui, sans-serif";
  ctx.fillText(`Completed ${data.completedOn}`, 56, 512);

  ctx.fillStyle = "#ffbf3c";
  ctx.font = "700 18px system-ui, sans-serif";
  ctx.fillText("EDUCATIONAL SIMULATION", 56, 546);

  ctx.fillStyle = "#9da7b3";
  ctx.font = "600 18px system-ui, sans-serif";
  ctx.fillText("NFA · Research aid only", 56, 574);
  ctx.fillText("costcocat.com", 56, 602);
  ctx.fillText("Not affiliated with Costco Wholesale.", 56, 630);

  ctx.fillStyle = "#1f2630";
  ctx.beginPath();
  ctx.arc(1048, 430, 78, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = "#e31837";
  ctx.lineWidth = 6;
  ctx.stroke();
  ctx.fillStyle = "#e6edf3";
  ctx.font = "700 22px system-ui, sans-serif";
  ctx.textAlign = "center";
  ctx.fillText(String(data.total), 1048, 424);
  ctx.font = "600 14px system-ui, sans-serif";
  ctx.fillText("MISSIONS", 1048, 448);
  ctx.textAlign = "left";
}

function roundRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
): void {
  const radius = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.arcTo(x + w, y, x + w, y + h, radius);
  ctx.arcTo(x + w, y + h, x, y + h, radius);
  ctx.arcTo(x, y + h, x, y, radius);
  ctx.arcTo(x, y, x + w, y, radius);
  ctx.closePath();
}

export function createCertificateCanvas(data: CertificateData): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = CERT_WIDTH;
  canvas.height = CERT_HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    throw new Error("Canvas is not available");
  }
  drawCertificate(ctx, data);
  return canvas;
}

export async function exportCertificatePng(data: CertificateData): Promise<Blob> {
  const canvas = createCertificateCanvas(data);
  const blob = await new Promise<Blob | null>((resolve) => {
    canvas.toBlob((value) => resolve(value), "image/png");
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
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
