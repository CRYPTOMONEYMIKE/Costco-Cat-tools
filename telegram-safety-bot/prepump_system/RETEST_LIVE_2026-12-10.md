# Pre-pump re-test on coins still trading at entry, plus exit-rule backtest
Generated Dec 10 2026, ~9:30 AM MST (box time). PAPER ONLY. Fixed $100 paper trades. No live system file, config or skill was changed.
Scratch code and raw outputs: `/workspace/telegram/prepump_system/scratch/retest_live_2026-12-10/` (build_entries.py, panelA.py, panelB.py, panelB_nodead.py, pa.txt, pb03.txt, pb015.txt, pb03_nodead.txt).

## Bottom line (plain language)
1. **The Dec 9 review's "108 winners" were mostly price glitches.** 84 of the 108 forward "winners" (and 388 of 881 all-time) have a computed peak above 50x, which is a bad-price artifact (those pools had ~$0 liquidity; the glitched rows had a median liquidity of $0.004 vs $22K). Real forward winners (>=2x, not glitched) number about 24. The volume/liquidity and first-hour-buyers "signals" came from those artifacts.
2. **Signals on live coins only:** volume/liquidity and first-hour buyers lose essentially all power (AUC 0.44-0.56 vs 0.64-0.65 before). Low top-10 holder share (AUC about 0.60-0.63) and organic share keep a modest, consistent edge. Buy/sell keeps a modest edge on the "+30% before -30%" label (42.3% vs 33.0% base, 1.28x lift, at >=2.0; forward 59% vs 42%).
3. **But a better hit rate does not become better P&L.** Stricter buy/sell (>=2.0, >=3.0) did NOT improve per-trade P&L vs a random live coin (-39% / -32% vs -31% in the pessimistic-dead view; -3% / +0.5% vs -5% in the no-dead view; all CIs overlap). Top-10 <= 18.6% is the only filter that helps in both views.
4. **Exit rule (half off at +30%, stop -15% or -25%, rest at 30 min):** a small but consistent improvement over the current 30-minute exit on the same sample: about +3 to +6 points per trade realistic, up to +5 to +8 optimistic. Not enough by itself to make the system profitable.
5. **The big uncertainty is dead pools.** About 30% of "live at entry" coins are tagged dead (liquidity under $1K at some poll within the 30-min window, or a ledger dead outcome, or stale after a drop). Counting those as -100%, every selection loses (baseline -30.8%, flags -28.4%, best filter -19.3%). If dead pools are NOT counted as wipeouts, everything is roughly flat (baseline -4.8%, flags -1.8%, best filter +6.1%). The truth is somewhere between; non-flag dead tagging is best-effort.
6. **Recommendation:** do not switch the main paper system yet. Run the new exit (half at +30%, stop -15%) as a parallel paper variant, and keep top-10 <= 18.6% as the filter. Do not adopt a stricter buy/sell filter or the volume/liquidity / buyers signals. Re-check after about 200 more candle-resolved live entries (about 1-2 weeks), and fix dead-pool tagging first, since it moves P&L by 25 points.

## Method
- **Universe:** every S60 snapshot in the pre-pump system state.db (58,001 snapshots since Nov 9; 2,310 flags) from `build_entries.py`.
- **Live at entry:** the system's own eligibility rule at the S60 snapshot: liquidity >= $5K, 1h volume >= $3K, >= 50 trades in the hour. A second, hindsight-only subset "kept trading after entry" is shown as a diagnostic (not tradeable).
- **Labels (from the nightly system_features.py):** `win` = peak >= 2x within 24h from poll prices. `tp30_first` = +38% raw before -30% raw. Peak > 50x is treated as an artifact and left unlabeled.
- **Forward** = t0 after Dec 8 9:55 PM box time (647 rows).
- **Exit sim sample:** 820 live-at-entry entries since Dec 3 (485 flags); 794 have usable GeckoTerminal 1-minute candles (entry price = last completed candle close, skipping rows more than 25% off the snapshot price). Entry = S60 snapshot time; positions are held up to 30 minutes.
- **Exits:** R0 current = all out at 30 min. R1 = half at +30%, stop -15%, rest at 30 min. R2 = same with stop -25%. R3 = half at +30% only. R4/R5 = stop only (-15% / -25%).
- **Fills:** *realistic* = trigger on candle close, fill at next candle open. *Optimistic* = intra-candle touch at the trigger price (stop checked first within a candle).
- **Costs:** 3% each way (system standard, comparable with the -37.6%/trade in the Dec 9 review). 1.5% each way also shown (the 1.5% table header prints as "2%" due to rounding).
- **Dead:** counted as -100% in the main tables. Tagged by ledger t30m "dead" outcome, prices-table liquidity < $1K in the window, or no candle in the last 10 minutes with price < 50% of entry. The "no-dead" table disables the dead rule and uses the last candle price.
- **Baseline:** "RANDOM live coin" = all live-at-entry entries, not just flags.
- hit +30% first = share of resolved entries (touch +30% or -30% within 30 min) that touch +30% first. Many entries never resolve, so n is smaller.

## Panel A: signal separation (AUC; 0.5 = no signal; "inverted" = lower value is better)
rows 7680 peak>50x artifacts unlabeled: 388

#### ALL-TIME | ALL (as in nightly review): n=7680
  target=win: n=7292 winners=493 base rate 6.8%
   AUC: vol_liq 0.65(+440/-6584); buy_sell 0.50(+462/-5313); buyer_seller 0.53(+462/-5313); buyers_h1 0.64(+493/-6799); organic_share 0.59(+337/-3199); top10_ex_pool 0.37(+329/-3149); holders 0.58(+329/-3160)
  target=tp30_first: n=3543 winners=1114 base rate 31.4%
   AUC: vol_liq 0.45(+995/-2249); buy_sell 0.54(+1017/-2311); buyer_seller 0.53(+1017/-2311); buyers_h1 0.51(+1114/-2429); organic_share 0.58(+760/-1554); top10_ex_pool 0.40(+748/-1531); holders 0.51(+748/-1532)

#### FORWARD (since Dec 8 9:55 PM) | ALL (as in nightly review): n=647
  target=win: n=563 winners=24 base rate 4.3%
   AUC: vol_liq 0.79(+17/-516); buy_sell 0.65(+23/-410); buyer_seller 0.73(+23/-410); buyers_h1 0.75(+24/-539); organic_share 0.58(+10/-132); top10_ex_pool 0.36(+10/-131); holders 0.70(+10/-132)
  target=tp30_first: n=279 winners=116 base rate 41.6%
   AUC: vol_liq 0.49(+98/-148); buy_sell 0.63(+105/-159); buyer_seller 0.61(+105/-159); buyers_h1 0.51(+116/-163); organic_share 0.55(+58/-81); top10_ex_pool 0.46(+58/-81); holders 0.52(+58/-81)

#### PRE-FORWARD (Nov 9 - Dec 8) | ALL (as in nightly review): n=7033
  target=win: n=6729 winners=469 base rate 7.0%
   AUC: vol_liq 0.65(+423/-6068); buy_sell 0.49(+439/-4903); buyer_seller 0.52(+439/-4903); buyers_h1 0.63(+469/-6260); organic_share 0.58(+327/-3067); top10_ex_pool 0.37(+319/-3018); holders 0.57(+319/-3028)
  target=tp30_first: n=3264 winners=998 base rate 30.6%
   AUC: vol_liq 0.45(+897/-2101); buy_sell 0.53(+912/-2152); buyer_seller 0.52(+912/-2152); buyers_h1 0.51(+998/-2266); organic_share 0.58(+702/-1473); top10_ex_pool 0.39(+690/-1450); holders 0.51(+690/-1451)

#### ALL-TIME | LIVE at entry (liq>=$5K, vol1h>=$3K, >=50 trades): n=3789
  target=win: n=3604 winners=346 base rate 9.6%
   AUC: vol_liq 0.54(+346/-3258); buy_sell 0.46(+346/-3082); buyer_seller 0.44(+346/-3082); buyers_h1 0.54(+346/-3258); organic_share 0.59(+337/-3199); top10_ex_pool 0.37(+329/-3149); holders 0.58(+329/-3160)
  target=tp30_first: n=2358 winners=777 base rate 33.0%
   AUC: vol_liq 0.42(+777/-1581); buy_sell 0.55(+776/-1580); buyer_seller 0.53(+776/-1580); buyers_h1 0.50(+777/-1581); organic_share 0.58(+760/-1554); top10_ex_pool 0.40(+748/-1531); holders 0.51(+748/-1532)

#### FORWARD (since Dec 8 9:55 PM) | LIVE at entry (liq>=$5K, vol1h>=$3K, >=50 trades): n=189
  target=win: n=143 winners=10 base rate 7.0%
   AUC: vol_liq 0.56(+10/-133); buy_sell 0.60(+10/-121); buyer_seller 0.51(+10/-121); buyers_h1 0.61(+10/-133); organic_share 0.58(+10/-132); top10_ex_pool 0.36(+10/-131); holders 0.70(+10/-132)
  target=tp30_first: n=140 winners=59 base rate 42.1%
   AUC: vol_liq 0.38(+59/-81); buy_sell 0.68(+59/-81); buyer_seller 0.57(+59/-81); buyers_h1 0.49(+59/-81); organic_share 0.55(+58/-81); top10_ex_pool 0.46(+58/-81); holders 0.52(+58/-81)

#### PRE-FORWARD (Nov 9 - Dec 8) | LIVE at entry (liq>=$5K, vol1h>=$3K, >=50 trades): n=3600
  target=win: n=3461 winners=336 base rate 9.7%
   AUC: vol_liq 0.54(+336/-3125); buy_sell 0.46(+336/-2961); buyer_seller 0.44(+336/-2961); buyers_h1 0.54(+336/-3125); organic_share 0.58(+327/-3067); top10_ex_pool 0.37(+319/-3018); holders 0.57(+319/-3028)
  target=tp30_first: n=2218 winners=718 base rate 32.4%
   AUC: vol_liq 0.43(+718/-1500); buy_sell 0.54(+717/-1499); buyer_seller 0.53(+717/-1499); buyers_h1 0.50(+718/-1500); organic_share 0.58(+702/-1473); top10_ex_pool 0.39(+690/-1450); holders 0.51(+690/-1451)

#### ALL-TIME | LIVE at entry + kept trading after entry (hindsight): n=2105
  target=win: n=1996 winners=302 base rate 15.1%
   AUC: vol_liq 0.48(+302/-1694); buy_sell 0.50(+302/-1689); buyer_seller 0.48(+302/-1689); buyers_h1 0.49(+302/-1694); organic_share 0.53(+294/-1675); top10_ex_pool 0.47(+288/-1663); holders 0.45(+288/-1663)
  target=tp30_first: n=1719 winners=658 base rate 38.3%
   AUC: vol_liq 0.46(+658/-1061); buy_sell 0.55(+658/-1061); buyer_seller 0.58(+658/-1061); buyers_h1 0.52(+658/-1061); organic_share 0.60(+645/-1050); top10_ex_pool 0.43(+636/-1041); holders 0.50(+636/-1041)

#### FORWARD (since Dec 8 9:55 PM) | LIVE at entry + kept trading after entry (hindsight): n=96
  target=win: n=70 winners=9 base rate 12.9%
   AUC: vol_liq 0.50(+9/-61); buy_sell 0.60(+9/-61); buyer_seller 0.56(+9/-61); buyers_h1 0.49(+9/-61); organic_share 0.43(+9/-61); top10_ex_pool 0.52(+9/-61); holders 0.52(+9/-61)
  target=tp30_first: n=90 winners=40 base rate 44.4%
   AUC: vol_liq 0.38(+40/-50); buy_sell 0.72(+40/-50); buyer_seller 0.58(+40/-50); buyers_h1 0.49(+40/-50); organic_share 0.51(+40/-50); top10_ex_pool 0.49(+40/-50); holders 0.48(+40/-50)

#### PRE-FORWARD (Nov 9 - Dec 8) | LIVE at entry + kept trading after entry (hindsight): n=2009
  target=win: n=1926 winners=293 base rate 15.2%
   AUC: vol_liq 0.48(+293/-1633); buy_sell 0.49(+293/-1628); buyer_seller 0.48(+293/-1628); buyers_h1 0.49(+293/-1633); organic_share 0.54(+285/-1614); top10_ex_pool 0.47(+279/-1602); holders 0.44(+279/-1602)
  target=tp30_first: n=1629 winners=618 base rate 37.9%
   AUC: vol_liq 0.46(+618/-1011); buy_sell 0.54(+618/-1011); buyer_seller 0.58(+618/-1011); buyers_h1 0.52(+618/-1011); organic_share 0.61(+605/-1000); top10_ex_pool 0.42(+596/-991); holders 0.51(+596/-991)


===== artifact check: forward 'winners' with peak>50x =====
forward rows 647 win(raw) 108 of which >50x 84 ; live-at-entry among those 46
liq median of >50x: 21930.52775 vs other winners 0.003997775138025535
all-time >50x 388 live at entry 185

===== threshold tables (live at entry), hit rate of target, with Wilson 95% CI =====
 [LIVE all-time] tp30_first base 33.0% (n=2358)
   buy_sell>=1.0: n=2143 hits=711 rate 33.2% [31.2,35.2] lift 1.01x
   buy_sell>=1.2: n=1724 hits=594 rate 34.5% [32.2,36.7] lift 1.05x
   buy_sell>=1.5: n=1016 hits=374 rate 36.8% [33.9,39.8] lift 1.12x
   buy_sell>=2.0: n=537 hits=227 rate 42.3% [38.2,46.5] lift 1.28x
   buy_sell>=3.0: n=269 hits=111 rate 41.3% [35.5,47.2] lift 1.25x
 [LIVE all-time] tp30_first base 33.0% (n=2358)
   buyer_seller>=1.0: n=1981 hits=671 rate 33.9% [31.8,36.0] lift 1.03x
   buyer_seller>=1.5: n=1226 hits=435 rate 35.5% [32.9,38.2] lift 1.08x
   buyer_seller>=2.0: n=1133 hits=410 rate 36.2% [33.4,39.0] lift 1.10x
 [LIVE all-time] win base 9.6% (n=3604)
   vol_liq>=1: n=2872 hits=329 rate 11.5% [10.3,12.7] lift 1.19x
   vol_liq>=2: n=2479 hits=266 rate 10.7% [9.6,12.0] lift 1.12x
   vol_liq>=5: n=1622 hits=152 rate 9.4% [8.0,10.9] lift 0.98x
 [LIVE all-time] win base 9.6% (n=3604)
   buyers_h1>=100: n=2979 hits=322 rate 10.8% [9.7,12.0] lift 1.13x
   buyers_h1>=300: n=2215 hits=218 rate 9.8% [8.7,11.2] lift 1.03x
   buyers_h1>=600: n=1792 hits=172 rate 9.6% [8.3,11.0] lift 1.00x
 [LIVE forward] tp30_first base 42.1% (n=140)
   buy_sell>=1.0: n=127 hits=55 rate 43.3% [35.0,52.0] lift 1.03x
   buy_sell>=1.2: n=106 hits=53 rate 50.0% [40.6,59.4] lift 1.19x
   buy_sell>=1.5: n=74 hits=42 rate 56.8% [45.4,67.4] lift 1.35x
   buy_sell>=2.0: n=39 hits=23 rate 59.0% [43.4,72.9] lift 1.40x
   buy_sell>=3.0: n=20 hits=13 rate 65.0% [43.3,81.9] lift 1.54x
 [LIVE forward] tp30_first base 42.1% (n=140)
   buyer_seller>=1.0: n=123 hits=56 rate 45.5% [37.0,54.3] lift 1.08x
   buyer_seller>=1.5: n=93 hits=44 rate 47.3% [37.5,57.4] lift 1.12x
   buyer_seller>=2.0: n=87 hits=41 rate 47.1% [37.0,57.5] lift 1.12x
 [LIVE forward] win base 7.0% (n=143)
   vol_liq>=1: n=105 hits=9 rate 8.6% [4.6,15.5] lift 1.23x
   vol_liq>=2: n=95 hits=8 rate 8.4% [4.3,15.7] lift 1.20x
   vol_liq>=5: n=61 hits=5 rate 8.2% [3.6,17.8] lift 1.17x
 [LIVE forward] win base 7.0% (n=143)
   buyers_h1>=100: n=115 hits=9 rate 7.8% [4.2,14.2] lift 1.12x
   buyers_h1>=300: n=80 hits=8 rate 10.0% [5.2,18.5] lift 1.43x
   buyers_h1>=600: n=63 hits=5 rate 7.9% [3.4,17.3] lift 1.13x
 [LIVE pre-forward] tp30_first base 32.4% (n=2218)
   buy_sell>=1.0: n=2016 hits=656 rate 32.5% [30.5,34.6] lift 1.01x
   buy_sell>=1.2: n=1618 hits=541 rate 33.4% [31.2,35.8] lift 1.03x
   buy_sell>=1.5: n=942 hits=332 rate 35.2% [32.3,38.3] lift 1.09x
   buy_sell>=2.0: n=498 hits=204 rate 41.0% [36.7,45.3] lift 1.27x
   buy_sell>=3.0: n=249 hits=98 rate 39.4% [33.5,45.5] lift 1.22x
 [LIVE pre-forward] tp30_first base 32.4% (n=2218)
   buyer_seller>=1.0: n=1858 hits=615 rate 33.1% [31.0,35.3] lift 1.02x
   buyer_seller>=1.5: n=1133 hits=391 rate 34.5% [31.8,37.3] lift 1.07x
   buyer_seller>=2.0: n=1046 hits=369 rate 35.3% [32.4,38.2] lift 1.09x
 [LIVE pre-forward] win base 9.7% (n=3461)
   vol_liq>=1: n=2767 hits=320 rate 11.6% [10.4,12.8] lift 1.19x
   vol_liq>=2: n=2384 hits=258 rate 10.8% [9.6,12.1] lift 1.11x
   vol_liq>=5: n=1561 hits=147 rate 9.4% [8.1,11.0] lift 0.97x
 [LIVE pre-forward] win base 9.7% (n=3461)
   buyers_h1>=100: n=2864 hits=313 rate 10.9% [9.8,12.1] lift 1.13x
   buyers_h1>=300: n=2135 hits=210 rate 9.8% [8.6,11.2] lift 1.01x
   buyers_h1>=600: n=1729 hits=167 rate 9.7% [8.4,11.1] lift 0.99x


## Panel B1: P&L, dead pools counted as -100% (main), 3% each way
entries 820 -> with usable candles 794  (flags 485); cost 3.0% each way

### Signals: share of entries that touch +30% within 30 min before -30% (hit30), and R0 30-min P&L
| Selection | n | hit +30% first | R0 net/trade (30m exit) [95% CI] | win% | dead at 30m |
|---|---|---|---|---|---|
| RANDOM live coin (baseline, all live-at-entry) | 794 | 56% (154/276) | -30.8% [-35.1%,-26.7%] | 24% | 30% |
| flags (current paper trades) | 485 | 65% (128/197) | -28.4% [-34.3%,-22.7%] | 31% | 31% |
| buy/sell >= 1.5 | 380 | 59% (65/110) | -39.8% [-46.4%,-33.5%] | 26% | 42% |
| buy/sell >= 2.0 (stricter) | 182 | 71% (40/56) | -39.1% [-48.8%,-28.2%] | 23% | 43% |
| buy/sell >= 3.0 (strictest) | 95 | 72% (21/29) | -32.3% [-47.2%,-15.7%] | 22% | 39% |
| top-10 <= 18.6% | 284 | 70% (90/129) | -19.8% [-27.1%,-11.9%] | 42% | 27% |
| top-10 <= 18.6% and buy/sell >= 2.0 | 85 | 76% (29/38) | -15.3% [-31.2%,+1.3%] | 33% | 25% |
| vol/liq >= 2 | 532 | 56% (124/220) | -36.7% [-42.2%,-31.0%] | 28% | 36% |
| buyers 1h >= 300 | 477 | 53% (93/174) | -38.8% [-44.5%,-32.8%] | 27% | 38% |
| flags & top-10<=18.6% (t10exit filter, current best) | 235 | 74% (86/117) | -19.3% [-27.5%,-11.0%] | 48% | 30% |
| flags & top-10<=18.6% & buy/sell>=2.0 | 65 | 75% (27/36) | -21.5% [-38.9%,-1.4%] | 37% | 29% |

### Exit rules, REALISTIC fills (trigger on candle close, fill next candle open); net per trade after 3% each way
| Exit rule | RANDOM live coin (baseline, all live-at-entry) | flags (current paper trades) | buy/sell >= 2.0 (stricter) | flags & top-10<=18.6% (t10exit filter, current best) | flags & top-10<=18.6% & buy/sell>=2.0 |
|---|---|---|---|---|---|
| R0 current exit: all out at 30 min | -30.8% (med -5.9%, win 24%, n=794) | -28.4% (med -5.9%, win 31%, n=485) | -39.1% (med -18.7%, win 23%, n=182) | -19.3% (med -1.1%, win 48%, n=235) | -21.5% (med -5.9%, win 37%, n=65) |
| R1 half @+30%, stop -15%, rest @30m | -27.3% (med -5.9%, win 24%, n=794) | -23.8% (med -5.9%, win 32%, n=485) | -35.1% (med -18.7%, win 23%, n=182) | -13.5% (med -1.0%, win 48%, n=235) | -14.2% (med -5.9%, win 37%, n=65) |
| R2 half @+30%, stop -25%, rest @30m | -28.0% (med -5.9%, win 24%, n=794) | -24.3% (med -5.9%, win 32%, n=485) | -35.4% (med -18.2%, win 23%, n=182) | -13.9% (med -1.0%, win 48%, n=235) | -15.0% (med -5.9%, win 37%, n=65) |
| R3 half @+30% only (no stop), rest @30m | -28.6% (med -5.9%, win 25%, n=794) | -25.1% (med -5.9%, win 33%, n=485) | -36.8% (med -18.6%, win 23%, n=182) | -14.9% (med -1.0%, win 49%, n=235) | -17.7% (med -5.9%, win 37%, n=65) |
| R4 stop -15% only (no partial TP) | -29.3% (med -6.2%, win 22%, n=794) | -27.0% (med -5.9%, win 30%, n=485) | -37.0% (med -20.4%, win 22%, n=182) | -17.5% (med -1.4%, win 47%, n=235) | -16.7% (med -5.9%, win 37%, n=65) |
| R5 stop -25% only (no partial TP) | -30.1% (med -6.0%, win 23%, n=794) | -27.6% (med -5.9%, win 30%, n=485) | -37.3% (med -18.7%, win 23%, n=182) | -18.2% (med -1.4%, win 47%, n=235) | -17.5% (med -5.9%, win 37%, n=65) |

### Exit rules, OPTIMISTIC fills (intra-candle touch at the trigger price); net per trade after 3% each way
| Exit rule | RANDOM live coin (baseline, all live-at-entry) | flags (current paper trades) | buy/sell >= 2.0 (stricter) | flags & top-10<=18.6% (t10exit filter, current best) | flags & top-10<=18.6% & buy/sell>=2.0 |
|---|---|---|---|---|---|
| R0 current exit: all out at 30 min | -30.8% (med -5.9%, win 24%, n=794) | -28.4% (med -5.9%, win 31%, n=485) | -39.1% (med -18.7%, win 23%, n=182) | -19.3% (med -1.1%, win 48%, n=235) | -21.5% (med -5.9%, win 37%, n=65) |
| R1 half @+30%, stop -15%, rest @30m | -24.1% (med -5.9%, win 25%, n=794) | -20.3% (med -5.9%, win 34%, n=485) | -30.7% (med -7.1%, win 26%, n=182) | -10.7% (med -0.0%, win 50%, n=235) | -7.9% (med -5.8%, win 42%, n=65) |
| R2 half @+30%, stop -25%, rest @30m | -25.3% (med -5.9%, win 23%, n=794) | -21.3% (med -5.9%, win 30%, n=485) | -31.4% (med -6.4%, win 23%, n=182) | -11.8% (med -2.9%, win 46%, n=235) | -8.8% (med -5.5%, win 37%, n=65) |
| R3 half @+30% only (no stop), rest @30m | -28.7% (med -5.9%, win 25%, n=794) | -25.0% (med -5.9%, win 32%, n=485) | -36.1% (med -18.6%, win 23%, n=182) | -15.2% (med -1.0%, win 48%, n=235) | -16.5% (med -5.9%, win 37%, n=65) |
| R4 stop -15% only (no partial TP) | -24.3% (med -7.8%, win 21%, n=794) | -21.0% (med -5.9%, win 28%, n=485) | -29.9% (med -20.0%, win 21%, n=182) | -10.6% (med -4.6%, win 44%, n=235) | -6.6% (med -5.9%, win 35%, n=65) |
| R5 stop -25% only (no partial TP) | -25.6% (med -6.2%, win 22%, n=794) | -22.2% (med -5.9%, win 29%, n=485) | -30.8% (med -18.7%, win 23%, n=182) | -12.1% (med -4.1%, win 45%, n=235) | -7.8% (med -5.9%, win 37%, n=65) |


## Panel B2: same, 1.5% each way
entries 820 -> with usable candles 794  (flags 485); cost 1.5% each way

### Signals: share of entries that touch +30% within 30 min before -30% (hit30), and R0 30-min P&L
| Selection | n | hit +30% first | R0 net/trade (30m exit) [95% CI] | win% | dead at 30m |
|---|---|---|---|---|---|
| RANDOM live coin (baseline, all live-at-entry) | 794 | 56% (154/276) | -28.6% [-33.1%,-24.4%] | 26% | 30% |
| flags (current paper trades) | 485 | 65% (128/197) | -26.2% [-32.3%,-20.3%] | 34% | 31% |
| buy/sell >= 1.5 | 380 | 59% (65/110) | -37.9% [-44.7%,-31.4%] | 28% | 42% |
| buy/sell >= 2.0 (stricter) | 182 | 71% (40/56) | -37.2% [-47.2%,-25.9%] | 24% | 43% |
| buy/sell >= 3.0 (strictest) | 95 | 72% (21/29) | -30.2% [-45.6%,-13.1%] | 23% | 39% |
| top-10 <= 18.6% | 284 | 70% (90/129) | -17.3% [-24.8%,-9.1%] | 46% | 27% |
| top-10 <= 18.6% and buy/sell >= 2.0 | 85 | 76% (29/38) | -12.7% [-29.1%,+4.4%] | 35% | 25% |
| vol/liq >= 2 | 532 | 56% (124/220) | -34.8% [-40.4%,-28.8%] | 31% | 36% |
| buyers 1h >= 300 | 477 | 53% (93/174) | -36.8% [-42.7%,-30.7%] | 30% | 38% |
| flags & top-10<=18.6% (t10exit filter, current best) | 235 | 74% (86/117) | -16.8% [-25.3%,-8.3%] | 52% | 30% |
| flags & top-10<=18.6% & buy/sell>=2.0 | 65 | 75% (27/36) | -19.0% [-37.0%,+1.7%] | 38% | 29% |

### Exit rules, REALISTIC fills (trigger on candle close, fill next candle open); net per trade after 2% each way
| Exit rule | RANDOM live coin (baseline, all live-at-entry) | flags (current paper trades) | buy/sell >= 2.0 (stricter) | flags & top-10<=18.6% (t10exit filter, current best) | flags & top-10<=18.6% & buy/sell>=2.0 |
|---|---|---|---|---|---|
| R0 current exit: all out at 30 min | -28.6% (med -3.0%, win 26%, n=794) | -26.2% (med -3.0%, win 34%, n=485) | -37.2% (med -16.2%, win 24%, n=182) | -16.8% (med +2.0%, win 52%, n=235) | -19.0% (med -3.0%, win 38%, n=65) |
| R1 half @+30%, stop -15%, rest @30m | -25.0% (med -3.0%, win 26%, n=794) | -21.4% (med -3.0%, win 34%, n=485) | -33.1% (med -16.2%, win 24%, n=182) | -10.8% (med +2.0%, win 53%, n=235) | -11.5% (med -3.0%, win 38%, n=65) |
| R2 half @+30%, stop -25%, rest @30m | -25.8% (med -3.0%, win 26%, n=794) | -22.0% (med -3.0%, win 34%, n=485) | -33.4% (med -15.6%, win 24%, n=182) | -11.2% (med +2.0%, win 53%, n=235) | -12.3% (med -3.0%, win 38%, n=65) |
| R3 half @+30% only (no stop), rest @30m | -26.4% (med -3.0%, win 28%, n=794) | -22.8% (med -3.0%, win 36%, n=485) | -34.9% (med -16.0%, win 24%, n=182) | -12.3% (med +2.1%, win 54%, n=235) | -15.2% (med -3.0%, win 38%, n=65) |
| R4 stop -15% only (no partial TP) | -27.1% (med -3.3%, win 24%, n=794) | -24.7% (med -3.0%, win 32%, n=485) | -35.1% (med -17.9%, win 23%, n=182) | -15.0% (med +1.6%, win 51%, n=235) | -14.1% (med -3.0%, win 38%, n=65) |
| R5 stop -25% only (no partial TP) | -28.0% (med -3.1%, win 25%, n=794) | -25.3% (med -3.0%, win 33%, n=485) | -35.3% (med -16.2%, win 24%, n=182) | -15.6% (med +1.6%, win 51%, n=235) | -14.9% (med -3.0%, win 38%, n=65) |

### Exit rules, OPTIMISTIC fills (intra-candle touch at the trigger price); net per trade after 2% each way
| Exit rule | RANDOM live coin (baseline, all live-at-entry) | flags (current paper trades) | buy/sell >= 2.0 (stricter) | flags & top-10<=18.6% (t10exit filter, current best) | flags & top-10<=18.6% & buy/sell>=2.0 |
|---|---|---|---|---|---|
| R0 current exit: all out at 30 min | -28.6% (med -3.0%, win 26%, n=794) | -26.2% (med -3.0%, win 34%, n=485) | -37.2% (med -16.2%, win 24%, n=182) | -16.8% (med +2.0%, win 52%, n=235) | -19.0% (med -3.0%, win 38%, n=65) |
| R1 half @+30%, stop -15%, rest @30m | -21.8% (med -3.0%, win 27%, n=794) | -17.8% (med -3.0%, win 36%, n=485) | -28.6% (med -4.2%, win 27%, n=182) | -7.9% (med +3.1%, win 54%, n=235) | -5.0% (med -2.8%, win 43%, n=65) |
| R2 half @+30%, stop -25%, rest @30m | -22.9% (med -3.0%, win 25%, n=794) | -18.8% (med -3.0%, win 33%, n=485) | -29.3% (med -3.5%, win 24%, n=182) | -9.1% (med +0.1%, win 50%, n=235) | -6.0% (med -2.5%, win 38%, n=65) |
| R3 half @+30% only (no stop), rest @30m | -26.5% (med -3.0%, win 27%, n=794) | -22.6% (med -3.0%, win 35%, n=485) | -34.1% (med -16.0%, win 24%, n=182) | -12.5% (med +2.0%, win 53%, n=235) | -13.9% (med -3.0%, win 38%, n=65) |
| R4 stop -15% only (no partial TP) | -21.9% (med -5.0%, win 23%, n=794) | -18.5% (med -3.0%, win 30%, n=485) | -27.7% (med -17.5%, win 23%, n=182) | -7.8% (med -1.6%, win 49%, n=235) | -3.7% (med -3.0%, win 37%, n=65) |
| R5 stop -25% only (no partial TP) | -23.2% (med -3.3%, win 24%, n=794) | -19.8% (med -3.0%, win 32%, n=485) | -28.6% (med -16.2%, win 24%, n=182) | -9.3% (med -1.1%, win 50%, n=235) | -4.9% (med -3.0%, win 38%, n=65) |


## Panel B3: sensitivity, dead pools NOT counted as wipeouts, 3% each way
entries 820 -> with usable candles 792  (flags 483); cost 3.0% each way

### Signals: share of entries that touch +30% within 30 min before -30% (hit30), and R0 30-min P&L
| Selection | n | hit +30% first | R0 net/trade (30m exit) [95% CI] | win% | dead at 30m |
|---|---|---|---|---|---|
| RANDOM live coin (baseline, all live-at-entry) | 792 | 55% (152/274) | -4.8% [-8.1%,-1.5%] | 29% | 0% |
| flags (current paper trades) | 483 | 65% (126/195) | -1.8% [-6.2%,+2.8%] | 40% | 0% |
| buy/sell >= 1.5 | 379 | 59% (64/109) | -2.4% [-7.5%,+2.8%] | 34% | 0% |
| buy/sell >= 2.0 (stricter) | 181 | 71% (39/55) | -2.9% [-9.9%,+5.8%] | 30% | 0% |
| buy/sell >= 3.0 (strictest) | 94 | 71% (20/28) | +0.5% [-10.4%,+13.6%] | 28% | 0% |
| top-10 <= 18.6% | 282 | 69% (88/127) | +2.8% [-3.7%,+10.5%] | 53% | 0% |
| top-10 <= 18.6% and buy/sell >= 2.0 | 84 | 76% (28/37) | +3.5% [-10.5%,+19.7%] | 44% | 0% |
| vol/liq >= 2 | 531 | 56% (123/219) | -4.4% [-8.7%,+0.1%] | 36% | 0% |
| buyers 1h >= 300 | 476 | 53% (92/173) | -4.9% [-9.5%,+0.3%] | 34% | 0% |
| flags & top-10<=18.6% (t10exit filter, current best) | 233 | 73% (84/115) | +6.1% [-1.9%,+14.5%] | 61% | 0% |
| flags & top-10<=18.6% & buy/sell>=2.0 | 64 | 74% (26/35) | +1.5% [-14.0%,+19.0%] | 52% | 0% |

### Exit rules, REALISTIC fills (trigger on candle close, fill next candle open); net per trade after 3% each way
| Exit rule | RANDOM live coin (baseline, all live-at-entry) | flags (current paper trades) | buy/sell >= 2.0 (stricter) | flags & top-10<=18.6% (t10exit filter, current best) | flags & top-10<=18.6% & buy/sell>=2.0 |
|---|---|---|---|---|---|
| R0 current exit: all out at 30 min | -4.8% (med -5.9%, win 29%, n=792) | -1.8% (med -5.9%, win 40%, n=483) | -2.9% (med -5.9%, win 30%, n=181) | +6.1% (med +3.9%, win 61%, n=233) | +1.5% (med +3.3%, win 52%, n=64) |
| R1 half @+30%, stop -15%, rest @30m | -3.6% (med -5.9%, win 29%, n=792) | -0.6% (med -5.9%, win 40%, n=483) | -1.8% (med -5.9%, win 29%, n=181) | +6.7% (med +3.7%, win 60%, n=233) | +2.9% (med +1.1%, win 50%, n=64) |
| R2 half @+30%, stop -25%, rest @30m | -4.4% (med -5.9%, win 29%, n=792) | -1.1% (med -5.9%, win 40%, n=483) | -2.1% (med -5.9%, win 30%, n=181) | +6.3% (med +3.8%, win 61%, n=233) | +2.1% (med +1.1%, win 50%, n=64) |
| R3 half @+30% only (no stop), rest @30m | -4.5% (med -5.9%, win 31%, n=792) | -1.4% (med -5.8%, win 41%, n=483) | -2.7% (med -5.9%, win 30%, n=181) | +6.3% (med +4.0%, win 62%, n=233) | +1.3% (med +3.3%, win 52%, n=64) |
| R4 stop -15% only (no partial TP) | -3.9% (med -5.9%, win 28%, n=792) | -1.0% (med -5.9%, win 38%, n=483) | -1.9% (med -5.9%, win 29%, n=181) | +6.6% (med +3.6%, win 60%, n=233) | +3.4% (med +1.1%, win 50%, n=64) |
| R5 stop -25% only (no partial TP) | -4.7% (med -5.9%, win 28%, n=792) | -1.6% (med -5.9%, win 38%, n=483) | -2.2% (med -5.9%, win 29%, n=181) | +5.9% (med +3.6%, win 60%, n=233) | +2.6% (med +1.1%, win 50%, n=64) |

### Exit rules, OPTIMISTIC fills (intra-candle touch at the trigger price); net per trade after 3% each way
| Exit rule | RANDOM live coin (baseline, all live-at-entry) | flags (current paper trades) | buy/sell >= 2.0 (stricter) | flags & top-10<=18.6% (t10exit filter, current best) | flags & top-10<=18.6% & buy/sell>=2.0 |
|---|---|---|---|---|---|
| R0 current exit: all out at 30 min | -4.8% (med -5.9%, win 29%, n=792) | -1.8% (med -5.9%, win 40%, n=483) | -2.9% (med -5.9%, win 30%, n=181) | +6.1% (med +3.9%, win 61%, n=233) | +1.5% (med +3.3%, win 52%, n=64) |
| R1 half @+30%, stop -15%, rest @30m | -1.0% (med -5.9%, win 30%, n=792) | +2.0% (med -5.9%, win 41%, n=483) | +2.6% (med -5.9%, win 33%, n=181) | +7.7% (med +2.8%, win 61%, n=233) | +9.3% (med +1.1%, win 55%, n=64) |
| R2 half @+30%, stop -25%, rest @30m | -2.2% (med -5.9%, win 28%, n=792) | +1.0% (med -5.0%, win 37%, n=483) | +2.0% (med -5.9%, win 29%, n=181) | +6.5% (med +3.3%, win 57%, n=233) | +8.4% (med +1.1%, win 50%, n=64) |
| R3 half @+30% only (no stop), rest @30m | -4.7% (med -5.9%, win 30%, n=792) | -1.4% (med -5.9%, win 41%, n=483) | -2.0% (med -5.9%, win 30%, n=181) | +5.8% (med +4.0%, win 62%, n=233) | +2.5% (med +3.3%, win 52%, n=64) |
| R4 stop -15% only (no partial TP) | +0.2% (med -5.9%, win 26%, n=792) | +3.4% (med -5.9%, win 35%, n=483) | +5.3% (med -5.9%, win 28%, n=181) | +10.3% (med +2.8%, win 56%, n=233) | +13.6% (med -1.5%, win 48%, n=64) |
| R5 stop -25% only (no partial TP) | -1.1% (med -5.9%, win 27%, n=792) | +2.2% (med -5.9%, win 37%, n=483) | +4.4% (med -5.9%, win 29%, n=181) | +8.8% (med +2.9%, win 57%, n=233) | +12.4% (med +1.1%, win 50%, n=64) |


## Interpretation
- **Signals:** among live coins, vol/liq and buyers_h1 (the Dec 9 headline signals) are no better than chance for 2x or +30%-first. Top-10 holder share and organic share are the stable ones. Buy/sell >= 2.0 raises +30%-first hit rate (42.3% vs 33.0%, CI 38-46%) but those coins also have a higher dead share (43% vs 30%), so P&L does not improve.
- **Exit rules:** R1 (half at +30%, stop -15%) beats R0 on every selection in every view tested, by +3 to +6 points (realistic) and up to +8 to +10 (optimistic). R1 and R2 are close; -15% is slightly better. Stop-only (R4) looks best in the optimistic no-dead view, but that depends on instant fills, so it is the least trustworthy number. Partial take-profit alone (R3) adds little.
- **Filters vs exits:** top-10 <= 18.6% is worth about +11 points vs the random live baseline (dead counted) or +8 (dead not counted). The exit rule adds a further +3 to +6. Neither is enough to reach positive expectancy in the pessimistic view.
- Median trade is about -5.9%: a flat coin just pays the 6% round trip.

## Caveats
- Dead-pool tagging is coarse for non-flags (only flags have a ledger dead outcome); it swings results by about 25 points and decides whether anything is profitable.
- Candle-resolved subset only (794 of 820). GeckoTerminal availability can bias toward larger pools.
- Bootstrap CIs mostly span zero or overlap between selections. Differences between filters are suggestive, not proven.
- Thresholds (top-10 <= 18.6%, buy/sell >= 2.0) are in-sample; forward n is small (140 live rows with the +30% label, 10 live 2x winners).
- Candle price glitches (> +900%) were excluded in earlier reviews; exit sims rely on candles that can also carry glitches, which would flatter the optimistic fills.
- This is the paper simulation, not a wallet or trade record.
