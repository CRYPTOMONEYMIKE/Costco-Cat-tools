# Lessons learned (append-only)

Private paper-only notes for the pre-pump system. Dated in PT (UTC-7). Add new entries at the bottom; never rewrite or delete old ones. Not advice. Nothing here is posted.

## Tue Nov 10, 2026 - 8:16 PM PT  exit-v1 launch, and a look back at the first two days

### This change (exit-v1 / exit-v1b)
- **What went right.** We wrote the default paper exit (`tp30_s30`), the partial-sell shadow rule, exit-outcome tags at 1h/6h/24h/7d, and the age-at-flag log without editing frozen prepump-v1 / rugwarn-v1 / rugfilter-v1 / callercluster-v1 / v13 thresholds or exitsim rule hashes. The fresh-only hypothesis (80-minute cutoff) was written down before any historical age table was computed. Profit metrics now lead the scorecard: expected value after a 3% each-way Solana cost assumption, win rate, average win, average loss, and a cumulative paper P&L curve of flags+exit vs random+exit. All raw rows (config snapshot, entries, outcomes, test results, P&L snapshots, exploratory JSON) are append-only. 172 tests passed (143 old + 29 new). Hashes unchanged.
- **What went wrong.** Nothing is profitable yet. On the live official replay, exit-v1 has expected value **-41.3% per trade** at 6h after costs (n=260, win rate 34%, avg win +41.1%, avg loss -83.5%, cumulative paper P&L -$10,741.71 at $100/trade). Random controls + the same exit are worse (EV -72.7%, n=168, cumulative -$12,209.96). The shadow rule barely moves the needle (EV -40.5%). 101 of 260 flagged 6h paths are dead, median 7.46 minutes to death. Historical age buckets have no contrast: every replay flag is 60.04–73.33 minutes old (all would pass an 80-minute cutoff); `<5` / `5-15` / `15-60` are empty because the flag fires at +60 min.
- **Lessons.** Profitability is the #1 goal, so "beats hold" or "loses less than random" is not enough to go to the group. A +30% take-profit is only about +22% after 3% each way, and a dead pool is -100%, so the death rate has to come down or the win rate has to go way up before this makes money. Exit tweaks around +20%/+30% are small next to being late on a pool that dies in under 10 minutes. Do not fit or move the 80-minute freshness cutoff on this empty historical split; wait for forward flags and Nov 14. Nothing is posted without Mike's approval and a pinned how-to.

### Earlier results this week, restated as lessons
- **Flags have not clearly beaten random coins as a way to make money.** The live `prepump_watch` flag has a higher 2x-hit rate than matched controls at 6h, but the median flagged return is worse (a lottery-ticket pattern: a few multiples, many large losses). After the new exit rule, flags still have a negative expected value. Lesson: a higher hit rate is not a profit edge if the misses go to zero.
- **Holding these flags loses almost everything.** In the 10 Nov exit-rule backtest, holding to 6h on live flags had mean about -67% and median -100% once dead or vanished pools were valued at 0 (61 of 127 marked dead). Lesson: an exit rule is mandatory for any paper or future group feature; "just hold the flag" is not a plan.
- **`tp30_s30` was the best simple exit we tested, and it still does not make money.** It cut the live 6h mean loss from about -67% to -31% in the backtest (and tonight, after 3% costs, EV is -41.3% on the larger scored sample). On the historical momentum arm it roughly broke even before this cost assumption. Lesson: use it as the default paper exit because it limits damage, not because it is profitable yet.
- **Pools die fast.** The backtest said many flagged pools were dead or under $1,000 liquidity, usually within about 14 minutes. Tonight's tagged outcomes put the median time-to-dead at 7.46 minutes (n=101). Lesson: any future "too late" or freshness filter, and any group take-profit tip, has to assume the window is minutes, not hours. The pre-registered 80-minute cutoff is about delayed *evaluation* of the +60 min flag, which is a different problem than death after the flag.
- **Rug filter and rug warnings have not produced a profitable signal by themselves.** The filter removes many drains but filtered signal coins still did not beat filtered random coins on exit rules (samples were small). Liquidity-drop warnings were no better than the high unconditional dump rate in a universe where almost everything falls. Lesson: keep them as paper risk tools; do not promote them as group buy/sell signals.
- **Do not tune frozen thresholds on these results.** Every time we have been tempted to "just tighten X", the standing rule has been: write a new version, pre-register it, and evaluate it on later data side by side. That is why exit-v1 is a new component and why the 80-minute cutoff is locked.
- **Group features stay behind a second gate.** Even a good paper result is not a Telegram alert. Each group feature needs Mike's approval and a pinned how-to. The first candidate, if Nov 14 looks good, is an educational "take profits early on new launches" tip, not a buy alert.


## Tue Nov 10, 2026 - 8:55 PM PT  Second Look vs random coins, and how big a random sample has to be

- **What went right.** Mike's rule is clear: keep testing Worth a Second Look, and only go live if it beats random coins, with a random subset big enough (as a share of daily launches) to stay honest. We wrote that down as a pre-registered gate before any official forward sample started, kept the section draft-only, and left every frozen threshold alone. Repeat-caller-blocked coins are tracked separately so we can see whether the block avoids losers or also misses winners.
- **What went wrong, or was already going wrong.** The first Second Look drafts are not beating random coins. Of the 10 pre-gate picks with a 24h reading, the median gross return is about -79% (mean about -70%). The old promotion-feed random sample (n=59) had a median of about -14.5%. 3 of 4 Nov 9 Second Look drafts fell more than 85% in a day. That is why the official gate starts only after 8:45 PM PT tonight, and why those already-seen picks are descriptive only: we do not get to lower n or change the "beats" rule after looking.
- **The old random control was not honest enough as a "market" baseline.** It drew from a 40-mint DexScreener promotion/boost feed, about 0.3% of the coins actually launched that day, and it was not a random draw of launches. Real daily volume, from our own collector, is on the order of 30,000 unique new Solana mints a day. A comparison that uses 30–65 promotion-feed coins can wander with a few lottery tickets and does not represent "coins launched today."
- **Lessons.** Profitability is the #1 goal, so a live Second Look section would need to beat a matched, same-filter random control after costs, on a sample large enough to read, and still get Mike's approval. Because memecoin 24h returns have a standard deviation around 70 percentage points, 50 picks can only detect a large edge; we should not pretend a smaller n is decisive. Sizing the all-launch random arm at 2% of daily launches (floor 400, cap 800) is the honest limit of the free APIs we already have: 5% would be a nicer share, but follow-up quotes would exceed the budget on days when stored 6h/24h snapshots do not exist for most dead launches. Document the achieved universe and the achieved percent, including collector gaps, rather than filling them in. Never delete these rows; a failed test is still evidence, and still usable content once Mike wants a post about what we learned.

## Tue Nov 10, 2026 - 9:55 PM PT  Nightly review
- **What went right.** Collector, hooks and all ledgers healthy; first forward fresh-only-h1 rows arrived (12 flags, 9 hit +30%). Using the system's own DB gave a 1,442-pool feature table instead of re-running the 356-coin study.
- **What went wrong.** Still nothing profitable after costs on any large sample; the forward bright spot is n=12 from one evening and its one loss was ~−100%, which is the whole pattern in miniature. Wallet tracing found only sniper bots on 3+ winners, which is not copyable and not beyond chance.
- **Why / lesson.** Winners by peak ≠ money: small, low-liquidity pools double and die. Promising pre-pump traits (more holders, less top-10 concentration, more organic volume) need to be tested as a new pre-registered variant on forward data, not bolted onto frozen rules. Testing thousands of wallets guarantees some look lucky; require multiple-testing correction before calling any wallet "smart money."


## Tue Nov 10, 2026 - 10:20 PM PT  Audit follow-through: cap real risk, tell the honest A+ number, keep unproven sections in test

- **What went right.** Mike's yes on the audit suggestions let us put a hard 10x cap in the living trading rules and start an append-only take/skip journal, without touching frozen pre-pump thresholds or deleting any source rows. The A+ headline is now computed from the live paper file and leads with the alerts he actually got, which are still negative. Second Look and Possible Mooners were already draft-blocked; raising the launch floor to 90 was done as dated addenda before official forward Second Look outcomes existed, so we are not moving a goal after seeing the result.
- **What went wrong, or was already going wrong.** The real-trade log is still only partial (mike_take is almost empty in setup_log; some closes did not store leverage, side or entry). A full unique-trade sum of the already-logged takes is about -$307, worse than the audit's partial ~-$268, because the earlier figure missed a winning half-fill and some later trades. The all-day A+ paper number (+0.132R) still looks fine until you put the alerted subset (−0.241R, n=412) first and take out the best day (then +0.080R). 40x BTC trades remain the large real losses.
- **Lessons.** A sizing line that "says 5x/10x" is not a cap if alerts can print "max 40x" and the journal records 40x fills. Lead with the number for the trades a person actually sees, not the all-day paper mix. Do not quote a stale readiness slice (n=389, −0.302R, "64% of R") as if it were today's file — recompute, and say what changed. Raising a pre-registered n from 50 to 90 is allowed only as a dated addendum written before official outcomes accrue, and it still does not replace Mike's approval to go live.

## Wed Nov 11, 2026 - 7:53 PM PT  Edu series drafts
- Drafted 2 educational post packages in /workspace/content/edu_series_2026-11-11/ from numbers already in this log (hold-to-6h, exit-v1 EV, Second Look vs random). Nothing posted; needs Mike's approval.

## Wed Nov 11, 2026 - 10:00 PM PT  Nightly review
- **What went right.** All systems and ledgers healthy; sample sizes now real (476 flags / 345 controls on exit-v1, 2,829 pools in the feature table). Lower top-10 holder concentration held up on fresh, out-of-sample data and on the outcome that actually matters (hitting +30% before -30%), not just a 2x peak. Flags keep beating random by ~13-21 pts per trade, and the rug filter widens the gap.
- **What went wrong.** Still nothing profitable after costs on any rule or arm. Last night's forward bright spot (+4.4% on 12 trades) became -47.8% on 210 trades. The fresh-only-h1 design cannot be judged because every forward entry is under 80 minutes old (no "older" arm).
- **Why / lesson.** Twelve trades from one evening is noise; wait for 50+. "Better than random" is not "profitable": both arms lose because most pools die inside one poll. A 2x peak on a thin or dead pool is not money; tp30_first is the honest target. Next candidate (needs Mike's approval, as a new versioned side-by-side variant, never by editing frozen config): require low top-10 concentration (plus rug filter) before a paper entry.

## Wed Nov 11, 2026 - 10:35 PM PT  t10rf-v1 side-by-side variant (Mike approved ~10:25 PM PT)
- **What went right.** The new lead became a versioned, pre-registered side-by-side track (`t10rf-v1`: top-10 ex-pool <= 18.6% + existing rf1_strict) without touching any frozen config. Reusing the exit_v1 outcome rows means the variant is scored with the exact same stick as flags and random. Adding a "random passing the same filter" arm and top-10-only / rug-only diagnostics lets us see which part does the work without stacking the weaker non-bot filter.
- **What went wrong.** No cutoff was written down when the lead was found, so the cutoff had to be chosen tonight (midpoint of the two reported medians, 18.6%). Every pre-registration coin overlaps or sits next to the discovery sample, so the historical pass is in-sample only. A single price-feed glitch row (+19 million %) slipped into exit_v1 at 9:57 PM PT and would swamp a mean-based headline.
- **Lessons.** Write the exact cutoff into the finding the night a lead appears. Never quote in-sample replay as out-of-sample; only forward rows after 10:30 PM PT count. Mean EV is fragile to one bad print: always look for absurd single trades before reading a headline.

## Thu Nov 12, 2026 - 9:58 PM PT  Nightly review
- **What went right.** Systems and every ledger healthy; samples keep growing (614 flags / 412 controls on exit-v1; 3,941 pools in the feature table). Flags still beat random by ~12-19 pts per trade, and the rug filter widens that gap on 30-min and sell-at-2x exits. Early rug warnings from top-holder dumps keep a 4.4x lift on 704 forward warnings.
- **What went wrong.** The automated section 0 headline now reads "Yes, profitable" because a handful of glitch prices (6 pools, up to +19 million %) dominate the mean. Real answer: still losing ~44-46% per trade. The top-10 concentration lead that t10rf-v1 was built on did not repeat on tonight's fresh rows (AUC 0.51 vs 0.30 last night).
- **Why / lesson.** A mean-based headline with no outlier guard is dangerous; always recompute without absurd rows before reading it, and the scorecard should get a reported (not silent) glitch guard — that needs Mike's OK since it changes reporting. One night's out-of-sample replication can be luck; let t10rf-v1 forward rows decide, do not re-tune.

## 2026-11-13 10:05 PM PT - nightly pre-pump review
- Went right: pipeline healthy (watchdog OK, status exit 0, all ledgers chain OK, frozen hashes OK). The scorecard now auto-excludes the >+900% glitch rows from section 0, so the headline correctly says "not profitable". Rug filter keeps beating random on the same exits (e.g. sell-all-at-2x -34.6% vs -64.5%), with filtered random still small (n=61-95).
- Went wrong: section 10 (exitsim) and the unfiltered columns of section 12 still include the 6 glitch pools and print absurd +18,000% to +125,000% averages; I had to recompute by hand from exports/exitsim_rule_results.csv. Every rule still loses money after 3% each way; nearest to break-even is filtered signal + 30-min exit at -26.5%.
- Why: most flagged pools die (dead 297/690 at 6h) and losses average -85% vs wins of +53%, so even a 28% win rate cannot pay. The edge vs random is real but too small to overcome costs and dead pools.
- Next: extending the >+900% exclusion to sections 10 and 12 would be a reporting-only fix (no rule change) to propose to Mike; keep watching t10rf-v1 forward until n≥100 and filtered random reaches 50+.


## 2026-11-15 10:15 PM PT - nightly pre-pump review (Sunday)
- Went right: pipeline healthy (watchdog OK, status exit 0, all ledgers chain OK, frozen hashes OK). Section 0 outlier guard caught a second glitch pool (GHzM66uj…) automatically. Low top-10 concentration (t10rf part A) strengthened out of sample: tp30 28% vs 16%, p=0.011 (n=159 vs 169). Rug-filtered flags keep beating filtered random on the same exits.
- Went wrong: still nothing profitable after costs on any rule or any of 150 exploratory exit combos; section 10/12 unfiltered columns are still polluted by glitch pools (+15,000% averages), so they need a hand recompute every night. The Nov 14 nightly entry is missing from this log. Daily captured launches dropped ~4x in five days, which shrinks forward samples and may bias the universe; the repeat-caller arm has only n=2.
- Why: dead pools (317/726 flags dead by 6h) and -85% average losses swamp +53% average wins; the signal's edge over random (~5–13 pts) is smaller than the hole. My exit grid is in-sample and fills at the last poll, so it is optimistic; even so it stays negative.
- Next: propose to Mike a reporting-only >+900% exclusion for sections 10/12; investigate the falling launch capture (source/rate limits) before trusting new forward counts; repeat-caller tracking needs far more tokens before any comparison.

## 2026-11-15 10:35 PM Pacific  t10exit-v1 paper pack (Mike approved 10:25 PM Pacific)
- **What went right.** The weekly-review suggestions became a new pre-registered side-by-side pack instead of edits to frozen exit-v1 or t10rf-v1. The 30-minute exit is the new default in that pack only; the old tp30_s30 exit is still scored from the existing exit_v1 rows. Partial 2x + 30-minute remainder, the low top-10 filter alone, and the fixed $100 size-until-100-trade-positive-EV rule are all written down before any new result is treated as evidence. Launch-capture now has an automatic warning line in the daily review.
- **What was already going wrong.** Nothing is profitable yet. Unique-mint capture is still below a 15,000/day pace even after tonight's collector fix, so the warning will fire immediately and should stay there until capture recovers. The collector was not restarted again tonight, so the new 5-minute hook waits for the next restart; watchdog and the nightly scorecard will still run the pack.
- **Lessons.** A "new default exit" is a new versioned pack, not an edit to a frozen default. Keep size fixed until a filtered group actually has a positive EV on a large forward sample; do not size up on a hopeful subgroup. A falling launch count is a data-quality problem that belongs in the daily review, not a footnote.

## 2026-11-16 nightly (Mon, 9:55 PM PT)
- Went right: the watchdog loop and supervisor restart are holding (all ledgers chain OK, hooks fresh). The top-10 ≤18.6% edge held at the same strength (28% vs 17% tp30, p=0.011, n=353) on a slightly bigger sample.
- Went wrong: the collector was dead about 10.5 hours today (10:32 AM to 9:07 PM PT) because the watchdog had not been running since Nov 10. Daily capture fell to 4,800 mints, and there are almost no new forward rows for t10exit-v1 (n=41 entries).
- Why: there was no persistent cron (apt failed), and the pid files went stale. Lesson: check the launch-capture line and the watchdog_loop pid every run, not just status exit code. A pass from status.py does not prove capture is healthy.

## 2026-11-17 nightly (Tue, ~10:05 PM Pacific)
- Went right: collector, supervisor and watchdog_loop all stayed up for the full day after the Nov 16 restart; status exit 0, every ledger chain OK, no frozen file touched.
- Went wrong: (1) Launch capture is still ~11k/day, a full day after the restart, so it is a source/throughput problem, not a dead process. (2) Scorecard section 11 silently printed "(unavailable)" because one stored poll had price=None. A try/except in the scorecard hides crashes, so read every section header, not just the exit code.
- Why: the rugwarn base-rate loop assumes every non-GONE poll has a price. Lesson: report-side code needs None guards; fix it in code (with Mike's OK), not by touching the frozen config. Until then use the scratch wrapper.
- Still no group or exit rule is profitable after costs. Filters cut losses versus random, but cutting a loss is not making money.

## 2026-11-18 nightly (Wed, ~9:55 PM Pacific)
- Went right: the Nov 17 collector keepalive fix worked — capture went from ~11k/day to ~36k/day pace, all ledgers chain OK, no frozen file touched. cvr-v1 reached a readable sample (487 calls).
- Went wrong: the top-10 ≤18.6% filter edge keeps fading as data grows (p 0.011 → 0.034 → 0.072). Small early samples overstate edges.
- Why: early significance came from a few hundred rows in a low-capture period; with more launches the gap shrank. Lesson: never size up or go live on a subgroup until a forward sample confirms it; keep the $100 fixed size. Still nothing is profitable after costs.


## 2026-11-19 nightly (Thu, ~10:00 PM Pacific)
- Went right: all processes up, all ledgers chain OK, no frozen file touched; launch capture healthy for a second day. The 30-minute exit keeps losing the least of any rule (-45% filtered, +12 pts vs random).
- Went wrong: the Nov 18 run said it updated wallet_watchlist.json but the file was last written Nov 17; backfilled tonight. The top-10 filter p-value swings night to night (0.011 → 0.072 → 0.019).
- Why: a log line was written from intent, not from checking the file. Lesson: verify file mtimes after each write. Swinging p-values mean the edge is real-ish but noisy; judge on the forward t10exit sample (needs 100+), not nightly p-values. Still nothing profitable after costs; keep $100 fixed.

## 2026-11-20 nightly (Fri, ~9:55 PM Pacific)
- Went right: all processes and ledgers healthy, capture healthy a third day, no frozen file touched. Checked the section 20a lookahead caveat against the actual t10exit entries instead of assuming: flags get enriched within ~0.2 min, so the top-10 filter is usable at entry.
- Went wrong: the "not already pumped" signal we called "strongest" for 10 days was mostly drained pools with junk price prints (70% of 2x labels had S60 liq < $1k). With those removed its AUC is 0.50. The Nov 12 note said "partly noise" but nobody re-tested it.
- Why: the feature table labels winners from raw prices with no liquidity floor. Lesson: every feature test must also be run on liq >= $1k rows; a label that an unfillable pool can win is not a label. The all-launch random arm in section 19 (4,655/4,655 at ~-100%) looks like the same class of problem and should be checked.

## 2026-11-21 nightly (Sat, ~9:55 PM Pacific)
- Went right: all processes and ledgers healthy, capture healthy a fourth day, no frozen file touched. Checked that the top-10 strengthening was not label drift (0 of 660 old rows changed) before calling it stronger.
- Went wrong: my first top-10 recount used a wrong registration timestamp (Nov 17 instead of Nov 11) and gave a different n; caught it by printing the epoch as a date. The top-10 filter wins more often but still loses ~43% per trade after costs, because the losers go to zero.
- Why: hand-typed epochs are error-prone. Lesson: always derive cutoffs with `date -d` and print them back in Pacific. A better hit rate is not profit; keep judging on 0c EV with the 100-trade gate and $100 fixed size.

## 2026-11-22 nightly + weekly (Sun, ~9:55 PM Pacific)
- Went right: all processes and ledgers healthy, capture healthy a fifth day, no frozen file touched. Re-derived the top-10 cutoffs with date -d (per yesterday's lesson) and got a result consistent with last night (33.6% vs 21.5%, n=846), so the hit-rate edge is stable.
- Went wrong: the forward filtered t30m sample grew only 71 -> 74 in a day, so the 100-trade sizing gate is weeks away at this pace, not days. cvr-v1 was not in the scorecard; had to run caller_vs_random.py report by hand.
- Why: the top-10 filter plus t30m needs a flag AND a filtered pass AND a closed 30-min exit, a narrow funnel. Lesson: when quoting a gate, also quote the accrual rate so nobody expects a verdict sooner than the data allows; keep cvr in the nightly checklist explicitly.


## 2026-11-25 nightly (Wed, ~10:00 PM Pacific)
- Went right: ledgers, hash chains and frozen configs all healthy; scorecard and cleanup ran clean; research files updated.
- Went wrong: launch capture collapsed from ~27k/day to ~5k/day starting Nov 23 (stream websocket connect_failed), and with nightly reviews paused Nov 23-24 nobody flagged it for two days. Watchdog restarts did not fix it because the process restarts but the upstream socket still refuses.
- Why: watchdog checks heartbeats, not capture volume; a live process with a dead feed looks healthy. Lesson: treat the status.py capture warning as an alert on its own, and when reviews are paused, keep at least the capture check running.


## 2026-11-25 launch-feed fix (Wed, ~11:05 PM Pacific)
- Went right: checked where launches actually come from before touching anything; the websocket blamed in the nightly note only watches flagged coins' pool balances, not new launches.
- Went wrong: two days of low capture were blamed on the websocket and on the watchdog; the real cause was the box being paused while no agent or routine ran (usage-saving mode from Nov 23). Restarts could never fix that.
- Why / lesson: long gaps in every log at the same minutes of each hour, plus process uptime (kernel clock) shorter than wall time, mean the box was frozen, not that a source failed. Check `ps -o etimes` vs the start time in the log before blaming a provider. Capture depends on the box being awake; pausing routines silently pauses data collection. The collector now logs `feed gap detected` and keeps `feed_gap_s_YYYYMMDD` in meta so this is visible next time.


## 2026-11-26 nightly (Thu, ~9:50 PM Pacific)
- Went right: health, chains and frozen configs all OK; capture back to ~29k/day pace the day after the feed fix, and the filtered t30m sample grew 12 trades in one day (vs 1 in 3 days during the outage), confirming the box-pause diagnosis.
- Went wrong: the forward research window again had no clean winners (all 25 "wins" sit on ~$6 liquidity junk prints); first tried caller_vs_random.py in prepump_system/ - it lives in /workspace/telegram/.
- Why / lesson: the junk-print artefact still dominates small forward windows, so only liq >= $1k rows count; run cvr with `cd /workspace/telegram && python3 caller_vs_random.py report`.


## 2026-11-27 (Fri ~10:00 PM Pacific)
- Went right: full nightly chain ran clean; capture stayed healthy a second day after the Nov 25 feed fix; filtered t30m forward sample grew 87 -> 90.
- Went wrong: I ran `system_features.py --help`, which the script took as a date and wrote three `--help` output files; I deleted those stray files (my own, not data) and re-ran with the real date.
- Why / lesson: system_features.py has no --help; read the docstring (`python3 system_features.py YYYY-MM-DD [forward_after_epoch]`) instead of probing with flags.

## 2026-11-28 ~9:55 PM Pacific
- Went right: all checks green first try; ran system_features.py with the documented positional args and cvr from /workspace/telegram (lessons from Nov 26/27 applied).
- Went wrong: nothing new; the filtered t30m arm added no forward rows today (n stays 90), so the $100 gate is still not met.
- Why / lesson: forward accrual for the filtered arm is slow (~0-5/day); expect the n=100 read in several days. No suggestion warranted from unchanged numbers.


## 2026-11-29 nightly + weekly (Sun, ~10:05 PM Pacific)
- Went right: health, chains, frozen configs OK; capture steady ~27-29k/day all week since the Nov 25 fix; RPC holder-dump warning keeps holding (73% at n=200).
- Went wrong: still no rule profitable after costs; filtered t30m accrues ~1 forward trade/day now, so the 100-trade gate is slow.
- Why / lesson: entry-side edge is the bottleneck, not the exit; keep defense (rug warnings, drain venues, caller-vs-random) as the useful output.


## 2026-11-30 nightly (Mon, ~9:50 PM Pacific)
- Went right: health, chains (now 15 incl. dumpwarn_exit) and frozen configs OK first try; capture at a record ~35k/day pace; used the documented system_features.py / cvr commands.
- Went wrong: the newly approved dumpwarn-exit-v1 is losing badly on its first forward day (-84.9%, n=61) vs the 30-minute exit (-49.0%); 48 of 61 entries went dead before any warning.
- Why / lesson: holder-dump warnings are a good defense alert but too slow as an exit; on these coins time is the risk, so a fast time exit beats waiting for a signal. Keep reporting it (no edits to the pre-registered rule) and flag it to Mike.

## 2026-12-01 nightly (Tue, ~10:00 PM Pacific)
- Went right: health, chains and frozen configs OK first try; capture ~33k/day; documented commands used.
- Went wrong: system_features flagged 3 wallets on 3+ winners for the first time, but checking the pools showed they are one bot cluster on the same 4 pools, with 2 of 3 wins being ~$1-2 liquidity junk prints.
- Why / lesson: the wallet-recurrence count does not filter junk-print wins or co-moving wallet clusters; always check pool overlap and winner liquidity (>= $1k) before treating a 3+ winner wallet as a finding.


## 2026-12-02 nightly (Wed, ~10:05 PM Pacific)
- Went right: health, chains and frozen configs OK first try; documented commands used; applied the Dec 1 lesson (checked pool overlap / bot flag before treating the 3+ winner wallets as news; they are the known cluster).
- Went wrong: still no rule profitable after costs; forward feature window again shows strong-looking AUCs (vol_liq, fdv) driven by ~$2-liquidity junk-print wins.
- Why / lesson: until the feature script filters winners to liq >= $1k, forward AUCs on small windows are not trustworthy; read the winner median liq before quoting any forward signal.

## 2026-12-03 nightly (Thu, ~9:55 PM Pacific)
- Went right: health, chains and frozen configs OK first try; documented commands used; applied the Dec 1/Dec 2 lessons (checked the two 3+ winner wallets against the watchlist: known bot cluster; checked winner median liq before reading the forward AUCs: ~$3, junk prints).
- Went wrong: still no rule profitable after costs; filtered t30m improved to -41.0% (n=117) but remains negative.
- Why / lesson: the junk-print problem keeps repeating nightly; the feature script needs a liq >= $1k winner filter before forward AUCs mean anything (a script change for Mike to approve, not done here).

## 2026-12-04 nightly
- Went right: collector/watchdog healthy, all ledgers chain OK, frozen configs untouched, scorecard + cleanup + feature study completed.
- Went wrong: status.py was OOM-killed in the caller_vs_random status() step; the 1.52 GB cvr outcomes ledger is loaded fully (twice) into memory. Running heavy scripts in the foreground also got cut when the OOM restarted the box exec daemon.
- Why / lesson: append-only ledgers grow without bound; any status/verify path must stream (count lines, hash incrementally) rather than load everything. Run long nightly scripts detached (setsid nohup) and poll output files.

## 2026-12-05 nightly (Sat, ~9:55 PM Pacific)
- Went right: status.py completed with exit 0 (yesterday's OOM did not recur); ran system_features detached with setsid nohup per the Dec 4 lesson; checked winner median liq before reading forward AUCs (≈$6.5k, real pools this time).
- Went wrong: still no rule profitable after costs; filtered t30m -40.8% (n=126). Bot-cluster wallets had been noted for days but never written into wallet_watchlist.json; fixed tonight.
- Why / lesson: record every recurring 3+ winner wallet in the watchlist (classified) the first time it shows up, so hit rates can be tracked over time instead of only in nightly notes.

## 2026-12-06 nightly (Sun, ~10:05 PM Pacific)
- Went right: all health checks green (watchdog, status exit 0, cvr_health OK, chains OK, frozen untouched); weekly review generated; feature study ran detached quickly.
- Went wrong: the 30-minute exit test silently stopped producing outcomes ~33 hours ago because price polls no longer reach new entries inside the 30-45 min window (watch list ~1,600 coins polled every 2-3h), plus a 6-hour overnight gap with no price rows. Health checks stayed green because they check process liveness and ledger chains, not outcome flow.
- Why / lesson: add an "outcomes flowing" check (new t30m outcomes in last 12h, share of new entries with a 30-45 min poll) to status/health; a poll-priority fix for fresh entries is a code change to propose to Mike, not done here.

## 2026-12-07 nightly (Mon, ~9:55 PM Pacific)
- Went right: all health checks green; last night's fix worked, t30m forward outcomes flowing again (filtered n 126 -> 157, all flags 275 -> 348).
- Went wrong: still no rule profitable after costs (best: rf1_strict filtered T30m -31.1%, n=263). Forward liq feature shows winners with near-zero liq at entry, likely a data artifact in the forward slice.
- Why / lesson: watch outcome flow, not just process health; check forward liquidity fields in system_features before reading any forward liq result.

## 2026-12-08 nightly (Tue, ~9:55 PM Pacific)
- Went right: all health checks green; t30m outcomes kept flowing (filtered forward n 157 -> 198, all flags 348 -> 441); feature study ran detached in ~4 min.
- Went wrong: still no rule profitable after costs (best: rf1_strict filtered T30m -31.1%, n=263; 0c filtered t30m -35.3%, n=198). Dump-warning exit keeps losing badly (-78.4%, n=427) because most coins die before any warning. Forward liquidity field still reads ~$0 for winners.
- Why / lesson: the edge vs random is real-looking (+29 pts for filtered t30m) but costs and dead pools swamp it; flagging is better as a defense tool than a buy rule. The forward liq artifact should be fixed at the source (snapshot liq on fresh pools) before any liquidity signal is read.

## 2026-12-09 nightly (Wed, ~9:50 PM Pacific)
- Went right: all health checks green; t30m forward samples keep growing (filtered n 198 -> 257, all flags 441 -> 574); forward feature study now has 108 winners, so activity signals (volume/liquidity, buyer/seller ratio, first-hour buyers) can be read with real sample.
- Went wrong: still nothing profitable after costs (best 0c filtered t30m -37.6%, n=257). Forward "win" AUCs mostly reflect alive-vs-dead pools; on the stricter tp30_first target most of the edge disappears.
- Why / lesson: separating live from dead pools is easy; separating pumps from flat live pools is the hard part, and the costs eat the gap. Next useful test (needs Mike's OK): restrict the comparison to pools still active at t0 so activity signals are judged fairly.

## 2026-12-10 nightly (Thu, ~10:05 PM Pacific)
- Went right: all health checks green; filtered t30m forward n 257 -> 274 with EV improving slightly (-37.6% -> -35.2%) and the gap to random holding at ~+27 pts.
- Went wrong: still nothing profitable after costs; forward t30m results grew slowly (last t30m result 6:46 PM Pacific, 5/7 recent matured entries covered), and tonight's forward feature slice was small (22 winners).
- Why / lesson: the filter keeps a stable edge over random but not over costs; buying after a caller's post is worse than from birth (median -51.5% vs -36.9%), so caller calls stay a defense signal, not an entry.

## 2026-12-11 nightly (Fri, ~9:50 PM Pacific, fast refresh)
- Went right: all health checks green; exit-results alarm from 1:50 PM Pacific had cleared by 1:57 PM and stayed OK; filtered t30m forward n 274 -> 297 with EV improving -35.2% -> -33.2%, gap to random +28.4 pts.
- Went wrong: still nothing profitable after costs (best forward filtered t30m -33.2%, n=297). New likely price glitch on forward flag 2jfLUJ7G…z2fY (+1.45 billion % at the 30-minute exit) was excluded and listed separately.
- Why / lesson: the filtered group keeps a steady edge over random but not over costs; keep glitch guards on, since one bad price print would otherwise flip a headline.


## 2026-12-12 nightly (Sat, ~9:55 PM Pacific, fast refresh)
- Went right: health green after recheck; filtered t30m forward n 297 -> 309 with EV improving -33.2% -> -32.3%, gap to random +28.9 pts. New parallel t10exit-v2 started logging (forward n still tiny).
- Went wrong: still nothing profitable after costs (best forward filtered t30m -32.3%, n=309). First status.py run flagged the exit_v1 hook as stalled (1,455 s); it was fresh again minutes later.
- Why / lesson: the filtered group keeps a steady edge over random but not over costs; a single stalled-hook reading right after watchdog.sh can be a lag in its background fallback ticks, so recheck status before calling it a failure.

## 2026-12-13 nightly (Sun, ~10:15 PM Pacific, weekly review)
- Went right: collector heartbeat, exit hooks and exit-results stayed OK; launch capture ~32k/day; filtered t30m forward n 309 -> 321, EV steady at -32.3%, still ~29 pts better than random.
- Went wrong: still nothing profitable after costs. Two data problems appeared: second_look_eval outcomes.jsonl has a truncated last line (hook stalled ~22 h, section 19 unavailable), and state.db is malformed since 9:42 PM Pacific (bots/early_trades/enrich steps failing; wallet recurrence could not refresh).
- Why / lesson: status.py exit code is driven by the second_look_eval stall, and the main exit pipeline kept running, but draft-only Second Look data stopped; a truncated append-only ledger line and a malformed DB need a backed-up repair, not a silent rewrite.

## 2026-12-14 nightly (Mon, ~9:51 PM Pacific, fast refresh)
- Went right: all health checks green on the first status run; Sunday's malformed state.db and truncated second_look_eval outcomes.jsonl are both healthy again (quick_check ok, hook fresh, section 19 back); launch capture ~33.9k/day; filtered t30m forward n 321 -> 347, EV -32.3% -> -33.0%, gap to random +28.2 pts.
- Went wrong: still nothing profitable after costs (best forward filtered t30m -33.0%, n=347). t10exit-v2 forward filtered lane -38.1% (n=43) trails baseline t30m.
- Why / lesson: the filtered group keeps a steady edge over random but not over costs; record who repairs data files and when, so a later nightly can tell a real fix from a silent change.

## 2026-12-15 nightly (Tue, ~9:57 PM Pacific, fast refresh)
- Went right: all health checks green on the first status run; state.db quick_check ok and second_look_eval outcomes intact; launch capture ~33.3k/day; filtered t30m forward n 347 -> 357, EV -33.0% -> -32.2%, gap to random +28.6 pts.
- Went wrong: still nothing profitable after costs (best forward filtered t30m -32.2%, n=357). t10exit-v2 forward filtered lane -36.6% (n=55) now has 50+ trades but still trails baseline t30m.
- Why / lesson: the filtered group keeps a steady edge over random but not over costs; when summarizing t10exit-v2, exclude only returns over +900%, not rows tagged pool_glitch_peak, because many of those are real -100% dead pools and dropping them flatters the lane.

## 2026-12-16 nightly (Wed, ~9:52 PM Pacific, fast refresh)
- Went right: all health checks green on the first status run; state.db quick_check ok and second_look_eval outcomes intact; launch capture ~32.9k/day; frozen configs unchanged.
- Went wrong: still nothing profitable after costs (best forward filtered t30m -32.2%, n=357). The forward evidence stopped growing: no new exit_v1 entries since Dec 15 12:38 PM Pacific, no captured S60 snapshot since Dec 15 1:00 PM Pacific, and no prepump evals on Dec 16, so every forward number is unchanged from Dec 15.
- Why / lesson: green watchdog/status and an "OK" exit-results check do not prove new forward evidence is arriving, because the exit-results alarm only looks at entries that matured; a nightly should also compare the newest entry and S60 capture times with now, and flag when they are more than a day old.

## 2026-12-17 nightly (Thu, ~10:06 PM Pacific, fast refresh)
- Went right: the collector process is still discovering. Its open database (deleted from the directory, still held by pid 832) has a fresh heartbeat and 30,679 unique mints on Dec 17. Ledgers chain OK, frozen configs unchanged, scorecard files refreshed. Forward filtered t30m is unchanged at -32.2% (n=357).
- Went wrong: status.py failed twice because the file at data/state.db is a different, stale copy (heartbeat stopped 12:10 PM Pacific; reported capture 11,104, pace about 12,200/day). Watchdog keeps restarting the supervisor, and the replacement collector exits because the original collector still holds the lock. cvr_health printed ATTENTION: caller_vs_random status timed out, and the on-disk outcomes index database fails quick_check. Nothing profitable after costs.
- Why / lesson: a stale heartbeat plus a low capture count can be a replaced database file, not a dead collector. Before treating those warnings as a capture failure, compare the inode and heartbeat of the file on disk with the database the running collector still has open. Do not restart or swap the database without a backed-up plan, because the live data may be only in the deleted file.

## 2026-12-18 nightly (Fri, ~9:55 PM Pacific, fast refresh)
- Went right: health is back to normal after the Dec 17 repair. status.py exit 0 on the recheck, proc-guard shows exactly one of each daemon with no split database files, cvr_health OK, launch capture about 36,800/day pace. Scorecard files and export CSVs refreshed.
- Went wrong: status.py exited 1 on the first run with four hooks marked STALLED (about 24-33 min since last run); the 60 s recheck cleared all of them, so it was a timing gap in the background fallback set. Forward evidence is still frozen: no new t30m result since Dec 15, and no captured S60 snapshot since Dec 17 11:20 PM Pacific. Nothing profitable after costs (best forward filtered t30m -32.2%, n=357; no forward cell above 0% with n>=50).
- Why / lesson: the 60 s stall recheck did its job and avoided a false alert. A hook marked STALLED once can just be a fallback pass that has not run yet, so only a stall that survives the recheck counts. The S60 gap is the thing to watch: if S60 capture stays at zero, the forward sample cannot grow and every scorecard stays unchanged.

## 2026-12-19 nightly (Sat, ~9:53 PM Pacific, fast refresh)
- Went right: watchdog OK, status.py exit 0 on the first run with no stalled hooks, ledgers chain OK, frozen configs unchanged, proc-guard shows exactly one of each daemon. Launch capture pace about 32,500/day, above the 15,000 floor. Scorecard files and export CSVs refreshed. No forward cell above 0% with n>=50 (best forward filtered t30m still -32.2%, n=357).
- Went wrong: cvr_health.sh printed ATTENTION (status unreadable). caller_vs_random samples.db is malformed (quick_check: invalid page numbers). Its ticks have failed with "database disk image is malformed" since Dec 18 11:09 PM Pacific; the last good tick was Dec 18 10:48 PM Pacific. The outcomes index itself is OK. The Friday nightly saw cvr_health OK, so this break started later that night and was not caught until tonight. Forward S60 capture is still stopped at Dec 17 11:20 PM Pacific.
- Why / lesson: cvr_health can be OK at the nightly check and the samples database can break within about an hour afterward, and a running caller_vs_random process does not mean its ticks are succeeding. A nightly check should also read the tail of observations/caller_vs_random/run.log and flag repeated tick errors, not only the one-line health result. Do not rebuild or swap samples.db without a backup and Mike's approval.

## 2026-12-20 nightly (Sun, ~10:06 PM Pacific, weekly review)
- Went right: watchdog, status.py (exit 0 first run), ledgers, frozen configs and proc-guard all OK. cvr_health OK again after Saturday's samples.db malformed alert. Launch capture pace about 41,000/day. S60 capture and 30-minute exit results resumed today, so forward filtered t30m finally moved (n 357 -> 366, EV -32.2% -> -31.5%).
- Went wrong: still nothing profitable after costs. Best forward filtered t30m is -31.5% (n=366). t10exit-v2 filtered lane -34.7% (n=64) still trails baseline t30m. Wallet recurrence could not refresh the 3+ winner list: early_buys now only covers Dec 17-20 and overlaps 7 feature pools, with 0 winners among them.
- Why / lesson: a recovered capture feed starts adding forward outcomes again, but one day of new S60 rows only nudges the sample. Wallet recurrence depends on early_buys covering the same pools as the feature table; after the state.db history gap, check the early_buys time span and overlap before reading a zero 3+ count as "no recurring wallets".

## 2026-12-21 nightly (Mon, ~9:58 PM Pacific, fast refresh)
- Went right: watchdog OK, status.py exit 0 on the first run, ledgers chain OK, frozen configs unchanged, proc-guard one of each daemon. Launch capture pace about 31,500/day, above the 15,000 floor. S60 capture and exit results kept flowing. Scorecard files and export CSVs refreshed. No forward cell above 0% with n>=50 (best forward filtered t30m -31.5%, n=378).
- Went wrong: cvr_health.sh printed ATTENTION (draws ledger failing verify). Since Dec 21 2:49 AM Pacific the caller_vs_random draws ledger has been re-appending hours that were already drawn (440 duplicate rows, 4 per tick), and 341 of those redraws carry a different, much smaller universe than the original. The draws sidecar index is missing 401 of the original ids (original lines 441-841), so the idempotency check has() does not see those hours. draws.jsonl passed 8 MiB around 2:41 AM, which is when a ledger switches from in-memory ids to the on-disk index. Sunday night's cvr_health was OK, so this began overnight and was not caught until tonight.
- Why / lesson: a ledger that grows past the on-disk index threshold can lose track of ids it already recorded, and an "idempotent" append then writes duplicates. A nightly check should compare each CVR ledger's row count with its unique-id count (and the index id count), not only trust ledgers_verify after the fact; cvr_health does flag the verify failure, but only once duplicates exist. Also, db_health OK and successful ticks do not mean the ledgers are clean. Do not rebuild the draws index or edit draws.jsonl without a backup and Mike's approval.

## 2026-12-22 nightly (Tue, ~9:59 PM Pacific, fast refresh)
- Went right: watchdog OK, frozen configs unchanged, ledgers chain OK, proc-guard one of each daemon. status.py first exited 1 with second_look_eval STALLED (last run 2457s ago); the 60 s recheck exited 0 and that hook was OK (94s), so no alert. cvr_health OK; draws.jsonl 887 rows / 887 unique ids, duplicate redraws from Dec 21 are gone. Launch capture pace about 29,950/day, above the 15,000 floor. Scorecard and export CSVs refreshed. Best forward filtered t30m -31.0% (n=382), still not profitable.
- Went wrong: still nothing profitable after costs. A single STALLED reading on second_look_eval cleared within a minute, so it was a slow tick, not a stopped hook.
- Why / lesson: one STALLED line can be a hook that is between ticks. Keep the 60 s recheck before calling status a failure. A CVR ATTENTION from a prior night should be rechecked against unique-id counts, not assumed still broken, and not assumed fixed without that count.

## 2026-12-23 nightly (Wed, ~9:52 PM Pacific, fast refresh)
- Went right: watchdog OK, status.py exit 0 on the first run with no STALLED hook, frozen configs unchanged, all 15 ledgers chain OK, proc-guard one of each daemon. cvr_health OK; draws.jsonl 911 rows / 911 unique ids, no duplicates. Launch capture pace about 48,832/day, above the 15,000 floor. scorecard.py and scorecard_cleanup.py (separate step) both exited 0; export CSVs refreshed. Best forward filtered t30m -30.4% (n=400), slightly better than Tuesday's -31.0% but still not profitable.
- Went wrong: still nothing profitable after costs. The dump-warning exit alarm at 3:15 PM Pacific cleared by 3:22 PM Pacific and the exit-results check is OK tonight.
- Why / lesson: running scorecard_cleanup.py as its own step after scorecard.py finished cleanly; keep that order so a cleanup failure cannot be hidden inside a chained command.

## 2026-12-24 nightly (Thu, ~9:56 PM Pacific, fast refresh)
- Went right: watchdog OK, status.py exit 0 on the first run with no STALLED hook, frozen configs unchanged, all 15 ledgers chain OK, proc-guard one of each daemon. cvr_health OK; draws.jsonl 935 rows / 935 unique ids, no duplicates. Launch capture pace about 42,588/day, above the 15,000 floor. scorecard.py and scorecard_cleanup.py (separate step) both exited 0; export CSVs refreshed. Best forward filtered t30m -28.9% (n=415), slightly better than Wednesday's -30.4% but still not profitable.
- Went wrong: still nothing profitable after costs. The exit-results alarm at 5:02 PM Pacific cleared by 5:52 PM Pacific and the exit-results check is OK tonight. t10exit-v2 forward filtered lane -24.4% (n=112) is less bad than Wednesday's -29.7% (n=98) but still trails baseline t30m on the same entries (-20.1%).
- Why / lesson: a less-negative filtered lane is not profit. Keep requiring forward EV above 0% after 3% each-way costs on 50+ closed trades before treating any group as profitable, and keep scorecard_cleanup.py as its own step after scorecard.py.

## 2026-12-25 nightly (Fri, ~9:53 PM Pacific, fast refresh)
- Went right: watchdog OK, status.py exit 0 on the first run with no STALLED hook, frozen configs unchanged, all 15 ledgers chain OK, proc-guard one of each daemon. cvr_health OK; draws.jsonl 959 rows / 959 unique ids, no duplicates. Launch capture pace about 46,735/day, above the 15,000 floor. scorecard.py and scorecard_cleanup.py (separate step) both exited 0; export CSVs refreshed. Best forward filtered t30m -27.7% (n=424), slightly better than Thursday's -28.9% but still not profitable.
- Went wrong: still nothing profitable after costs. The exit-results alarm at 5:33 AM Pacific cleared by 6:32 AM Pacific and the exit-results check is OK tonight. t10exit-v2 forward filtered lane -21.3% (n=122) is less bad than Thursday's -24.4% (n=112) but still trails baseline t30m on the same entries (-16.5%).
- Why / lesson: a less-negative filtered lane is not profit. Keep requiring forward EV above 0% after 3% each-way costs on 50+ closed trades before treating any group as profitable, and keep scorecard_cleanup.py as its own step after scorecard.py.

## 2026-12-26 nightly (Sat, ~9:51 PM Pacific, fast refresh)
- Went right: watchdog OK, status.py exit 0 on the first run with no STALLED hook, frozen configs unchanged, all 15 ledgers chain OK, proc-guard one of each daemon. cvr_health OK; draws.jsonl 983 rows / 983 unique ids, no duplicates. Launch capture pace about 53,093/day, above the 15,000 floor. scorecard.py and scorecard_cleanup.py (separate step) both exited 0; export CSVs refreshed. Best forward filtered t30m -26.1% (n=436), slightly better than Friday's -27.7% but still not profitable.
- Went wrong: still nothing profitable after costs. Dump-warning exit alarms at 9:42 AM Pacific and 5:00 PM Pacific cleared by 10:32 AM Pacific and 5:22 PM Pacific, and the exit-results check is OK tonight. t10exit-v2 forward filtered lane -18.6% (n=134) is less bad than Friday's -21.3% (n=122) but still trails baseline t30m on the same entries (-12.5%).
- Why / lesson: a less-negative filtered lane is not profit. Keep requiring forward EV above 0% after 3% each-way costs on 50+ closed trades before treating any group as profitable, and keep scorecard_cleanup.py as its own step after scorecard.py.

## 2026-12-27 nightly (Sun, ~10:07 PM Pacific, weekly review)
- Went right: watchdog OK, status.py exit 0 on the first run with no STALLED hook, frozen configs unchanged, all 15 ledgers chain OK, proc-guard one of each daemon. cvr_health OK; draws.jsonl 1008 rows / 1008 unique ids, no duplicates. Launch capture pace about 37,650/day, above the 15,000 floor. scorecard.py wrote the daily scorecard and weekly_review_2026-12-27.md; scorecard_cleanup.py ran as its own step and exited 0; scorecard.py --stdout exited 0. Best forward filtered t30m -25.7% (n=446), slightly better than Saturday's -26.1% (n=436) but still not profitable.
- Went wrong: still nothing profitable after costs. t10exit-v2 forward filtered lane -18.0% (n=144) is less bad than Saturday's -18.6% (n=134) but still trails baseline t30m on the same entries (-12.1%). Section 11 drained-pool event count is 3,351 tonight versus 3,994 on Saturday's scorecard; the drop is recorded, cause not established in this review. Wallet recurrence still overlaps only a handful of feature pools (9), so it does not refresh the Dec 10 wallet study.
- Why / lesson: a less-negative filtered lane is not profit. Keep requiring forward EV above 0% after 3% each-way costs on 50+ closed trades before treating any group as profitable, and keep scorecard_cleanup.py as its own step after scorecard.py.

## 2026-12-28 nightly (Mon, ~9:59 PM Pacific, fast refresh)
- Went right: watchdog OK, status.py exit 0 on the first run with no STALLED hook, frozen configs unchanged, all 15 ledgers chain OK, proc-guard one of each daemon. cvr_health OK; draws.jsonl 1031 rows / 1031 unique ids, no duplicates. Launch capture pace about 44,215/day, above the 15,000 floor. scorecard.py and scorecard_cleanup.py (separate step) both exited 0; 25 export CSVs refreshed. Forward filtered t30m -25.6% (n=451), essentially unchanged from Sunday's -25.7% (n=446) and still not profitable.
- Went wrong: still nothing profitable after costs. t10exit-v2 forward filtered lane -17.8% (n=150) is slightly less bad than Sunday's -18.0% (n=144) but still trails baseline t30m on the same entries (-12.1%). Cleanup report section 20a shows current S15 holder-data lag of 44.5 min after snapshot (67 min pool age) and S60 lag of 2478.6 min, while its Honest-limits addendum still states older lags of about 26 and 31 min; use the current section 20a table.
- Why / lesson: a less-negative filtered lane is not profit. Keep requiring forward EV above 0% after 3% each-way costs on 50+ closed trades before treating any group as profitable, and keep scorecard_cleanup.py as its own step after scorecard.py.

## 2026-12-29 nightly (Tue, ~9:56 PM Pacific, fast refresh)
- Went right: watchdog OK, status.py exit 0 on the first run with no STALLED hook, frozen configs unchanged, all 15 ledgers chain OK, proc-guard one of each daemon. cvr_health OK; draws.jsonl 1055 rows / 1055 unique ids, no duplicates. Launch capture pace about 47,899/day, above the 15,000 floor. The retried scorecard.py and separate scorecard_cleanup.py both exited 0; 25 export CSVs refreshed. Forward filtered t30m -24.8% (n=457), slightly better than Monday's -25.6% (n=451) and still not profitable.
- Went wrong: the first scorecard.py run stopped when the automation tool session disconnected; running the retry as a separate background process completed it. Still nothing profitable after costs. t10exit-v2 forward filtered lane -16.7% (n=156) is slightly less bad than Monday's -17.8% (n=150) but still trails baseline t30m on the same entries (-10.3%). Cleanup report section 20a shows S15 holder-data median lag jumped from 44.5 min on Dec 28 to 2601.8 min (S60: 2872.9 min); cause not established, worth checking at the weekly review.
- Why / lesson: a less-negative filtered lane is not profit. Holder fields that arrive long after entry must not be treated as known at entry time. Keep requiring forward EV above 0% after 3% each-way costs on 50+ closed trades before treating any group as profitable.

## 2026-12-30 nightly (Wed, ~9:46 PM Pacific, fast refresh)
- Went right: watchdog OK, no pending watchdog alert; cvr_health OK; launch capture pace about 37,699/day, above 15,000. Frozen configs unchanged. The separate scorecard_cleanup.py step exited 0, and 10 CSV exports from intact ledgers were refreshed.
- Went wrong: status.py failed twice and scorecard.py failed because the final record of ledgers/late_party.jsonl (line 216661) was truncated when the disk ran out of space at 11:56 AM Pacific. The collector heartbeat stayed healthy while that ledger stopped receiving records and some S15 and alert steps kept failing. Still not profitable: forward filtered t30m -24.6% (n=459).
- Why / lesson: a healthy collector heartbeat does not mean every ledger is intact. A disk-full error during a ledger append can leave a partial record that persists after disk space is freed; preserve the damaged ledger for backup and repair it deliberately rather than skipping or rewriting append-only records casually. Keep the same forward profitability requirement after 3% each-way costs.

## 2026-12-31 nightly (Thu, fast refresh)
- Went right: watchdog, status and cvr_health OK; no pending watchdog alert. All 15 ledgers, including late_party, passed chain checks, and the full scorecard and 25 CSV exports refreshed normally after last night's truncated-ledger failure. Launch capture pace about 42,914/day, above 15,000. Frozen configs unchanged.
- Went wrong: still not profitable after 3% each-way costs. Forward filtered t30m -24.3% (n=465), slightly better than Dec 30 (-24.6%, n=459). Median holder-data lag worsened again: S15 3355.5 min (Dec 30: 3326.9), S60 3549.4 min (Dec 30: 3431.4). The Honest-limits addendum still quotes the older lag figures.
- Why / lesson: recovery from a ledger failure is confirmed when status, the full scorecard and CSV exports all read the ledger successfully; keep the quarantining safeguard in common.py. A small improvement in a negative EV is not profit, and delayed holder fields must not be treated as known at entry.
