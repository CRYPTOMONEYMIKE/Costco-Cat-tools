export interface TextWrapResult {
  lines: string[];
  truncated: boolean;
}

export function wrapCanvasText(
  measure: (text: string) => number,
  text: string,
  maxWidth: number,
  maxLines: number,
): TextWrapResult {
  if (maxWidth <= 0 || maxLines <= 0) return { lines: [], truncated: text.length > 0 };
  const words = text.split(/\s+/).filter(Boolean);
  const lines: string[] = [];
  let current = "";

  const pushLine = (line: string): boolean => {
    if (lines.length >= maxLines) return false;
    lines.push(fitLine(measure, line, maxWidth));
    return true;
  };

  for (const word of words) {
    const next = current ? `${current} ${word}` : word;
    if (measure(next) <= maxWidth) {
      current = next;
      continue;
    }
    if (current) {
      if (!pushLine(current)) return { lines, truncated: true };
      current = "";
    }
    if (measure(word) <= maxWidth) {
      current = word;
    } else {
      if (!pushLine(word)) return { lines, truncated: true };
    }
  }
  if (current) {
    if (!pushLine(current)) return { lines, truncated: true };
  }
  return { lines, truncated: false };
}

export function fitLine(measure: (text: string) => number, text: string, maxWidth: number): string {
  if (measure(text) <= maxWidth) return text;
  const ellipsis = "…";
  let low = 0;
  let high = text.length;
  while (low < high) {
    const mid = Math.ceil((low + high) / 2);
    const candidate = `${text.slice(0, mid)}${ellipsis}`;
    if (measure(candidate) <= maxWidth) low = mid;
    else high = mid - 1;
  }
  return `${text.slice(0, Math.max(0, low))}${ellipsis}`;
}

export const CARD_WIDTH = 1200;
export const CARD_HEIGHT = 675;
export const CARD_MAX_TEXT_WIDTH = 1080;
