# Nov 29 2026, 6:28 PM Pacific — Heads-up label, range stale claims, shared fast-alert filter

Mike approved 6:22 PM PT ("Do all suggestions"). Nothing posted by this change set. Backups: change-backups/20261129-1825-heads-up-stale-fast/.

- Telegram `format_entry` / `format_red_flags_post` prefix "Heads-up:" on the first bullet when the mint is new to the public bar (not in redflags_posted.json). Shared X helper: `with_heads_up_opener`. Idempotent; already-posted mints are unchanged.
- `stale_claim_check.parse_current_claims` treats "35K to 85K" / "35k->85k" / "from 35K to 85K" as a current claim of the end value. Regression: @auronfxt "85K" on INUCRYPTED with pool ~$1.5K now flags stale.
- Fast-alert and post-crash counts share `is_countable_claim_post` and `fdv_at_closed_candle_before` (retweets out; closed candle before the post minute only). Tests: test_research_publish.py, test_stale_claim_check.py, test_promo_pattern_flags.py.

# Research safeguards — Nov 6, 2026
Standalone scripts (git rev-parse confirmed not in a repository).

## Implemented
- Dedicated red_flags / possible_mooner routing, before generic content route.
- Missing, shared or conflicting topic IDs fail closed even with active reply context.
- redflag publication no longer grants passed tokens moderation exemption. Existing curated/manual/historical records untouched.
- Possible Mooner command explicitly draft-only pending publication evidence gate.
- Legacy on-chain scanner no longer labels incomplete data as passed; currently all its outputs carry incomplete coverage.
- --snapshot writes uniquely named research_drafts snapshots instead of daily output paths; legacy daily invocation unchanged for compatibility.
- Ambiguous ticker extras fail instead of resolving by highest trading volume.
- research.py: evidence eligibility rubric, collision rejection, immutable snapshots and results/corrections events. No network or publishing.

## Operator use
`python3 redflags.py --snapshot --quiet` is a research-only API scan; it does NOT perform X discovery, apply the proposed $10m cohort or guarantee exact-extra selection. Do not use its legacy daily draft as an automatically qualified Mooner list. New agent-driven X research must produce source URLs and current evidence. Do not run tg.py to publish yet.

Topic IDs are deliberately unset until actual topics/permissions are verified. No service restart performed: new short-lived helper processes load patches; the already-running bot keeps its in-memory prior code until a separately reviewed restart. No Telegram API call made here.

## Ranking policy (proposal, not validated model)
Initial comparable cohort: verified Solana meme-token identity, proposed FDV <=$10m. Fix observation window/time and dimensions/weights BEFORE scoring. Assess controls, transfer restrictions, pool liquidity/removability, concentration with pool exclusions, and original-account copy-promotion evidence using comparable fresh sources. Unresolved critical risks disqualify watchlist eligibility; missing data never boosts rank. Publish exclusions/coverage, sampling bias, exact denominator and ties. Initially use rank X of N comparably assessed eligible scans, not 'top 5%'. No rank estimates probability of mooning or certifies safety. Confidence/coverage are independent of risk severity.

## Results & Corrections
Use research.append_result for each shortlisted mint; include snapshot links, baseline price/liquidity/time, evidence, selection decision, unknowns, and followups 24h/7d. Preserve failed, unqualified, missing and delisted outcomes. Corrections reference prior snapshot; append rather than rewrite. Followup scheduling is not implemented by this utility.

## Member requests / perks — design only
Free: essential warnings, corrections, safety learning and basic evidence access.
Request intake: exact chain+mint, public claim/source, question; no seed/key/approval request, no buy test. Dedup by mint/question, bounded queue with anti-spam, public status, sources and unknowns, no guaranteed turnaround or favorable rank.
Phase 1: review archive, results ledger and basic request pilot.
Phase 2 after Mike reviews rules/budget: CCAT-holder archive search/tools and bounded additional requests. Separate private research group, not public topic privacy.
Phase 3 after eligibility/pricing/security review: NFT workshops/office hours and capped research credits with expiry/transfer/lost-wallet policies. No preferential warning timing, pay-to-rank or investment promise.
No wallet verifier, VIP group, holdings threshold, prices, token/NFT changes or minting enabled.

## Rollback
Original bot.py, tg.py, redflags.py are in change-backups/redflags-20261106-2203/. Restore only those three if needed, with review (restoring reinstates prior unsafe routing/pass behavior). New files can remain inert. Do not restore unrelated config/data or delete history. Historical exemption provenance review is alongside backups; no revocations performed.

## Continuation: actual topic activation
Verified existing Bot API getMe/getChat/getChatMember: forum supergroup, bot administrator with can_manage_topics=true. Created ONLY Red Flags (2690) and Possible Mooner (2691), persisted actual roles in topics.json. Backup topics.json.bak-before-research-topics-20261106. Route checks performed in memory without sending. No custom messages/pins. Official reference: https://core.telegram.org/bots/api#createforumtopic . Connector absence checked via installed-server status and catalog search; official Bot API used with existing environment/client, no credentials opened or printed.

No running-service restart: main immediately consumes queued updates and can trigger welcome/moderation responses (bot.py 939-960); cannot guarantee a silent activation under current no-send requirement. New helper processes use current code; persistent process has old code until reviewed restart.

Independent extraction/durable-demand evidence schema now implemented in research.py; each metric defaults unknown and requires sources/timestamps. Exit assumptions, changes, matched cohort and all-candidate 24h/7d outcomes are explicit fields, not populated by invented fetchers. New tests: 9 total passed. Historical buyer/holder/deployer fetchers, executable exit quotes, matched cohort selection and outcome automation remain to implement.

## 2026-11-08 Red Flags launch prep (auto-publish gated OFF)
- Added `research_publish.py`: red_flags-only auto-publish behind `config.research_publish.red_flags_auto=false`.
- Quiet hours 00:00–05:59 PT with queue; 24h mint dedupe unless fact fingerprint changes; Mike disclaimer footer.
- `tg.py` still hard-blocks `possible_mooner` and `second_look`. No live posts performed in this change.
- Drafts for approval: `drafts/redflags_launch_2026-11-08/`. Backup: `change-backups/redflags-launch-20261108/`.


## 2026-11-11 Liquidity display-mismatch note wording (source attribution only)
- Approved wording fix: the automatic `liquidity_display_mismatch` note now names whichever source (DexScreener or RugCheck) actually provided the lower figure, instead of always saying "the lower RugCheck figure is used." The check still uses the lower number. Thresholds, frozen configs, and classification logic were not changed.
- `research_publish.py` docstring updated to match; it already passed through `liquidity_check.py`'s note and did not hardcode the old sentence in published text. `research.py` already said "the lower, conservative figure" and was left unchanged.
- Tests cover both directions (DexScreener lower and RugCheck lower), including the published draft note. Backup: `change-backups/liquidity-note-attribution-20261111-0855/`. No Telegram sends, no service restart, no .env/keys printed.

## 2026-11-11 Fake market-cap check and creator-history 6-hour re-check
- Approved the same day as the 2:15 PM Pacific Red Flags run. Two additions only; frozen Possible Mooners and Worth a Second Look thresholds were not changed. No Telegram sends, no service restart, no .env/keys printed, no wallets connected.
- `fake_mcap_check.py`: a standard Red Flag fires when a promotional post claims a market cap more than 3x the pool's observed all-time high (the highest FDV/market-cap figure in the pool/DexScreener/GeckoTerminal data supplied at check time). Exactly 3x does not fire. The result records the claimed value, the pool high, the ratio, the source of each figure, and the check time in Pacific / Vancouver time. Wording is facts-only and names the source that has the lower figure. `research_publish.format_entry` includes that note when the check fired.
- `creator_history_recheck.py`: when a Red Flag rests only on a creator-history label, a 6-hour re-check is scheduled inside the existing research/follow-up flow (no new routine). Due items are listed with `python3 creator_history_recheck.py due` and observations (price, market cap, liquidity, volume) append to `observations/creator_history_rechecks.jsonl`. History is never deleted. The log never posts to the group.
- WOOHAO (BLVpn8ofkjnAzpWGaVpspZ5bHTeXDbXFgX4vn3fkpump) is the first logged example: flagged privately around 8:15 AM Pacific on Nov 11, 2026; 6-hour observation around 2:20 PM Pacific with an unverified ~$13M DexScreener FDV (liquidity figures look odd and are stored as unverified).
- Tests: `test_fake_mcap_check.py`, `test_creator_history_recheck.py`. Backup of edited files: `change-backups/fake-mcap-creator-recheck-20261111-1500/`.
2026-11-14T08:45:29-07:00 added symlink /workspace/telegram/EVALUATION_PROTOCOL.md -> observations/EVALUATION_PROTOCOL.md (path aid for routine helpers; no file edited)

## 2026-11-15 6:00 PM Pacific — X scan v2, graphic hosting, repeat-caller auto-update, gap check (Mike approved 5:42 PM PT)
- Added x_query_sets.json + x_scan.py (plan/next/record/summary; per-run cap 30 X calls; raw results kept read-only under <run dir>/x_scan/raw).
- Added repeat_callers_update.py (append-only, backup first, private; one row per account+mint per run).
- Added host_graphic.py (Costco Cat Wix media only; verify = HTTP 200 + image type + identical bytes; ledger research_work/hosted_graphics.jsonl).
- Added run_gap_check.py (missed 2/8/14/20 PT slots + box freeze detection; log research_work/missed_runs.jsonl).
- Tests: test_x_scan.py, test_repeat_callers_update.py, test_host_graphic.py, test_run_gap_check.py.
- No changes to bot.py, research_publish.py or any posting code.

## 2026-11-15 ~10:15 PM Pacific — Mike approved (t2375u "Do all suggestions but 7")
- Red Flags DRAFT-ONLY window: config.json research_publish.draft_only_until = 2026-11-16T22:00:00-07:00. research_publish.process() holds every would-be post in research_work/redflags_draft_only.jsonl (nothing sent, nothing queued); flush_queue() holds the queue; bad value fails safe (stays draft-only). `python3 research_publish.py status` shows draft_only_active. Auto-publish resumes by itself after the time passes.
- Promotion-only gate (Second Look evaluator fix): research.watchlist_score() adds promotion_only_evidence when two-sided activity, holder breadth and durable demand all score 0; score number unchanged, but meets_floor=False. research.classify() sends promotion-only rows (component test, reviewer evidence_basis, or why_interesting that cites only promotion) to not_listed. second_look_eval.ingest_picks() ignores promotion-only Second Look rows. Existing 14 Second Look rows: none affected.
- Rule 7 (auto-block repeat-caller tokens) REJECTED. Replaced by caller_vs_random.py (cvr-v1) tracking; see observations/caller_vs_random/DESIGN_cvr-v1.md.
- second_look_eval.py read cache: ids()/append_once() no longer re-parse the multi-MB outcomes ledger per job (follow_up_due went from >120 s to 0.3 s). This was starving the pre-pump collector's discovery loop. Results identical; ledgers untouched.
- Tests: test_promo_only_draft_only.py (11), test_caller_vs_random.py (8). Backups: change-backups/20261115-2150-draftonly-promoonly/.

## 2026-11-16 8:35 PM Pacific — Mike approved ending Red Flags draft-only (t2466u: "You can auto post if its running fine")
- Cleared config.json research_publish.draft_only_until (was 2026-11-16T22:00:00-07:00). red_flags_auto stays true. Future runs can auto-post again outside quiet hours.
- Backup: change-backups/config.json.bak-pre-end-draftonly-20261116-2035 (exact filename on disk).
- Caller-vs-random collector was not restarted or modified.

## 2026-11-16 9:00 PM Pacific — Mike approved all four suggestions (t2468u: "Do all suggestions")
- Restarted the pre-pump GeckoTerminal new-pools collector (stale pid 3328376, last_discovery 10:32 AM Pacific; supervisor and watchdog were down). Stale pid files were backed up and cleared; supervisor `run.sh` restarted at 9:07 PM Pacific. Watchdog re-enabled via `watchdog_loop.sh` (runs `watchdog.sh` every 5 min; pid `data/watchdog_loop.pid`) plus idempotent `start_keepalive.sh`, a `~/.bashrc` hook, and `/etc/profile.d/prepump-watchdog.sh`. Cron could not be installed: `apt-get` failed with HTTP 500 on the Debian repos, and the box has no systemd user bus. No data backfill. The discovery gap from 10:32 AM Pacific Nov 16 until the 9:07 PM restart is real and is not fabricated.
- `promo_pattern_flags.py`: automatic Red Flag when call/claim posts appear after a pool FDV drop of 80% or more from the high before the post time; fake market-cap check runs on every post in a fast-climbing promo burst (8+ posts from 5+ accounts in 30 min). Tests in `test_promo_pattern_flags.py`.
- `x_scan.py record`: if the result file is a truncated preview, automatically read the Full text saved file and archive that. Tests in `test_x_scan.py`.
- Policy note only (no gate change): Worth a Second Look and Possible Mooners stay draft-only / not buy ideas; do not size up A+ alerts until the data shows an edge.
- Backups: `change-backups/20261116-2105-mike-approved-suggestions/`. Nothing posted by this change set.


## 2026-11-17 3:21 PM Pacific — Mike approved the three 2:15 PM Red Flags suggestions (t2484u: "Do suggestions")
- Post-crash call flags still fire (private Red Flag / serious_unresolved) on a single post or account, but they only go public (Telegram Red Flags topic / X via research_publish.select_for_publish) when at least 2 distinct accounts OR at least 3 posts back the claim. Below that bar they are skipped with reason post_crash_thin_evidence, unless a non-overridden fake-mcap or burst fake-mcap check also fired. Helpers in promo_pattern_flags.py; classify still records the private flag.
- Worth a Second Look drafts are deferred one research run (new second_look_hold.py, append-only ledger observations/second_look_hold.jsonl). The draft is released only if the token still holds at or above 50% of its pool high at the next run; it is dropped if below. Incomplete quotes stay pending (not sent, not dropped). Section stays draft-only; nothing is posted. Historical classifications are not rewritten. GEKKO (8 AM draft, down ~76-78% by 2:15 PM) is the motivating case and is left as already recorded.
- fake_mcap_check.py (and the promo-burst path that calls it) ignores retweets, prediction-style posts ("I think it hits $X", "could hit", "going to", and close variants), and posts that name more than one token. Motivating false hits: a GTAVI retweet prediction ("I think we get $10M") and a CYBEROPOLYPSE multi-token leaderboard ($1.36M = GTAVI).
- Tests: test_promo_pattern_flags.py (public bar), test_research_publish.py (publish skip), test_fake_mcap_check.py (eligibility), test_second_look_hold.py (defer/release/drop). Backup: change-backups/20261117-1521-mike-approved-suggestions/. Nothing posted by this change set. X thread copy and CA format were not changed.
- The caller-vs-random matched.jsonl integrity check was diagnosed read-only and not modified (hash-chain forks from concurrent writers; see the report).

## 2026-11-17 5:47 PM Pacific — Mike approved (t2486u: "Do all suggestions"): ledger lock + no full CAs in public Red Flags
- caller_vs_random.py (cvr-v1, paper-only): every append to the four ledgers (events, draws, matched, outcomes) now holds an exclusive fcntl.flock on a sidecar `<ledger>.jsonl.lock` file and re-reads the file tail inside the lock (true last hash + current id/call set) before writing. has()/meta() pick up rows appended by other processes (the always-on `run` collector and the watchdog/routine `ingest-calls` were both writing with stale in-memory state). A second matched row for an already-matched call is refused, and only the winning writer tracks its controls in samples.db.
- Append-only kept: no existing row was deleted or rewritten. The 12 historic prev_hash forks in matched.jsonl (first at line 78) and its 223 duplicate call rows stay in the file. `Ledger.verify_detail()` separates historic forks/duplicates (written before LEDGER_LOCK_FIX_AT = 2026-11-17T17:54:00-07:00, just after the old collector pid 83864 stopped at 5:53:38 PM Pacific) from new ones. `verify()` is True when hashes are intact and there are no NEW forks/duplicates; `verify_detail()["ok_strict"]` stays False for matched.jsonl forever because of the historic forks. `status` shows both.
- Reports/evaluations count only the FIRST (earliest) matched row per call. Later duplicate rows and their extra controls are listed as excluded duplicates (`report()["matched_first_only"]`, `first_matches()`); matched-arm outcomes for controls that are not in a call's first match are excluded from the arm statistics (raw rows kept).
- Collector restarted the same way (`caller_vs_random.py ensure`: detached, run.out/run.log).
- Red Flags public text never shows a full contract address: research_publish.format_entry/format_red_flags_post render CAs as first 6 + "…" + last 4 (e.g. CUg5Ab…pump), shorten the copycat "real contract" line, run redact_full_cas() over the whole post (notes/reasons) and refuse to return text that still contains one (assert_no_full_ca). `research_publish.public_x_text(text)` does the same for per-run X thread scripts. The legacy daily alert (redflags.py token_block) shows the short CA and drops the solscan/bubblemaps/rugcheck links that carried the full CA. Full CAs stay in private files (redflags_posted.json, publish log, queue, classifications, redflags/<date>.json).
- Tests: test_caller_vs_random.py 8 -> 13 (two-process concurrent appends: no fork/duplicate; stale instance; historic vs new forks; first-match report; losing matcher does not track controls), test_research_publish.py 15 -> 20, test_offline.py "verify links present" check replaced by a no-full-CA check (its 3 pre-existing failures unchanged). Backup: change-backups/20261117-1749-ledger-lock/. Nothing posted, no trading.
- Not changed (flag for Mike): feeds.py Launch Watch (`CA: {m}` + verify links) and prepump_system/alerts.py still print full CAs; they are not Red Flags formatters.

## 2026-11-18 8:39 AM Pacific — Mike approved the three 8 AM Red Flags suggestions (t2540u: "Do suggestions")
- Second price-history source for the post-crash check: when GeckoTerminal has no USD candles on the DexScreener pair address (typical for TTWO-quoted pools), `pool_price_history.build_fdv_series` looks up the mint's other GeckoTerminal pools (often a SOL pool, or the same quote under a different pool address) and uses those 5-min OHLCV candles. If only quote-token candles exist, they are converted to USD via the quote token's USD price (scalar or series). `promo_pattern_flags.check_posts_after_crash` / `apply_auto_checks` accept `fallback_series` only when the primary series is empty. Source labels use the 6…4 short pool address, never a full CA. Birdeye public returned 401 without a key; DexScreener has no public OHLCV. Today's 7 TTWO shortlist tokens all get a usable crash check under this fallback (0 of 7 did this morning).
- Fake market-cap check: dollar figures next to Vol / volume (for example "1h Vol: $712.4K") are not treated as market-cap claims. The pool high is only a historical high (`pool_high_usd` or an OHLCV-derived high), never a current / today's snapshot such as DexScreener (current) FDV. Today's two false alarms are cleared: Koda (volume figure vs current FDV) and FAILED (real $55.49K mcap claim vs current FDV; also under 3x today's fallback historical high of about $42.8K).
- Copied / near-duplicate promo text across accounts, including the "TG eating massively" / "DM for entry" template, is recorded as supporting evidence of a shared caller network (`promo_pattern_flags.check_copied_promo_text`). It does not set serious_unresolved by itself, is never public on its own, and does not name accounts. Attached on apply_auto_checks / review_update when it fires.
- Tests: test_fake_mcap_check.py 22 -> 31, test_promo_pattern_flags.py 25 -> 34, new test_pool_price_history.py (11). Related healthy suites 248 passed. Pre-existing import-time failures in test_offline / test_forum / test_caller_lookup / test_coin_facts / test_controls were not touched. Backup: change-backups/20261118-0845-redflags3/. Nothing posted, no routines changed, no ledgers rewritten.

## 2026-11-18 8:58 PM Pacific — Mike approved the four Red Flags suggestions (t2544u: "Do all suggestions")
- Official public bar for post-crash call flags is now counted on 1-minute candles, not 5-minute (`promo_pattern_flags.PUBLIC_BAR_CANDLE_AGGREGATE = 1`, frozen). A post that lands mid-bar (still only ~75% down) is never treated as post-crash. 5-minute results may be kept as a diagnostic. `check_posts_after_crash_public_bar` / `apply_auto_checks(..., pool_series_5min=...)` nest both views but decide public/private from the 1-minute result. Motivating near-misses: Rubio at 2 PM (12:28 PM post was 76.5% down on 1-min, 84.4% on the 5-min bar close) and BUNC at 8 PM. Dry run on today's saved candles, same post filter as the runs: Rubio and BUNC stay private (2 posts / 1 account); MAGA stays public (2/2 on both resolutions). Publishing rules were not changed and nothing was posted.
- `pool_price_history.build_fdv_series` accepts `aggregate=` (pass 1 for the official public-bar series; default stays 5 for backward compatibility). When every pool address still has no candles, it tries GeckoTerminal token-level OHLCV, then an optional DexScreener snapshot series. Birdeye still returns 401 without a key; DexScreener has no public OHLCV endpoint, so those are not called. Dry run on today's empty-primary tokens (ADCY, Cooldog, VC, APY): 1-min candles were found on fallback GT pools (14/9/5/8 candles), so the token-level step was not needed this time.
- `caller_vs_random.ingest_calls` retries on SQLite "database is locked" / busy (5 tries, 0.5–8s backoff) and rematches leftover events from a prior locked crash (append-once; no ledger rewrite). `samples.db` now opens with WAL + busy_timeout=60s. The 9 lock-casualty calls from the 2:16 PM ingest (events written 2:21 PM Pacific, no match row at the 2:28 PM status) already received match rows from the collector's `match_pending` between 2:31 and 2:39 PM Pacific (6 matched, 1 partial, 2 no_match). None were still unmatched; no new match rows were appended. Ledgers verify with 0 new forks (12 historic matched.jsonl forks unchanged).
- New private append-only tracker `quote_pair_watch.py` (`observations/quote_pair_watch/events.jsonl`): coins trading in TTWO- or DJT-quoted pools are recorded as a data series (price, FDV, liquidity, volume). Nothing is posted, queued, or attached to a public Red Flag. Dry run appended 11 snapshots from today's 2 PM and 8 PM DexScreener files (9 TTWO, 2 DJT including MAGA and MAGACITY). Dedup is mint+pool+run+time; existing rows are never rewritten.
- Tests: test_promo_pattern_flags.py 34 -> 38, test_pool_price_history.py 11 -> 16, test_caller_vs_random.py 13 -> 17, new test_quote_pair_watch.py (5). Related healthy suites 266 passed. Pre-existing import-time failures in test_offline / test_forum / test_caller_lookup / test_coin_facts / test_controls were not touched. Backup of pre-change sources: change-backups/20261118-2058-redflags4/. Nothing posted, no routines changed, no ledgers rewritten.

## 2026-11-29 11:45 PM Pacific — Mike approved the five weekly pre-pump follow-ups (t2881u: "Do all")
- Paper only. No wallets, no trades, no frozen threshold edits, no ledger rewrites. Backup: change-backups/20261129-2325-prepump-followups/.
- New paper exit `dumpwarn-exit-v1` (new config + module + ledger). Exit at first `topholder_dump_rpc` warning after entry, else 6h; 3% each way. FORWARD only is official evidence. Added as section 0d next to t30m and random. Collector/watchdog/status hooked.
- Red Flags rule (H) for dump-warning / dev-sell heads-ups on coins people are already talking about. Helper `dumpwarn_heads_up.py` writes candidates for the Red Flags run. Sleep window 11 PM–8 AM Pacific, 24h dedupe, max 6, RF priority, factual wording only, hard 280-char check. Rule G (quote-posts) kept.
- Factual higher-risk launch venue line for Meteora DBC and PumpSwap in Red Flags (`research_publish.format_entry`) and dump-risk trigger facts. Recomputed drain-v1 rates: Meteora DBC 38.4% (276/718), PumpSwap 31.4% (674/2,147), Pump.fun 0.7% (2/273) of ≥$25k-at-S15 pools under $1k by S60.
- Caller-vs-random receipt thread scheduled on @early4lph4 for Mon Nov 30 11:00 AM Pacific (Buffer 6b0d1ac83e3c74012223ed2d, customScheduled, not shareNow). Chart numbers match the text. Logged to /workspace/x/performance/ (template_id ED-05).
- Losing buy-side variants retired for new paper trades after 2026-11-29T23:35:00-07:00: exit-v1 / exit-v1b / half2x_t30m (history kept). exitsim half-at-2x rules set `active: false` without changing frozen spec hashes. t30m, rug-filter + T30m, and the historical comparison remain.
- Tests: 91 (prepump exit suites including new dumpwarn tests) + 15 (heads-up + venue) + 55 (research_publish) passed.

## 2026-12-04 (Mike approved t3216u)
- x_scan.py: removed "author_id" from POST_FIELDS (x connector search_posts_all rejects it as a post.fields value; author_id is returned by default and still expanded via EXPANSIONS). Added VALID_POST_FIELDS assert so a bad field fails offline. First live call now succeeds (verified s_A_1_p1, Dec 4 ~6:47 PM PT).
- research_publish.py: 24h dedupe fixed. should_skip() used to treat any fingerprint change as "material_change", but the fingerprint hashes notes containing live prices/times, so it changed every run (GI re-queued for Telegram 5:42 PM after 2:34 PM post). Now an in-window repeat is skipped unless the decision has a NEW risk signature entry (risk_signature(): normalized reasons + risk tags). posted ledger rows now store risk_sig. Test: test_dedupe_gi_regression_* in test_research_publish.py. Backups: change-backups/20261204-redflags-fixes/.
