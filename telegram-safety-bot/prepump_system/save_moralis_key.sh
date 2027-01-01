#!/bin/bash
# Prompts for the Moralis Data Feeds key (cm_live_..., hidden) and stores it in .env without echoing.
# The paid plan is Data Feeds Starter (Continuum Sink), not the Web3 Data API.
# This script does not call solana-gateway or any Moralis HTTP API.
cd /workspace/telegram/prepump_system
read -s -p "Paste Moralis Data Feeds key (cm_live_...) then Enter: " K; echo
[ -z "$K" ] && { echo "empty, nothing saved"; exit 1; }
touch .env; chmod 600 .env
grep -v '^MORALIS_API_KEY=' .env > .env.tmp; mv .env.tmp .env; chmod 600 .env
echo "MORALIS_API_KEY=$K" >> .env
if [[ "$K" == cm_live_* ]]; then
  echo "Saved. Key looks like a Data Feeds (cm_live_) key. The feed stub stays disabled until a local sink is approved."
else
  echo "Saved. Warning: key does not start with cm_live_ (Data Feeds keys usually do). Nothing was sent to any API."
fi
