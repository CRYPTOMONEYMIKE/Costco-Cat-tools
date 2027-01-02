# Costco Cat Poison Radar (poison-radar, Telegram v1, Dec 25 2026)

Address-poisoning history checker and before-you-paste address diff tool. 100% read-only: never connects a wallet,
never asks to sign, never wants a seed phrase.

- `/poisonradar <public Solana wallet>` scans the wallet's recent public history (last 40 transactions) for
  lookalike dust traps and dust spam. Verdict HIGH RISK / CAUTION / CLEAN, with a side-by-side "spot the spoof"
  character diff for each lookalike.
- `/poisonradar <expected address> <pasted address>` compares two addresses character by character (Solana or EVM
  0x, offline): EXACT MATCH / SPOOF ALERT / DIFFERENT ADDRESS / INVALID ADDRESS.
- Solscan / Solana Explorer / SolanaFM / Solana Beach account links (and Etherscan-family links for the diff) are
  accepted and parsed locally.

Ported from the Costco Cat Poison Radar web app (source in `reference/`, extracted from
`/workspace/costco_cat_tools/kepler2_reviews/dec22_source_zips/poison-radar-source-bundle.txt`; identical to
`/tmp/kep441_scan/bundles/poison-radar`).

## Commands
- `/poisonradar` - how to use
- `/poisonradar <public Solana wallet | explorer account link>` - live read-only history scan
- `/poisonradar <expected> <pasted>` - before-you-paste diff (also `diff a b`, `a vs b`, `a, b`)
- `/poisonradar demo` - demo list
- `/poisonradar demo poisoned` - built-in poisoned active wallet (HIGH RISK, 3 lookalikes, offline)
- `/poisonradar demo dust` - built-in dust-spammed wallet (CAUTION, 8 pings, offline)
- `/poisonradar demo clean` - built-in clean wallet (CLEAN, offline)
- `/poisonradar demo solana` / `demo evm` - before-you-paste spoof examples (offline)
- Alias: `/addrcheck`. Neither "poisonradar" nor "addrcheck" matches any existing bot command or moderation filter.
  The existing `/poison` Address Poisoning Check is unchanged.
- `/tools` button: "☠️ Poison Radar (/poisonradar)" (callback `poisonradar:how`), shown while mode is public.

## Parity
2,249 case groups / 80,398 leaf values compared against the web TypeScript: base58 decode/encode, address
normalization / chain detection, lookalike matching, dust thresholds, shortening, the web STOP guard, the
before-you-paste diff (verdicts, explanations, character cells), spoof pairs / dust floods / reports, jsonParsed
transaction parsing, demo wallets, RPC whitelist validation, rate limiting, and live scans against a mocked RPC.
0 mismatches. Reference vitest: 5 files, 26/26 passed. Reference tsc: 0 errors.
Comparison notes: JS `undefined` properties are dropped on both sides (the reference runner prints them as
"undef"); for a non-JSON RPC body the engine-specific JSON SyntaxError text is compared as one error class (both
sides raise RpcError code "network").

## Telegram additions
1. Telegram rendering: verdict, headline, wallet summary, spot-the-spoof diff lines (^ = matching start/end,
   x = different), scanned transfers, technical details. Label-safe: no @ mentions and no clickable links.
2. Two addresses in one message run the diff; one address runs the history scan.
3. Explorer account links are accepted (parsed locally, never fetched).
4. Secret Guard = the web STOP guard plus the shared Telegram guard (WIF, base64 64-byte keypairs, JSON keypair
   objects, xprv family, PEM, nsec1, labelled/embedded secrets, comma seed lists, secrets hidden inside link paths).
5. Two public addresses side by side: the web STOP guard strips whitespace before its base58 private-key check, so
   two public Solana addresses pasted together can decode as 64 bytes and look like a private key. Telegram treats
   exactly two tokens that are each a valid public address (or explorer link holding one) as public. A secret next
   to an address is still refused.
6. Live RPC: publicnode now rejects JSON-RPC batches with more than one getTransaction call ("Maximum number of
   'getTransaction' calls in a batch request is 1"). The live transport falls back to the same read-only
   getTransaction calls one at a time, in the same order. Only https://solana-rpc.publicnode.com is contacted, and
   only with getSignaturesForAddress / getTransaction. Injected transports (tests, parity) keep the web batch flow.

## /tools length
Before and after: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). The button adds no text. Checked by test.

## Safety
- Secrets are refused before any logging or network call, never echoed or logged (recent.jsonl redaction hook in
  bot.py), and the pasted message is deleted when the bot has permission. Valid public wallets and explorer account
  links are not secrets.
- If the guard itself fails, it fails closed.

## Layout
- `pradar/`: Poison Radar logic ported from the web app, plus Telegram input parsing, rendering and Secret Guard
- `tests/`: `python3 -m unittest discover -s tests -v`; `python3 tests/parity_cases.py` (runs the reference
  TypeScript with vite-node)
- `telegram_integration/`: poison_radar_tg.py, test_poison_radar_tg.py, modified/ bot.py, free_tools_menu.py,
  config.json, poison_radar_tg.py
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/poison-radar-20261225/`)
- Config: config.json -> "poison_radar": {"mode": "off|admins|public", "user_cooldown_seconds": 20}. Live: public.
  Mode is read on each command, so it can be changed without a restart.
