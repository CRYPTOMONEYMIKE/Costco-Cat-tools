import { CA_REGEX, isValidSolanaCa } from "./base58";
import { looksLikeWalletSecret, STOP_MESSAGE } from "./secrets";

export type InputCheck =
  | { ok: true; mint: string }
  | { ok: false; error: string; stopped: boolean };

export function validateScanInput(raw: string): InputCheck {
  if (looksLikeWalletSecret(raw)) {
    return { ok: false, error: STOP_MESSAGE, stopped: true };
  }
  const mint = raw.trim();
  if (!mint) {
    return {
      ok: false,
      error: "Paste a Solana contract address, or tap a FICTIONAL DEMO button.",
      stopped: false,
    };
  }
  if (!CA_REGEX.test(mint) || !isValidSolanaCa(mint)) {
    return {
      ok: false,
      error: "That is not a valid Solana contract address. Use 32–44 base58 characters.",
      stopped: false,
    };
  }
  return { ok: true, mint };
}
