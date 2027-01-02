import type { CreatorGroup, RankedToken, TokenSnapshot } from "../types";

export function groupByCreator(tokens: Array<TokenSnapshot | RankedToken>): CreatorGroup[] {
  const map = new Map<string, CreatorGroup>();

  for (const token of tokens) {
    const creator = token.rug?.creator?.trim();
    if (!creator) continue;
    const existing = map.get(creator);
    const danger = Boolean(token.rug?.dangerFlag || token.rug?.insiderFlag);
    if (!existing) {
      map.set(creator, {
        creator,
        mints: [token.mint],
        symbols: [token.symbol],
        serial: false,
        danger,
      });
      continue;
    }
    if (!existing.mints.includes(token.mint)) {
      existing.mints.push(token.mint);
      existing.symbols.push(token.symbol);
    }
    existing.danger = existing.danger || danger;
  }

  return [...map.values()]
    .map((group) => ({
      ...group,
      serial: group.mints.length >= 2,
    }))
    .sort((a, b) => Number(b.serial) - Number(a.serial) || b.mints.length - a.mints.length);
}

export function serialCreatorGroups(tokens: Array<TokenSnapshot | RankedToken>): CreatorGroup[] {
  return groupByCreator(tokens).filter((group) => group.serial);
}
