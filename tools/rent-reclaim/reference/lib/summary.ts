import { formatSol, formatUsd, type RentReport } from "./rent";

export interface ScanSummary {
  headline: string;
  detail: string;
}

export function buildSummary(report: RentReport, options?: { demoName?: string }): ScanSummary {
  const emptyCount = report.emptyCloseable.length;
  const frozenEmpty = report.frozenEmpty.length;
  const sol = formatSol(report.recoverableLamports, 4);
  const usd = formatUsd(report.recoverableUsd);
  const prefix = options?.demoName ? `${options.demoName}: ` : "";

  if (emptyCount === 0 && frozenEmpty === 0 && report.dustCount === 0) {
    return {
      headline: `${prefix}This wallet has 0 empty token accounts. Nothing to reclaim right now.`,
      detail:
        "No empty SPL Token or Token-2022 accounts are locking rent that can be closed. Keep any account that still holds tokens you want.",
    };
  }

  if (emptyCount === 0 && frozenEmpty > 0) {
    return {
      headline: `${prefix}You have ${frozenEmpty} empty token accounts, but they are frozen, so that rent cannot be closed from here.`,
      detail:
        "A frozen token account cannot be closed until the mint's freeze authority thaws it. Ignore anyone who asks you to connect a wallet or paste a seed phrase to “unfreeze” an account.",
    };
  }

  const frozenBit =
    report.frozenCount > 0
      ? ` ${report.frozenCount} frozen account${report.frozenCount === 1 ? "" : "s"} cannot be closed.`
      : "";
  const dustBit =
    report.dustCount > 0
      ? ` ${report.dustCount} dust account${report.dustCount === 1 ? "" : "s"} still hold a tiny balance and need a burn before they can be closed.`
      : "";

  return {
    headline: `${prefix}You have ${emptyCount} empty token account${emptyCount === 1 ? "" : "s"} locking up ${sol} SOL (~${usd}) in rent — here's how to reclaim it safely without getting drained by a fake SOL Incinerator site.`,
    detail: `Closeable empty accounts: ${report.splEmptyCloseable} SPL Token and ${report.token2022EmptyCloseable} Token-2022. Recoverable rent uses each account's exact lamports.${frozenBit}${dustBit} This page never connects a wallet and never asks you to sign.`,
  };
}
