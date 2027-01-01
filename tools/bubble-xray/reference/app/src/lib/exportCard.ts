import { formatPct, formatUsd, shortenAddress, utcStamp } from "./format";
import type { HolderNode, ScanResult } from "./types";
import { buildVerdict, HONEST_LIMIT } from "./verdict";

const WIDTH = 1200;
const HEIGHT = 675;
export const REVOKE_DELAY_MS = 5000;

function roleColor(node: HolderNode): string {
  if (node.role === "infra") return "#5ec8d8";
  if (node.role === "cluster") {
    const hues = [8, 32, 198, 280, 152, 48];
    const hue = hues[(node.clusterIndex ?? 0) % hues.length]!;
    return `hsl(${hue} 78% 58%)`;
  }
  return "#d7c39a";
}

function drawMiniMap(
  ctx: CanvasRenderingContext2D,
  nodes: HolderNode[],
  edges: ScanResult["analysis"]["edges"],
  x: number,
  y: number,
  w: number,
  h: number,
): void {
  ctx.save();
  ctx.fillStyle = "#10192b";
  ctx.strokeStyle = "#2a3a58";
  ctx.lineWidth = 2;
  roundRect(ctx, x, y, w, h, 18);
  ctx.fill();
  ctx.stroke();

  const shown = nodes.slice(0, 18);
  if (shown.length === 0) {
    ctx.fillStyle = "#9aabc4";
    ctx.font = "22px sans-serif";
    ctx.fillText("No holder bubbles to preview", x + 28, y + h / 2);
    ctx.restore();
    return;
  }

  const maxPct = Math.max(...shown.map((node) => node.pct), 0.1);
  const positions = new Map<string, { x: number; y: number; r: number }>();
  shown.forEach((node, index) => {
    const angle = (index / shown.length) * Math.PI * 2 - Math.PI / 2;
    const ring = 0.28 + (index % 3) * 0.08;
    const cx = x + w / 2 + Math.cos(angle) * w * ring;
    const cy = y + h / 2 + Math.sin(angle) * h * ring;
    const r = 10 + Math.sqrt(node.pct / maxPct) * 28;
    positions.set(node.id, { x: cx, y: cy, r });
  });

  for (const edge of edges) {
    const a = positions.get(edge.source);
    const b = positions.get(edge.target);
    if (!a || !b) continue;
    ctx.strokeStyle = "rgba(255, 196, 92, 0.7)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(a.x, a.y);
    ctx.lineTo(b.x, b.y);
    ctx.stroke();
  }

  for (const node of shown) {
    const pos = positions.get(node.id);
    if (!pos) continue;
    ctx.beginPath();
    ctx.fillStyle = roleColor(node);
    ctx.arc(pos.x, pos.y, pos.r, 0, Math.PI * 2);
    ctx.fill();
    ctx.lineWidth = 2;
    ctx.strokeStyle = "rgba(8, 12, 22, 0.7)";
    ctx.stroke();
  }
  ctx.restore();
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

export function wrapLines(
  text: string,
  maxWidth: number,
  maxLines: number,
  measure: (value: string) => number,
): string[] {
  const words = text.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0 || maxLines <= 0) return [];

  const ellipsize = (line: string): string => {
    if (measure(line) <= maxWidth) return line;
    let trimmed = line;
    while (trimmed.length > 0 && measure(`${trimmed}…`) > maxWidth) {
      trimmed = trimmed.slice(0, -1).trimEnd();
    }
    return trimmed ? `${trimmed}…` : "…";
  };

  const lines: string[] = [];
  let index = 0;
  while (index < words.length && lines.length < maxLines) {
    const lastLine = lines.length === maxLines - 1;
    let line = "";
    while (index < words.length) {
      const word = words[index]!;
      const next = line ? `${line} ${word}` : word;
      if (line && measure(next) > maxWidth) break;
      line = next;
      index += 1;
      if (measure(line) > maxWidth) break;
    }
    if (lastLine && index < words.length) {
      const marked = measure(`${line}…`) <= maxWidth ? `${line}…` : ellipsize(line);
      lines.push(marked);
      break;
    }
    lines.push(ellipsize(line));
  }
  return lines;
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
  const lines = wrapLines(text, maxWidth, maxLines, (value) => ctx.measureText(value).width);
  lines.forEach((line, index) => {
    ctx.fillText(line, x, y + index * lineHeight);
  });
}

export function renderXrayCard(result: ScanResult, canvas = document.createElement("canvas")): HTMLCanvasElement {
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas is not available");

  ctx.fillStyle = "#0c1424";
  ctx.fillRect(0, 0, WIDTH, HEIGHT);
  ctx.fillStyle = "#e31837";
  ctx.fillRect(0, 0, 14, HEIGHT);
  ctx.fillStyle = "#1d4f91";
  ctx.fillRect(14, 0, 8, HEIGHT);

  ctx.fillStyle = "#f4efe4";
  ctx.font = "700 34px sans-serif";
  ctx.fillText("Costco Cat Holder Bubble Map", 48, 58);
  ctx.font = "500 22px sans-serif";
  ctx.fillStyle = "#c9d4e8";
  ctx.fillText("Bundle X-Ray", 48, 90);

  ctx.fillStyle = "#f4efe4";
  ctx.font = "700 28px sans-serif";
  ctx.fillText(`${result.name}  ·  ${result.symbol}`, 48, 138);
  ctx.font = "18px sans-serif";
  ctx.fillStyle = "#9aabc4";
  ctx.fillText(shortenAddress(result.mint, 6), 48, 166);

  drawMiniMap(ctx, result.analysis.nodes, result.analysis.edges, 48, 190, 520, 390);

  const statsX = 600;
  const stats = [
    ["Top cluster", formatPct(result.analysis.topClusterPct)],
    ["Linked wallets", String(result.analysis.linkedWalletCount)],
    ["Top-10 ex-LP", formatPct(result.analysis.top10ExInfraPct)],
    ["Liquidity", result.market.liquidityUsd > 0 ? formatUsd(result.market.liquidityUsd) : "None reported"],
  ];
  stats.forEach((stat, index) => {
    const col = index % 2;
    const row = Math.floor(index / 2);
    const sx = statsX + col * 280;
    const sy = 210 + row * 92;
    ctx.fillStyle = "#162238";
    roundRect(ctx, sx, sy, 260, 78, 14);
    ctx.fill();
    ctx.fillStyle = "#9aabc4";
    ctx.font = "16px sans-serif";
    ctx.fillText(stat[0]!, sx + 18, sy + 28);
    ctx.fillStyle = "#f4efe4";
    ctx.font = "700 28px sans-serif";
    ctx.fillText(stat[1]!, sx + 18, sy + 60);
  });

  ctx.fillStyle = "#f4efe4";
  ctx.font = "20px sans-serif";
  wrapText(
    ctx,
    buildVerdict(result.analysis, {
      holdersMissing: result.holdersMissing,
      graphEmpty: result.graphEmpty,
      graphFailed: result.graphFailed,
    }),
    statsX,
    424,
    540,
    26,
    3,
  );

  ctx.fillStyle = "#9aabc4";
  ctx.font = "15px sans-serif";
  wrapText(ctx, HONEST_LIMIT, statsX, 512, 540, 20, 3);

  ctx.fillStyle = "#9aabc4";
  ctx.font = "16px sans-serif";
  ctx.fillText(`Scanned ${utcStamp(new Date(result.scannedAt))}`, 48, 640);
  ctx.fillText("NFA · Research aid only. Not affiliated with Costco Wholesale.", 430, 640);
  return canvas;
}

export async function downloadXrayPng(result: ScanResult): Promise<void> {
  const canvas = renderXrayCard(result);
  const blob = await new Promise<Blob>((resolve, reject) => {
    canvas.toBlob((value) => {
      if (value) resolve(value);
      else reject(new Error("PNG export failed"));
    }, "image/png");
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  const safeSymbol = result.symbol.replace(/[^A-Za-z0-9_-]/g, "") || "token";
  link.href = url;
  link.download = `bubble-xray-${safeSymbol}.png`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => {
    URL.revokeObjectURL(url);
  }, REVOKE_DELAY_MS);
}
