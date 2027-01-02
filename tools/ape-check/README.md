# Ape Checklist (/apecheck) - Costco Cat Telegram, free tool (Dec 29 2026)

Method from @0xbenarrd's GMGN starter filters: https://x.com/0xbenarrd/status/2134569659789631898

## How members use it
- /tools -> tap "📋 Ape Checklist (before you buy)". Opens the DM (/start apecheck), asks for the CA, answers the next message.
- Or /apecheck <CA or DexScreener / Pump.fun link> in the group or DM. Tickers are refused (they get copied).
- Answer: ✅/❌ per line, "passes X of Y" headline (🟢 all pass, 🟡 1-2 fail, 🔴 3+ fail or RugCheck rugged), short plain tips for fails, then /samedev and /bubbles next steps and technical details.

## Checks (thresholds in config.json ape_check.rules, edit live)
LP burnt or locked >= 90% (n/a while on a launchpad curve) · mint authority off · freeze off · age 15 min+ (DexScreener pool date, RugCheck detectedAt fallback) · liquidity $20K+ · market cap $100K-$1M · top 10 under 30% (pools, lockers, burn excluded) · dev under 5% (RugCheck creatorBalance) · insiders/bundlers under 10% (RugCheck insider networks) · smart money 2+ shown as "not checked" (no honest free source).

## Safety
Seeds/keys refused before any network call (Coin Age input guard), deleted when possible, redacted from logs. Read-only; RugCheck + DexScreener only (same allow-listed hosts as Same-Dev).

## Files
apecheck/core.py, apecheck/render.py; /workspace/telegram/ape_check_tg.py + test_ape_check_tg.py (copies in telegram_live/); guided_tools.py now lists ape_check_tg; config.json "ape_check".

## Tests
python3 /workspace/telegram/test_ape_check_tg.py (16 tests) · python3 /workspace/tools/ape-check/live_check.py

## Dec 29 2026: Kepler #2 review fixes
- H1: a non-admin /apecheck with one CA, DexScreener link or Pump.fun link is exempt from link moderation (strict
  canonical forms only, guided_tools.single_input_ok); full group-handler regression test in
  test_guided_moderation_live.py (fails if the exemption is removed). Anything extra in the message stays moderated.
- H2: exact bonding-curve market types; pump_fun_amm (PumpSwap) is a real pool.
- M3: missing holder %, insider holdings or authority fields are "unknown", never a pass.
- M4: provider failure reasons kept; one short retry for 429 / 5xx / timeout inside a 25 s deadline; "rate-limited"
  message instead of "check the address"; never a green headline while lines are unknown.
- M5: latest prompt wins across Bag Watch and guided tools (shared dm_waiting + end_prompts).
- Lows: redaction for every accepted command form; burn / locker / pool-owner exclusions; FDV fallback marked;
  full ISO times with zones, future dates unknown; rules validated (bad ones logged, defaults used) and labels /
  usage follow the active rules; exact pair + USDC/USDT-base handling for pool addresses; canonical address
  (zero-width removed); bounded job queue, cooldown/busy keep the prompt; admins mode works; secrets still refused
  after a tool is switched off; unrounded comparisons; "holder data not shown"; plain /start clears prompts.
- Tests: test_ape_check_tg.py 52 OK. code_check PASS.
