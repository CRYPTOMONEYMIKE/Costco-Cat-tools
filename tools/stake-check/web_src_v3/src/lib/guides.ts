export const FIX_STEPS = [
  {
    title: '1. Deactivate the stake',
    body: 'In Phantom or Solflare, open the stake account and choose Unstake / Deactivate. This tells Solana to stop delegating to the bad validator.',
  },
  {
    title: '2. Wait for the epoch to finish',
    body: 'The stake shows Deactivating, then Inactive. This usually takes about 2 to 3 days. You cannot withdraw until it is Inactive.',
  },
  {
    title: '3. Withdraw or re-delegate',
    body: 'When the stake is Inactive, withdraw the SOL back to your wallet. If you still want to stake, create a new stake to a validator with a fair commission that is actually voting.',
  },
] as const

export const FIND_STAKE_STEPS = [
  {
    title: 'Phantom',
    body: 'Open Solana in your token list. On the browser extension, look under Native Stakes / Your stake / Other, then open the stake account and copy its address. On mobile, open Solana, then Earn or Your Positions, then Native.',
  },
  {
    title: 'Solflare',
    body: 'Open the Staking tab. Your staking accounts are listed separately from your main wallet. Open a stake account and copy that stake account address.',
  },
  {
    title: 'Solscan',
    body: 'Paste your wallet address into Solscan, open the Stake Accounts tab, then copy the stake account address. Your wallet address and your stake account address are different.',
  },
] as const

