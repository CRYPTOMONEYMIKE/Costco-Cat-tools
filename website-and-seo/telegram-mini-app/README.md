# Costco Cat ($CCAT) Telegram Mini App Wrapper

Clean, self-contained Telegram WebApp wrapper that brings the **Costco Cat Safety Lab** and **Safety Escape Room** directly inside Telegram.

## Files
- `index.html` — Telegram WebApp wrapper using Telegram's official `telegram-web-app.js` SDK (`WebApp.ready()`, `WebApp.expand()`, theme sync, Safety Lab / Escape Room tabs, and safe fallback link).
- `manifest.json` — Configuration manifest with the `SAFETY_LAB_URL` placeholder for hosted project `bc-171a423c-d12b-5fb4-b328-f30d99cd2e20`.
- `bot_wiring_guide.md` — Step-by-step instructions to connect the Mini App in BotFather and add a `web_app` button in `bot.py`.

## Quick Setup (Once Mike Hits Publish)
1. Publish hosted Safety Lab project `bc-171a423c-d12b-5fb4-b328-f30d99cd2e20` and copy its live `https://...` URL.
2. Replace `__SAFETY_LAB_URL__` in both `manifest.json` and `index.html` with that live HTTPS URL.
3. Host `index.html` on HTTPS (e.g. under `https://costcocat.com/miniapp/` or alongside the hosted Safety Lab).
4. Follow `bot_wiring_guide.md` to register the URL in BotFather and expose the launch button in the bot.

## Security & Safety Guarantees
- **Read-only:** never requests wallet connections, signatures, or seed phrases.
- **HTTPS-only:** refuses non-HTTPS target URLs and falls back cleanly to `https://costcocat.com`.
- **Sandboxed iframe:** uses explicit iframe `sandbox` attributes and `rel="noopener noreferrer"` on external links.

## Hosting & Security Notes (Kepler #2 review fix L4, Dec 19 2026)
- **Strict CSP:** index.html ships a Content-Security-Policy meta tag: only Telegram's telegram-web-app.js and inline script/style are allowed, frames must be https:, and no network connect-src.
- **Separate origin:** host this wrapper on a **different origin** than the hosted Safety Lab (SAFETY_LAB_URL). The iframe uses allow-scripts allow-same-origin; that combination is only safe when the framed page is cross-origin to the wrapper. If the wrapper and Safety Lab must share one origin, remove allow-same-origin from the iframe sandbox attribute.
- **Open in Browser:** a compact "Open in Browser" button now lives in the top bar, so it stays available even after the Safety Lab loads inside Telegram.
