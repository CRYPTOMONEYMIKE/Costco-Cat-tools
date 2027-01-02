import type { Currency, ScanResult, VerdictModel } from '../types';
import { pickTopProblemCoin } from './buckets';
import { convertUsd, formatGapPct, formatMoney, shortMint } from './format';

export function buildVerdictModel(result: ScanResult, currency: Currency): VerdictModel {
  const { usd, cad } = result.solPrices;
  const paper = convertUsd(result.summary.paperUsd, currency, usd, cad);
  const exit =
    result.summary.exitUsd == null ? null : convertUsd(result.summary.exitUsd, currency, usd, cad);
  const gap = paper != null && exit != null && !result.summary.incomplete ? paper - exit : null;
  const top = pickTopProblemCoin(result.holdings);

  return {
    title: 'Costco Cat Honest Bags',
    paperLabel: formatMoney(paper, currency),
    exitLabel: exit == null || result.summary.incomplete ? 'Incomplete' : formatMoney(exit, currency),
    gapLabel: gap == null ? '—' : formatMoney(gap, currency),
    gapPctLabel:
      gap == null || result.summary.exitUsd == null
        ? '—'
        : formatGapPct(result.summary.paperUsd, result.summary.exitUsd),
    topCoinLabel: top
      ? `${top.symbol} · ${top.label} · paper ${formatMoney(convertUsd(top.paperUsd ?? 0, currency, usd, cad), currency)}`
      : 'No trapped or costly bags in the main list',
    takeaway: result.summary.takeaway,
    footer: 'costcocat.com  ·  Read-only  ·  Not financial advice',
    incomplete: result.summary.incomplete,
  };
}

export function formatVerdictLines(model: VerdictModel): string[] {
  return [
    model.title,
    `Paper Value: ${model.paperLabel}`,
    `Real Exit Value: ${model.exitLabel}`,
    `Gap: ${model.gapLabel} (${model.gapPctLabel})`,
    `Top bag: ${model.topCoinLabel}`,
    model.takeaway,
    model.footer,
  ];
}

export function verdictDownloadName(wallet: string): string {
  const tag = wallet === 'demo' ? 'demo' : shortMint(wallet).replace('…', '-');
  return `honest-bags-verdict-${tag}.png`;
}

export function drawVerdictCard(canvas: HTMLCanvasElement, model: VerdictModel): void {
  const width = 1200;
  const height = 630;
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('Canvas is not available');

  ctx.fillStyle = '#14181f';
  ctx.fillRect(0, 0, width, height);

  ctx.fillStyle = '#e0b43a';
  ctx.fillRect(0, 0, 16, height);

  ctx.fillStyle = '#c81e3a';
  ctx.fillRect(16, 0, 8, height);

  ctx.fillStyle = '#e0b43a';
  ctx.font = '700 28px "Trebuchet MS", "Segoe UI", sans-serif';
  ctx.fillText('COSTCO CAT', 64, 72);

  ctx.fillStyle = '#f6f1e6';
  ctx.font = '700 54px "Trebuchet MS", "Segoe UI", sans-serif';
  ctx.fillText('Honest Bags Verdict', 64, 132);

  ctx.fillStyle = '#b7c0cc';
  ctx.font = '400 22px "Trebuchet MS", "Segoe UI", sans-serif';
  ctx.fillText('Paper value vs what you can really walk away with', 64, 170);

  drawStatBox(ctx, 64, 210, 330, 180, 'PAPER VALUE', model.paperLabel, '#e0b43a');
  drawStatBox(ctx, 418, 210, 330, 180, 'REAL EXIT VALUE', model.exitLabel, '#3dbe7a');
  drawStatBox(ctx, 772, 210, 364, 180, 'GAP', `${model.gapLabel}  (${model.gapPctLabel})`, '#e85d4c');

  ctx.fillStyle = '#f6f1e6';
  ctx.font = '700 24px "Trebuchet MS", "Segoe UI", sans-serif';
  ctx.fillText('Top trapped / costly bag', 64, 440);
  ctx.fillStyle = '#d5dbe3';
  ctx.font = '400 22px "Trebuchet MS", "Segoe UI", sans-serif';
  wrapText(ctx, model.topCoinLabel, 64, 474, 1070, 28);

  ctx.fillStyle = '#9aa6b4';
  ctx.font = '400 18px "Trebuchet MS", "Segoe UI", sans-serif';
  wrapText(ctx, model.takeaway, 64, 530, 1070, 24);

  ctx.fillStyle = '#e0b43a';
  ctx.font = '600 18px "Trebuchet MS", "Segoe UI", sans-serif';
  ctx.fillText(model.footer, 64, 598);
}

function drawStatBox(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  label: string,
  value: string,
  accent: string,
): void {
  ctx.fillStyle = '#1d232d';
  roundRect(ctx, x, y, w, h, 18);
  ctx.fill();
  ctx.fillStyle = accent;
  ctx.fillRect(x, y, 8, h);
  ctx.fillStyle = '#9aa6b4';
  ctx.font = '700 16px "Trebuchet MS", "Segoe UI", sans-serif';
  ctx.fillText(label, x + 28, y + 42);
  ctx.fillStyle = '#f6f1e6';
  ctx.font = '700 36px "Trebuchet MS", "Segoe UI", sans-serif';
  wrapText(ctx, value, x + 28, y + 100, w - 48, 40);
}

function wrapText(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  maxWidth: number,
  lineHeight: number,
): void {
  const words = text.split(' ');
  let line = '';
  let cursor = y;
  for (const word of words) {
    const next = line ? `${line} ${word}` : word;
    if (ctx.measureText(next).width > maxWidth && line) {
      ctx.fillText(line, x, cursor);
      line = word;
      cursor += lineHeight;
    } else {
      line = next;
    }
  }
  if (line) ctx.fillText(line, x, cursor);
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

export async function canvasToPngBlob(canvas: HTMLCanvasElement): Promise<Blob> {
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/png'));
  if (!blob) throw new Error('Could not make the verdict PNG');
  return blob;
}
