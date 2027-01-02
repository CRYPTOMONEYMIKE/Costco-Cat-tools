#!/bin/bash
# Run existing Telegram + tool regression suites (Big-Buyers Check build). Usage: run_regress.sh <telegram_dir> <outfile>
TG="$1"; OUT="$2"; : > "$OUT"
cd "$TG" || exit 2
for t in test_agent_shield_tg.py test_ask_costco_cat_tg.py test_fake_bot_detector_tg.py test_honest_bags_tg.py test_lend_health_tg.py test_receipts_ledger_tg.py test_sol_name_check_tg.py test_stable_peg_tg.py test_stock_check_tg.py test_program_guard_tg.py test_lst_peg_tg.py test_stake_check_tg.py test_volume_xray_tg.py test_fee_trail_tg.py test_exit_ladder_tg.py test_nonce_guard_tg.py test_unlock_watch_tg.py test_sandwich_check_tg.py test_fee_meter_tg.py test_wallet_radar_tg.py test_sign_decoder_tg.py test_crypto_first_aid_tg.py test_rent_reclaim_tg.py test_portfolio_scan_tg.py test_link_xray_tg.py test_copycat_radar_tg.py test_bubble_xray_tg.py test_launch_radar_tg.py test_copy_audit_tg.py test_rug_check_scorecard_tg.py test_safety_hub_tg.py test_poison_radar_tg.py test_tokenomics_lab_tg.py test_rug_proof_sim_tg.py test_red_flag_wall_tg.py test_excess_rent_tg.py test_same_dev_tg.py test_pnl_helper_tg.py test_entry_map_tg.py test_sweeper_check_tg.py test_hijack_check_tg.py test_lp_watch_tg.py test_grad_check_tg.py test_sell_pressure_tg.py test_pair_check_tg.py test_gift_check_tg.py test_lp_owners_tg.py test_dev_cashout_tg.py test_meta_check_tg.py test_holder_breadth_tg.py test_pool_cash_tg.py test_handed_out_tg.py test_paired_with_tg.py test_what_address_tg.py test_from_peak_tg.py test_social_match_tg.py test_sold_gone_tg.py test_quick_flip_tg.py test_coin_age_tg.py test_big_buyers_tg.py test_offline.py; do
  [ -f "$t" ] || { echo "$t MISSING" >> "$OUT"; continue; }
  o=$(DRY_RUN=1 timeout 600 python3 "$t" 2>&1); rc=$?
  fails=$(echo "$o" | grep -E '^FAIL' | tr '\n' ' ' | cut -c1-300)
  summ=$(echo "$o" | grep -E '^(RESULT|OK|Ran )' | tr '\n' ' ')
  echo "$t rc=$rc :: $summ $fails" >> "$OUT"
done
for d in stock-check lend-health stable-peg honest-bags sol-name-check fake-bot-detector ask-costco-cat receipts-ledger program-guard lst-peg stake-check volume-xray fee-trail exit-ladder nonce-guard unlock-watch sandwich-check fee-meter wallet-radar sign-decoder crypto-first-aid rent-reclaim portfolio-scan link-xray copycat-radar bubble-xray launch-radar copy-audit rug-check-scorecard safety-hub poison-radar tokenomics-lab rug-proof-sim red-flag-wall excess-rent same-dev pnl-helper entry-map sweeper-check hijack-check lp-watch grad-check sell-pressure pair-check gift-check lp-owners dev-cashout meta-check holder-breadth pool-cash handed-out paired-with what-address from-peak social-match sold-gone quick-flip coin-age big-buyers agent-shield-api x-ca-vault; do
  [ -d "/workspace/tools/$d/tests" ] || continue
  o=$(cd "/workspace/tools/$d" && timeout 600 python3 -m unittest discover -s tests 2>&1); rc=$?
  echo "$d unit rc=$rc :: $(echo "$o" | grep -E '^(OK|FAILED|Ran)')" >> "$OUT"
done
