# Costco Cat X CA History & Deleted-Receipt Tracker ("CA Receipt Vault") - Phase 1

Built Dec 24 2026 after Mike approved "Yes start building". Read-only research aid. NFA.

## What it does
- Archives X posts that contain contract addresses (Solana base58, EVM `0x...`, pump.fun / DexScreener / Solscan / Birdeye links).
- Grades each token with DexScreener (`/latest/dex/tokens/<CA>`) and RugCheck (`/v1/tokens/<CA>/report/summary`): alive / dead / rugged / unknown. Keeps the peak market cap seen.
- Deleted receipts: an archived CA post is marked `deleted` only with positive evidence (a per-id lookup says it is gone, or a timeline fetch known to be complete does not include it). A partial timeline never marks deletions. A deleted post that reappears goes back to active.
- Username changes: tracked by the permanent numeric X user id; lookups by an old handle still find the account.

## Files
- `vault.py` - SQLite backend + CLI (`init`, `ingest`, `check`, `timeline`, `verify`, `extract`, `stats`, `export`). DB: `data/receipt_vault.sqlite` (override with `X_CA_VAULT_DB`).
- `server.py` - local web server for `web/` + `/api/vault/*` and the holder gate API (`/api/holder/nonce`, `/api/holder/verify-wallet`, `/api/holder/access-code`, same names/payloads as the live gated tools). Binds 127.0.0.1.
- `web/index.html`, `web/app.js` - the web tool (free CA history + scorecard; holder section behind the dual-path gate).
- `tests/` - `test_vault.py`, `test_server.py` (unittest), `test_web_js.js` (node).
- Telegram: `/workspace/telegram/xcheck.py`, hook in `/workspace/telegram/bot.py`, tests `/workspace/telegram/test_xcheck.py`. Config `xcheck.mode` = off (default) | admins | public.

## Feeding the vault from scanners (Red Flags, Launch Radar, Copycat Radar)
```python
import sys; sys.path.insert(0, "/workspace/tools/x-ca-vault")
import vault
vault.feed_tweet({"id": tweet_id, "text": text, "author_id": user_id, "username": handle, "created_at": iso}, source="redflags")
vault.feed_payload(x_api_v2_json, source="launch-radar")
```
CLI: `python3 vault.py ingest saved_x_results.json --source redflags`

## Deleted-receipt checks
- Full timeline known: `python3 vault.py timeline @handle timeline.json --complete`
- Per-id lookups (e.g. X API get posts by id; missing = gone): `python3 vault.py verify results.json` with `{"<tweet_id>": true|false|null}` (null = lookup failed, ignored).
- The free public X embed timeline is rate-limited (HTTP 429 on Dec 24 2026), so live X reads should come from the X connector via an agent, like `/caller` does.

## Holder gate
- Access-code path: server reads `CCAT_HOLDER_ACCESS_CODE` from env; disabled if unset. The code is never stored in web files.
- Wallet path: verifies the ed25519 signature and one-time nonce. This local server does NOT check $CCAT/NFT holdings, so it only unlocks wallets in `CCAT_HOLDER_TEST_WALLETS`. On deployment, point the page at the live holder gate, which does the holdings check.
- Holder data is only served by `/api/vault/holder` to an unlocked session, so it is not exposed in static files.

## Tests
```bash
python3 -m unittest discover -s tests -v
node tests/test_web_js.js
cd /workspace/telegram && python3 test_xcheck.py
/workspace/tools/code_check.py /workspace/tools/x-ca-vault
```

## Phase 2
X Profile Overlay inside Browser Extension v2.0: a "Costco Cat CA History" pill under the profile bio fed by `vault.py export` / the vault API.
