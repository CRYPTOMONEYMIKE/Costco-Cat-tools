# Wallet Age & Funder Check (/walletage) + guided /tools router — Costco Cat Telegram (v3, Dec 29 2026)

Inspired by @0xbenarrd's method "check dev launch history and wallet funding" (https://x.com/0xbenarrd/status/2134939540045357489), @GoldFarmer8 ("check who funded it") and @DEFADE_.

## How members use it
- /tools -> "🧬 Wallet Age & Who Funded It" opens a DM (/start walletage); the bot asks for a PUBLIC wallet; the next message is checked. /cancel stops.
- Or /walletage <wallet or explorer link> (alias /whofunded) in the group or DM.
- Answer: age and transaction count, the first funder (first incoming SOL in execution order; a fee-payer guess is labelled "possible funder"), the funder's age or exchange label, and whether the funder sent 0.01+ SOL to 5+ other accounts recently. Never says "safe". Mints redirect to /coinage.

## Guided tools (shared pieces)
- guided_tools.py: one router for Wallet Age (/walletage), Ape Checklist (/apecheck) and Cielo List Mover (/importlist, /cielo). One /tools button each (no extra /tools text), deep link to DM, prompt, the next DM answered.
- dm_waiting.py: ONE in-memory per-user "waiting for your answer" state shared with Bag Watch (newest prompt wins; monotonic clock, swept, 20,000 cap). Bag Watch also keeps its prompt in SQLite so it survives restarts; a newer guided prompt clears it.
- guided_base.py: replies, secret deletion, cooldowns, bounded jobs (2 running + 4 queued).
- Modes (config.json per tool): off | admins | public. Any other value = off.
- Group moderation: classify() skips link moderation ONLY for a plain-text command of a tool with MOD_EXEMPT = True (Wallet Age, Ape Check), from a member allowed to use it, followed by exactly one address or one https explorer link with an exact host and path (solscan.io/account|token, explorer.solana.com/address, solana.fm/address, dexscreener.com/solana, birdeye.so/token, pump.fun/coin, gmgn.ai/sol/token|address). Captions, edits, hidden links, buttons, extra text and /importlist are always moderated.

## Data and safety
- History from api.mainnet-beta, then Helius, then Pocket. One provider per walk (restart on the next provider after any error or malformed page). Pocket is untrusted: its results are "partial", never green. 45 s deadline, 8 requests/s global limit.
- Exchange labels: /workspace/telegram/prepump_system/cex_addresses.json (public seed list).
- Seeds/keys are refused before any network call, deleted when possible, never logged. Read-only.

## Install / upgrade
1. Copy to /workspace/telegram: guided_tools.py, guided_base.py, dm_waiting.py, wallet_age_tg.py, ape_check_tg.py, import_list_tg.py, bag_watch_tg.py (bag_watch_tg imports dm_waiting).
2. (Do NOT run patch_guided.py: it is disabled. Edit the live files directly.) Previously: python3 patch_guided.py 'wallet_age={"mode":"public","user_cooldown_seconds":20}'   (fresh, v1 and v2 installs all end in the v3 wiring: 6 bot.py hooks incl. the narrowed moderation check and guided DM before Bag Watch; validated in memory, atomic writes, nothing written on error)
3. ./stop.sh; ./start.sh in /workspace/telegram, then ./status.sh.

## Tests
- python3 /workspace/telegram/test_wallet_age_tg.py        (see the test output for the current count; 51 was the v1 count)
- python3 /workspace/telegram/test_guided_moderation_live.py (loads the real bot.py with network blocked; scam text after each tool command is still moderated)
- python3 test_patch_guided.py                              (installer: fresh, upgrade, no-op, missing-file)
- python3 live_check.py                                      (real RPC, Telegram mocked)

## Dec 29 2026: Kepler #2 v3 review fixes (router + engine)
- Deploy: the live files in /workspace/telegram are edited directly. patch_guided.py is DISABLED (it exits unless
  ALLOW_PATCH_GUIDED=1, which only its own test uses on a temp copy). Do not run it on the live bot.
- /cancel ends the guided prompt AND Bag Watch's saved prompt (memory + database, so it also works after a restart).
- Any other command (except Bag Watch's own /bagwatch commands) ends both prompts (guided_tools.end_prompts).
- A consumed prompt can only come back during the same request (cooldown or busy); dm_waiting.restore never creates a
  new prompt and the cap is enforced; direct commands never revive an old prompt.
- If clearing Bag Watch's prompt fails, the new prompt is not sent (error message instead, logged).
- Group moderation exemption only for canonical input: one raw ASCII Base58 address, or an exact https explorer link
  (optional www., at most one trailing slash, only the listed queries), with a space after the command.
- Hard deadline: queue time counts; the last request before the deadline is abandoned at the deadline.
- Malformed RPC objects (account without owner, transaction without instruction/accountKeys lists or meta.err) move
  on to the next provider.
- Tests: test_wallet_age_tg.py (64), test_import_list_tg.py (44), test_guided_moderation_live.py (6). code_check PASS.
