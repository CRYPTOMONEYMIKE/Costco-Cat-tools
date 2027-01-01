# Bag Watch (/bagwatch) - Costco Cat Telegram holder perk (Dec 29 2026)

Inspired by Tailwatch (research: /workspace/next_tool_research_2026-12-29/RESEARCH.md, top recommendation).

## How holders use it
- /tools -> tap "🎒 Watch My Bags". The tap opens the private chat with @CostcopussycatCCAT_bot (/start bagwatch), which asks for the public wallet address.
- Or DM /bagwatch, then send the public wallet address (or /bagwatch <public wallet>).
- The bot reads the coins the wallet holds (Portfolio Rug-Exposure Scan holdings reader + dust/spam filter), skips SOL/stablecoins, dust and spam, keeps the top 10 by dollar value, and re-reads holdings every hour.
- Every 4 minutes (on the Watch Bot loop) it checks each watched coin and DMs the holder in plain words with evidence if:
  - liquidity drains (pool money down 30%+ from its baseline),
  - trading dries up (24h volume down 80%+ from baseline, or down 50%+ with 5 or fewer trades in 24h; only after at least $1,000 baseline volume, so quiet trading alone never alerts),
  - mint or freeze authority is turned on or changes to a different wallet,
  - top-10 non-pool holder share jumps 10+ points.
- Cooldown: the same alert for the same coin is not repeated for 6 hours unless it gets worse (liquidity drop +15 points, volume drop +10, concentration jump +5).
- /bagwatch status shows what is watched. /bagwatch stop turns it off and deletes the stored wallet and coins.
- In the group, /bagwatch replies with a button to open the DM. Wallet addresses are not taken in the group.

## Holder gate
The Telegram bot has no per-person holder check (no Telegram account is linked to a wallet; config notes say holders_only gating was never implemented).
Bag Watch instead checks the watched PUBLIC wallet on-chain: it must hold at least min_ccat (1,000,000) $CCAT. Group admins are exempt.
The check repeats on each hourly holdings refresh; if the wallet no longer holds the minimum, watching stops.
Limit: anyone can paste a public wallet that holds CCAT. Set holders_only=false to open it to everyone.

## Safety
Public addresses only. Seed phrases, private keys and key files are refused by the Portfolio Scan secret guard before any network call,
never stored or logged, and the pasted DM is deleted when possible. Read-only: nothing is signed.

## Files
- /workspace/telegram/bag_watch_tg.py (module, own database bag_watch.sqlite)
- /workspace/telegram/test_bag_watch_tg.py (offline; the count grows with each review fix pass)
- Hooks: bot.py (import, group command, DM handler before Watch Bot, /tools callback, log redaction), free_tools_menu.py (button), watch_bot.py (loop call)
- patch_bagwatch.py (wiring script), backups: /workspace/telegram/change-backups/bagwatch_20261229/
- Config: config.json "bag_watch" (mode public, holders_only true)

## Tests
python3 /workspace/telegram/test_bag_watch_tg.py
python3 /workspace/tools/bag-watch/live_check.py

## Dec 29 2026: Kepler #2 review fixes (6 High, 7 Medium, 8 Low)
- Stop deletes everything: "/bagwatch stop" deletes the wallet row, coins, alert records and queued alerts in one transaction (works even while Bag Watch is off). Old inactive rows from v1 are cleaned on start-up; SQLite secure_delete is on; the database file is owner-only (0600).
- No stale writes: every subscription has a generation number. Background refresh / checks / deliveries re-check it under the lock and drop results for a user who stopped or switched wallet meanwhile.
- Alerts are never lost: alert records and the message are saved together in a delivery queue (bw_outbox). Delivery retries with backoff and honours Telegram's retry_after; 429s never pause anyone; only 3 permanent failures (e.g. the user blocked the bot) pause, and /bagwatch status says so. Undelivered alerts expire after 24 h.
- Never blocks the Watch Bot: maybe_cycle starts the pass in its own daemon thread and returns at once; one pass at a time; 150 s budget per pass; RugCheck results cached 15 min; 429 back-off for RugCheck (5 min) and DexScreener (2 min); hourly refreshes spread (15 users per pass), wallets shared by users read once, failed refreshes retried after 15 min.
- Every coin gets checked: coins are checked oldest-first (checked_at), so with more than 150 mints the rest are checked next pass. /bagwatch status shows coins not checked in the last 30 minutes.
- No trimming: alerts are split into several messages under 3,900 UTF-16 units, each coin's alerts kept together.
- Order: each pass checks coins and queues alerts FIRST, then refreshes holdings. On refresh a coin is kept if its market lookup failed or it is still held but collapsed.
- Missing market fields stay unknown (no false 100% drop). A watched coin DexScreener no longer lists is looked up on GeckoTerminal; 2 confirmed misses in a row send a "can't find any trading pool" alert.
- Alert rules: baselines are stable (pool / volume peak, lowest concentration) and are not reset by an alert. Inside the 6 h cooldown an alert repeats only if it got worse (15 / 10 / 5 points); after the cooldown a problem that is still there (not better) repeats; going back under the threshold closes the episode. Volume: alert when down 80%, or down 50% with 5 or fewer trades in 24 h; a low first volume baseline rises when volume rises. A zero liquidity baseline rises when liquidity appears.
- Admins: admin status is re-checked every refresh; admins-only mode checks and alerts only current admins; admins have 10 reserved slots above max_users. Group /bagwatch works for admins in admins mode and replies once per 30 s per member.
- Holdings: SOL and stablecoins (USDC, USDT, PYUSD, EURC, USDS, FDUSD, USDY, UXD) are removed first, then every remaining holding is priced (up to 300), already-watched coins always included; the user is told if the list was limited. Holder concentration groups accounts by owner.
- Holder gate: CCAT balance uses exact amount/decimals; any malformed reply is "unknown", never 0. 6 failed checks in a row pause with a message; a wallet that drops below 1,000,000 CCAT is told and its data deleted.
- Secrets: any private message (new or edited, text or photo caption) that the Portfolio Scan guard classifies as a seed phrase / private key is deleted and refused, even when Bag Watch was not asking and even while it is off; the delete result is logged as ok true/false only. Files uploaded while Bag Watch waits for an address are deleted and refused.
- Setup runs in a small worker pool (3 at once, "busy" reply otherwise); a second address during the cooldown gets a "one moment" reply.
- patch_bagwatch.py is DISABLED (it produced a broken bot.py). Deploy = copy bag_watch_tg.py into /workspace/telegram and restart the bot; the database migrates itself (schema v2, ALTER TABLE for new columns).
Tests: /workspace/telegram/test_bag_watch_tg.py (50 tests, 23 new).
