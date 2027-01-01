# Costco Cat .SOL Name Check (sol-name-check v1, Dec 25 2026)

"Who does this .sol name really pay?" Type a .sol / .sns name (or a subdomain like `pay.name.sol`) and the tool shows:
- the exact wallet address the name sends money to, and whether the name is registered
- how that address was found (registry owner, tokenized NFT holder, or a SOL record redirect)
- a lookalike warning: it builds common lookalike spellings (0/o, 1/l and other swaps, missing/extra letter,
  added digits, swapped letters, dashes; max 36) and checks on chain which exist and pay a DIFFERENT wallet

Reverse mode: paste a wallet address and see its primary .sol name (and whether that setting is out of date).

Lesson: names are easier to read than addresses, but a one-letter-different name can belong to a scammer,
so always check the full address behind it.

## Data
Read-only Solana RPC reads only (no paid APIs, no keys needed). Resolution follows @bonfida/spl-name-service 4.0.1:
1. tokenized domain (name-tokenizer NFT record tag 2 = active): the current NFT holder (getTokenLargestAccounts + token account owner)
2. SOL record V2 that is fresh (staleness id = registry owner) and self-signed (RoA id = content)
3. legacy SOL record V1 with a valid ed25519 signature by the registry owner
4. the registry owner (flagged if it is an off-curve program address)
If a branch cannot be checked, the answer is "could not fully resolve" instead of guessing.

RPC endpoints (fixed allow-list, https only, 8 s timeout, 20 s body deadline, 4 MB cap):
publicnode (account reads), Tatum gateway and mainnet-beta (indexed NFT holder lookup; publicnode refuses it with 403).
HELIUS_API_KEY, if set, is only a last-resort fallback. Live results were cross-checked against the official SDK.

## Layout
- `snc/keys.py`: pure-Python base58, ed25519 on-curve check, PDA derivation
- `snc/rpc.py`: allow-listed read-only RPC client with timeouts and fallback
- `snc/resolve.py`: input parsing, PDA derivation, resolution branches, reverse / primary-name lookup
- `snc/lookalike.py`: lookalike spelling generator
- `snc/check.py`: main API `check(text, lookalikes=True)`
- `snc/fmt.py`: plain-English, label-safe output (kid-simple summary on top, technical details below)
- `cli.py`: `python3 cli.py bonfida.sol`, `python3 cli.py <wallet>`, `--json`, `--no-lookalikes`, `--simple`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline, fake chain)

## Telegram
- `/workspace/telegram/sol_name_check_tg.py`: `/solname <name.sol or wallet>`, alias `/namecheck`
- `/tools` menu button: ".SOL Name Check (/solname)" (callback `solname:how`), shown while public
- Hooks in `bot.py` (import, command dispatch, callback, and a moderation exemption so a wallet pasted after
  /solname is answered instead of treated as an off-topic address) and `free_tools_menu.py`
- Config `config.json -> sol_name_check.mode` = off | admins | public (live, no restart). `lookalikes` true/false.
- Test: `cd /workspace/telegram && python3 test_sol_name_check_tg.py`
- Backups of the files before the change: `/workspace/change-backups/sol-name-check-20261225/`
