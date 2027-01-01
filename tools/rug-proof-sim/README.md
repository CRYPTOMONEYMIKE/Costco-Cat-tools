# Costco Cat Rug-Proof Simulator (rug-proof-sim, Telegram v1, Dec 25 2026)

A 10-mission fictional crypto-safety practice game. Players pick the safest move on each labeled FICTIONAL SIMULATION
card with inline A/B/C/D buttons, get instant plain-English feedback plus a Pro Rule, can retry missed missions as
drills, and finish with a first-try Safety Score, a rank and a 1200x675 certificate badge PNG.
Never connects a wallet, never asks to sign, never wants a seed phrase, and makes no network calls.

Ported from the Costco Cat Rug-Proof Simulator web app v2 (source in `reference/`, extracted from
`/workspace/costco_cat_tools/kepler2_reviews/dec22_source_zips/rug-proof-sim-source-v2.zip`).

## Commands
- `/rugsim` - welcome screen with a Start Mission 1 button (mid-game it shows your current screen again)
- Buttons: Start Mission 1 -> A / B / C / D -> Next mission / See results -> Certificate badge, Share text,
  Retry missed missions, Restart bootcamp
- `/rugsim start | next | retry | restart | share | cert`
- `/rugsim a|b|c|d` (or 1-4) - answer without buttons
- `/rugsim name <display name>` - name on the badge (sanitized like the web input, max 24 characters)
- Alias: `/rugproof`. Neither "rugsim" nor "rugproof" matches any existing bot command or moderation filter.
- `/tools` button: "🎮 Rug-Proof Sim (/rugsim)" (callback `rugsim:menu`), shown while mode is public.
- Game buttons carry the owner's user id and a per-run nonce: other members cannot play someone else's game, and
  buttons from an old run are refused. Each player's progress is saved in `/workspace/telegram/data/rug_proof_sim_sessions.json`
  (expires after 6 hours idle).

## Parity
8,654 case groups / 3,787,972 leaf values compared against the web TypeScript: mission catalog and default slots,
sanitizeHandle / clampHandleInput, rankForScore, nextStreak, progressLabel, isCorrectChoice, score / recovered /
missed / first-try missed, share text, completion date, certificate normalization, seeded RNG, choice shuffles,
slot placement, and 1,200 full session traces through the App.tsx state machine (start, choose, next, retry,
restart, drills). 0 mismatches. Reference vitest: 5 files, 28/28 passed. Reference tsc: 0 errors.
Comparison note: numbers are compared as IEEE doubles.

## Telegram additions
1. Telegram rendering of welcome, mission card, feedback and results, with inline buttons. Label-safe: no @ mentions
   and no clickable links (fictional .example domains are shown with a word joiner).
2. Text shortcuts (/rugsim a, next, retry...) and /rugsim name.
3. Certificate PNG redrawn with Pillow in the web layout and colours.
4. Secret Guard = the shared Telegram guard copied unchanged from Tokenomics Lab / Poison Radar (web STOP guard plus
   WIF, base64 64-byte keypairs, JSON keypair objects, xprv family, PEM, nsec1, labelled/embedded secrets, comma seed
   lists, secrets hidden inside link paths).

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secrets are refused before any logging, never echoed or logged (recent.jsonl redaction hook in bot.py), and the
  pasted message is deleted when the bot has permission.
- If the guard itself fails, it fails closed.

## Layout
- `rpsim/`: logic ported from the web app (sanitize, scoring, shuffle, share, engine, certificate), mission data,
  Telegram rendering and Secret Guard
- `tests/`: `python3 -m unittest discover -s tests -v`; `python3 tests/parity_cases.py` (runs the reference
  TypeScript with vite-node)
- `telegram_integration/`: rug_proof_sim_tg.py, test_rug_proof_sim_tg.py, modified/ bot.py, free_tools_menu.py,
  config.json, rug_proof_sim_tg.py, test_rug_proof_sim_tg.py
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/rug-proof-sim-20261225/`)
- Config: config.json -> "rug_proof_sim": {"mode": "off|admins|public", "user_cooldown_seconds": 3}. Live: public.
  Mode is read on each command, so it can be changed without a restart.
