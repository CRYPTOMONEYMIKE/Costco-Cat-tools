export type FlowValue = number | null;

export type EtfRow = {
  date: string;
  funds: Record<string, FlowValue>;
  total: number | "unknown" | null;
  incomplete: boolean;
};

export type EtfParseResult = {
  funds: string[];
  latest: EtfRow | null;
  recent: EtfRow[];
};

const SKIP_LABELS = new Set(["fee", "staking fee", "seed", "total", "average", "maximum", "minimum", ""]);

function decodeEntities(text: string): string {
  return text
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&#(\d+);/g, (_, n) => String.fromCharCode(Number(n)))
    .replace(/&[a-z]+;/gi, " ");
}

function cellText(html: string): string {
  return decodeEntities(html.replace(/<[^>]+>/g, " ")).replace(/\s+/g, " ").trim();
}

function parseRows(tableHtml: string): string[][] {
  const rows: string[][] = [];
  const rowRe = /<tr\b[^>]*>([\s\S]*?)<\/tr>/gi;
  let rowMatch: RegExpExecArray | null;
  while ((rowMatch = rowRe.exec(tableHtml))) {
    const cells: string[] = [];
    const cellRe = /<t[hd]\b[^>]*>([\s\S]*?)<\/t[hd]>/gi;
    let cellMatch: RegExpExecArray | null;
    while ((cellMatch = cellRe.exec(rowMatch[1] ?? ""))) {
      cells.push(cellText(cellMatch[1] ?? ""));
    }
    if (cells.length) rows.push(cells);
  }
  return rows;
}

function extractTable(html: string): string {
  const match = html.match(/<table\b[^>]*class="[^"]*etf[^"]*"[^>]*>[\s\S]*?<\/table>/i);
  if (match) return match[0];
  const fallback = html.match(/<table\b[^>]*>[\s\S]*?<\/table>/i);
  if (!fallback) throw new Error("no table");
  return fallback[0];
}

function looksLikeTicker(value: string): boolean {
  return /^[A-Z]{2,5}$/.test(value);
}

function parseFlowCell(raw: string): { kind: "dash" | "empty" | "number"; value: number | null } {
  const text = raw.replace(/,/g, "").trim();
  if (text === "-" || text === "—") return { kind: "dash", value: null };
  if (text === "") return { kind: "empty", value: null };
  const paren = text.match(/^\(([-+]?\d+(?:\.\d+)?)\)$/);
  if (paren) return { kind: "number", value: -Number(paren[1]) };
  if (/^[-+]?\d+(?:\.\d+)?$/.test(text)) return { kind: "number", value: Number(text) };
  return { kind: "empty", value: null };
}

function headerMap(rows: string[][]): { columns: string[]; totalIndex: number; start: number } {
  let width = 0;
  let headerEnd = 0;
  for (let i = 0; i < Math.min(rows.length, 8); i++) {
    const row = rows[i]!;
    width = Math.max(width, row.length);
    const tickerCount = row.filter(looksLikeTicker).length;
    const hasTotal = row.some((cell) => cell.toLowerCase() === "total");
    if (hasTotal || tickerCount >= 3) headerEnd = i + 1;
  }
  if (headerEnd === 0) throw new Error("could not map fund headers");

  const columns: string[] = [];
  let totalIndex = -1;
  for (let col = 0; col < width; col++) {
    let ticker = "";
    for (let i = 0; i < headerEnd; i++) {
      const cell = rows[i]?.[col] ?? "";
      if (cell.toLowerCase() === "total") totalIndex = col;
      if (looksLikeTicker(cell)) ticker = cell;
    }
    columns[col] = ticker;
  }
  if (totalIndex < 0) totalIndex = width - 1;
  const funds = columns.filter((name, index) => name && index !== totalIndex);
  if (funds.length < 3) throw new Error("could not map fund headers");
  return { columns, totalIndex, start: headerEnd };
}

function almostEqual(a: number, b: number, fundCount: number): boolean {
  const tolerance = Math.max(0.15, fundCount * 0.051);
  return Math.abs(a - b) <= tolerance;
}

export function parseFarsideHtml(html: string, recentLimit = 10): EtfParseResult {
  const rows = parseRows(extractTable(html));
  const { columns, totalIndex, start } = headerMap(rows);
  const funds = columns.filter((name, index) => name && index !== totalIndex);
  const daily: EtfRow[] = [];

  for (let i = start; i < rows.length; i++) {
    const row = rows[i]!;
    const label = (row[0] ?? "").trim();
    if (SKIP_LABELS.has(label.toLowerCase())) continue;
    if (!/^\d{1,2}\s+[A-Za-z]{3}\s+\d{4}$/.test(label)) continue;

    const fundValues: Record<string, FlowValue> = {};
    let dashCount = 0;
    let numberCount = 0;
    for (let col = 0; col < columns.length; col++) {
      const name = columns[col];
      if (!name || col === totalIndex) continue;
      const parsed = parseFlowCell(row[col] ?? "");
      if (parsed.kind === "dash") dashCount += 1;
      if (parsed.kind === "number") numberCount += 1;
      fundValues[name] = parsed.kind === "number" ? parsed.value : null;
    }

    const incomplete = dashCount === funds.length && numberCount === 0;
    const totalParsed = parseFlowCell(row[totalIndex] ?? "");
    daily.push({
      date: label,
      funds: fundValues,
      total: totalParsed.kind === "number" ? totalParsed.value : null,
      incomplete,
    });
  }

  const usable = daily.filter((row) => !row.incomplete);
  const checked = usable.map((row, indexFromOldest) => {
    const fromNewest = usable.length - 1 - indexFromOldest;
    if (fromNewest >= recentLimit) return row;
    const values = funds.map((name) => row.funds[name]);
    if (values.some((value) => value === null || value === undefined)) {
      return { ...row, total: "unknown" as const };
    }
    const sum = values.reduce<number>((acc, value) => acc + (value ?? 0), 0);
    if (typeof row.total !== "number" || !almostEqual(sum, row.total, funds.length)) {
      return { ...row, total: "unknown" as const };
    }
    return row;
  });

  const recent = checked.slice(-recentLimit).reverse();
  return { funds, latest: recent[0] ?? null, recent };
}
