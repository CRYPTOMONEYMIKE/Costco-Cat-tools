# Cat Predictions: prize rules (approved Dec 4, 2026)

Mike approved these rules on Dec 4, 2026 at 9:47 AM PT. The game is a public TEST and uses play points only.
Nothing is paid automatically. Mike sends every prize himself.

## 1. The two boards
- **Weekly board** (`/predictweek`): points earned from predictions on markets settled that week.
  It resets every Monday at 12:00 AM Pacific. **Weekly prizes come from this board.**
- **All-time board** (`/predictall`): total points earned from predictions. It never resets.
  Milestone badges: 🥉 100 · 🥈 500 · 🥇 1,000 points.
- `/predictors` shows both boards. `/mypoints` shows your own weekly and all-time numbers and your next badge.
- Points earned = what you got back from settled markets minus what you put in. Free starting points and daily
  top-ups don't count, so the daily top-up can't beat being right.
- A market counts in the week it is settled.
- **Ties:** whoever made their earliest prediction in that week first ranks higher.

## 2. Who can play and who can win
- **Anyone in the group can play.** Entry is free. Points are free, can't be bought, sold, sent or exchanged,
  and have no cash value. No purchase is needed to play.
- **Only wallets holding at least 1,000,000 CCAT can win a prize.** The wallet must be linked and must pass the checks below.
- One person, one Telegram account, one wallet.

## 3. Weekly prizes (top 3 on the weekly board, after checks)
No token prizes and no USDT prizes.

| Place | Prize |
|---|---|
| 1st | CCAT NFT + "Top Predictor" title in the group + shoutout from @CostcoPussyCat |
| 2nd | CCAT NFT + NFT allowlist / first-mint spot for the next drop |
| 3rd | CCAT NFT + NFT allowlist / first-mint spot for the next drop |

All of the top 3 also get a shoutout in the weekly recap.

## 4. Monthly grand prize
- Fixed calendar months (December, January, and so on).
- A week counts toward the month in which that week **ends** (Sunday, Pacific).
- The best total of those weeks wins a **rarer CCAT NFT**.
- Same checks as the weekly prizes.

## 5. Holder bonus
- **+10% weekly points** if the linked wallet held at least 1,000,000 CCAT for the **whole week**
  (checked across the wallet's on-chain balance history, not just two moments).
- The bonus only changes the prize ranking. It doesn't change the points people see on the boards.

## 6. Checks before any prize (anti multi-account and holding)
1. **Distinct wallet per winner.** Each winner links one CCAT wallet. If two accounts in the running link the
   same wallet, both are out.
2. **Funding links.** A read-only on-chain trace looks for direct SOL or CCAT transfers between candidate wallets.
   Linked wallets are flagged for Mike. If confirmed, both are out.
3. **Wallet ownership proof.** The winner proves they control the wallet with a tiny self-transfer carrying a code
   we give them, or by posting that code. **Never share a seed phrase or private key. We never ask for one.**
4. **Telegram account.** In the group 7+ days, has a username, and has real chat history (not only predictions).
5. **Copycat timing.** Accounts that make the same predictions within about 2 minutes of each other, 3+ times,
   are flagged for Mike.
6. **Holding check.** The wallet must hold at least 1,000,000 CCAT **at payout time** and **at one random earlier
   time that week** (read-only balance lookup on public Solana RPC, rebuilt from the wallet's transaction history).
   Under the minimum at either check = skipped, and the prize passes to the next person on the weekly board.

Tool: `python3 -m predict_bot.verify_winners` writes a per-winner report to `predict_bot/reports/`.
Linked wallets go in `predict_bot/prize_wallets.json`. The minimum is `prize_min_ccat` in `predict_bot/config.json`.

## 7. Approval and delivery
- **Mike approves every payout.** Nothing is paid automatically.
- **Mike sends every prize himself.** The bot never touches a wallet.
- Winners are posted in the group each Monday, after checks and Mike's OK.
- Before a prize is handed out, the winner answers a **skill-testing question** (a simple math question) in a DM.
  This is the usual Canadian requirement for prize contests.

## 8. Fair play
- Predictions must be things anyone can check from a public source. Every result is posted with its source link.
- **No CCAT price predictions**, so the game never looks like it's pushing our own coin.
- Mike can void a market or disqualify an account for cheating.
