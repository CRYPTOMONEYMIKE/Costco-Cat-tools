# Costco Cat Sign Decoder (sign-decoder, Telegram v1, Dec 25 2026)

Read-only before-you-sign Solana transaction decoder. Paste a base64 or base58 transaction (legacy, v0 with address
lookup tables, or v1), a transaction signature, or a Solscan / Solana Explorer transaction link. It explains every
instruction in plain English and gives a verdict: STOP (drainer / takeover risk), CAUTION (high-risk permission) or
LOOKS STANDARD.

Ported from the Costco Cat Before-You-Sign Solana Transaction Decoder web app (source in `reference/`, copied from
`/tmp/kep441_scan/bundles/sign-decoder`; its own vitest suite passes 23/23). The earlier checker run on that web bundle
failed only because `vite/client` types were missing without node_modules; with its lockfile install, tsc is clean.

## Commands
- `/signdecoder` - how to use
- `/signdecoder <base64 or base58 transaction>` - offline decode plus a read-only simulation (never signs or sends)
- `/signdecoder <transaction signature>` or a Solscan transaction link - looks up the landed transaction
- `/signdecoder demo` - list demos; `demo fake-airdrop | demo wallet-takeover | demo unlimited-delegate | demo clean-jupiter`
- Alias: `/decode` (checked: no existing command uses /signdecoder or /decode)
- `/tools` button: "🔍 Sign Decoder (/signdecoder)" (callback `signdecoder:how`), shown while public.
- `/presign` is NOT changed: it stays the older Phase 11B before-you-sign decoder.

## Verdicts (same as the web app)
- STOP: System Assign / AssignWithSeed (wallet owner takeover), AuthorizeNonceAccount (durable nonce trap),
  SPL Token / Token-2022 SetAuthority, or a claim/airdrop memo combined with a critical flag.
- CAUTION: Approve / ApproveChecked delegates, CloseAccount, Burn, stake authorize/withdraw, extreme priority fee
  (>= 1,000,000 micro-lamports per CU), v1 priority fee >= 10,000,000 lamports, claim memo plus a transfer.
- LOOKS STANDARD: none of the above.

## Fixes vs the web app
1. jsonParsed signature lookups: the RPC returns known System / SPL Token instructions as parsed JSON with no raw
   `data`. The web app then labelled them "unknown", so a landed Assign, AuthorizeNonce, Approve, SetAuthority or
   CloseAccount could be missed. The port rebuilds the raw instruction from the parsed type and info, so the same
   risk rules apply. Confirmed on live mainnet transactions (inner SPL approvals were flagged).
2. Hidden inner instructions: a pasted raw transaction is simulated read-only (sigVerify false,
   replaceRecentBlockhash true, innerInstructions true). Inner instructions are added to the explanation, and if they
   raise the risk, the verdict is raised and the hidden instruction is shown. If simulation is unavailable, the
   offline decode is still shown with a note.
3. Durable nonce advance plus a SOL/token transfer is CAUTION (possible delayed-drain pattern). This only raises.
4. Input: URL-safe base64, missing base64 padding, surrounding quotes, and Solscan / Explorer transaction links are
   accepted. Demo words are accepted.
5. Output is label-safe: memos and RPC error text are cleaned (no @ mentions, no links, control characters removed).

## Parity
1,408 comparisons against the web TypeScript: binary decoding (legacy / v0 / v1, truncated and mutated bytes),
input classification, web Secret Guard, raw analysis, RPC analysis, balance diffs, the four scenarios, encoders and
fake keys. 0 mismatches. One generated case is raised from standard to CAUTION by fix 4's nonce rule (documented).

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secrets (seed phrases incl. 15/18/21 words, numbered lists and leading prose, base58/base64 ed25519 keypairs, JSON
  keypair bytes/objects, 64-hex seeds, PEM, xprv/yprv/zprv, nsec1) are refused before any network call, never echoed
  or logged (including recent.jsonl, via a log-redaction hook in bot.py); in Telegram the pasted message is deleted
  when possible.
- Pasted transactions and 64-byte transaction signatures are not treated as secrets (a 64-byte value is refused only
  when it is a real ed25519 keypair, same rule as the web app).
- Network: read-only Solana JSON-RPC getTransaction and simulateTransaction only. https only, fixed host allow-list
  (solana-rpc.publicnode.com, api.mainnet-beta.solana.com, solana.drpc.org), redirects refused, JSON required, size
  cap, timeouts. No wallet connect, no signing, nothing is sent.

## Layout
- `sdec/`: decode_tx, explain, risk, analyze, balances, encode_tx, scenarios, secret_guard, inputs, net, render, check,
  base58, bip39_english (package named `sdec` to avoid clashes with other tool packages)
- `cli.py`: `python3 cli.py [demo fake-airdrop | <tx> | <signature>] [--offline] [--json]`
- `tests/`: `python3 -m unittest discover -s tests -v` (parity runs the reference TypeScript with node)
- `telegram_integration/`: sign_decoder_tg.py, test_sign_decoder_tg.py, modified bot.py / free_tools_menu.py / config section
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/sign-decoder-20261225/`)
