import { DEFAULT_HANDLE, HANDLE_MAX_LENGTH } from "../types";

const CONTROL_CHARS = /[\u0000-\u001F\u007F-\u009F\u200B-\u200F\u202A-\u202E\u2060-\u206F\uFEFF]/g;
const HTML_TAGS = /<\/?[^>]+>/g;
const HTML_ENTITIES = /&(#x?[0-9a-fA-F]+|[a-zA-Z]+);/g;
const DISALLOWED = /[^\p{L}\p{N} @._+-]/gu;

export function sanitizeHandle(raw: unknown): string {
  if (typeof raw !== "string") {
    return DEFAULT_HANDLE;
  }

  let value = raw.normalize("NFKC");
  value = value.replace(CONTROL_CHARS, "");
  value = value.replace(HTML_TAGS, "");
  value = value.replace(HTML_ENTITIES, "");
  value = value.replace(/[<>&"'`]/g, "");
  value = value.replace(DISALLOWED, "");
  value = value.replace(/\s+/g, " ").trim();

  if (value.length > HANDLE_MAX_LENGTH) {
    value = value.slice(0, HANDLE_MAX_LENGTH).trim();
  }

  return value.length > 0 ? value : DEFAULT_HANDLE;
}

export function clampHandleInput(raw: string): string {
  return raw.normalize("NFKC").replace(CONTROL_CHARS, "").slice(0, HANDLE_MAX_LENGTH * 2);
}
