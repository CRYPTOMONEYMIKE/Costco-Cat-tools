# Costco Cat Stablecoin Peg Check (stable-peg v1, Dec 25 2026)

"Is my dollar coin still worth $1?" Pick a stablecoin on Solana (USDC, USDT, PYUSD, USDS, USDG, USD1, USDe,
FDUSD, USDH, EURC, USDY) and the tool shows:
- its live price vs $1 and a plain verdict: "USDC is $0.9998, on peg, normal", "a little below $1",
  "Warning: trading X% below $1", or "BIG WARNING ... depeg"
- other Solana tokens that use the same ticker (copies / lookalikes), with their mint, price, liquidity and
  whether Jupiter marks them verified, so beginners can tell the real coin from copies
- a thin-liquidity note when a coin has under $100K liquidity (it can LOOK off peg just from few trades)
- with no name: all the main stablecoins at a glance

Special cases:
- EURC tracks 1 euro, not $1, so it is compared with the euro's dollar value (ECB rate via Frankfurter).
- USDY is a yield token meant to grow above $1, so it is labelled that way instead of "above peg".
- A mint that uses a known stablecoin ticker but is not the real mint gets "NOT the real USDC" plus the real mint;
  if it is also nowhere near $1 it is called a copycat token rather than a "depeg".
- An unknown mint / ticker is checked too, and is labelled "not a known stablecoin" when its price is not near $1.

Status bands (distance from the peg): within 0.5% = on peg; 0.5-1% = a little off; 1-3% = warning; over 3% = depeg.

Lesson: "stable" means it tries to stay at $1, not that it always does.

## Data
Free public endpoints only, no keys, no paid APIs. https only, fixed host allow-list, redirects refused,
8 s timeout, 20 s body deadline, 4 MB cap, 60 s in-memory cache.
- Jupiter lite API: `price/v3` (Solana market price + liquidity) and `tokens/v2/search` (token info + same-ticker copies)
- DefiLlama `stablecoins.llama.fi/stablecoins?includePrices=true` (cross-check price, backing type, Solana supply);
  used as the price fallback if Jupiter is down
- Frankfurter `api.frankfurter.dev` EUR/USD rate (EURC only)
If every source fails the answer is "Couldn't get live prices right now. Please try again shortly."

## Layout
- `speg/coins.py`: known Solana stablecoins and their canonical mints
- `speg/net.py`: allow-listed read-only HTTP JSON client with timeouts, size cap, cache
- `speg/check.py`: input parsing, peg evaluation, copies, overview; API `check(text, copies=True)`, `overview()`
- `speg/fmt.py`: plain-English, label-safe output (kid-simple summary on top, technical details below)
- `cli.py`: `python3 cli.py`, `python3 cli.py USDC`, `python3 cli.py <mint>`, `--json`, `--simple`, `--no-copies`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline, fake data sources)

## Telegram
- `/workspace/telegram/stable_peg_tg.py`: `/peg [ticker or mint]`, alias `/stablepeg`; bare `/peg` = overview
- `/tools` menu button: "💵 Stablecoin Peg (/peg)" (callback `peg:how`), shown while public
- Hooks in `bot.py` (import, command dispatch, callback, and a moderation exemption so a mint pasted after
  /peg is answered instead of treated as an off-topic address) and `free_tools_menu.py`
- Config `config.json -> stable_peg.mode` = off | admins | public (live, no restart). `copies` true/false.
- Test: `cd /workspace/telegram && python3 test_stable_peg_tg.py`
- Backups of the files before the change: `/workspace/change-backups/stable-peg-20261225/`
