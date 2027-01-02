import { hostnameToUnicode } from "./punycode";

const CONFUSABLES: Record<string, string> = {
  а: "a",
  е: "e",
  о: "o",
  р: "p",
  с: "c",
  у: "y",
  х: "x",
  і: "i",
  ј: "j",
  ѕ: "s",
  ԁ: "d",
  ԛ: "q",
  ԝ: "w",
  Α: "a",
  Β: "b",
  Ε: "e",
  Ζ: "z",
  Η: "h",
  Ι: "i",
  Κ: "k",
  Μ: "m",
  Ν: "n",
  Ο: "o",
  Ρ: "p",
  Τ: "t",
  Υ: "y",
  Χ: "x",
  α: "a",
  ο: "o",
  ρ: "p",
  ν: "v",
  τ: "t",
  ι: "i",
  κ: "k",
  "à": "a",
  "á": "a",
  "â": "a",
  "ã": "a",
  "ä": "a",
  "å": "a",
  "è": "e",
  "é": "e",
  "ê": "e",
  "ë": "e",
  "ì": "i",
  "í": "i",
  "î": "i",
  "ï": "i",
  "ò": "o",
  "ó": "o",
  "ô": "o",
  "õ": "o",
  "ö": "o",
  "ù": "u",
  "ú": "u",
  "û": "u",
  "ü": "u",
  "ý": "y",
  "ÿ": "y",
  "ñ": "n",
  "ç": "c",
  "š": "s",
  "ž": "z",
  "ł": "l",
};

export function unicodeFromHostname(hostname: string): string {
  return hostnameToUnicode(hostname);
}

export function foldHomoglyphs(input: string): string {
  const nfkc = input.normalize("NFKC").toLowerCase();
  const stripped = nfkc.normalize("NFD").replace(/\p{M}+/gu, "");
  let out = "";
  for (const ch of stripped) {
    out += CONFUSABLES[ch] ?? ch;
  }
  return out;
}

export function hasNonAscii(input: string): boolean {
  return /[^\u0000-\u007f]/.test(input);
}

export function hasPunycode(hostname: string): boolean {
  return hostname
    .toLowerCase()
    .split(".")
    .some((label) => label.startsWith("xn--"));
}

export function detectHomoglyphs(hostname: string, unicodeHostname: string): {
  punycode: boolean;
  unicode: boolean;
  mixedScript: boolean;
  folded: string;
} {
  const punycode = hasPunycode(hostname);
  const unicode = hasNonAscii(unicodeHostname) || hasNonAscii(hostname);
  const folded = foldHomoglyphs(unicodeHostname || hostname);
  const mixedScript = unicode && /[a-z]/i.test(folded);
  return { punycode, unicode, mixedScript, folded };
}
