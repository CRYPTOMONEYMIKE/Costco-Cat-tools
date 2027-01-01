# Costco Cat Tokenomics Lab (tokenomics-lab, Telegram v1, Dec 25 2026)

Offline simulator: FDV vs market cap, constant-product slippage, and 12-month unlock dilution before you buy.
Never connects a wallet, never asks to sign, never wants a seed phrase, and makes no network calls.

Ported from the Costco Cat Tokenomics Lab web app v2 (source in `reference/`, extracted from
`/workspace/costco_cat_tools/kepler2_reviews/dec22_source_zips/tokenomics-lab-source-v2.zip`).

## Commands
- `/tokenomics` - how to use
- `/tokenomics demo` - list the 5 built-in example tokens (offline)
- `/tokenomics demo healthy|lowfloat|thin|insider|custom` - run one example (preset names also work without "demo")
- `/tokenomics circ=800M total=1B price=0.002 lp=400K top10=18 unlock=1 cliff=0 sell=500` - your own numbers
- `/tokenomics healthy sell=5000` - start from an example and change some numbers
- `/tokenomics mcap=1600000 circ=800M` - market cap sets the price from circulating supply (same as the web field)
- `/tokenomics 800000000 1000000000 0.002 400000 18 1 0 500` - 8 numbers in field order
- Alias: `/fdvlab`. Neither "tokenomics" nor "fdvlab" matches any existing bot command or moderation filter.
- `/tools` button: "🧪 Tokenomics Lab (/tokenomics)" (callback `tokenomics:how`), shown while mode is public.
- A token mint, $TICKER or link gets a note that the lab is an offline simulator and needs numbers (not a lookup).

## Parity
31,280 case groups / 1,258,749 leaf values compared against the web TypeScript: formatting (USD, exact USD, price,
tokens, percent, ratio, UTC stamps), parseNumber, input drafting / sanitizing / blur clamp, clamp, market cap and
price conversion, valuation, pool state, token and USD sells, unlock timeline, slippage curve, full analyze
(scenarios, risk score and level), float sentence, kid summary, technical lines, plain-text summary, presets,
and report-card line wrapping. 0 mismatches. Reference vitest: 2 files, 28/28 passed. Reference tsc: 0 errors.
Comparison note: JSON has one number type. An integral double above 2^53 is printed by JavaScript as an integer
literal and by Python as a float literal, so numbers are compared as IEEE doubles.

## Telegram additions
1. Telegram rendering: verdict and score, plain-English summary, valuation, exit check for your sell / 5% whale /
   20% insider dump, 12-month unlock line, tips, technical breakdown. Label-safe: no @ mentions and no clickable links.
2. Named fields, preset + overrides, and 8 positional numbers. k/m/b/t suffixes are a Telegram convenience on top of
   the web parseNumber.
3. Secret Guard = the shared Telegram guard copied unchanged from Poison Radar (web STOP guard plus WIF, base64
   64-byte keypairs, JSON keypair objects, xprv family, PEM, nsec1, labelled/embedded secrets, comma seed lists,
   secrets hidden inside link paths).

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secrets are refused before any logging, never echoed or logged (recent.jsonl redaction hook in bot.py), and the
  pasted message is deleted when the bot has permission. Valid public mints, wallets and explorer links are not secrets.
- If the guard itself fails, it fails closed.

## Layout
- `tlab/`: Tokenomics Lab logic ported from the web app, plus Telegram input parsing, rendering and Secret Guard
- `tests/`: `python3 -m unittest discover -s tests -v`; `python3 tests/parity_cases.py` (runs the reference
  TypeScript with vite-node)
- `telegram_integration/`: tokenomics_lab_tg.py, test_tokenomics_lab_tg.py, modified/ bot.py, free_tools_menu.py,
  config.json, tokenomics_lab_tg.py
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/tokenomics-lab-20261225/`)
- Config: config.json -> "tokenomics_lab": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Live: public.
  Mode is read on each command, so it can be changed without a restart.
