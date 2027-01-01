import { VOTE_PROGRAM_ID } from './address.ts'
import { isAbortError, rpcCall, RpcError } from './rpc.ts'
import { fetchSolUsd } from './price.ts'
import { preflightLookupInput } from './preflight.ts'
import {
  classifyAccountKind,
  classifyStakeState,
  parseStakeAccount,
  authoritiesMatch,
  withLockupStatus,
  type AccountInfoValue,
} from './stake.ts'
import {
  findVoteAccount,
  toValidatorSnapshot,
  totalActivatedStake,
  type VoteAccountsResult,
} from './validator.ts'
import {
  buildStakeVerdict,
  buildValidatorVerdict,
  missingAccountVerdict,
  otherProgramVerdict,
  rpcUnavailableVerdict,
  validatorNotFoundVerdict,
  walletAddressVerdict,
} from './verdict.ts'
import type { CheckReport, StakeReport, ValidatorReport } from './types.ts'

interface EpochInfo {
  epoch: number
}

interface AccountInfoResult {
  value: AccountInfoValue | null
}

export interface LookupOptions {
  signal?: AbortSignal
  fetchImpl?: typeof fetch
  nowUnixSeconds?: number
  includePrice?: boolean
  priceTimeoutMs?: number
}

function asAccountInfo(value: AccountInfoValue | null): AccountInfoValue | null {
  if (value === null) return null
  return {
    lamports: value.lamports,
    owner: value.owner,
    data: value.data,
  }
}

async function loadPrice(options: LookupOptions): Promise<number | null> {
  if (options.includePrice === false) return null
  return fetchSolUsd({
    signal: options.signal,
    fetchImpl: options.fetchImpl,
    timeoutMs: options.priceTimeoutMs,
  })
}

export async function checkStakeAccount(
  rawInput: string,
  options: LookupOptions = {},
): Promise<CheckReport> {
  const preflight = preflightLookupInput(rawInput)
  if (!preflight.ok) {
    if (preflight.reason === 'secret') {
      throw new Error('Secret input must be rejected before any network lookup.')
    }
    throw new Error('Enter a valid Solana address before looking it up.')
  }

  try {
    const [accountResult, epochInfo, solUsd] = await Promise.all([
      rpcCall<AccountInfoResult>(
        'getAccountInfo',
        [preflight.address, { encoding: 'jsonParsed', commitment: 'finalized' }],
        options,
      ),
      rpcCall<EpochInfo>('getEpochInfo', [{ commitment: 'finalized' }], options),
      loadPrice(options),
    ])

    const account = asAccountInfo(accountResult.value)
    const kind = classifyAccountKind(account)

    if (kind === 'missing') {
      return {
        kind: 'missing',
        address: preflight.address,
        verdict: missingAccountVerdict(),
      }
    }

    if (kind === 'wallet' && account) {
      return {
        kind: 'wallet',
        source: 'live',
        address: preflight.address,
        owner: account.owner,
        verdict: walletAddressVerdict(),
      }
    }

    if (kind !== 'stake' || account === null) {
      const owner = account?.owner ?? 'unknown'
      return {
        kind: 'other',
        source: 'live',
        address: preflight.address,
        owner,
        isVoteAccount: owner === VOTE_PROGRAM_ID,
        verdict: otherProgramVerdict(owner),
      }
    }

    const parsed = parseStakeAccount(account)
    const nowUnixSeconds = options.nowUnixSeconds ?? Math.floor(Date.now() / 1000)
    const lockup = withLockupStatus(parsed?.lockup ?? null, epochInfo.epoch, nowUnixSeconds)
    const stakeState = classifyStakeState(parsed, epochInfo.epoch)
    const votePubkey = parsed?.votePubkey ?? null

    let validator = null
    let validatorMissing = false
    if (votePubkey) {
      const voteAccounts = await rpcCall<VoteAccountsResult>(
        'getVoteAccounts',
        [{ commitment: 'finalized', votePubkey }],
        options,
      )
      const found = findVoteAccount(voteAccounts, votePubkey)
      if (found) {
        validator = toValidatorSnapshot(found.record, found.delinquent, null)
      } else {
        validatorMissing = true
      }
    }

    const draft: Omit<StakeReport, 'verdict'> = {
      kind: 'stake',
      source: 'live',
      exampleLabel: null,
      address: preflight.address,
      currentEpoch: epochInfo.epoch,
      stakeState,
      accountLamports: BigInt(account.lamports),
      rentExemptReserveLamports: parsed?.rentExemptReserveLamports ?? 0n,
      stakedLamports: parsed?.stakedLamports ?? 0n,
      votePubkey,
      staker: parsed?.staker ?? null,
      withdrawer: parsed?.withdrawer ?? null,
      authoritiesMatch: authoritiesMatch(parsed?.staker ?? null, parsed?.withdrawer ?? null),
      lockup,
      validator,
      validatorMissing,
      solUsd,
    }

    return { ...draft, verdict: buildStakeVerdict(draft) }
  } catch (error) {
    if (options.signal?.aborted) throw error
    if (error instanceof RpcError || error instanceof Error || isAbortError(error)) {
      return { kind: 'rpc-unavailable', verdict: rpcUnavailableVerdict() }
    }
    return { kind: 'rpc-unavailable', verdict: rpcUnavailableVerdict() }
  }
}

export async function checkValidator(
  rawInput: string,
  options: LookupOptions = {},
): Promise<CheckReport> {
  const preflight = preflightLookupInput(rawInput)
  if (!preflight.ok) {
    if (preflight.reason === 'secret') {
      throw new Error('Secret input must be rejected before any network lookup.')
    }
    throw new Error('Enter a valid Solana vote account before looking it up.')
  }

  try {
    const [voteAccounts, epochInfo, solUsd] = await Promise.all([
      rpcCall<VoteAccountsResult>('getVoteAccounts', [{ commitment: 'finalized' }], options),
      rpcCall<EpochInfo>('getEpochInfo', [{ commitment: 'finalized' }], options),
      loadPrice(options),
    ])

    const found = findVoteAccount(voteAccounts, preflight.address)
    if (!found) {
      return {
        kind: 'missing',
        address: preflight.address,
        verdict: validatorNotFoundVerdict(),
      }
    }

    const validator = toValidatorSnapshot(
      found.record,
      found.delinquent,
      totalActivatedStake(voteAccounts),
    )
    const report: ValidatorReport = {
      kind: 'validator',
      source: 'live',
      exampleLabel: null,
      currentEpoch: epochInfo.epoch,
      validator,
      solUsd,
      verdict: buildValidatorVerdict(validator),
    }
    return report
  } catch (error) {
    if (options.signal?.aborted) throw error
    return { kind: 'rpc-unavailable', verdict: rpcUnavailableVerdict() }
  }
}

