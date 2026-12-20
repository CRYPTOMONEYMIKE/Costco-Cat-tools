# Prediction game for the Costco Cat group (play points only)

**Play points only.** No money, no tokens, no wallets, no payouts, nothing to win or redeem. Betting is regulated in
Canada/BC, so the game never touches value: points have no cash value, can't be bought, sold, sent or exchanged, and no
prize is tied to them. (If Mike ever wants prizes, get legal advice first. Do not bolt prizes onto this.)

Status: **built and tested, NOT installed in the live bot, NOT launched.** `config.json` says `"mode": "off"`.

## How it works
- Members start with **1,000 points** (first time they use any command). `/dailypoints` adds **100** once per Pacific day,
  but never lifts the free balance above 1,000.
- An admin creates a market: a question, 2 to 6 options, and a close time in Pacific.
- Members `/predict <market> <option> <points>` (min 10, max 500 per market, add to a side but not switch sides).
- **Parimutuel payouts:** when an admin resolves the market, everyone who picked the winning option splits the *whole* pool
  in proportion to what they put in. No house cut. Whole points only, split by largest remainder, so the payout always
  equals the pool exactly. If nobody picked the winner, or the market is voided, everyone gets their points back.
- Resolving **requires a source link** (https page; trading/DEX links are refused). It can only happen after close.
- `/predictors` ranks by **net points earned from predictions** (total minus the start and daily grants), so the daily
  top-up can't beat being right. Members appear after their first settled prediction.

Rules built in: questions can't mention money/betting words, giveaways, links, wallet addresses or our own token ($CCAT);
per-admin limits (5 new markets a day, 10 open at once, close time within 30 days); names are cleaned (no links or @pings);
2-second per-member cooldown.

## Commands
Members: `/predicthelp` `/markets` `/market 3` `/predict 3 1 100` `/mypoints` `/dailypoints` `/predictors`
Admins: `/newmarket 2026-12-05 18:00 | Question? | Option A | Option B` (Pacific), `/closemarket 3`, `/resolve 3 1 https://source`, `/voidmarket 3 reason`
(Existing commands `/points`, `/leaderboard`, `/paper` are the old activity/paper-trading ones and are untouched.
`/mypoints` is the prediction points; `/points` is the weekly activity points. Nothing here shadows an existing command.)
Non-admins who type an admin command get no reply.

## Files
| File | What |
|---|---|
| `engine.py` | rules + SQLite store. Pure standard library, injectable clock |
| `hook.py` | Telegram glue (command parsing, gating, replies via the bot's `send`, so dry-run is honoured) |
| `cli.py` | local tools: `status`, `markets`, `board`, `audit`, `mode`, `simulate` |
| `test_predict_bot.py` | 41 tests |
| `bot_hook.patch` | the 2-spot change to `bot.py` (not applied) |
| `config.json` | `mode` (off/admins/public), optional `thread_id`, limits (see `DEFAULTS` in `engine.py`) |
| `data/predict.db` | state (created on first use). `ledger` and `events` tables are append-only (triggers block UPDATE/DELETE) |
| `data/events.jsonl` | append-only audit log of every change, fsynced |
| `PINNED_HOWTO_DRAFT.md` | the short pinned message (draft, unposted) |
| `HACKATHON_NOTES.md` | Solana hackathon fit and what it would need |

The bot token is never read, printed or logged by this code (a test checks the source). It makes no network calls of its own;
it only replies through `bot.send`.

## Test it (safe, nothing is sent)
```
cd /workspace/telegram
python3 -m unittest predict_bot.test_predict_bot -v     # 41 tests
python3 -m predict_bot.cli simulate                     # scripted walkthrough in a temp dir, prints the replies
python3 -m predict_bot.cli audit                        # on live data later: ledger sums + points conservation
```

## Turn it on (Mike's steps; each is a separate OK)
1. **Install the hook** (needs a bot restart, so pick a quiet moment): `cd /workspace/telegram && patch bot.py < predict_bot/bot_hook.patch`,
   then restart with the usual `stop.sh` / `start.sh`. While `mode` is `off` the commands behave as if they don't exist.
2. **Admin-only test:** `python3 -m predict_bot.cli mode admins`. Only group admins can use it. Create a test market that closes in 5 minutes,
   predict from two admin accounts if possible, resolve with a link, check `/predictors`, then run `cli audit`.
   (Or run the bot with `DRY_RUN=1` first: replies are only logged as `WOULD_sendMessage`.) Mode changes are picked up within
   seconds, no restart.
3. **Reset test data** before launch: stop, delete `predict_bot/data/`, start. (Or keep it, nothing in it is sensitive.)
4. **Optional topic:** create a "Predictions" topic and put its thread id in `config.json` as `"thread_id": <id>`; commands elsewhere get one polite redirect.
5. **Go public:** `python3 -m predict_bot.cli mode public`, then post and pin `PINNED_HOWTO_DRAFT.md` (with Mike's OK).
6. **Turn off any time:** `python3 -m predict_bot.cli mode off`. Data stays.

## Known limits / ideas for later
- Resolution is one admin, final (a mistake is fixed only by voiding before resolving). A two-admin confirm or dispute window would be a next step.
- Markets close by the clock (checked on each command); there is no automatic "closing soon" or "resolve me" ping. `cli markets` / `pending_resolution()` list what needs resolving.
- Timezone uses the system tzdata for America/Vancouver (currently UTC-7 in winter), shown as "PT".
- Single group, single process (a lock plus SQLite transactions make concurrent commands safe).
