import type { AnalysisResult } from "./types";

const WIDTH = 1200;
const HEIGHT = 675;

function wrapText(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  maxWidth: number,
  lineHeight: number,
  maxLines: number,
): number {
  const words = text.split(/\s+/);
  let line = "";
  let lines = 0;
  for (const word of words) {
    const test = line ? `${line} ${word}` : word;
    if (ctx.measureText(test).width > maxWidth && line) {
      ctx.fillText(line, x, y);
      y += lineHeight;
      lines += 1;
      line = word;
      if (lines >= maxLines) return y;
    } else {
      line = test;
    }
  }
  if (line && lines < maxLines) {
    ctx.fillText(line, x, y);
    y += lineHeight;
  }
  return y;
}

export function renderVerdictCard(analysis: AnalysisResult): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas is not available");

  ctx.fillStyle = "#120e0b";
  ctx.fillRect(0, 0, WIDTH, HEIGHT);

  ctx.fillStyle = "#c4452d";
  ctx.fillRect(0, 0, 18, HEIGHT);

  ctx.fillStyle = "#f0a15a";
  ctx.beginPath();
  ctx.arc(78, 78, 28, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#120e0b";
  ctx.font = "700 22px Trebuchet MS, sans-serif";
  ctx.fillText("CC", 64, 86);

  ctx.fillStyle = "#f6efe6";
  ctx.font = "700 28px Trebuchet MS, sans-serif";
  ctx.fillText("Costco Cat Before-You-Sign", 122, 72);
  ctx.fillStyle = "#cbbba8";
  ctx.font = "500 18px Trebuchet MS, sans-serif";
  ctx.fillText("100% Read-Only  •  Never Connects Your Wallet", 122, 100);

  const badgeColor =
    analysis.verdict === "stop" ? "#d7263d" : analysis.verdict === "caution" ? "#e0a100" : "#2f9e6b";
  ctx.fillStyle = badgeColor;
  roundRect(ctx, 48, 140, 1104, 92, 16);
  ctx.fill();
  ctx.fillStyle = "#fffaf4";
  ctx.font = "800 32px Trebuchet MS, sans-serif";
  ctx.fillText(analysis.verdictTitle, 72, 196);

  ctx.fillStyle = "#f6efe6";
  ctx.font = "500 22px Trebuchet MS, sans-serif";
  wrapText(ctx, analysis.kidSummary, 52, 274, 1100, 30, 3);

  ctx.fillStyle = "#cbbba8";
  ctx.font = "600 18px Trebuchet MS, sans-serif";
  ctx.fillText(
    `${analysis.versionLabel}  •  ${analysis.instructions.length} instruction${analysis.instructions.length === 1 ? "" : "s"}  •  fee payer ${analysis.feePayer.slice(0, 4)}…${analysis.feePayer.slice(-4)}`,
    52,
    380,
  );

  ctx.fillStyle = "#f6efe6";
  ctx.font = "700 20px Trebuchet MS, sans-serif";
  ctx.fillText("Key red flags", 52, 424);

  const flags = analysis.flags.slice(0, 4);
  ctx.font = "500 18px Trebuchet MS, sans-serif";
  if (!flags.length) {
    ctx.fillStyle = "#9ad7b8";
    ctx.fillText("No takeover or high-risk permission flags decoded.", 52, 456);
  } else {
    flags.forEach((flag, index) => {
      ctx.fillStyle = flag.severity === "critical" ? "#ff8b8b" : "#ffd27a";
      ctx.fillText(`• ${flag.title}`, 52, 456 + index * 28);
    });
  }

  ctx.fillStyle = "#8d7d6c";
  ctx.font = "500 16px Trebuchet MS, sans-serif";
  ctx.fillText("costcocat.com   ·   sign-decoder.apps.grok.bot", 52, 640);
  ctx.fillText("Educational decoder. Always verify amounts before you sign.", 620, 640);

  return canvas;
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

export async function downloadVerdictCard(analysis: AnalysisResult): Promise<void> {
  const canvas = renderVerdictCard(analysis);
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/png"));
  if (!blob) throw new Error("Could not export PNG");
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `costco-cat-verdict-${analysis.verdict}.png`;
  link.click();
  URL.revokeObjectURL(url);
}
