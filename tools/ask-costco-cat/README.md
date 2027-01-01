# Ask Costco Cat (Reputation Engine Phase 2)

Plain-language questions answered only from the Costco Cat Receipts Ledger. Read-only. No network calls and no language model.
If the ledger has no record, the answer says so. A missing record does not mean safe or unsafe.

## Telegram
- `/ask <question>` (alias `/askccat`)
- `/tools` button: Ask Costco Cat (/ask)
- Config: `config.json` -> `ask_costco_cat.mode` = off | admins | public (live: public)

Examples:
- `/ask is belemradio reliable?`
- `/ask what happened to $PQC`
- `/ask who are the riskiest callers?`
- `/ask receipts of the day`
- `/ask how many calls are logged?`

## Safety
- Seed phrases, hex private keys, base58 private keys and keypair JSON are refused and never echoed.
- Label-safe: no @ mentions, contract addresses truncated, no buy/DEX links, NFA footer.
- `/ask` skips link/address moderation so a member can paste a contract address or X link to ask about it.

## Pages
`exports/seo/ask.html` and `ask.md` are local drafts for costcocat.com. They are not published.
They list the 25 caller pages and 40 token pages already exported by the Receipts Ledger.

## Tests
    python3 -m unittest discover -s tests -v
    python3 /workspace/telegram/test_ask_costco_cat_tg.py
