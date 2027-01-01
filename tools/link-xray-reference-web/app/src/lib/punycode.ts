const BASE = 36;
const TMIN = 1;
const TMAX = 26;
const SKEW = 38;
const DAMP = 700;
const INITIAL_BIAS = 72;
const INITIAL_N = 128;

function adapt(delta: number, numPoints: number, firstTime: boolean): number {
  let d = firstTime ? Math.floor(delta / DAMP) : delta >> 1;
  d += Math.floor(d / numPoints);
  let k = 0;
  while (d > ((BASE - TMIN) * TMAX) >> 1) {
    d = Math.floor(d / (BASE - TMIN));
    k += BASE;
  }
  return k + Math.floor(((BASE - TMIN + 1) * d) / (d + SKEW));
}

function decodeDigit(cp: number): number {
  if (cp - 48 < 10) return cp - 22;
  if (cp - 65 < 26) return cp - 65;
  if (cp - 97 < 26) return cp - 97;
  return BASE;
}

/** Decode a punycode label body (without the xn-- prefix). */
export function decodePunycodeBody(input: string): string {
  const output: number[] = [];
  let n = INITIAL_N;
  let i = 0;
  let bias = INITIAL_BIAS;

  const basic = input.lastIndexOf("-");
  const start = basic > 0 ? basic + 1 : 0;
  if (basic > 0) {
    for (let j = 0; j < basic; j += 1) output.push(input.charCodeAt(j));
  }

  let index = start;
  while (index < input.length) {
    const oldi = i;
    let w = 1;
    for (let k = BASE; ; k += BASE) {
      if (index >= input.length) throw new Error("Invalid punycode");
      const digit = decodeDigit(input.charCodeAt(index));
      index += 1;
      if (digit >= BASE) throw new Error("Invalid punycode");
      i += digit * w;
      const t = k <= bias ? TMIN : k >= bias + TMAX ? TMAX : k - bias;
      if (digit < t) break;
      w *= BASE - t;
    }
    const outLen = output.length + 1;
    bias = adapt(i - oldi, outLen, oldi === 0);
    n += Math.floor(i / outLen);
    i %= outLen;
    output.splice(i, 0, n);
    i += 1;
  }

  return String.fromCodePoint(...output);
}

export function decodePunycodeLabel(label: string): string {
  const lower = label.toLowerCase();
  if (!lower.startsWith("xn--")) return label;
  try {
    return decodePunycodeBody(label.slice(4));
  } catch {
    return label;
  }
}

export function hostnameToUnicode(hostname: string): string {
  return hostname
    .split(".")
    .map((label) => decodePunycodeLabel(label))
    .join(".");
}
