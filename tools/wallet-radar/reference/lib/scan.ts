import { detectSecretMaterial, detectWalletInput } from "./detect";
import { scanEvmWallet } from "./evmScan";
import { scanSolanaWallet, SOLANA_BROWSER_RPCS, SOLANA_SERVER_RPCS } from "./solanaScan";
import type { EvmChainId, LookupOutcome } from "./types";

export async function scanPublicWallet(input: {
  address: string;
  chainId?: EvmChainId;
  fetchImpl?: typeof fetch;
  mode?: "server" | "browser";
}): Promise<LookupOutcome> {
  const secret = detectSecretMaterial(input.address);
  if (secret) {
    return { ok: false, status: "invalid", message: secret.message };
  }

  const detected = detectWalletInput(input.address);
  if (detected.blocked) {
    return { ok: false, status: "invalid", message: detected.message };
  }
  if (detected.kind === "invalid") {
    return { ok: false, status: "invalid", message: detected.message };
  }

  if (detected.kind === "solana") {
    return scanSolanaWallet(detected.address, {
      fetchImpl: input.fetchImpl,
      endpoints: input.mode === "browser" ? SOLANA_BROWSER_RPCS : SOLANA_SERVER_RPCS,
    });
  }

  return scanEvmWallet(detected.address, input.chainId ?? "1", {
    fetchImpl: input.fetchImpl,
  });
}
