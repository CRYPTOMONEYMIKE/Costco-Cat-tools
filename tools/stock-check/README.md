# Costco Cat Tokenized Stock Check (stock-check, Telegram v1, Dec 25 2026)

"Is this tokenized stock real?" A member types `/stock TSLAx` (or `$NVDAx`, `TSLA`, or a mint address) and the bot
shows the verified issuer mint (xStocks / Backpack Securities) and lists the unverified tokens that use the same
ticker, including lookalikes with hidden or look-alike Unicode characters. With a mint, it says whether that exact
mint is the verified issuer token or a copy, shows the on-chain controls, and points to the real issuer mint.

Based on the Wave 5 research pick "stock-check" (Dec 23 2026) and the approved stock-check web app logic
(known-issuer list, verified = Jupiter verified + xstocks/stocks/rwa/equities tag or the dated known-issuer list).
The web app itself was not changed or published by this build.

## Why this one
- Telegram already has /sandwich and /locks, which cover the sandwich-check and unlock-watch ideas.
- Tokenized stocks are a fast-growing Solana category, and copies reuse the same ticker and name
  (live today: TSLAx has 6 unverified copies, NVDAx has 16).
- Nothing in the Telegram bot answered "is this tokenized stock the real mint?" before this build.
- Next candidates: honest-bags (paper value vs real exit value), program-guard, lst-peg, stake-check.

## Behaviour notes
- A bare stock ticker such as `TSLA` also searches `TSLAx`. Copies are matched against the x ticker, and a verified
  issuer token with the bare ticker (Backpack Securities "TSLA") is listed as a real issuer token too.
- Issuer controls (mint, freeze, pause, permanent delegate, transfer hook) on a verified issuer token are explained
  as expected, never as a danger sign. On an unverified copy, switched-on controls are called out.
- If Jupiter search is down, the dated known-issuer list still gives the real mint for 8 major xStocks.
- Crude token names are shown as [name hidden].

## Safety
- Ticker or mint only. Seed phrases, base58/hex private keys and JSON keypair files are refused before any network
  call, never echoed back, and never logged. In Telegram the pasted message is deleted when possible.
- Read-only: Jupiter lite token search (GET) and public Solana RPC getAccountInfo (POST). https only, fixed host
  allow-list (lite-api.jup.ag, solana-rpc.publicnode.com, solana.api.pocket.network), redirects refused, timeouts,
  size cap, 60 s cache. No keys.
- Output is label-safe for Telegram (no @ mentions, no links, dots shown as [.], odd characters as [U+XXXX]).

## Layout
- `sc/guard.py` input guard; `sc/issuers.py` known-issuer list; `sc/net.py` allow-listed client
- `sc/check.py` classification; `sc/fmt.py` CLI/Telegram rendering
- `cli.py`: `python3 cli.py TSLAx [--json] [--simple]`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline, saved samples in `samples/`)
- `telegram_integration/`: `stock_check_tg.py`, `test_stock_check_tg.py`, and the modified bot.py, free_tools_menu.py

## Telegram
- `/workspace/telegram/stock_check_tg.py`: `/stock <ticker or mint>`, alias `/stockcheck`
- `/tools` menu button: "📈 Tokenized Stock Check (/stock)" (callback `stock:how`), shown while public
- Config `config.json -> stock_check.mode` = off | admins | public (live, no restart). Shipped as public.
- Test: `cd /workspace/telegram && python3 test_stock_check_tg.py`
- Backups of the files before the change: `/workspace/change-backups/stock-check-20261225/`
