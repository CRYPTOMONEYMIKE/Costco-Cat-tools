# Pre-pump system (PRIVATE, PAPER-ONLY) - built Nov 9 2026
Nothing here posts to Telegram/X or trades. Group-facing alerts go live only after Mike picks them from the scorecard, each with a pinned how-to post first.

## Layout
| file | component |
|---|---|
| `collector.py` | 1. new-pair collector (GeckoTerminal new_pools -> snapshots at +3(hot only)/15/30/60 min, then 6h/24h for coins eligible at +60); price poller for the watch list; rotation |
| `prepump_watch.py` | 2. hidden paper flag + seeded matched controls + outcome scoring |
| `botwallets.py` | 3. organic-volume metric (29 research bot-like wallets + auto-detected, evidence ledger) |
| `caller_timing.py` | 4. early/late caller lists from Caller Receipts history, plus forward-measured posts |
| `dumpwatch.py` | 5. dump-risk triggers on the watch list (`python3 dumpwatch.py add MINT SYMBOL` / `data/watchlist.json`) |
| `takeprofit.py` | 6. 2x/3x/5x paper nudges |
| `latecomer.py` | 7. late-to-the-party flags (collector first sight, scan/caller ingests, known late caller) |
| `scorecard.py` | 8. weekly/daily scorecard -> `reports/scorecard_YYYY-MM-DD.md`, CSV exports in `exports/` |
| `exitsim.py` | 10. PAPER-ONLY exit-rule simulator: 10 active exit rules (+1 inactive) x flags / first-hour signal / matched controls / random sample; raw path + per-trade facts in `ledgers/exitsim_raw.jsonl`, results in `ledgers/exitsim_results.jsonl`, CSVs `exports/exitsim_*.csv`; config `exitsim_config.json`; `python3 exitsim.py scorecard|rerun|export|status|tick_now|backfill_study` (v1.2: added T30m, T1h and sell-all-at-2x exits, the 12h time exit is `active:false` = not evaluated for new coins or reported, historical rows kept; new time-to-peak section + `exports/exitsim_peak_timing.csv`) (runs automatically from `collector.tick` every ~5 min and from `watchdog.sh`) |
| `rugwarn.py` | 11. (v1.2, Nov 9) PAPER-ONLY early rug/dump warning tracker `rugwarn-v1` (config `rugwarn_config.json`, ledger `ledgers/rugwarn.jsonl`): first liquidity removal (LP down >=15% in one tick/15 min), creator sells, top-holder dumps; RugCheck-based signals are replayed on stored data (backfill) and run forward; Helius/RPC balance polling of creator + top-3 holders is forward-only and budget-capped (12 calls/tick, 3,000 credits/day). Outcomes at 2h/6h/24h (drained? drawdown? lead time) are appended later as new rows. `python3 rugwarn.py tick|backfill|report|export|status` (runs from `collector.tick` every ~5 min and from `watchdog.sh`) |
| `rugfilter.py` | 12. (v1.2) PAPER-ONLY rug filter on the first-hour signal `rugfilter-v1` (config `rugfilter_config.json`, ledger `ledgers/rugfilter.jsonl`): every exitsim coin classified ONCE, outcome-blind (LP locked/burned >=90%, creator <5% of supply, bot-like buyer share <20% as a sniper/bundle proxy). Report = signal vs random, filtered vs unfiltered, per exit rule. `python3 rugfilter.py tick|report|export` |
| `callercluster.py` | 13. (v1.3, Nov 10) PAPER-ONLY caller-cluster observation `callercluster-v1` (config `callercluster_config.json`, ledger `ledgers/callercluster.jsonl`): 8+ known repeat callers posting a new coin inside a 15-minute window that reaches 8 callers within 15 minutes of launch (15 min pre-launch slack). NEUTRAL, not a scam verdict, not an automatic Red Flag. Baseline snapshot + follow-ups at 1h/6h/24h/7d vs matched random-control coins (pumped 2x+, drained/rugged, median return). `python3 callercluster.py tick|backfill|report|export|status` (runs from `collector.tick` every ~5 min, from ingest, and from `watchdog.sh`). Draft wording with required asterisk: `drafts/11_caller_cluster.md`. Nothing is posted until Mike approves the data. |
| `exit_v1.py` | 18. (Nov 10, 8:05 PM PT) PAPER-ONLY default exit `exit-v1` (`tp30_s30`: sell all at +30% or -30% stop) plus shadow `exit-v1b` (50% at +20%, rest at +30%, same stop) on every `prepump_watch` flag and matched control; outcomes tagged at 1h/6h/24h/7d; pool age at flag time logged; pre-registered fresh-only cutoff 80 min tested only on later data. Scorecard section 0 leads with EV after a 3% each-way Solana cost assumption, win rate, avg win/loss, and the cumulative paper P&L curve. `python3 exit_v1.py tick` / `status` / `report` / `export` / `exploratory` (runs from `collector.tick` and `watchdog.sh`). |
| `drafts/` | 9. future group alert templates (DRAFT, never sent) |
| `ingest_existing.py` | forward-only bridge from the existing scan (`observations/`) and Caller Receipts files |
| `watchdog.sh` / `run.sh` / `stop.sh` / `status.py` | liveness |

## Ledgers (immutable evidence base)
`ledgers/<component>.jsonl` - append-only, each row sha256-chained to the previous (`prev_hash`,`hash`). Outcomes are NEW rows referencing the original id.
`python3 status.py` verifies every chain; `scorecard.py` appends the heads to `reports/ledger_heads.jsonl`. Operational data (snapshots, price samples) is in `data/state.db` (sqlite).

## Run / keep alive (no systemd on the box)
`./watchdog.sh` is idempotent: starts `run.sh` (supervisor loop restarting `collector.py run` with backoff) if it is down or the heartbeat is >10 min stale. Keys are read from the env or the chmod-600 `.env` (HELIUS_API_KEY, optional BIRDEYE_API_KEY). Never printed.
`./stop.sh` stops both. `collector.py once` runs one tick.

The box has no systemd user bus, so keep-alive is `./watchdog_loop.sh` (runs `watchdog.sh` every 5 minutes, pid `data/watchdog_loop.pid`) plus, when cron is installed, `*/5` and `@reboot` entries pointing at `watchdog.sh`. Start or recover with `./start_keepalive.sh` (idempotent). Watchdog was last down from Nov 10 through Nov 16 9:07 PM Pacific; the collector discovery gap from Nov 16 10:32 AM Pacific onward was not backfilled.

Policy (Mike, Nov 16 2026 9:00 PM Pacific): Worth a Second Look and Possible Mooners stay draft-only / not buy ideas; do not size up A+ alerts until the data shows an edge. Paper modules in this folder stay paper-only.

## Frozen rules
`config.json` (version `prepump-v1`) holds every threshold. Do not tune on results; bump `config_version` and start a new evaluation instead.

## Free-tier budgets
GeckoTerminal <=27 calls/min (limiter), DexScreener 4/s, RugCheck ~0.6/s, Helius standard RPC (1 credit/call; DAS/Enhanced Tx never used): counter in sqlite; low-priority calls stop at 22k credits/day, everything at 30k/day or 900k/month, then public RPC fallback.

## Tests
`python3 -m unittest discover -s tests -v` (offline; fixtures from live API samples).

## v1.2 additions (Mon Nov 9 2026, ~10:50-11:05 PM PT) - all paper-only, nothing posted
- **Pre-registration:** `rugwarn_config.json`, `rugfilter_config.json`, `config.json` and every exit-rule spec hash are recorded in `frozen_hashes.json`; `python3 status.py` fails (exit 1) if a frozen file or rule spec changes. New rules/variants are ADDED with an `added_at` stamp; results for a rule only count as FORWARD for coins entered after that stamp (earlier coins are shown as replays).
- **Ledgers (append-only, hash-chained):** `rugwarn` (warning rows + outcome rows), `rugfilter` (one outcome-blind class row per coin). `status.py` verifies both chains, checks that the hooks have run recently (<20 min), that every exitsim coin is classified, RPC credit use, and that the historical 12h rows are still in the ledger.
- **Collector hooks:** `collector.tick` runs `rugfilter.tick` and `rugwarn.tick` right after `exitsim.tick` (every ~5 min); `watchdog.sh` also calls them as a fallback. RugCheck insider-network fields (`insiders_n`, `insider_pct`) are now stored in `enrich` (forward only) for the `rf1_insider` variant.
- **Reports:** scorecard sections 10 (exits + time-to-peak), 11 (rug warnings), 12 (rug filter); on Sundays (PT) the scorecard also writes `reports/weekly_review_YYYY-MM-DD.md` (`scorecard.py --weekly` forces it) with sample sizes, vs-random comparisons and the standing rule: **nothing goes to the group without Mike's approval and a pinned how-to post first.**
- **Tests:** `tests/test_v12.py` (detectors, outcomes, filter variants, new exit rules, frozen hashes). `python3 -m unittest discover -s tests -v`.

## v1.3 addition (Tue Nov 10 2026, ~5:32 PM PT) - paper-only, nothing posted
- **Caller-cluster observation (suggestion 4, Mike approved):** `callercluster-v1` is pre-registered in `callercluster_config.json` (also recorded in `frozen_hashes.json`; existing frozen files were not changed). An observation is logged when 8 or more known repeat callers post the same new coin inside a 15-minute window that reaches 8 callers within 15 minutes of recorded launch. This is a neutral observation, not a scam verdict and not an automatic Red Flag. Follow-ups at 1h, 6h, 24h and 7d use the existing outcomes machinery and are compared with matched random-control coins. The daily scorecard (the 9:30 PM PT nightly review) and the Sunday weekly review include section 13. Draft public wording, with the required asterisk, is in `drafts/11_caller_cluster.md` and is not sent by this system.


## v13 (Nov 10): real-time watch, Possible-Mooner arms, early callers, group-alert drafts, /mycoin, backups
Commands: `python3 v13.py status|report|drafts|tick|register`, `python3 stream_watch.py status|once|timing|report`, `python3 caller_early.py`, `python3 backup_sources.py`, `python3 ../coin_facts.py mode off|admins|public`.
Files: v13_config.json (+frozen_hashes_v13.json), v13util.py, stream_watch.py, mooner_variants.py, caller_early.py, alerts.py (DRY RUN; deliver() raises), coinfacts.py, backup_sources.py, v13.py, tests/test_v13.py, drafts/v13/.
Go-live gates (all need Mike): each group alert/section needs its pinned how-to posted first, then set alerts.live and approved_by_mike_at AND write a sender (none exists on purpose); /mycoin: post how-to, then `coin_facts.py mode admins`, then `public` (bot restart needed once to load the hook).
Moralis Data Feeds Starter is paid and active ($10/month, renews 11 Dec 2026, 10 GB included, overage $1/GB) but **not wired as a live source**. A `cm_live_...` Data Feeds key is saved in `.env` (never printed). The plan is Data Feeds (Continuum Sink / Kafka / account-specific REST), not the Web3 Data API; there is no solana-gateway client. Official docs have no public holders/top-holders request API, and a Solana Token Holders or transfers feed is hundreds of GB/month, so `moralis_feeds.py` stays a disabled stub (`disabled_stub`). Usage hooks remain at zero for the 7 Dec keep-or-cancel reminder. Design note: `reports/moralis_data_feeds_design.md`.
Shyft key rotation (manual, browser): shyft.to dashboard -> API keys -> create a new key, delete the old one; put the new value in SHYFT_API_KEY in prepump_system/.env (chmod 600; never paste it in chat/logs); run `python3 backup_sources.py` and confirm shyft_rpc_ok.


## t10rf-v1 side-by-side paper variant (Wed Nov 11 2026, ~10:30 PM PT) - Mike approved ~10:25 PM PT, paper-only
`variant_t10rf.py` + `variant_t10rf_config.json` (hash in `frozen_hashes_t10rf.json`) + ledger `ledgers/variant_t10rf.jsonl`. Rule: prepump-v1 flag AND RugCheck top-10 ex-pool at +60 min <= 18.6% AND rugfilter-v1 `rf1_strict`. Classifies every exit_v1 entry (flags + matched controls) once, outcome-blind; scores from the existing exit_v1 outcome rows (same entry, checks, costs, exits). Scorecard section 0b (daily + weekly). Samples: `forward` (t0 after 2026-11-11 10:30 PM PT, the only evidence), `replay_discovery` (in the Nov 11 feature table, in-sample), `replay_pre_registration`. No extra non-bot filter stacked; fresh-only-h1 unchanged; watch-list wallets unused. `python3 variant_t10rf.py tick|report|historical|export|status`.

## Nov 15 2026 ~10:00 PM PT: capture-drop fix (no frozen config changed)
Daily unique-mint capture fell 24.4k (Nov 10) -> 15.6k -> 9.9k -> ~6k (Nov 15). Cause: the collector tick calls second_look_eval.tick every 5 min; its follow_up_due() re-read and re-parsed the whole outcomes ledger (3.8 MB, growing with each day's 400-800 all-random mints x 4 horizons) once per job x horizon, so each run took many minutes (py-spy: stuck in second_look_eval._load_lines/ids). Discovery only runs between tick steps, so it was starved (discover calls/day 758 -> 157). Box freezes on Nov 14-15 (about 2.5h, 3.8h and 14.3h) cut more. Fix: cached ledger reads in second_look_eval.py (follow_up_due >120 s -> 0.3 s); collector restarted 9:59 PM PT via the supervisor. frozen_hashes untouched.

## t10exit-v1 paper pack (Sun Nov 15 2026, ~10:32 PM Pacific) - Mike approved 10:25 PM Pacific, paper-only
`variant_t10exit.py` + `variant_t10exit_config.json` (hash in `frozen_hashes_t10exit.json`) + ledger `ledgers/variant_t10exit.jsonl`. Same exit_v1 entries (flags + matched controls). Filter: RugCheck top-10 ex-pool at +60 min <= 18.6% (the frozen t10rf-v1 part A cutoff, not stacked with the rug filter; that combination stays in section 0b). New default paper exit: sell all at the first poll at/after 30 minutes (vanished pair = 0). The previous default exit-v1 `tp30_s30` is still tracked as a comparison and is not deleted (read from existing exit_v1 outcomes). Partial take-profit: sell 50% at 2x, remainder at the 30-minute mark or a -30% stop, scored on both filtered and unfiltered groups. Every paper trade uses a fixed $100 notional; sizing stays fixed until a filtered group shows positive EV after costs across at least 100 forward trades (this module never auto-resizes). Scorecard section 0c (daily + weekly). Section 1 of the daily review (and the Sunday weekly review) also warns if unique-mint capture falls below about 15,000/day. `python3 variant_t10exit.py tick|report|export|status|launch_health`. Frozen configs were not changed. The collector hook loads on the next collector restart; `watchdog.sh` also runs the tick, plus `caller_vs_random.py ingest-calls` and `ensure` (cvr-v1, not a new routine).


- **Dec 6 2026 plumbing (paper-only):** `priority_poll.py` (run every 5 min by `watchdog.sh`; also `collector.poll_priority` in every tick) price-checks coins in their 30-45 min exit window first. `variant_t10exit.exit_results_health()` raises an ALARM line in scorecard section 1 / `status.py` if 30-min exit results stop while flags exist (state in `data/exit_results_alarm.json`). See progress_log.md for the root cause (slow `ingest` step).
