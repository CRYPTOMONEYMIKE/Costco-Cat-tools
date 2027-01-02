export function ellipsize(text: string, maxChars: number): string {
  if (text.length <= maxChars) return text;
  if (maxChars <= 3) return ".".repeat(Math.max(0, maxChars));
  return `${text.slice(0, maxChars - 3)}...`;
}

export function wrapCardLines(text: string, maxChars: number, maxLines: number): string[] {
  const words = text.split(/\s+/).filter(Boolean);
  const lines: string[] = [];
  let current = "";

  const pushCurrent = () => {
    if (current) lines.push(current);
    current = "";
  };

  for (const word of words) {
    const pieces = word.length > maxChars ? chunkLong(word, maxChars) : [word];
    for (const piece of pieces) {
      const next = current ? `${current} ${piece}` : piece;
      if (next.length <= maxChars) {
        current = next;
      } else {
        pushCurrent();
        current = piece;
      }
      if (lines.length >= maxLines) {
        const last = lines[maxLines - 1] ?? "";
        lines.length = maxLines;
        lines[maxLines - 1] = last.endsWith("...") ? last : ellipsize(`${last}...`, maxChars);
        return lines;
      }
    }
  }
  pushCurrent();
  if (lines.length > maxLines) {
    const kept = lines.slice(0, maxLines);
    const last = kept[maxLines - 1] ?? "";
    kept[maxLines - 1] = last.endsWith("...") ? last : ellipsize(`${last}...`, maxChars);
    return kept;
  }
  return lines;
}

function chunkLong(word: string, maxChars: number): string[] {
  const chunks: string[] = [];
  for (let i = 0; i < word.length; i += maxChars) {
    chunks.push(word.slice(i, i + maxChars));
  }
  return chunks;
}
