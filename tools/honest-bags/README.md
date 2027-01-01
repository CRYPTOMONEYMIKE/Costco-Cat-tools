# Costco Cat Honest Bags (honest-bags, Telegram v1, Dec 25 2026)

"Your wallet says $X on paper. How much could you really walk away with if you sold?"
A member types `/bags <public wallet>` (aliases `/honestbags`, `/realvalue`; a Solscan wallet link works too) and the bot
shows the wallet's **paper value** vs **real exit value** from live Jupiter sell quotes into SOL, the gap, and a label for
each coin: Cash (SOL/USDC/USDT), Easy Exit (under 3%), Costly Exit (3-15%), Trapped (over 15%, dead pool, or no sell route).

Ported to Python from the honest-bags web app v2 source bundle (`web_src_v2/`), which Kepler #2 APPROVED on Dec 23 2026.
The web app itself was not changed or published by this build.

## Kepler #2 review notes and how this build handles them
v1 review (Dec 23 2026, CHANGES REQUESTED: 3 must-fix, 4 should-fix, 2 polish). v2 fixed all of them and was APPROVED.
- Must-fix 1, stale scan race: each Telegram scan keeps all state in local variables; nothing shared is overwritten by a
  newer or older request. Covered by a concurrent-scan unit test.
- Must-fix 2, 64-hex / 0x 32-byte seeds slipped past the guard: refused, plus PEM, xprv, nsec1 (unit + Telegram tests).
- Must-fix 3, priceImpactPct "0" hid heavy-loss bags as Easy Exit: label uses max(Jupiter impact, paper-vs-exit drop).
- Should-fix 4, round-trip CAD mismatch: not applicable (Telegram build is USD only and has no round-trip command).
- Should-fix 5, SOL mint round-trip message: not applicable (no round-trip). Solscan /account/, /address/ and /token/ links parse.
- Should-fix 6, missing timeouts: every request has a 9 s timeout (quotes 7 s), plus a 20 s body deadline and a 75 s scan budget.
- Should-fix 7, blob URL revoke; polish 8 og.jpg; polish 9 CSP frame-ancestors: web-only, not applicable.
- v2 approval optional note (SOL mint + CAD round-trip double conversion): not applicable, no round-trip / CAD in Telegram.

## Changes found while building (Dec 25 2026)
- The web v2 RPC hosts no longer serve getTokenAccountsByOwner without a token (pocket: "excluded from account secondary
  indexes"; publicnode: "Indexed requests require a personal token"). Token accounts are read from
  api.mainnet-beta.solana.com, with pocket as fallback. A failed read says "Couldn't read this wallet right now" and is
  never shown as an empty $0 wallet.
- DexScreener's deepest JitoSOL pool reported priceUsd $799,536 (real about $80), which made a healthy bag look Trapped.
  Paper prices now cross-check DexScreener against Jupiter price v3; if they differ by more than 3x, Jupiter's price is used.
- Wrapped SOL token accounts are labelled "SOL (wrapped)" so they are not confused with the native SOL balance.

## Safety
- Public wallet address only. Seed phrases (incl. numbered), base58 / 64-hex / 128-hex private keys, JSON keypair files,
  PEM / xprv / nsec1 are refused before any network call, never echoed, never logged. In Telegram the pasted message is
  deleted when possible.
- Read-only: RPC getBalance + getTokenAccountsByOwner, price GETs, Jupiter quote GET (price quote only, no swap, no signing).
  https only, fixed host allow-list, redirects refused, size caps, short caches. No keys.
- Output is label-safe (no @ mentions, no links, dots shown as [.]); crude token names shown as [name hidden].

## Layout
- `hb/guard.py` input guard; `hb/net.py` allow-listed client, RPC failover, prices, quotes
- `hb/mathx.py` labels/summary; `hb/scan.py` wallet scan; `hb/fmt.py` rendering
- `cli.py`: `python3 cli.py <public wallet> [--json]`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline)
- `telegram_integration/`: honest_bags_tg.py, test_honest_bags_tg.py, modified bot.py, free_tools_menu.py, config section
- `web_src_v2/`: approved web v2 source (reference)

## Telegram
- `/workspace/telegram/honest_bags_tg.py`: `/bags <public wallet>`, aliases `/honestbags`, `/realvalue`
- `/tools` menu button: "🎒 Honest Bags (/bags)" (callback `bags:how`), shown while public
- Config `config.json -> honest_bags.mode` = off | admins | public (live, no restart). Shipped as public.
- Test: `cd /workspace/telegram && python3 test_honest_bags_tg.py`
- Backups of the files before the change: `/workspace/change-backups/honest-bags-20261225/`
