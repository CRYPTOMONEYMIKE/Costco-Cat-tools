/// <reference types="vite/client" />

declare module "*.mjs" {
  export function isMint(value: unknown): boolean;
  export function sanitizeRpc(payload: unknown): {
    jsonrpc: string;
    id: unknown;
    method: string;
    params: unknown[];
  } | null;
  export function validRpc(payload: unknown): boolean;
}
