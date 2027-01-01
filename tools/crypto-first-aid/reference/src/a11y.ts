export function checklistAriaLabel(index: number, title: string): string {
  return `Mark step ${index + 1} done: ${title}`;
}

export function utcTimestamp(date = new Date()): string {
  return date.toISOString().replace(/\.\d{3}Z$/, "Z");
}
