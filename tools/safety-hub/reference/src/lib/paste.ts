/** Insert pasted text at the current input selection, matching browser cursor splicing. */
export function splicePaste(
  current: string,
  pasted: string,
  selectionStart: number | null,
  selectionEnd: number | null,
): string {
  const start = selectionStart ?? current.length;
  const end = selectionEnd ?? current.length;
  const from = Math.max(0, Math.min(start, end, current.length));
  const to = Math.max(0, Math.min(Math.max(start, end), current.length));
  return `${current.slice(0, from)}${pasted}${current.slice(to)}`;
}
