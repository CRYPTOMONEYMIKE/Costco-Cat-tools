# 🐱 Costco Cat Safety Lab (#6)

One free web page with the 5 Costco Cat safety tools, all read-only:
🕵️ Dev Detective · 👯 Copycat Checker · 🔗 Link Check · 👛 Wallet Health · 📦 Bundle X-Ray

- **Never asks to connect a wallet, sign anything, or type a seed phrase.** Only public addresses, links and CAs.
- **Free public APIs only** (RugCheck, Jupiter lite-api, DexScreener, GeckoTerminal, GoPlus, public Solana RPC). No Helius, no Birdeye.
- Reuses the live Telegram engines in /workspace/telegram/safety_tools.py (imported read-only). The engine's own cache is redirected to data/engine_cache.json, so nothing in /workspace/telegram is written.
- Python standard library only (plus requests, which the engine already uses). No new dependencies.
- Built Dec 19, 2026. **Not published anywhere yet**: putting it on costcocat.com needs Mike's 👍.

## Files
| Path | What it is |
|---|---|
| server.py | stdlib HTTP server: serves static/ and the JSON API |
| static/index.html, static/app.js, static/styles.css | mobile-friendly dashboard |
| test_safety_lab.py | automated tests (mocked + live read-only) |
| sample_outputs/ | live API responses, test results and browser screenshots |
| data/ | runtime cache/logs (safe to delete) |

## API
| Endpoint | Tool |
|---|---|
| GET /api/health | status, cache stats, limits |
| GET /api/dev?ca=<CA or $TICKER> | #1 Dev Detective + Token-2022 trap check |
| GET /api/twins?q=<CA or TICKER> | #2 Copycat Checker (official $CCAT EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH always pinned for CCAT queries) |
| GET /api/link?url=<URL> | #3 Link & Phishing Check |
| GET /api/wallet?addr=<PUBLIC KEY> | #4 Wallet Health Check |
| GET /api/bundle?ca=<CA or $TICKER> | #5 Launch Bundle X-Ray |

Every result has "summary" (plain English, first), then "details" (technical), plus level, icon, links, telegram_command, cached and checked_at_pt.
Errors are JSON: {"ok": false, "error": "..."} with 400 (bad input), 404 (not found), 422 (address is a token, not a wallet), 429 (rate limited), 502/503 (data source busy).
Only GET/HEAD/OPTIONS are allowed; POST/PUT/DELETE/PATCH return 405.

Protections:
- TTL cache: 5 minutes per identical query (X-Cache: HIT/MISS). Identical requests arriving at the same time share one upstream call. Errors are not cached.
- Per-IP token bucket: 20 requests/minute per IP (burst 20). Over the limit returns 429 with Retry-After. /api/health is not limited.
- CORS: allows https://www.costcocat.com and https://costcocat.com (change with SAFETY_LAB_ORIGINS, comma list, * allowed).
- Input checks: length limits, control characters, base58 + 32-byte address check, only http/https links, seed-phrase-looking input is refused and never echoed back. Token names are cleaned by the engine. Banned words are scrubbed from every response.
- Security headers: CSP (scripts only from self), nosniff, no-referrer; the page can be framed only by costcocat.com / Wix hosts (frame-ancestors).

Environment options: PORT (default 8787), HOST (default 127.0.0.1), SAFETY_LAB_CACHE_TTL (300), SAFETY_LAB_RATE (20), SAFETY_LAB_BURST, SAFETY_LAB_ORIGINS, SAFETY_LAB_TRUST_PROXY=1 (use the first X-Forwarded-For IP, only behind a trusted proxy/host), SAFETY_LAB_ENGINE (path to safety_tools.py), SAFETY_LAB_QUIET=1.

## Run locally
    cd /workspace/costco_cat_tools/safety_lab
    python3 server.py --port 8787          # open http://127.0.0.1:8787/
    python3 test_safety_lab.py             # full tests; SAFETY_LAB_SKIP_LIVE=1 for mocked only
    # stop with Ctrl+C

Shareable links: /?tool=bundle&q=<CA> (tool = dev, twins, link, wallet, bundle). The page reads tool and q on load and runs the check, and "Copy Share Link" copies the current one.

## Deploy behind a free HTTPS host
The stdlib server is fine behind a host's HTTPS proxy. Any free Python host works (for example Render free web service, Railway trial, Fly.io, PythonAnywhere):
1. Upload this folder plus safety_tools.py (and the config.json / redflags.py it reads) from /workspace/telegram.
2. Set SAFETY_LAB_ENGINE to wherever safety_tools.py was uploaded.
3. Start command: HOST=0.0.0.0 SAFETY_LAB_TRUST_PROXY=1 python3 server.py (most hosts pass the port in PORT).
4. Check https://<your-host>/api/health returns "ok": true.

Static-only hosts (GitHub Pages, Netlify, Cloudflare Pages) can host static/, but the API still needs the Python server somewhere. In that case add
<script>window.SAFETY_LAB_API = "https://<your-api-host>";<\/script> before app.js, and add the static site's origin to SAFETY_LAB_ORIGINS.

## Connect to costcocat.com (needs Mike's 👍 first; nothing has been published)
Easiest: a Wix Embed (Embed a Site / iframe) element on a new /safety-lab (or /tools) page pointing at https://<your-host>/?tool=dev. Set the iframe height to about 1400 px on mobile.
Or link to the hosted page from the costcocat.com menu and from the Telegram bot.
If the host blocks framing, remove the iframe and use a button link instead.
Each report already links back to @CostcopussycatCCAT_bot and the matching Costco Cat guides.

Footer shown on the page: Read-Only — Never Connect a Wallet • NFA • Not affiliated with Costco Wholesale
