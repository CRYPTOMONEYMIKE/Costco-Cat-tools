# Link X-Ray Telegram tool

Read-only phishing-link and fake-airdrop inspector for the Costco Cat Telegram group.

Commands: /linkxray and /checklink. Alias /link stays the older Link Check. /xray stays the web-tool shortcut. /phish was not used.

Ported from the Costco Cat Link X-Ray web app (copy at /workspace/tools/link-xray-reference-web/app). Parity: 553 checks, 0 mismatches, with the extra Telegram brand list turned off.

Telegram adds official-domain and lookalike checks for Tensor, DexScreener, Birdeye, Solscan, CoinGecko, Kraken, Discord, Telegram, X, and Costco Cat.

Answers defang inspected links (hxxps://example[.]com) and replace @ with [@]. bot.send disables link previews.

Live checks: DNS, RDAP age, pinned HEAD redirect trace, max 5 hops, private/loopback/link-local/metadata/reserved blocked, file:// and non-http(s) not fetched, no JavaScript. This computer's resolver maps public names into 198.18.0.0/15, so those proxy answers fall back to DNS-over-HTTPS and the DoH answers are still checked as public before connecting.

Config: config.json -> "link_xray": {"mode": "public", "user_cooldown_seconds": 20, "live": true}. Read on each command, no restart.

/tools text stays 3,889 chars / 3,916 UTF-16 units. The menu gets one inline button only.
