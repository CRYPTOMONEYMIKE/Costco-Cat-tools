# Costco Cat Receipts Ledger (Phase 1)

Phase 1 of the Costco Cat Crypto Safety & Reputation Engine: a SQLite ledger that keeps every saved caller post ("call"),
its 1h / 24h / 7d outcome, and coordinated-push clusters. The Telegram `/ledger` and `/receipts` commands read it now.
Phase 2 (Ask Costco Cat + costcocat.com pages) and Phase 3 (Agent Shield API/MCP) will read it too, through `rledger.query`
or `cli.py export-json`.

## Layout
- `data/receipts_ledger.db` (SQLite, WAL): tables `callers`, `calls`, `outcome_snapshots`, `clusters`, plus `tokens`, `candles`, `score_misses`, `meta`
- `rledger/db.py`: schema + connections (`connect(readonly=True)` for readers)
- `rledger/ingest.py`: backfill from saved Red Flags files (read-only on sources)
- `rledger/scoring.py`: return math, crash flags, post-crash claims, clusters, caller scorecards + risk score
- `rledger/prices.py`: score-due (GeckoTerminal OHLCV + DexScreener, free, no keys)
- `rledger/query.py`: read API (caller, receipts, leaderboard, stats, export)
- `rledger/fmt.py`: label-safe Telegram text (no @, truncated CAs, no buy/DEX links, NFA)
- `cli.py`: `ingest | ingest-posts | score-due | recompute | caller | receipts | leaderboard | export-json | stats`
- `run_update.sh [MAX_MINTS]`: routine hook (ingest + score-due). `run_score_backfill.sh`: one-time history fill
- `tests/`: `python3 -m unittest discover -s tests -v`
- Telegram: `/workspace/telegram/receipts_ledger_tg.py` (+ `test_receipts_ledger_tg.py`), hooks in `bot.py` and `free_tools_menu.py`,
  config `config.json -> receipts_ledger.mode` = off | admins | public (live, no restart)

## Sources ingested
- `/workspace/redflags/candidates_*/<token>/`: onchain_verify / dexscreener / rugcheck (token facts), saved 1m OHLCV, x_posts.json,
  x_caller_posts.json, x_scan/posts.json
- `/workspace/telegram/research_work/repeat_callers.json` (verified "Nx on my call" claims), `after_crash_claim_counts.json`
  (claims posted after a crash), `redflags_posted.json` (Red Flags posted)

## Definitions
- call = one saved post naming a token (mint in text, `$TICKER` in a token folder, or a verified claim). total_calls = distinct tokens.
- outcome at 1h/24h/7d = price at post time + horizon vs price at post (same candle source). is_rug = at or below -90%.
- rug_count ("tokens they posted that crashed") = distinct tokens with a <= -90% outcome, a verified >= 80% crash after the
  caller's first post, or a saved check that saw the token down >= 90%.
- post_crash_claim = a gain claim posted after the token's verified crash (or >= 80% below the pool high at post time).
- cluster = 3+ distinct accounts posting one token inside 60 minutes (notes count identical copy-paste text).
- risk_score (0-100) = 45 x crash rate + 25 x min(1, post-crash claims / 3) + 15 x min(1, clusters / 3) + 15 x (avg 24h <= -50%: 1, < 0: 0.5).


## Phase 1.5 and Phase 2 (Dec 24 2026)
- `python3 cli.py ingest-tg`: Telegram lead logs. Reads `/workspace/telegram/research_work/tg_leads_screened.json` when present, other `tg_leads*` / call-channel logs there, and the screened copies in `/workspace/redflags/candidates_*/tg_leads_screened.json`. A caller+mint already in the ledger is not inserted again. Token-only leads update token facts and do not invent callers. Hooked into `run_update.sh`.
- `python3 cli.py receipts-of-day`: label-safe daily summary (repeat callers, worst 24h-7d crash rates, biggest coordinated-push clusters).
- `python3 cli.py export-seo`: JSON + HTML + Markdown bundles in `exports/seo/` for top callers and posted Red Flags tokens.
- `export-json` now includes an `seo` section (short CAs).
- Read helpers for Ask Costco Cat: `query.get_caller_summary`, `query.get_token_receipts`, `query.get_top_risk_callers`.
- Telegram: `/leaderboard risk` and `/leaderboard crashes` show the receipts board while `receipts_ledger.mode` is public. Bare `/leaderboard` stays the existing paper-trading leaderboard.
