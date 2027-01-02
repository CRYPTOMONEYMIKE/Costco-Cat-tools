import type { XrayReport } from "./types";

const W = 1200;
const H = 675;

function wrapText(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
  const words = text.split(/\s+/);
  const lines: string[] = [];
  let current = "";
  for (const word of words) {
    const next = current ? `${current} ${word}` : word;
    if (ctx.measureText(next).width <= maxWidth) current = next;
    else {
      if (current) lines.push(current);
      current = word;
    }
  }
  if (current) lines.push(current);
  return lines;
}

export function drawSafetyCard(canvas: HTMLCanvasElement, report: XrayReport): void {
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const danger = report.grade === "F" || report.grade === "D";
  const caution = report.grade === "C";
  const accent = danger ? "#ff4d5e" : caution ? "#ffbf3c" : "#3fd17a";

  ctx.fillStyle = "#0d1117";
  ctx.fillRect(0, 0, W, H);

  const gradient = ctx.createLinearGradient(0, 0, W, 0);
  gradient.addColorStop(0, "#e31837");
  gradient.addColorStop(0.55, "#8c1024");
  gradient.addColorStop(1, "#005daa");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, W, 92);

  ctx.fillStyle = "#ffffff";
  ctx.font = "700 34px system-ui, sans-serif";
  ctx.fillText("Costco Cat Link X-Ray", 40, 58);

  ctx.font = "600 18px system-ui, sans-serif";
  ctx.fillText("Read-only phishing & fake airdrop check", 720, 56);

  ctx.fillStyle = "#161b22";
  ctx.fillRect(40, 116, 1120, 468);
  ctx.strokeStyle = accent;
  ctx.lineWidth = 4;
  ctx.strokeRect(40, 116, 1120, 468);

  ctx.fillStyle = accent;
  ctx.font = "800 84px system-ui, sans-serif";
  ctx.fillText(String(report.score), 70, 210);
  ctx.font = "700 28px system-ui, sans-serif";
  ctx.fillText("/ 100", 250, 210);

  ctx.fillStyle = "#e6edf3";
  ctx.font = "800 64px system-ui, sans-serif";
  ctx.fillText(`Grade ${report.grade}`, 70, 282);

  ctx.font = "600 26px system-ui, sans-serif";
  ctx.fillStyle = accent;
  const verdictLines = wrapText(ctx, report.verdict, 1040);
  verdictLines.slice(0, 2).forEach((line, i) => ctx.fillText(line, 70, 328 + i * 32));

  ctx.fillStyle = "#9da7b3";
  ctx.font = "500 22px ui-monospace, Menlo, monospace";
  const defanged = report.defanged.length > 70 ? `${report.defanged.slice(0, 67)}...` : report.defanged;
  ctx.fillText(defanged, 70, 404);

  ctx.fillStyle = "#e6edf3";
  ctx.font = "600 22px system-ui, sans-serif";
  ctx.fillText("Top flags", 70, 448);
  ctx.font = "500 20px system-ui, sans-serif";
  const flags = (report.redFlags.length ? report.redFlags : report.greenSignals).slice(0, 3);
  flags.forEach((flag, i) => {
    ctx.fillStyle = flag.kind === "red" ? "#ff4d5e" : "#3fd17a";
    ctx.fillText(`● ${flag.title}`, 70, 480 + i * 28);
  });

  ctx.fillStyle = "#9da7b3";
  ctx.font = "600 18px system-ui, sans-serif";
  ctx.fillText("NFA · Research aid only", 40, 628);
  ctx.fillText(`Scanned ${report.scannedAt}`, 40, 656);
  if (report.fictionalDemo) {
    ctx.fillStyle = "#ffbf3c";
    ctx.font = "800 18px system-ui, sans-serif";
    ctx.fillText("FICTIONAL DEMO", 980, 628);
  }
  ctx.fillStyle = "#9da7b3";
  ctx.font = "600 16px system-ui, sans-serif";
  ctx.fillText("Never paste a seed phrase. Costco Cat will never ask for one.", 430, 656);
}

export function downloadSafetyCard(report: XrayReport): void {
  const canvas = document.createElement("canvas");
  drawSafetyCard(canvas, report);
  const link = document.createElement("a");
  link.download = `costco-cat-link-xray-${report.grade}.png`;
  link.href = canvas.toDataURL("image/png");
  link.click();
}

export function summaryText(report: XrayReport): string {
  const flags = report.redFlags.slice(0, 4).map((f) => `• ${f.title}`).join("\n") || "• No major red flags";
  return [
    "Costco Cat Link X-Ray",
    `Score: ${report.score}/100  Grade: ${report.grade}`,
    report.verdict,
    `Link: ${report.defanged}`,
    flags,
    report.fictionalDemo ? "FICTIONAL DEMO" : "",
    `Scanned ${report.scannedAt}`,
    "NFA · Research aid only",
  ]
    .filter(Boolean)
    .join("\n");
}
