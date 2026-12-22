# Bring a Cat referral program: runbook (launched Dec 6, 2026, 4:08 PM PT)

Rules (Mike, Dec 6): referred must hold 1M CCAT for 14 days; referrer holds 1M CCAT; max 5 credited referrals per referrer per month; direct only.
Cost rules (Mike, Dec 6 t3365u): rewards = NFTs/allowlist/titles only (no tokens/cash); hard monthly budget; keep only if worth it.

Files
- referral.py: bot side (/mylink, /myreferrals, records joins from chat_member invite_link, removes pasted own links without a strike). Config referral_config.json (mode on/off, hot reload; set "off" to pause).
- referrals.json: links + recorded joins (bot writes). referral_rewards.jsonl: rewards actually issued. referral_roi.jsonl: ROI snapshot per run.
- predict_bot/verify_referrals.py: read-only on-chain checks, cap, reward plan under the budget, ROI snapshot + KEEP/ADJUST/STOP verdict.
  Daily gate: `python3 -m predict_bot.verify_referrals --daily` (prints EMPTY if no joins). Full report: no flag. After Mike sends a reward:
  `python3 -m predict_bot.verify_referrals issue <referrer_uid> <title|allowlist|nft|rare_nft> <YYYY-MM> [note]` (refuses over the monthly cap).
- Wallets: members DM an admin (admins never DM first); admin records public address + proof in predict_bot/prize_wallets.json keyed by Telegram user id (same file as the prediction game). Never seed phrases.
- growth_daily.py: member count vs baseline (116 at launch), referral verdict, each growth idea's review date. growth_ideas.json: ideas + stop rules. growth_log.jsonl: post log.
- referral_assets/: cards, texts, post scripts (post_referral.py, post_growth.py: refuse to post twice).
- Tests: python3 test_referral.py (13 tests: bot side + chain side with a fake chain).
- bot.py backup: bot.py.bak-pre-referral-20261206 ; config.json backup: config.json.bak-pre-referral-20261206 (only the help text changed).

Reviews: day 14 = Sun Dec 20, 2026; day 30 = Tue Jan 5, 2027. Set nft_value_usd in referral_config.json budget to turn on the $ cost-per-retained-holder test (until then the 0.34 NFT-per-retained-holder test applies).
Pause: referral_config.json mode "off" (commands ignored, joins not recorded). Single bot instance: use ./stop.sh then ./start.sh only.
