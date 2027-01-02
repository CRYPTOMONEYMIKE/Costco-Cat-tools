# Costco Cat Organic Volume & Wash-Trade X-Ray (volume-xray, Telegram v1, Dec 25 2026)

A member types `/vol <token mint or ticker>` (aliases `/volxray`, `/wash`) and gets a read-only check of whether a
token's trading volume looks real (organic) or fake (wash-traded by bots).

What it checks: the last 300 trades of the token's top pool (DexScreener picks the pool, GeckoTerminal supplies the
trades) through 6 weighted checks:
1. Unique traders vs trade count (22%)
2. Top wallet concentration, by trades and by USD volume (18%)
3. Ping-pong / round-trip wash loops: same wallet buys and sells a similar size within 5 minutes (22%)
4. Repeated identical trade sizes (16%)
5. Buy/sell imbalance and cadence, including one-sided "honeypot" tapes and robotic 50/50 drumbeats (10%)
6. 24h volume vs liquidity (12%)

Organic Score 0-100: >= 72 ORGANIC VOLUME, >= 42 MIXED / WATCH CLOSELY, otherwise LIKELY WASH-TRADED. Under 8 trades
is NOT ENOUGH TRADES YET. The reply shows the verdict, a plain-English explanation, market stats, each check, the
busiest wallets, and any robotic size spike.

Inputs: Solana mint, pool address (falls back to a pool lookup), DexScreener / Solscan / Birdeye / GeckoTerminal /
pump.fun links, EVM token contracts, or a ticker (Jupiter token search, verified tokens first; DexScreener search by
24h volume as fallback; other tokens with the same ticker are listed). Demo tapes: `/vol demo wash`,
`/vol demo mixed`, `/vol demo organic`.

Ported to Python from the volume-xray web v2 source (`web_src_v2/`), which Kepler #2 APPROVED / signed off to ship on
Dec 23 2026. The web app itself was not changed or published by this build (one smoke-test line was changed to a
literal text match to clear a Semgrep warning).

## Kepler #2 notes and how this build handles them
- v1 blocker 1 (JUP, WIF, USDC flagged MIXED): v2 deep-liquidity and round-size softening ported exactly. Live on
  Dec 25 2026: JUP 87, BONK ~89, WIF 81, USDC 85, SOL 83, all ORGANIC; the wash-loop demo still scores 8 (WASH).
- v1 blocker 2 (stale-scan race) and web-only items (CSP, OG image, accessibility, proxy routes, UI state): not
  applicable to Telegram; each Telegram request builds its own result.
- v1 should-fix 3 (top-3 copy said 4 wallets): kept fixed.
- v1 should-fix 4 (top-wallet volume share ranked by trades): kept fixed, with a test.
- v1 should-fix 5 (organic text false claims): kept fixed; thin buy-only tapes -> insufficient, < 20 trades -> not organic.
- v1 should-fix 6 (histogram spike threshold 40): kept; Healthy Organic demo has 0 spikes.
- v1 should-fix 10 (limited tape banner): shown when fewer than 25 trades came back.
- v1 should-fix 11 (upstream HTML treated as JSON): responses must have a JSON content type, size-capped while reading.
- v2 optional polish: single-bin identical-size histogram only marks a spike at >= 40 trades.
- v1 nice-to-have: trades sorted oldest-first before taking the last 300, with a test.
- Telegram additions: ticker lookup that prefers the Jupiter-verified token (a plain liquidity ranking picked a
  copycat BONK pool with $1.7M listed liquidity and $0.52 of 24h volume), pool-address fallback, and a stronger secret
  guard (64-hex, 0x 32-byte, PEM, xprv, nsec1, prefixed / prose / 13-word phrases, quoted-number keypairs, secrets
  hidden inside links).

## Safety
- Public token addresses / tickers only. Secrets are refused before any network call, never echoed, never logged; in
  Telegram the pasted message is deleted when possible.
- Read-only public GET requests to api.dexscreener.com, api.geckoterminal.com and lite-api.jup.ag. https only, fixed
  host allow-list, redirects refused, timeouts and size caps. No keys, no wallet connection.
- If a data source is down the reply says so and gives no verdict; if the trades feed is down the verdict is
  NOT ENOUGH TRADES YET, never a wash accusation.
- Output is label-safe (no @ mentions, no links); token names/symbols from APIs are cleaned.

## Layout
- `vx/`: guard, base58, parse, net, lookup, detectors, soften, score, explain, scenarios, fmt, render
- `cli.py`: `python3 cli.py [mint | ticker | demo wash|mixed|organic] [--json]`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline, fixtures from Dec 25 2026)
- `telegram_integration/`: volume_xray_tg.py, test_volume_xray_tg.py, modified bot.py / free_tools_menu.py / config section
- `backups_before_change/`: bot files before the change (`/workspace/change-backups/volume-xray-20261225/`)

## Telegram
- `/workspace/telegram/volume_xray_tg.py`: `/vol [mint or ticker]`, aliases `/volxray`, `/wash`
- `/tools` menu button: "🔬 Volume X-Ray (/vol)" (callback `volxray:how`), shown while public
- Config `config.json -> volume_xray.mode` = off | admins | public (live, no restart). Shipped as public.
- Test: `cd /workspace/telegram && python3 test_volume_xray_tg.py`
