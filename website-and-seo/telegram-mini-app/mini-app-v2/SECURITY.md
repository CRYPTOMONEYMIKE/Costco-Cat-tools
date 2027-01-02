# Security review

This is a public Telegram Mini App. Telegram `initData` is the access check for API routes once `TELEGRAM_BOT_TOKEN` is set.

## Checks

- **No secrets in the client.** The bot token is read only from `process.env.TELEGRAM_BOT_TOKEN` on the server. It is never sent to the browser, logged, or prefixed with `NEXT_PUBLIC_`.
- **Telegram initData validation.** The server rebuilds the data-check string, verifies HMAC-SHA256 with the bot token, uses a timing-safe compare, and rejects stale or future `auth_date` values.
- **Input validation on CA.** Token lookup accepts a Solana base58 address or a `dexscreener.com/solana/...` link only. Other hosts, chains, and schemes are rejected. The server never fetches a visitor-supplied URL. If DexScreener has no pair, the server reads that mint from public Solana RPC only.
- **SSRF allowlist.** Outbound fetches are limited to known public data hosts. Redirects are followed manually, re-checked against the allowlist, and capped at 3 hops. Response bodies are capped at 2 MB.
- **Farside fetch fallback.** If Node is challenged by Cloudflare, the server may retry the two hardcoded Farside URLs through Python with a minimal environment. Visitor input never reaches that helper.
- **Rate limiting.** API routes use a proxy single-IP header or the rightmost forwarded hop, cap stored buckets, prune periodically, and also limit by Telegram user id after initData is verified.
- **Preview mode.** If `TELEGRAM_BOT_TOKEN` is unset, APIs return 503 unless the process is not production and `ALLOW_PREVIEW_MODE=1`.
- **Holder proof.** Challenges bind the app domain and Telegram user id, require the canonical message, reject replayed nonces, and keep the Holder badge on a signed server entitlement.
- **XSS.** UI renders text, not HTML. Red Flag links must be `https`.
- **Wallet safety.** Holder checks are read-only RPC balance lookups. The app may ask Phantom to sign a message. It never asks to sign or send a transaction.
- **Source failures.** Failed public APIs return `Source unavailable` instead of invented numbers.
- **ETF honesty.** Incomplete newest Farside rows are skipped. If fund cells do not add up to Total, the total is `unknown`.
- **Fear & Greed honesty.** Stale or future-dated prints are never labeled Today.

## Residual risk

- In-memory rate limits and caches reset when the server restarts.
- Production refuses API traffic when `TELEGRAM_BOT_TOKEN` is unset.
- Public Solana RPC endpoints can rate-limit. The holder check then shows source unavailable.
- Farside is behind Cloudflare. If the host is challenged, ETF flows show source unavailable.
