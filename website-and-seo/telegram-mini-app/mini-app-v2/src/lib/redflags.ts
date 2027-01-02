import redflags from "../../data/redflags.json";

export type RedFlag = {
  id: string;
  example: boolean;
  ticker: string;
  ca: string;
  date: string;
  summary: string;
  link: string;
};

function safeLink(link: string): string | null {
  try {
    const url = new URL(link);
    if (url.protocol !== "https:") return null;
    return url.toString();
  } catch {
    return null;
  }
}

export function loadRedFlags(): { updated: string; note: string; items: RedFlag[] } {
  const items: RedFlag[] = [];
  for (const item of redflags.items ?? []) {
    const link = safeLink(item.link);
    if (!item.ticker || !item.ca || !item.date || !item.summary || !link) continue;
    items.push({
      id: String(item.id),
      example: Boolean(item.example),
      ticker: String(item.ticker).slice(0, 24),
      ca: String(item.ca).slice(0, 64),
      date: String(item.date).slice(0, 32),
      summary: String(item.summary).slice(0, 500),
      link,
    });
  }
  items.sort((a, b) => b.date.localeCompare(a.date));
  return {
    updated: String(redflags.updated ?? ""),
    note: String(redflags.note ?? ""),
    items,
  };
}
