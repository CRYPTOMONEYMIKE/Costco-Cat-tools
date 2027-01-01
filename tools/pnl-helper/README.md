# Costco Cat Year-End PnL / Cost-Basis Helper (pnl-helper, Telegram v1, Dec 25 2026)

Read-only. Given a PUBLIC Solana wallet (or a Solscan / Solana Explorer / SolanaFM / Solana Beach account link),
the helper reads this tax year's (Jan 1 Pacific to now) public swaps and transfers and returns a plain-English
Year-End PnL and cost-basis estimate:

- estimated realized result in SOL, with a USD estimate at today's SOL price
- realized wins and realized losses, with winning/losing sell counts
- top winning and top losing tokens
- swap count (buys, sells, token-for-token swaps) and network fees paid (including failed transactions)
- sells whose buy was not found in the scanned history are listed separately and NOT counted as profit
  (this is the "$0 cost basis" trap some tax apps fall into)
- transfers in/out are not treated as buys/sells
- coins still held from buys seen in the scan, with their cost basis
- scan window details, and a clear PARTIAL note when the wallet has more history than the scan window
- notes on what is estimated vs what needs a tax pro. Estimate only, not tax advice. NFA.

Cost basis uses FIFO lots valued in the SOL (or USDC/USDT converted at today's SOL price) that actually moved in
the same transaction, so long-tail coins get a real cost basis. Buys before Jan 1 that fall inside the scan set
the cost basis for later sells. Add the word "csv" to get a CSV file of every classified transaction
(spreadsheet-formula-safe text cells).

## Data sources
- Solana JSON-RPC, read-only methods only: getAccountInfo (reject a token mint pasted by mistake),
  getSignaturesForAddress (pages of 1,000, up to 3 pages, back to Jan 1), getTransaction (jsonParsed,
  maxSupportedTransactionVersion 1, needed because version-1 transactions now exist).
- Endpoint order: api.mainnet-beta.solana.com first. On Dec 25 2026 Pocket and PublicNode returned only the last
  1-2 days of wallet history, while mainnet-beta returned up to 1,000 signatures going back weeks. Helius
  (HELIUS_API_KEY) returned HTTP 429, so it is only a last resort.
- Jupiter lite-api token search for symbols; DexScreener for today's SOL/USD price.
- Scan caps: newest 120 transactions of this year, plus up to 30 older ones for cost basis, 120 s time budget.

## Commands
- /taxpnl - how to use
- /taxpnl <public wallet> or a Solscan / explorer account link - live estimate
- /taxpnl <public wallet> csv - live estimate plus a CSV file
- /taxpnl demo - demo list; /taxpnl demo profit | demo loss | demo active (offline, made-up data)
- Alias: /costbasis. /pnl is not a command.
- /tools button: "📊 Year-End PnL (/taxpnl)" (callback taxpnl:how), shown while public.

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secret Guard copied unchanged from Same-Dev Bag Check (identical SHA-256 for secret_guard.py and web_secrets.py),
  including the inputs.secret_in_link base64 "+" check. One extra check was added: a base64 64-byte keypair that
  contains both "+" and "/" inside a link, because "/" is also a path separator and could split the key.
  Secrets are refused before any logging or network call, redacted in recent.jsonl, and the pasted message is
  deleted when possible. Public wallets and explorer links are not flagged.
- Never connects a wallet, never signs, never asks for keys.

## Known limits
- Busy wallets have far more history than the scan window (for example ~3,000 transactions in 3 days); the report
  says PARTIAL and covers only the most recent trades.
- Transactions with several token changes at once are counted as "other" and left out of PnL.
- USD uses today's SOL price, not each trade day's price. CAD conversion, transfers between your own wallets,
  staking/airdrop income, NFTs and other chains/exchanges need a tax pro.

## Layout
- pnlhelper/: inputs, ledger, scan, demos, render, check, net, secret_guard, web_secrets, addresses, base58,
  bip39_english, jsutil, jsnum
- cli.py: python3 cli.py [wallet | link | demo profit|loss|active] [csv]
- tests/: python3 -m unittest discover -s tests -v
- telegram_integration/: pnl_helper_tg.py, test_pnl_helper_tg.py, modified bot.py / free_tools_menu.py / config.json
- backups_before_change/: bot files before the change (also /workspace/change-backups/pnl-helper-20261225/)
- Config: config.json -> "pnl_helper": {"mode": "off|admins|public", "user_cooldown_seconds": 30}. Live: public.
- Live bot folder: /workspace/telegram (there is no /workspace/costco_cat_telegram_bot folder on this computer).
