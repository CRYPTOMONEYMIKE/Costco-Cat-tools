# Costco Cat Unlock Watch (unlock-watch, Telegram v1, Dec 25 2026)

Members type `/unlockwatch <Solana token mint>` (alias `/unlocks`) in the Costco Cat Telegram group for a read-only look at:

1. Jupiter Lock and Streamflow vaults among the token's top 100 holders (directly, or through a token account they own).
2. How much of the supply those vaults hold, and how much is still time-locked vs already claimable.
3. When the next cliff or unlock hits, with the first 24-hour unlock wave summed across vaults (dates in UTC).

Ported from the Token Unlock Watch web v2 that Kepler #2 approved on Dec 23 2026 (v2 review, then the assets sign-off
with 33/33 tests; see the review files in this folder). The approved v2 web source is kept as reference at
`/workspace/tools/unlock-watch-reference-web-v2/` and is included in the release as `web_src_v2/`.

## Commands
- `/unlockwatch`: how to use
- `/unlockwatch <mint>` or `/unlocks <mint>`, or a Solscan token link
- `/unlockwatch demo cliff` · `/unlockwatch demo clear`: the 2 approved offline examples (Example / Replay Data)
- `/tools` button: "🔓 Unlock Watch (/unlockwatch)" (callback `unlockwatch:how`), shown while public
- `/locks` was NOT used: it is the older Phase 13C token locks check, which is unchanged.

## Kepler #2 v2 fixes kept in the port
1. Next unlock wave sums every vault whose next unlock is within 24h of the earliest one (inclusive of +24h).
2. Streamflow: cliff 0 and now < start returns 0; periods count from max(start, cliff); next unlock matches.
3. UTC dates everywhere ("... UTC").
4. Missing holder accounts described as "had no on-chain account data (such as empty PDAs or closed accounts)".
5. Supply read with getAccountInfo (mint account) first, getTokenSupply fallback.
6. Jupiter schedule with frequency 0 unlocks the remaining periods at the cliff.
7. Numbered seed lists ("1. word", "1) word", "1 word") refused; the Telegram guard also refuses "1- word" / "1: word".
8. Upcoming events listed per vault in the timeline.

Parity: 2,061 comparisons of schedule math, decoders, verdict text, formatting and the v2 secret guard against the
approved v2 TypeScript all match (tests/parity_reference_output.json). The only wording change is "This page" ->
"This check". Live JUP check matches the review: next unlock wave starts Jan 31, 2027, 2:51 AM UTC, 6 vaults within
24 hours, about 188.57 million tokens (2.75% of supply).

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Public token mints only. Secrets are refused before any network call, never echoed or logged (including recent.jsonl /
  queue, via an /unlockwatch + /unlocks log-redaction hook in bot.py); in Telegram the pasted message is deleted when possible.
- Read-only: GET Jupiter holder list, RPC getMultipleAccounts / getAccountInfo / getTokenSupply only. https only, fixed
  host allow-list (datapi.jup.ag, publicnode, pocket.network), redirects refused, timeouts, size caps, JSON required.
- A failed holder list or RPC read says "Couldn't check (RPC / API unavailable)", never a clean result.
- Output is label-safe (no @ mentions, no links); addresses shown shortened.

## Layout
- `uw/`: constants, base58, bytesutil, secret_guard, jupiter_lock, streamflow, format, verdict, examples, rpc, analyze, render, check
- `cli.py`: `python3 cli.py [mint | Solscan token URL | demo cliff|clear] [--json]`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline)
- `telegram_integration/`: unlock_watch_tg.py, test_unlock_watch_tg.py, modified bot.py / free_tools_menu.py / config section
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/unlock-watch-20261225/`)

## Telegram
- `/workspace/telegram/unlock_watch_tg.py`
- Config `config.json -> unlock_watch.mode` = off | admins | public (live, no restart). Shipped as public.
- Test: `cd /workspace/telegram && python3 test_unlock_watch_tg.py`
