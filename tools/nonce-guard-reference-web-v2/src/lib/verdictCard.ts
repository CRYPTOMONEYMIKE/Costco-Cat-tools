import type { ScanSuccess, VerdictCardModel } from "./types";
import { ownerHeadline } from "./ownerCheck";
import { verdictBadge } from "./verdict";

export const VERDICT_CARD_WIDTH = 1200;
export const VERDICT_CARD_HEIGHT = 630;

export function shortAddress(address: string): string {
  if (address.length <= 12) return address;
  return `${address.slice(0, 6)}…${address.slice(-6)}`;
}

export function formatVerdictCard(result: ScanSuccess): VerdictCardModel {
  return {
    title: "Costco Cat Nonce Guard",
    badge: verdictBadge(result.verdict),
    ownerStatus: ownerHeadline(result.ownerStatus, result.ownerProgram),
    nonceTxCountLabel: `Recent nonce transactions: ${result.nonceTxCount}`,
    addressShort: shortAddress(result.address),
    footer: "Read-only check · last 35 transactions · costcocat.com",
    demoLabel: result.demo ? "DEMO" : null,
  };
}

export function badgePillWidth(textWidth: number, padX = 28): number {
  return Math.ceil(textWidth + padX * 2);
}

function badgeColor(badge: VerdictCardModel["badge"]): string {
  if (badge === "Safe" || badge === "Unfunded") return "#3dbe7a";
  if (badge === "Caution") return "#e0a100";
  return "#e24b4b";
}

export function drawVerdictCard(
  canvas: HTMLCanvasElement,
  result: ScanSuccess,
): VerdictCardModel {
  const model = formatVerdictCard(result);
  canvas.width = VERDICT_CARD_WIDTH;
  canvas.height = VERDICT_CARD_HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) return model;

  ctx.fillStyle = "#1a1410";
  ctx.fillRect(0, 0, VERDICT_CARD_WIDTH, VERDICT_CARD_HEIGHT);

  ctx.fillStyle = "#261e18";
  ctx.fillRect(36, 36, VERDICT_CARD_WIDTH - 72, VERDICT_CARD_HEIGHT - 72);

  ctx.fillStyle = "#e8a54b";
  ctx.fillRect(36, 36, 16, VERDICT_CARD_HEIGHT - 72);

  ctx.fillStyle = "#f4e8d4";
  ctx.font = "700 42px Georgia, serif";
  ctx.fillText(model.title, 84, 120);

  ctx.fillStyle = "#cbbba6";
  ctx.font = "500 24px sans-serif";
  ctx.fillText(`Wallet ${model.addressShort}`, 84, 168);

  const badgeText = model.badge.toUpperCase();
  ctx.font = "800 36px sans-serif";
  const badgeWidth = badgePillWidth(ctx.measureText(badgeText).width);
  const color = badgeColor(model.badge);
  ctx.fillStyle = color;
  roundRect(ctx, 84, 210, badgeWidth, 78, 16);
  ctx.fill();
  ctx.fillStyle = "#1a1410";
  ctx.fillText(badgeText, 112, 262);

  if (model.demoLabel) {
    ctx.font = "800 22px sans-serif";
    const demoWidth = badgePillWidth(ctx.measureText(model.demoLabel).width, 18);
    const demoX = 84 + badgeWidth + 16;
    ctx.fillStyle = "#e8a54b";
    roundRect(ctx, demoX, 222, demoWidth, 54, 14);
    ctx.fill();
    ctx.fillStyle = "#1a1410";
    ctx.fillText(model.demoLabel, demoX + 18, 258);
  }

  ctx.fillStyle = "#f4e8d4";
  ctx.font = "600 28px sans-serif";
  wrapText(ctx, `Owner status: ${model.ownerStatus}`, 84, 350, 1000, 36);

  ctx.font = "600 28px sans-serif";
  ctx.fillText(model.nonceTxCountLabel, 84, 450);

  ctx.fillStyle = "#cbbba6";
  ctx.font = "500 22px sans-serif";
  ctx.fillText(model.footer, 84, 540);

  return model;
}

function roundRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  width: number,
  height: number,
  radius: number,
): void {
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.arcTo(x + width, y, x + width, y + height, radius);
  ctx.arcTo(x + width, y + height, x, y + height, radius);
  ctx.arcTo(x, y + height, x, y, radius);
  ctx.arcTo(x, y, x + width, y, radius);
  ctx.closePath();
}

function wrapText(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  maxWidth: number,
  lineHeight: number,
): void {
  const words = text.split(" ");
  let line = "";
  let cursorY = y;
  for (const word of words) {
    const test = line ? `${line} ${word}` : word;
    if (ctx.measureText(test).width > maxWidth && line) {
      ctx.fillText(line, x, cursorY);
      line = word;
      cursorY += lineHeight;
    } else {
      line = test;
    }
  }
  if (line) ctx.fillText(line, x, cursorY);
}

export function downloadVerdictCard(
  canvas: HTMLCanvasElement,
  address: string,
): void {
  const link = document.createElement("a");
  link.download = `costco-cat-nonce-guard-${shortAddress(address).replace("…", "-")}.png`;
  link.href = canvas.toDataURL("image/png");
  link.click();
}
