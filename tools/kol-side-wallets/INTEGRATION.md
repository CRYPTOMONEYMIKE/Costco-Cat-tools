# Integration note: KOL Side-Wallet Finder in /tools (not done)

This module is standalone. Nothing in /workspace/telegram was changed and nothing was deployed.

Suggested later wiring, once the bot worker is free and Kepler #2 has reviewed this module:

1. Copy the kolside/ and data/ directories next to the bot, the same way other tools ship their package. data/sources/ is provenance only and is not needed at runtime. Give the bot a writable cache directory through KOL_SIDE_WALLETS_CACHE or check.run(..., cache_dir=...); the default is history_cache/ beside kolside/.
2. Add kol_side_wallets_tg.py with a /sidewallets <handle | wallet> command (alias /kolwallets). Call kolside.check.run(text) in a worker thread, because a lookup can take up to 30 seconds, then reply with kolside.render.render_telegram(result). This returns plain text of at most 4,000 UTF-16 units and always keeps the disclaimer. Send it with parse_mode disabled (no Markdown or HTML parsing), because handles can contain underscores. Optionally disable link previews.
3. Before calling run, check the raw message with kolside.inputs.parse_input. If it returns kind secret, reply with the STOP message, delete the pasted message when possible, and do not log it.
4. Config: {"kol_side_wallets": {"mode": "off|admins|public", "user_cooldown_seconds": 30, "daily_cap": 100}}. Start at admins-only.
5. Required global limit: run only 1 lookup at a time across the whole bot, and enforce a daily cap for all users combined (suggested default: 100 lookups per Pacific Time day). If another lookup is running or the daily cap is reached, reply that the user should try later; do not start another lookup. Each lookup can use up to 700 public RPC calls (normally about 300 or fewer, and very few when cached). These public nodes are shared with other tools such as Wallet Age. After a timeout, a cancelled daemon thread can keep an in-flight request open for up to about 5 seconds; keep the global lock for 5 seconds after a timed-out lookup before allowing another.
6. /tools button: "KOL Side Wallets (/sidewallets)". Check the /tools text stays under 4,096 UTF-16 units.
7. Keep the wording as is: leads, not proof of ownership, with the transaction links shown.
8. Add a "Show hidden tokens" button and a /sidewallets_all <handle | wallet> command that call check.run(text, show_spam=True). Both must use the same permission checks and limits.
9. Run the module tests and /workspace/tools/code_check.py again after wiring, then send the build to Kepler #2 for review.

## Before opening it to everyone
Kepler #2 approved v2 for admins-only use once its four Medium issues are fixed. It did not give a separate reason for restricting access. The practical concerns are the shared public RPC load and the fact that third-party caller attributions and transfer links are leads, not proof that one person owns both wallets.

Before switching to public mode: run the admins-only version in the bot and confirm the global limit, cooldown, daily cap, plain-text replies and secret-message deletion work there; monitor public RPC rate limits; and have Kepler #2 review the integrated version. Keep it admins-only until Mike approves public access.
