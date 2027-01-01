import {
  AFFILIATION_LINE,
  ANTI_RECOVERY_BANNER,
  APP_NAME,
  CHAIN_LABEL,
  INCIDENT_LABEL,
  NFA_LINE,
  SITE_LINE,
} from "./copy";
import { CARD_HEIGHT, CARD_MAX_TEXT_WIDTH, CARD_WIDTH, fitLine, wrapCanvasText } from "./canvasText";
import { utcTimestamp } from "./a11y";
import { getTriagePlan } from "./triage";
import type { Chain, Incident } from "./types";

export interface ActionCardInput {
  chain: Chain;
  incident: Incident;
  completed: number;
  recordedAt?: string;
}

function drawRoundedRect(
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

export function drawActionCard(canvas: HTMLCanvasElement, input: ActionCardInput): void {
  canvas.width = CARD_WIDTH;
  canvas.height = CARD_HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas is unavailable.");

  const plan = getTriagePlan(input.chain, input.incident);
  ctx.fillStyle = "#0d1117";
  ctx.fillRect(0, 0, CARD_WIDTH, CARD_HEIGHT);

  const gradient = ctx.createLinearGradient(0, 0, CARD_WIDTH, 0);
  gradient.addColorStop(0, "#e31837");
  gradient.addColorStop(0.55, "#8c1024");
  gradient.addColorStop(1, "#005daa");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, CARD_WIDTH, 92);

  ctx.fillStyle = "#ffffff";
  ctx.font = "700 32px system-ui, sans-serif";
  ctx.fillText(fitLine((t) => ctx.measureText(t).width, APP_NAME, CARD_MAX_TEXT_WIDTH), 48, 42);
  ctx.font = "500 20px system-ui, sans-serif";
  ctx.fillText("First-Aid Action Card · 60-second recovery order", 48, 72);

  ctx.fillStyle = "#161b22";
  drawRoundedRect(ctx, 36, 112, 1128, 78, 14);
  ctx.fill();
  ctx.fillStyle = "#ffbf3c";
  ctx.font = "700 20px system-ui, sans-serif";
  const banner = wrapCanvasText((t) => ctx.measureText(t).width, ANTI_RECOVERY_BANNER, CARD_MAX_TEXT_WIDTH, 2);
  banner.lines.forEach((line, i) => ctx.fillText(line, 56, 144 + i * 26));

  ctx.fillStyle = "#e6edf3";
  ctx.font = "700 24px system-ui, sans-serif";
  ctx.fillText(
    fitLine((t) => ctx.measureText(t).width, plan.headline, CARD_MAX_TEXT_WIDTH),
    48,
    222,
  );
  ctx.fillStyle = "#9da7b3";
  ctx.font = "500 17px system-ui, sans-serif";
  ctx.fillText(
    fitLine(
      (t) => ctx.measureText(t).width,
      `${CHAIN_LABEL[input.chain]} · ${INCIDENT_LABEL[input.incident]} · Completed ${input.completed} of ${plan.steps.length}`,
      CARD_MAX_TEXT_WIDTH,
    ),
    48,
    248,
  );

  plan.steps.forEach((step, index) => {
    const y = 278 + index * 46;
    ctx.fillStyle = "#1f2630";
    drawRoundedRect(ctx, 48, y - 24, 1104, 40, 10);
    ctx.fill();
    ctx.fillStyle = "#e31837";
    ctx.font = "800 18px system-ui, sans-serif";
    ctx.fillText(String(index + 1), 66, y);
    ctx.fillStyle = "#e6edf3";
    ctx.font = "600 18px system-ui, sans-serif";
    ctx.fillText(fitLine((t) => ctx.measureText(t).width, step.title, 1000), 100, y);
  });

  ctx.fillStyle = "#9da7b3";
  ctx.font = "500 16px system-ui, sans-serif";
  const measure = (t: string) => ctx.measureText(t).width;
  ctx.fillText(fitLine(measure, NFA_LINE, 220), 48, 628);
  ctx.fillText(fitLine(measure, AFFILIATION_LINE, 420), 270, 628);
  ctx.fillText(fitLine(measure, SITE_LINE, 140), 1010, 628);
  ctx.fillText(fitLine(measure, `UTC ${input.recordedAt ?? utcTimestamp()}`, 280), 48, 654);
}

export function downloadActionCard(canvas: HTMLCanvasElement, filename: string): Promise<void> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) {
        reject(new Error("Could not export PNG."));
        return;
      }
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      link.rel = "noopener";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => {
        URL.revokeObjectURL(url);
      }, 5000);
      resolve();
    }, "image/png");
  });
}
