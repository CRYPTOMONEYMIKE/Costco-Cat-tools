# Bot Wiring Guide — Costco Cat Safety Lab Mini App

Follow these steps once Mike hits **Publish** on Safety Lab project `bc-171a423c-d12b-5fb4-b328-f30d99cd2e20`:

## Step 1: Configure `SAFETY_LAB_URL`
Replace `__SAFETY_LAB_URL__` in:
- `/workspace/costco_cat_tools/telegram_mini_app/manifest.json`
- `/workspace/costco_cat_tools/telegram_mini_app/index.html`

Example:
```json
"SAFETY_LAB_URL": "https://safety.costcocat.com"
```

## Step 2: Register the Mini App in BotFather
1. Open **@BotFather** in Telegram.
2. Send `/mybots` → select the Costco Cat bot → **Bot Settings** → **Menu Button** → **Configure Menu Button**.
3. Set the URL to your hosted `index.html` HTTPS URL (e.g. `https://costcocat.com/miniapp/`).
4. Set the button label to: `🛡️ Safety Lab`.
5. Optional: send `/newapp` to create a direct deep link (`t.me/<bot_username>/safetylab`).

## Step 3: Add a `web_app` Inline Button in `bot.py` / `watch_bot.py`
Telegram allows launching a Mini App from any private DM inline keyboard button:

```python
reply_markup = {
    "inline_keyboard": [
        [
            {
                "text": "🛡️ Open Safety Lab",
                "web_app": {"url": "https://costcocat.com/miniapp/"}
            },
            {
                "text": "🚪 Escape Room",
                "web_app": {"url": "https://costcocat.com/miniapp/#escape-room"}
            }
        ]
    ]
}
```

## Step 4: Test Checklist
- Open the bot in private DM on mobile & desktop Telegram.
- Tap **🛡️ Safety Lab** → confirm `WebApp.ready()` and `WebApp.expand()` open full-height with Telegram theme colors.
- Switch between **Safety Lab** and **Escape Room** tabs.
- Verify the **Open in Browser** fallback link works via `WebApp.openLink`.

## Step 5: Hosting origin & sandbox (Kepler #2 review fix L4)
- Host index.html on a **separate origin** from the published Safety Lab URL (for example wrapper on https://mini.costcocat.com/ and Safety Lab on its own published host).
- If both must live on the same origin, edit the iframe in index.html and remove allow-same-origin from sandbox so the framed page cannot reach the wrapper's origin.
- Keep the CSP meta tag in index.html. If you add a new script or API host later, update the CSP deliberately.
