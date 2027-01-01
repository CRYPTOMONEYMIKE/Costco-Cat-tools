/** Make a URL safer to paste in chat by breaking the scheme and dots. */
export function defangUrl(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) return "";

  let out = trimmed
    .replace(/^https:\/\//i, "hxxps://")
    .replace(/^http:\/\//i, "hxxp://")
    .replace(/^hxxps:\/\//i, "hxxps://")
    .replace(/^hxxp:\/\//i, "hxxp://");

  if (!/^hxxps?:\/\//i.test(out) && /^[a-z0-9.-]+\.[a-z]{2,}/i.test(out)) {
    out = `hxxps://${out}`;
  }

  return out.replace(/\./g, "[.]");
}

export function refangUrl(raw: string): string {
  return raw
    .trim()
    .replace(/\[\.\]/g, ".")
    .replace(/^hxxps:\/\//i, "https://")
    .replace(/^hxxp:\/\//i, "http://");
}
