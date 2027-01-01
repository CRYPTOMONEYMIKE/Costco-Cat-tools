import type {
  StakeReport,
  StakeState,
  ValidatorSnapshot,
  Verdict,
} from './types.ts'

function verdict(
  level: Verdict['level'],
  title: Verdict['title'],
  summary: string,
  reasons: string[],
): Verdict {
  return { level, title, summary, reasons }
}

export function rpcUnavailableVerdict(): Verdict {
  return verdict(
    'unavailable',
    "Couldn't Check (RPC Unavailable)",
    'The public Solana servers did not answer, so this tool cannot say the stake or validator is healthy.',
    ['No live chain data was loaded.', 'Try again in a minute, or check Solscan while the public RPC is busy.'],
  )
}

export function walletAddressVerdict(): Verdict {
  return verdict(
    'caution',
    'Caution',
    'This looks like a regular wallet address, not a stake account. Your staked SOL lives in a separate stake account.',
    [
      'Copy the stake account address from Phantom, Solflare, or Solscan.',
      'Then paste that stake account address here.',
    ],
  )
}

export function missingAccountVerdict(): Verdict {
  return verdict(
    'caution',
    'Caution',
    'No account was found at that address. Double-check that you copied the full stake account or vote account.',
    ['A brand-new unused address will also show up as missing.'],
  )
}

export function otherProgramVerdict(owner: string): Verdict {
  const voteAccount = owner === 'Vote111111111111111111111111111111111111111'
  return verdict(
    'caution',
    'Caution',
    voteAccount
      ? 'That address is a validator vote account, not a stake account. Switch to Validator Vote Account Check to inspect it.'
      : 'That address exists, but it is not a stake account. It belongs to a different Solana program.',
    voteAccount
      ? [`Account owner: ${owner}`, 'Use the button below to check this vote account.']
      : [`Account owner: ${owner}`, 'Paste a stake account address, or switch to Validator Vote Account Check if this is a vote pubkey.'],
  )
}

export function validatorNotFoundVerdict(): Verdict {
  return verdict(
    'caution',
    'Caution',
    'That vote account was not in the current or delinquent validator lists. It may be inactive, unstaked, or mistyped.',
    ['Copy the vote account from a validator page, not the validator identity / node address, unless they match.'],
  )
}

function stakeStateReason(state: StakeState): string | null {
  switch (state) {
    case 'Active':
      return 'This stake is Active, so it can earn rewards while the validator is voting.'
    case 'Activating':
      return 'This stake is still Activating. Rewards usually start after warmup finishes.'
    case 'Deactivating':
      return 'This stake is Deactivating. Wait until it is Inactive before you withdraw.'
    case 'Inactive':
      return 'This stake is already Inactive, so it is not earning new staking rewards. You do not need to deactivate it again.'
    case 'Uninitialized':
      return 'This stake account is Uninitialized and is not delegated to a validator.'
    default:
      return null
  }
}

function stakeIsSettled(state: StakeState): boolean {
  return state === 'Inactive' || state === 'Uninitialized'
}

export function buildStakeVerdict(report: Omit<StakeReport, 'verdict'>): Verdict {
  const reasons: string[] = []
  const stateReason = stakeStateReason(report.stakeState)
  if (stateReason) reasons.push(stateReason)

  let level: Verdict['level'] = 'healthy'

  if (report.source === 'live' && report.validatorMissing && report.votePubkey) {
    level = 'caution'
    reasons.push('The stake account loaded, but the validator vote account was not in the live validator list.')
    reasons.push('Validator commission and delinquent status could not be confirmed.')
  }

  if (!stakeIsSettled(report.stakeState)) {
    if (report.validator?.health === 'critical') {
      level = 'action'
      reasons.push(...report.validator.healthFlags)
    } else if (report.validator?.health === 'caution') {
      if (level === 'healthy') level = 'caution'
      reasons.push(...report.validator.healthFlags)
    }
  } else if (report.validator) {
    reasons.push(
      'The vote account shown is historical. This inactive stake is no longer earning from that validator.',
    )
  }

  if (report.authoritiesMatch === false) {
    level = 'action'
    reasons.push(
      'The withdraw authority is different from the stake authority. Only keep this setup if you trust that withdrawer completely.',
    )
  }

  if (report.lockup?.active) {
    if (level === 'healthy') level = 'caution'
    reasons.push(
      'An active lockup is set. The custodian can block withdrawals until the lockup epoch or time ends.',
    )
  }

  if (report.stakeState !== 'Active' && level === 'healthy') {
    level = 'caution'
  }

  if (level === 'action') {
    return verdict(
      'action',
      'Action Needed',
      report.stakeState === 'Inactive'
        ? 'This stake is already inactive, but a withdraw-authority or lockup detail still needs a closer look before you move the SOL.'
        : 'This stake needs a closer look. A 13-year-old version: something here can stop you from earning rewards or moving your SOL.',
      reasons,
    )
  }
  if (level === 'caution') {
    return verdict(
      'caution',
      'Caution',
      report.stakeState === 'Inactive'
        ? report.lockup?.active
          ? 'This stake is inactive, but an active lockup can still block withdrawals until it expires or the custodian signs.'
          : 'This stake is already inactive. You can withdraw it when you are ready; there is nothing left to deactivate.'
        : 'This stake is readable, but one or more details deserve a second look before you leave it alone.',
      reasons,
    )
  }
  return verdict(
    'healthy',
    'Healthy',
    'This stake looks healthy: it is active, the validator is voting, commission is not high, and the withdraw authority matches.',
    reasons,
  )
}

export function buildValidatorVerdict(validator: ValidatorSnapshot): Verdict {
  if (validator.health === 'critical') {
    return verdict(
      'action',
      'Action Needed',
      'This validator is not a safe place to leave stake if you want rewards.',
      validator.healthFlags,
    )
  }
  if (validator.health === 'caution') {
    return verdict(
      'caution',
      'Caution',
      'This validator is voting, but the commission is high enough that you should compare other validators.',
      validator.healthFlags,
    )
  }
  return verdict(
    'healthy',
    'Healthy',
    'This validator is voting and its commission is not in the caution range.',
    [
      `Commission is ${validator.commission}%.`,
      'It is in the current validator set, so it is not marked delinquent.',
    ],
  )
}

