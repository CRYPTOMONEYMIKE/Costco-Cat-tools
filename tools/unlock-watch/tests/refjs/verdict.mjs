// src/lib/constants.ts
var NO_VAULTS_HEADLINE = "No on-chain lock vaults found among the top 100 holders";
var UNAVAILABLE_HEADLINE = "Couldn't check (RPC / API unavailable)";

// src/lib/format.ts
function formatTokenAmount(amount, digits = 2) {
  if (!Number.isFinite(amount)) return "unknown";
  const abs = Math.abs(amount);
  if (abs >= 1e9) {
    return `${(amount / 1e9).toLocaleString(void 0, { maximumFractionDigits: digits })} billion`;
  }
  if (abs >= 1e6) {
    return `${(amount / 1e6).toLocaleString(void 0, { maximumFractionDigits: digits })} million`;
  }
  return amount.toLocaleString(void 0, { maximumFractionDigits: digits });
}
function formatExactAmount(amount) {
  if (!Number.isFinite(amount)) return "unknown";
  return amount.toLocaleString(void 0, { maximumFractionDigits: 4 });
}
function formatPercent(part, whole) {
  if (!Number.isFinite(part) || !Number.isFinite(whole) || whole <= 0) {
    return "unknown";
  }
  const pct = part / whole * 100;
  if (pct > 0 && pct < 0.01) return "<0.01%";
  return `${pct.toLocaleString(void 0, { maximumFractionDigits: 2 })}%`;
}
function rawToUi(raw, decimals) {
  const base = 10 ** decimals;
  return Number(raw) / base;
}
function formatUtc(timestamp) {
  if (!Number.isFinite(timestamp) || timestamp <= 0) return "unknown date";
  const formatted = new Date(timestamp * 1e3).toLocaleString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "UTC"
  });
  return `${formatted} UTC`;
}

// src/lib/verdict.ts
function sumBalance(vaults) {
  return vaults.reduce((total, vault) => total + vault.balanceUi, 0);
}
function sumRaw(vaults, key) {
  let total = 0n;
  for (const vault of vaults) {
    const value = vault[key];
    if (value === null) return null;
    total += value;
  }
  return total;
}
function eventAmountUi(vault, amountRaw, decimals) {
  if (!vault.decoded) return vault.balanceUi;
  return rawToUi(amountRaw, decimals);
}
function summarizeUnlockWave(vaults, decimals) {
  const dated = vaults.filter((vault) => vault.nextUnlock !== null).sort(
    (a, b) => (a.nextUnlock?.timestamp ?? 0) - (b.nextUnlock?.timestamp ?? 0)
  );
  const first = dated[0];
  if (!first?.nextUnlock) return null;
  const windowEnd = first.nextUnlock.timestamp + 24 * 60 * 60;
  let amountUi = 0;
  let vaultCount = 0;
  for (const vault of dated) {
    const event = vault.nextUnlock;
    if (!event || event.timestamp > windowEnd) continue;
    amountUi += eventAmountUi(vault, event.amountRaw, decimals);
    vaultCount += 1;
  }
  return {
    timestamp: first.nextUnlock.timestamp,
    amountUi,
    vaultCount
  };
}
function buildVerdict(result) {
  if (result.status === "blocked") {
    return {
      tone: "blocked",
      headline: "Secret input rejected",
      paragraphs: [result.message],
      nextUnlockLabel: null
    };
  }
  if (result.status === "invalid") {
    return {
      tone: "invalid",
      headline: "That mint address is not valid",
      paragraphs: [result.message],
      nextUnlockLabel: null
    };
  }
  if (result.status === "unavailable") {
    return {
      tone: "unavailable",
      headline: UNAVAILABLE_HEADLINE,
      paragraphs: [
        "The public holder list or a Solana RPC did not answer, so this page cannot say whether lock vaults are present.",
        "A failed check is not a clean bill of health. Try again in a minute.",
        result.reason && result.reason !== UNAVAILABLE_HEADLINE ? `Detail: ${result.reason}` : "No lock result was recorded for this mint."
      ],
      nextUnlockLabel: null
    };
  }
  const { vaults, coverage } = result;
  const missingNote = coverage.accountsMissing > 0 ? `${coverage.accountsMissing} of the top holder accounts had no on-chain account data (such as empty PDAs or closed accounts), so this check may have missed a vault.` : null;
  if (vaults.length === 0) {
    return {
      tone: "clear",
      headline: NO_VAULTS_HEADLINE,
      paragraphs: [
        `This check looked at ${coverage.holdersChecked} of the top ${coverage.holdersReturned} holders for this mint.`,
        ...missingNote ? [missingNote] : [],
        "That only means none of those top holders were Jupiter Lock or Streamflow vaults. Smaller vaults, or vaults outside the top 100, can still exist.",
        "It is still worth reading the project\u2019s own unlock notes, and checking again later if a large wallet suddenly appears."
      ],
      nextUnlockLabel: null
    };
  }
  const held = sumBalance(vaults);
  const heldPct = formatPercent(held, coverage.supplyUi);
  const stillLockedRaw = sumRaw(vaults, "stillTimeLockedRaw");
  const claimableRaw = sumRaw(vaults, "claimableNowRaw");
  const next = summarizeUnlockWave(vaults, coverage.decimals);
  const paragraphs = [
    `We found ${vaults.length} lock or vesting vault${vaults.length === 1 ? "" : "s"} among the top 100 holders.`,
    `Those vaults still hold about ${formatTokenAmount(held)} tokens (${formatExactAmount(held)}), which is ${heldPct} of the total supply.`
  ];
  if (stillLockedRaw !== null && claimableRaw !== null) {
    const stillUi = rawToUi(stillLockedRaw, coverage.decimals);
    const claimUi = rawToUi(claimableRaw, coverage.decimals);
    paragraphs.push(
      `About ${formatTokenAmount(stillUi)} of that is still time-locked, so the recipient cannot take it yet. About ${formatTokenAmount(claimUi)} is already unlocked and could be claimed now.`
    );
  } else {
    paragraphs.push(
      "At least one vault was detected without a fully readable schedule, so the locked-versus-claimable split is incomplete. The timeline still shows the vault balance."
    );
  }
  if (next) {
    const waveLabel = next.vaultCount > 1 ? `The next unlock wave starts ${formatUtc(next.timestamp)}. ${next.vaultCount} vaults unlock within 24 hours, totaling about ${formatTokenAmount(next.amountUi)} tokens (${formatPercent(next.amountUi, coverage.supplyUi)} of supply).` : `The next major unlock is ${formatUtc(next.timestamp)}. About ${formatTokenAmount(next.amountUi)} tokens (${formatPercent(next.amountUi, coverage.supplyUi)} of supply) become claimable around then.`;
    paragraphs.push(waveLabel);
    paragraphs.push(
      "For a buyer, that date matters because newly claimable tokens can be moved or sold after the recipient claims them. A lock is a timer, not a promise that the tokens will never reach the market."
    );
  } else {
    paragraphs.push(
      "No future unlock date is left on the decoded schedules. Tokens still sitting in a vault may already be claimable, or the schedule could not be read."
    );
  }
  if (missingNote) paragraphs.push(missingNote);
  paragraphs.push(
    "This page only inspected the top 100 holders. It is a flashlight, not a full map of every lock on Solana."
  );
  return {
    tone: "locks",
    headline: `${vaults.length} lock vault${vaults.length === 1 ? "" : "s"} found in the top 100 holders`,
    paragraphs,
    nextUnlockLabel: next ? formatUtc(next.timestamp) : null
  };
}
export {
  buildVerdict,
  summarizeUnlockWave
};
