# Draft-only observation pipeline
Written Nov 6, 2026. Nothing here starts recurring processes or sends to Telegram.

## Documented public sources
- https://docs.dexscreener.com/api/reference : GET /tokens/v1/solana/{mints}, public market pairs. Exact chain/base mint filtered; selected largest-liquidity pair tie-break by pair address.
- https://api.rugcheck.xyz/swagger/doc.json : GET /v1/tokens/{id}/report, no paid refresh. Identity-match report before interpreting explicit authority/null/holder/extension fields. Raw report retained.
- https://developers.jup.ag/docs/swap : GET /swap/v2/order without taker is keyless quote-only (0.5 requests/sec). No wallet, transaction generation, signing, execution or approvals. Calls must be spaced at least 2 seconds if repeated. Do not retry auth/review failures via another route.

## Safe commands
From /workspace/telegram:
`python3 observe.py baseline --batch UNIQUE_BATCH_ID --input candidates.json`
`python3 observe.py followup --batch EXISTING_BATCH_ID --hours 24`
`python3 observe.py followup --batch EXISTING_BATCH_ID --hours 168`
Optional indicative exit quote:
`python3 observe.py quote --mint EXACT_SOLANA_MINT --raw-amount POSITIVE_INTEGER_TOKEN_UNITS`

Input JSON array (1-100), each row chain=solana, exact mint, role=candidate or control_pool. Include selection_reason and, for controls, nonqualification_reason. Controls must have been selected as research nonqualifiers before outcomes are known. No ticker resolution. Every requested mint retained, including API failures; no API-trend displacement. New batch ID per new cohort; repeated baseline/followup runs are idempotent. Followup refuses before due and never replaces baseline pool with a new one.

Output: observations/BATCH/baseline.json, followup_24h.json, followup_168h.json. Atomic no-overwrite local publication. Do not edit these files; append corrections in separate research results records referencing the originals.

## Matching rules declared in advance
Same chain and same baseline bands (lower inclusive, upper exclusive):
Pair age hours: [0,6),[6,24),[24,72),[72,168),[168,720),[720,infinity).
FDV USD: [0,100k),[100k,1m),[1m,10m),[10m,infinity); overall ceiling <=10m, positive FDV required.
Pool liquidity USD: [0,10k),[10k,50k),[50k,200k),[200k,1m),[1m,infinity).
Missing matching dimensions exclude matching, never improve ranking. One unused control per candidate; lexicographic mint tie-break. Baseline collection must complete in <=5 minutes or no matches assigned. This is an observation window, not literally simultaneous ticks. It is a matching policy, NOT a safety/return qualification score. Selected sample/control-pool coverage is not the whole market. No future outcomes influence matches. No suitable control => unmatched; never backfill controls using performance hindsight.

## Measurement limitations
Source retrieval start/end recorded; Dexscreener does not supply metric as-of, so freshness remains unknown rather than certified. RugCheck detectedAt is not necessarily current metric time. Authorities/nulls/risks are third-party reports, not independently verified chain facts.
24h/7d = first observation at/after baseline+24h/+168h. With six-hour runs nominal delay is 0-6h; outages can exceed this. Actual latency and late flag recorded per observation. Price/liquidity percent changes only when exact baseline mint/pool is observed. Source failures, absent pools and missing baselines remain explicit; absent pool is NOT confirmed delisting. No actual intraperiod drawdown, realized returns, fees or slippage are fabricated from two endpoint values.

Quote output stores raw amount, route/fees/impact returned by provider, retrieval time and no guarantee. A tiny smoke-test amount does not demonstrate useful exit capacity. Raw amounts require trustworthy decimals before USD-sized comparisons; no conversion is guessed. No automatic quote sizes or trades. Caller should obtain comparable meaningful trade sizes, quotes at observation time and transaction-cost assumptions before making exit-depth comparisons. Never equate pool liquidity to executable depth.

## Pilot
pilot_20261106_2210 baseline: three candidates observed; no supplied controls, so all unmatched. Collected Nov 6 22:10:40 America/Dawson_Creek. Targets Nov 7 22:10:40 and Nov 13 22:10:40 America/Dawson_Creek. This newer baseline does not replace the initial 22:07 evidence snapshot; it starts a separate prospective measurement series.
Quote smoke test: HODL raw 1000000 units, provider HTTP200, transaction=null; only about $0.004 input according to provider, NOT a meaningful position-size exit test.

## Remaining work
Promoter/deployer wallet attribution and buyer/holder retention histories are NOT fetched. Neither independent dimension can certify comparative appreciation. Intraperiod time series/drawdown, meaningful USD-sized quote ladder with verified decimals and cost assumptions, independent chain checks, broader X pagination/cluster evidence and automatic outcome reporting still require work. Parent routine should invoke baseline once per prospective cohort and due followups thereafter; this script installs no scheduler.

## Rollback
New files observe.py, test_observe.py, research_candidates_20261106.json, OBSERVATIONS_RUNBOOK.md are standalone. No bot/service/config modifications in this stage. Leave observations/history intact; stop invoking new commands if rollback needed. Prior-stage backups are under change-backups/research-stage2-20261106/.

Routine due discovery: `python3 observe.py due` prints due batch/hour pairs, read-only. Invoke followup for each returned pair. Existing pilot followups are not due tonight. Control-pool roles/reasons must be supplied prospectively in each new input; the script does not discover or certify controls. Preserve the input alongside research sources. Pilot baseline predates addition of normalized security_facts; its raw security reports are retained unchanged, and later followups/new cohorts use the newer normalized fields.

## Tiered draft watchlist (2026-11-07, tiered-v1)

New `observe.py baseline` runs automatically persist the versioned selection inside
`baseline.json`, plus local-only `watchlist.json` and ready-to-copy `watchlist.txt`.
Use these canonical artifacts for each run; do not repeat the obsolete claim that
all missing data disqualifies candidates. Nothing here sends or publishes anything.
The original `research.qualification()` remains the stricter **complete-coverage**
assessment for backwards compatibility, not the draft watchlist selector.

- Only socially discovered `candidate` records compete. Control-pool tokens are
  retained for outcomes but never silently turned into calls.
- All known serious/heavy security warnings, critical risks, scam/rug evidence,
  cannot-sell/honeypot signals, creator/linked-wallet dumping, live relevant
  authorities (including the observed pool's quote token), liquidity pulls and
  extreme concentration are absolute blocks. Conflicting danger reports remain
  blocks until reconciled, not mere unchecked items. Unknown is not evidence of safety.
- Structured narrative flags should supply `severity: serious/heavy/high/danger`
  or `hard_block: true`; use `critical_risks` or named HARD_SIGNALS for known facts.
  Collect preserves these inputs. Do not hide a known bad fact in an unknown list.
- Unknown demand, retention, attribution, holder breadth, history and other absent
  evidence earn zero corresponding points and remain explicitly **Unchecked**.
- Evidence points: observed liquidity 0/15/25/35 at $10k/$25k/$50k;
  recent two-sided hourly activity 0/15/25 at 10/50 transactions;
  pair history 0/5/10 at 1h/6h; reported holder breadth 0/5/10 at 100/500;
  provider-reported null base mint+freeze controls 10; fully sourced fresh/reliable
  durable-demand assessment 10. Soft provider warnings subtract 5 each, capped 15.
  This is an evidence score, NOT safety, upside, win probability or a promised return.
- Minimum floor 50/100; at most 10, sorted score descending with mint tie-break.
  No daily quota overrides the floor or hard blocks. Each run can return zero.
- Followups retain all candidates and controls and add `watchlisted_at_baseline`
  and `selection_version`. These are draft watchlist decisions, not executed trades
  or published calls. Matching remains prospective and unchanged.

`python3 rescore_watchlists.py` uses stored snapshots only, without network calls.
Historical what-if artifacts live under `research_drafts/tiered_rescores/` and are
clearly retrospective, immutable and separate from the original zero-call batches.
Followups keep `retrospective_watchlisted` separate from original baseline labels;
never report these hindsight groupings as live call performance.

Regression: `python3 -m unittest test_research_safety test_observe test_watchlist -v`.
The two later local assembly builders append canonical ranked output rather than
the obsolete zero-qualifier line. Scheduled-run prompt must direct the agent to
use `watchlist.txt`, preserve narrative/security facts, and never force call volume.

## Three sections (added Nov 7, 2026, three-section-v1)
Red Flags / Worth a Second Look / Possible Mooners. `research.classify(assessment, review)` decides a section; decisions append to `observations/classifications.jsonl` (append-only, separate from immutable baselines, selections, scores, rankings and random-control records).
- Hard blocks or reviewer-marked serious unresolved risk -> red_flags (private triage/rejected tracking); never second_look or possible_mooner. No downgrade path.
- second_look = RESEARCH ONLY: eligible, reviewed as non-serious, and requires exact chain/mint plus why_interesting, specific_concern, missing_evidence, next_checks. Not a softer recommendation.
- possible_mooner requires watchlisted + explicit review clearance. Unreviewed warnings -> not_listed. No quotas; uncertainty alone is not wrongdoing.
- Draft-only: tg.py refuses `second_look` and `possible_mooner` posts. Topic "Worth a Second Look" created Nov 7, 2026 8:36 PM (UTC-7) via `tg.py topics create`, thread 2793, role second_look. Posting still refused by tg.py.
- RELEASE GATE: before any group release, Mike must approve the group explainer (drafts/GROUP_EXPLAINER_three_sections_DRAFT.md) and posting.
- RED FLAGS ONLY: Mike approved taking Red Flags live as neutral heads-ups; Possible Mooners and Worth a Second Look stay in testing. Prefer `drafts/redflags_launch_2026-11-08/EXPLAINER.txt` for the Red Flags topic pin.

## Worth a Second Look launch gate (pre-registered 2026-11-10 8:45 PM PT)
- Stays draft-only / test mode. Topic 2793 is registered; `tg.py` and `research_publish.py` still refuse group posts.
- Official go-live rule is locked in `observations/SECOND_LOOK_LAUNCH_GATE_PREREGISTERED_2026-11-10.md`. Do not edit those numbers later. Live posting needs Mike's approval AND a forward sample of 50+ unique picks beating matched random after 3% each-way costs at 24h, with bootstrap 95% CI lower bounds > 0 on both the mean and the median difference.
- Evaluator: `second_look_eval.py` (ledgers in `observations/second_look_eval/`). Hooked into the pre-pump collector tick and the daily / Nov 14 scorecard as section 19. Never posts.
- Official random arms: (1) matched on the same hard-block floor and `match_key` age/FDV/liquidity bands; (2) unfiltered all-launch random = 2% of that PT day's unique mints discovered by the existing GeckoTerminal collector, floor 400, cap 800. Repeat-caller-blocked coins are a separate tracked arm and are not in the gate. The older DexScreener promotion-feed `controls-v1` sample is unchanged and is not the official Second Look random arm.
- Accrual for the official gate starts strictly after 2026-11-10T20:45:00-07:00. Already-classified picks are descriptive only.


## Red Flags auto-publish (2026-11-08, gated OFF)
- Module: `research_publish.py`. Publishes ONLY `section=red_flags` into topic 2690 via `content:redflag` routing.
- Switch: `config.json` → `research_publish.red_flags_auto` (default **false**). Flip to true only after Mike confirms the group explainer.
- Quiet hours: 12:00–5:59 AM PT; overnight finds queue to `research_work/redflags_queue.jsonl`; `python3 research_publish.py flush-queue` after 6 AM.
- Dedupe: same mint skipped 24h unless fact fingerprint changes (`research_work/redflags_posted.json`).
- `second_look` and `possible_mooner` stay draft-blocked in `tg.py` and are ignored by this module.
- After each research run (when enabled): `python3 research_publish.py process --classifications PATH`.
- Launch drafts: `drafts/redflags_launch_2026-11-08/` (EXPLAINER, FIRST_POST, POSTING_STEPS). Do not post until Mike confirms the explainer.

## Fake market-cap check and creator-history 6-hour re-check (2026-11-11)

Approved Nov 11, 2026. These sit in the coordinated-promotion Red Flags flow. They do not change frozen Possible Mooners or Worth a Second Look thresholds, and they do not post anything new to the Telegram group.

### Fake market-cap check
`python3 fake_mcap_check.py --text "POST TEXT" --pool-high 112000 --pool-source "GeckoTerminal"`
or call `fake_mcap_check.check(post_text, pool_observations, checked_at=...)` from a classify script.

A Red Flag fires only when the claimed market cap is **more than 3x** the pool's observed all-time high in the data supplied at check time. Record claimed value, pool high, ratio, sources, and check time (Pacific / Vancouver time). Use the facts-only `note` in the review write-up and pass `fake_mcap_check` on the classification row. If `review_update(result)` returns `serious_unresolved`, treat it as a standard Red Flag.

### Creator-history 6-hour re-check
For a Red Flag that rests only on a creator-history label (no other official reasons, and notes that do not add a second basis), schedule a 6-hour re-check. No new routine: after the existing `observe.py due` and `controls.py due` steps, also run:

`python3 creator_history_recheck.py sync`
`python3 creator_history_recheck.py due`
`python3 creator_history_recheck.py run-due`   # GET-only DexScreener fetch; appends to observations/creator_history_rechecks.jsonl; never posts

`due` and `run-due` refuse until six hours after the flag. Repeat observations for the same schedule id are not written. The JSONL log is append-only. All timestamps use America/Dawson_Creek (Vancouver / Pacific time).

### Post-crash call/claim flag and promo-burst fake market-cap (Nov 16 2026 9:00 PM Pacific)
Mike approved these automatic checks. Frozen thresholds live in `promo_pattern_flags.py` and are not tuned on results.

- Call/claim posts (claim multiples or "on my call" phrasing) that appear after the pool FDV is down 80% or more from the high observed *before* the post time are a standard Red Flag (`promo_pattern_flags.check_posts_after_crash`).
- When a mint has a fast-climbing promo burst (8 or more promo posts from 5 or more accounts inside some 30-minute window), run `fake_mcap_check` on every post in the burst (`promo_pattern_flags.check_burst_fake_mcaps`). A fire on any post is a standard Red Flag.
- `promo_pattern_flags.apply_auto_checks(...)` sets `serious_unresolved` and attaches `post_crash_check` / `burst_fake_mcap_check` (and `fake_mcap_check` when a burst post fires). Dev sells stay neutral. Times are Vancouver / Pacific.

### Policy — draft-only sections and A+ size (Nov 16 2026 9:00 PM Pacific)
Worth a Second Look and Possible Mooners stay draft-only and are not buy ideas until the data shows an edge. `tg.py` and `research_publish.py` continue to refuse those sections. Do not size up A+ alerts until the alerted-trade data shows an edge. This is a policy confirmation; existing gates are unchanged.

