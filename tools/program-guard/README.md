# Costco Cat Program Guard (program-guard, Telegram v1, Dec 25 2026)

"Who can change this app?" A member types `/program <Program ID>` (aliases `/programguard`, `/pguard`; a known name
like `/program Squads v4` or a Solscan account link also works) and the bot reads public Solana mainnet data and says:
- Immutable (Frozen Forever): upgrade authority removed, or a non-upgradeable loader (BPF Loader 1/2, Native Loader)
- Upgradeable (Program-Controlled Admin): admin is a Squads v3/v4 or SPL Governance account, another program's account,
  or an off-curve PDA (multisig vault / governance treasury, no private key)
- Upgradeable (Single Wallet Admin, Caution): admin is an on-curve wallet (or an unfunded on-curve address)
- Not a Solana program (wallet / token mint / token account explained), No account found, Couldn't Check (RPC unavailable)
Plus details: loader, ProgramData account, upgrade authority, authority type and owner, last upgraded slot and UTC time.

Ported to Python from the Program Upgrade Guard web v2 source bundle (`web_src_v2/`), which Kepler #2 APPROVED on
Dec 23 2026. The web app itself was not changed or published by this build.

## Kepler #2 review notes and how this build handles them
v1 review (Dec 23 2026, NEEDS CHANGES: 1 blocker, 1 high-impact bug, 3 polish). v2 fixed all 5 and was APPROVED.
- BLOCKER 1, off-curve PDAs flagged as single-wallet admin: pure-integer Ed25519 is_on_curve check; off-curve authority
  that is missing or System-owned is "off-curve PDA" -> Program-Controlled Admin. Verified live: Jupiter Lock, Streamflow,
  Marinade, SPL Stake Pool, Raydium AMM v4 all Program-Controlled; Squads v4 Immutable (same as Kepler #2's v2 check).
- HIGH-IMPACT 2, jsonParsed ignored dataSlice and downloaded the full ELF: ProgramData header read with base64 +
  dataSlice 0..45 (live: ~342-byte response).
- Polish 3, duplicated "Z UTC": timestamps are "YYYY-MM-DD HH:MM:SS UTC".
- Polish 4, 64-char hex keys: guard blocks 64-hex and 128-hex, with or without 0x.
- Polish 5, CSP form-action: web-only, not applicable.

## Changes found while building (Dec 25 2026)
- publicnode and pocket no longer keep old block times (getBlockTime: "Block ... cleaned up"), so the last-upgrade time
  would be missing. api.mainnet-beta.solana.com (which still returns them) was added as a third RPC fallback; the
  existing fallback loop reaches it. If no host has the time, the slot is shown with the web v2 note.

## Safety
- Public Program ID only. Seed phrases (incl. numbered), base58 / 64-hex / 128-hex private keys, JSON keypair files,
  PEM / xprv / nsec1 are refused before any network call, never echoed, never logged. In Telegram the pasted message is
  deleted when possible.
- Read-only: only getAccountInfo and getBlockTime (other RPC methods refused). https only, fixed host allow-list,
  redirects refused, size caps. No keys.
- Output is label-safe (no @ mentions, no links).

## Layout
- `pg/guard.py` input guard; `pg/base58.py`, `pg/ed25519.py`; `pg/classify.py`; `pg/rpc.py`; `pg/analyze.py`; `pg/fmt.py`
- `cli.py`: `python3 cli.py <program id | name | link> [--json]`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline)
- `telegram_integration/`: program_guard_tg.py, test_program_guard_tg.py, modified bot.py, free_tools_menu.py, config section
- `web_src_v2/`: approved web v2 source (reference)

## Telegram
- `/workspace/telegram/program_guard_tg.py`: `/program <Program ID>`, aliases `/programguard`, `/pguard`
- `/tools` menu button: "🛡️ Program Guard (/program)" (callback `pguard:how`), shown while public
- Config `config.json -> program_guard.mode` = off | admins | public (live, no restart). Shipped as public.
- Test: `cd /workspace/telegram && python3 test_program_guard_tg.py`
- Backups of the files before the change: `/workspace/change-backups/program-guard-20261225/`
