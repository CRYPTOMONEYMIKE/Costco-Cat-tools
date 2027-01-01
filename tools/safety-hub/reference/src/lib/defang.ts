/** Turn a live URL into a non-clickable research form. */
export function defangUrl(input: string): string {
  return input
    .replace(/\bhttps:\/\//gi, "hxxps://")
    .replace(/\bhttp:\/\//gi, "hxxp://")
    .replace(/\bftp:\/\//gi, "fxp://")
    .replace(/\bjavascript:/gi, "javascript[:]")
    .replace(/\bdata:/gi, "data[:]")
    .replace(/\bvbscript:/gi, "vbscript[:]")
    .replace(/(^|[\s"'<(])\/\//g, "$1hxxp://");
}

export function defangForDisplay(input: string): string {
  const trimmed = input.trim();
  const defanged = defangUrl(trimmed);
  if (/^(hxxps?|fxp):\/\//i.test(defanged)) return defanged;
  if (/^(javascript|data|vbscript)\[:\]/i.test(defanged)) return defanged;
  if (/^hxxp:\/\//i.test(defanged)) return defanged;
  if (/^[a-z0-9.-]+\.[a-z]{2,}([/:?#].*)?$/i.test(trimmed)) {
    return `hxxps://${defanged}`;
  }
  return defanged;
}
