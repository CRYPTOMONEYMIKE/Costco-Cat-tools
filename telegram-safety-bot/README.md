# Costco Cat Telegram Safety Bot 🐱🛡️

The free safety bot that runs in the Costco Cat ($CCAT) Telegram group. It checks tokens, wallets, links and transactions, and teaches people how to spot scams. 🔎🐾

**Source snapshot:** the live bot as wired through Phase 15.2, from the verified release `phase15_2_patched_wired_2026-12-20.zip`.
That release includes Phase 11A (lookalike v2 in `/link`), Phase 11B `/presign`, Phase 11C `/drain`, Phase 12A `/admincheck`, `/scamcheck`, `/sendcheck`, and Phase 12B `/sweeper`, `/approvals`, all wired directly into the bot. ✅

**Tests:** 23 suites, **2,092/2,092 checks passing**, zero failures.

Phase 15.1 fixes: `/airdrop` RDAP domain-age lookup now follows the `rdap.org` redirect only to registry RDAP servers listed in the IANA bootstrap (full SSRF checks kept), unofficial hosts are defanged in `/airdrop` and `/bridge` replies, `?`/`#` no longer pollute host parsing, and `jupiter` is recognised by `/bridge`.

Phase 15.2 fix (Kepler #2 [B1-1]): `/bridge <name>` replies for bridges whose display name ends in "Bridge" (`jupiter`, `debridge`, `superbridge`, `arbitrum`, `optimism`) are no longer cut down to the header line. `phase15/bridge.py` now builds the header first and then appends the Plain English text, `Verified Domain(s)`, and the NFA footer. Regression tests cover every `BRIDGE_KEYWORDS` key.

The test runner creates `config.json` from `config.example.json` and unpacks the blocklist `.gz` automatically if they are missing, so tests pass on a fresh checkout.

## Commands added in Phases 11B to 12B

| Command | What it does |
|---|---|
| `/presign <unsigned tx>` | Before-you-sign decoder: flags account takeovers, token approvals, authority changes and account closes before you sign |
| `/drain <public wallet>` | Post-drain tracer: follows outbound SOL/token transfers 1 to 2 hops and labels known exchange wallets |
| `/admincheck <name or @handle>` | Catches lookalike letters, hidden characters and fake admin/support names |
| `/scamcheck <pasted text>` | Scores a pasted DM, email or post 0 to 100 for scam lures and defangs links |
| `/sendcheck <address>` or `/sendcheck <a> vs <b>` | Checks what an address is before you send, and highlights lookalike address swaps |
| `/sweeper <0xWallet>` | Checks Ethereum, Base, BSC and Arbitrum for EIP-7702 delegations that can sweep a wallet |
| `/approvals <0xWallet> [chain]` | Read-only list of open token/NFT approvals, flagging unlimited and risky spenders |

## Setup

1. Python 3.10+ only. No pip packages needed (standard library only). 🐍
2. Unpack the local phishing/drainer blocklist (shipped compressed to keep the repo small):
   ```bash
   gunzip -k job2a_phishing_drainer_domains.json.gz
   ```
3. Copy the example config and put your own group chat ID in `chat_id` (the example uses `0`):
   ```bash
   cp config.example.json config.json
   ```
4. Put the bot token in the environment. Never put it in a file in this repo. 🔐
   ```bash
   export TELEGRAM_BOT_TOKEN="..."
   python3 bot.py
   ```

## Tests

```bash
cp config.example.json config.json
gunzip -k job2a_phishing_drainer_domains.json.gz
python3 test_phase7_suites_unittest.py          # runs all 23 suites (config + blocklist prepared automatically)
python3 -m unittest predict_bot.test_predict_bot
python3 -m unittest discover -s phase11bc/tests -t phase11bc
python3 -m unittest discover -s phase12a/tests -t .
python3 -m unittest discover -s phase12b/tests -t .
```

## What's inside

- `bot.py`, `features.py`, `tg.py`, `watch_bot.py`: bot core, commands and the Watch Bot.
- `safety_tools.py` + `phase*_tools.py` / `phase*_cards.py`: the safety commands (`/check`, `/wallet`, `/link`, `/dev`, `/bundle`, `/tx`, `/wrapped`, `/socials`, and more).
- `lookalike_v2.py`: fake-site / lookalike domain detection.
- `phase11bc/`, `phase12a/`, `phase12b/`: the `/presign`, `/drain`, `/admincheck`, `/scamcheck`, `/sendcheck`, `/sweeper` and `/approvals` modules, with their own tests.
- `market_safety_board/`, `evm_safety_scanner/`, `weekly_safety_recap/`: `/pegs`, `/funding`, `/fees`, `/evm`, weekly recap drafts.
- `class/lessons.json`, `safety_quiz/bank.json`: Crypto Class lessons and the Safety Quiz.
- `predict_bot/`: community prediction contest bot.
- `kepler2_original/`: the original standalone Phase 10A/10B packages.
- `phase12_wiring_*.diff`: the exact wiring changes for Phase 12.

## Safety

Read-only tools. They never ask for a seed phrase or private key. 🚫🗝️
Education only. Not financial advice. Not affiliated with Costco Wholesale.
