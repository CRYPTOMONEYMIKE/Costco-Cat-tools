# Costco Cat Token-Account Hijack Check (hijack-check, Telegram v1, Dec 25 2026)

Read-only. Given a PUBLIC Solana wallet (or a Solscan / Solana Explorer / SolanaFM / Solana Beach account link),
the check answers "were my token accounts handed to someone else?". A scam transaction can hide a
SetAuthority (AccountOwner) on the victim's token accounts, or a System Assign on the wallet itself. Nothing moves
at that moment, but afterwards someone else controls those accounts, and they disappear from a plain
getTokenAccountsByOwner wallet scan.

Checks:
- Wallet account owner via getAccountInfo. Not the System Program = takeover, when the history shows the Assign on
  the wallet or the account has no data. A program-owned address that holds program data and has no Assign in its
  history is labelled as a program account, not a hijacked wallet.
- History: getSignaturesForAddress (newest 200) + getTransaction (jsonParsed, 6 parallel reads, 80 s budget).
  Looks for SPL Token / Token-2022 SetAuthority with authorityType = AccountOwner signed by this wallet that hands
  one of its token accounts to another owner (a change back to the same owner is a no-op and ignored; changes on
  other people's accounts are ignored; failed transactions are ignored), System Assign / AssignWithSeed on the
  wallet itself (Assign on other accounts, e.g. new token accounts or pump.fun curves, is ignored), and token
  accounts closed or moved after an authority change.
- getMultipleAccounts: current state of each reassigned token account (exists? owner now? balance?) and of each new
  owner. A new owner that is a program or PDA (staking, escrow, vesting, LP) is labelled and gives CHECK THIS, not
  HIJACKED. An account handed away that is owned by the wallet again gives CHECK THIS.
- getTokenAccountsByOwner (SPL Token + Token-2022): a delegate with a delegated amount above 0 gives CHECK THIS.
  A foreign close authority is listed as a note only: on the Dec 25 sample wallets it was common and set on purpose
  (rent-reclaim services, frozen launchpad / lock tokens), so it does not change the verdict.

Verdicts, plain English first: HIJACKED / CHECK THIS / NO HIJACK SIGNS / COULD NOT CHECK (never green when history
or token-account data is missing). HIJACKED adds urgent steps and points to /firstaid. Technical evidence below,
read-only / NFA notes.

## Live tuning (Dec 25 2026, 14 public wallets from /workspace/next_tool_research_2026-12-25/wallets.txt)
13 clean, 1 CHECK THIS (a real delegate). No false HIJACKED. Assign instructions seen in those histories were all on
other accounts, and SetAuthority closeAccount changes were common; neither is flagged. Scan time 5-44 s.

## Commands
- /hijackcheck - how to use
- /hijackcheck <public wallet address> or a Solscan / Solana Explorer account link - live check
- /hijackcheck demo - demo list; /hijackcheck demo hijacked | demo watch | demo clean (offline, made-up data)
- Alias: /tokentakeover.
- /tools button: "🕵️ Token Hijack Check (/hijackcheck)" (callback hijackcheck:how), shown while public.

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secret Guard copied unchanged from sweeper-check / Holder Entry Map (identical SHA-256 for secret_guard.py and
  web_secrets.py); inputs.py link checks (base64 "+" and "/" keypair checks) identical apart from demo aliases and
  the command name in the invalid-input message. Secrets are refused before any logging or network call, redacted in
  recent.jsonl, and the pasted message is deleted when possible.
- Read-only RPC methods only: getAccountInfo, getSignaturesForAddress, getTransaction, getTokenAccountsByOwner,
  getMultipleAccounts. Public endpoints: mainnet-beta, Pocket, PublicNode (Helius last; it was out of quota).

## Known limits
- Reads the newest 200 signatures only; an older hijack can be missed.
- Only sees token accounts that appear in that history.

## Layout
- hijackcheck/: inputs, scan, demos, render, check, net, secret_guard, web_secrets, addresses, base58,
  bip39_english, jsutil, jsnum
- cli.py: python3 cli.py [wallet | link | demo hijacked|watch|clean]
- tests/: python3 -m unittest discover -s tests -v
- telegram_integration/: hijack_check_tg.py, test_hijack_check_tg.py, modified bot.py / free_tools_menu.py / config.json
- backups_before_change/: bot files before the change (also /workspace/change-backups/hijack-check-20261225/)
- Config: config.json -> "hijack_check": {"mode": "off|admins|public", "user_cooldown_seconds": 30}. Live: public.
