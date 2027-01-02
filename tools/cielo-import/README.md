# Cielo List Mover (/importlist, alias /cielo) — Costco Cat Telegram bot, Dec 29 2026

Why: Cielo's wallet tracker stops tracking Dec 31 2026 (CSV export opened Dec 28, last export/withdraw Jan 20 2027). Members can move their tracked wallet list into our free Watch Bot in one step.

How: /tools -> "📥 Move My Cielo Wallet List" opens a DM. Send the Cielo CSV export (or paste addresses, one per line, label after). Public Solana wallets + labels are added to the user's Watch Bot wallet list (normal 4-wallet cap, file order). EVM wallets and duplicates are counted and skipped. Watch Bot then DMs on SOL moves / sells (/watchlist, /unwatchwallet).

Safety: file read in memory only (200 KB cap, .csv/.txt/.tsv), never saved; pasted lists never logged; any seed phrase or private key anywhere (including one word per line) refuses the whole list and deletes the message; in the group the command only points to the DM. Read-only on-chain (Watch Bot snapshot).

Files: cieloimport/parse.py, telegram_live/import_list_tg.py + test_import_list_tg.py, live_check.py, reports/.
Config: config.json "import_list": mode off|admins|public, max_file_bytes, user_cooldown_seconds.

## Dec 29 2026: Kepler #2 review fixes
1. Plain DM text (a pasted list) is never logged: bot.py only logs the user id for DMs; covered by
   test_guided_moderation_live.test_plain_dm_list_not_logged.
2. Seed check gathers the words of every line without an address (numbering removed) and checks them together;
   a Solana CLI keypair JSON array is refused too.
3. Cap re-counted inside Watch Bot's DB lock before each insert; a row only counts as added when it was inserted.
4. An import no longer clears the member's own Watch Bot pause (dm_ok=1, dm_fails=0 only).
5. One wallet per row: the header's address column if there is one, else the first address.
6. ISO dates/times and links are never used as labels.
7. urllib3 logger set to WARNING (request URLs contain the bot token).
8. UTF-16 exports (BOM) are decoded.
9. Cooldown / busy keeps the prompt and says a file wasn't read. Pasted secrets are refused before cooldown/busy.
