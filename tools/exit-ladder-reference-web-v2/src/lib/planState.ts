import type { LadderRungInput, TradeInputs } from './types'
import type { TokenSnapshot } from './market'

export function displayTargetMcap(rung: LadderRungInput, entryMcapUsd: number | null): number {
  if (entryMcapUsd && entryMcapUsd > 0 && rung.multiplier > 0) {
    return entryMcapUsd * rung.multiplier
  }
  return Number.isFinite(rung.targetMcap) && rung.targetMcap > 0 ? rung.targetMcap : 0
}

export function syncRungTargetMcaps(rungs: LadderRungInput[], entryMcapUsd: number | null): LadderRungInput[] {
  return rungs.map((rung) => ({
    ...rung,
    targetMcap: displayTargetMcap(rung, entryMcapUsd),
  }))
}

export function applyTokenSnapshot(inputs: TradeInputs, snapshot: TokenSnapshot): TradeInputs {
  const entryMcapUsd = snapshot.marketCapUsd
  return {
    ...inputs,
    mint: snapshot.mint,
    tokenSymbol: snapshot.symbol,
    tokenName: snapshot.name,
    entryPriceUsd: snapshot.priceUsd,
    entryMcapUsd,
    rungs: syncRungTargetMcaps(inputs.rungs, entryMcapUsd),
  }
}

export function nextRungId(sequence: number): string {
  return `rung-${sequence}`
}

export function shouldApplyFetchedSolPrice(userEditedSolPrice: boolean, fetchedPrice: number | null): boolean {
  return !userEditedSolPrice && fetchedPrice !== null && Number.isFinite(fetchedPrice) && fetchedPrice > 0
}
