# Costco Cat Safety Hub (safety-hub, Telegram v1, Dec 25 2026)

Read-only, local-only safety router. Paste a Solana CA, a 0x wallet, a $TICKER, or a suspicious crypto URL / domain.
The hub detects the shape locally and routes to the matching check:
- Solana mint or wallet -> 15-Second Rug-Check Scorecard (/rugscore; /walletradar if it is a wallet)
- Official Costco Cat contract -> Copycat check + Rug-Check Scorecard (/copycat)
- EVM 0x wallet -> Wallet Radar (/walletradar)
- $TICKER -> Copycat & Serial-Rugger Radar (/copycat), CAUTION because tickers are not unique
- URL / domain -> Phishing Link & Fake Airdrop X-Ray (/linkxray), with the web app's local inspection: dangerous
  schemes, @ userinfo trick, HTTP, unusual ports, punycode, homoglyphs / mixed scripts, brand typosquats, raw /
  private / reserved IPs (incl. IPv6, IPv4-mapped, CGNAT), localhost, shorteners, claim/airdrop wording.
It never connects a wallet, never signs anything, never asks for keys and makes no network calls at all.

Ported from the Costco Cat Safety Hub web app (source in `reference/`, extracted from
`/workspace/costco_cat_tools/kepler2_reviews/dec22_source_zips/safety-hub-source-v2.zip`; identical to
`/tmp/kep441_scan/bundles/safety-hub`).

## Commands
- `/safetyhub` - how to use
- `/safetyhub <Solana CA | 0x wallet | $TICKER | link>` - detect + route (+ local link inspection for URLs)
- `/safetyhub demo` - demo list
- `/safetyhub demo phishing` - fictional lookalike Phantom claim URL (STOP, offline)
- `/safetyhub demo solana` - fictional Solana mint (offline)
- `/safetyhub demo evm` - fictional EVM wallet (offline)
- `/safetyhub tools` - the 5-tool launchpad with the matching group commands
- `/safetyhub checklist` - 30-second crypto safety checklist
- Alias: `/safetycheck`. Neither "safetyhub" nor "safetycheck" matches any existing bot command or moderation filter.
- `/tools` button: "🧭 Safety Hub (/safetyhub)" (callback `safetyhub:how`), shown while mode is public.

## Parity
4,354 case groups / 43,401 leaf values compared against the web TypeScript: base58 decode/encode and
pubkey/secret/WIF checks, the web STOP guard (BIP39 windows, 0x/bare 64-hex, JSON keypairs, WIF, base58 secrets,
explorer tx exemption), input detection and URL-shape detection, defanging, punycode decode, IPv4/IPv6 parsing and
classification, URL inspection (verdict, score, findings, technical lines, kid summary, defanged form), original
hostname / userinfo / registrable domain, Levenshtein, quick-check results and share summaries for every input kind
(with pinned clocks), share-card text layout (ellipsize / wrap, UTF-16 lengths), paste splicing, and UTC stamps.
0 mismatches. Reference vitest: 9 files, 52/52 passed. Reference tsc: 0 errors.

## Telegram additions
1. Telegram rendering: verdict + detected kind, defanged input, route, plain-English summary, checks, technical
   details, and a "Next step in this group" line pointing at the matching bot command. Label-safe: no @ mentions and
   no clickable links (links defanged, domains shown with [.]).
2. `/safetyhub tools` and `/safetyhub checklist` expose the web launchpad and checklist as text.
3. Secret Guard = the web STOP guard plus the shared Telegram guard (base64 64-byte keypairs, JSON keypair objects,
   WIF, xprv family, PEM, nsec1, labelled/embedded secrets, comma seed lists, secrets hidden inside link paths).
4. Explorer transaction links: the web guard lets a 64-hex transaction hash through inside a known explorer /tx/ link;
   the Telegram guard keeps that allowance only when the message is exactly one such link and nothing else in it is a
   secret. Note: the older shared phase9a log helper in bot.py still redacts any 64-hex run from recent.jsonl, so such
   links are stored redacted (safe, pre-existing behaviour); Safety Hub itself answers them normally.
5. No network: the hub is local-only, like the web app.

## Reference copy notes
- `reference/node_modules` is a symlink to the original bundle's node_modules and is excluded from releases.
- `reference/hooks/`: node resolver hook so the parity runner can import extensionless .ts imports.
- `shub/whatwg.py` is the Link X-Ray WHATWG URL parser, with two fixes found by parity: unbracketed IPv6 hosts and
  IPv6 zone identifiers are rejected, as WHATWG URL does.

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secrets are refused before any logging, never echoed or logged (recent.jsonl redaction hook in bot.py), and the
  pasted message is deleted when the bot has permission. Valid public mints, wallets and explorer links are not secrets.
- If the guard itself fails, it fails closed.

## Layout
- `shub/`: Safety Hub logic ported from the web app, plus Telegram input parsing, rendering and Secret Guard
- `tests/`: `python3 -m unittest discover -s tests -v` (parity runs the reference TypeScript with node)
- `telegram_integration/`: safety_hub_tg.py, test_safety_hub_tg.py, modified/ bot.py, free_tools_menu.py, config.json,
  safety_hub_tg.py
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/safety-hub-20261225/`)
- Config: config.json -> "safety_hub": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Live: public.
  Mode is read on each command, so it can be changed without a restart.
