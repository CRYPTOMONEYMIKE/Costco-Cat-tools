# Agent Shield API (Safety & Reputation Engine, Phase 3)

A read-only JSON API so AI agents, trading bots and web tools can query Costco Cat's safety engine in one call.
Python standard library only (http.server / ThreadingHTTPServer). No paid dependencies, no API keys.

It does not re-implement any safety logic. It calls the existing modules:
- Receipts Ledger: /workspace/tools/receipts-ledger (rledger.query, opened read-only)
- Ask Costco Cat: /workspace/tools/ask-costco-cat (askcc.engine)
- Fake AI Trading-Bot Detector: /workspace/tools/fake-bot-detector (fbd.analyze)
- .SOL Name Check: /workspace/tools/sol-name-check (snc.check)
- Stablecoin Peg: /workspace/tools/stable-peg (speg.check)
- Lend Health: /workspace/tools/lend-health (lh.check, lh.guard)

## Run

    ./run_api.sh                    # 127.0.0.1:8795
    ./run_api.sh --port 9000
    python3 cli.py serve --host 127.0.0.1 --port 8795

Environment: AGENT_SHIELD_HOST (default 127.0.0.1), AGENT_SHIELD_PORT (default 8795),
AGENT_SHIELD_MAX_BODY (default 8192 bytes), AGENT_SHIELD_RATE_LIMIT (default 60),
AGENT_SHIELD_RATE_WINDOW (default 60 seconds), AGENT_SHIELD_CORS_ORIGINS (extra allowed origins, comma-separated).
--no-fetch stops /v1/botcheck from opening links.

The running local instance: PID in run/api.pid, log in run/api.log, bound to 127.0.0.1 only (not public).

## Endpoints

| Method | Path | What it returns |
|---|---|---|
| GET | /health | status, version, loaded modules, ledger stats |
| GET | /v1/caller/<handle> | Receipts Ledger caller reputation and scorecard |
| GET | /v1/token/<query> | Receipts Ledger token receipts ($TICKER, mint, or mint prefix) |
| GET | /v1/ask?q=<question> | Ask Costco Cat plain-language answer plus structured data |
| POST | /v1/botcheck | Fake AI Trading-Bot Detector result, body {"input": "..."} (optional "fetch": false) |
| GET | /v1/solname/<name_or_wallet> | .sol name resolver and lookalike check, or reverse wallet lookup (?lookalikes=0 to skip) |
| GET | /v1/peg | peg check for all 11 tracked stablecoins |
| GET | /v1/peg/<ticker_or_mint> | peg check for one stablecoin (?copies=0 to skip copy search) |
| GET | /v1/lendhealth/<public_wallet> | Jupiter Lend liquidation health (public wallet only) |
| GET | /openapi.json | OpenAPI 3.0 schema for auto-discovery by agents and MCP tools |

## curl examples

    curl -s http://127.0.0.1:8795/health
    curl -s http://127.0.0.1:8795/openapi.json
    curl -s http://127.0.0.1:8795/v1/caller/belemradio
    curl -s "http://127.0.0.1:8795/v1/token/%24PQC"
    curl -s "http://127.0.0.1:8795/v1/ask?q=is%20belemradio%20reliable%3F"
    curl -s -X POST -H 'Content-Type: application/json' \
         -d '{"input":"guaranteed 10% daily AI trading bot"}' http://127.0.0.1:8795/v1/botcheck
    curl -s http://127.0.0.1:8795/v1/solname/bonfida.sol
    curl -s http://127.0.0.1:8795/v1/peg
    curl -s http://127.0.0.1:8795/v1/peg/USDC
    curl -s http://127.0.0.1:8795/v1/lendhealth/HQYw7QyYPgx89KpQCPQpMqxacJbMfyyekx6hcTLsR91T

CLI without the server: python3 cli.py caller belemradio, python3 cli.py shield bonfida.sol, python3 cli.py openapi.

## Errors

Every error is JSON: {"ok": false, "error": {"code": "...", "message": "..."}}. No stack traces are returned.
Codes: bad_input, bad_handle, bad_wallet, missing_input, input_too_long, secret_input_refused (400),
not_found (404), method_not_allowed (405), length_required (411), body_too_large (413), uri_too_long (414),
unsupported_media_type (415), rate_limited (429, with Retry-After), internal_error (500), ledger_unavailable / busy (503).

## Security

- Binds to 127.0.0.1 by default.
- Request body capped at 8 KiB (413). Chunked bodies are refused (411). Paths over 4 KiB are refused (414).
- Per-IP rate limit, 60 requests per 60 seconds by default (429).
- Read-only: GET, POST and OPTIONS only. POST is accepted only on /v1/botcheck. The ledger is opened read-only and botcheck logging is off.
- Secret-input guard on every endpoint: seed phrases (including one inside a longer sentence), hex private keys, base58 private keys and keypair JSON are refused before any lookup or network call. The refused text is never echoed. /v1/lendhealth also runs the Lend Health guard.
- CORS only for https://costcocat.com and https://www.costcocat.com.
- The access log records time, method, route name and status only, never the input.
- Security headers: X-Content-Type-Options: nosniff, Cache-Control: no-store, Referrer-Policy: no-referrer.

## Telegram

- /shield shows Agent Shield status (engine, local API, ledger size) and the checks it offers.
- /shield <anything> runs a quick combined safety check and routes the input to the right tool:
  .sol name to .SOL Name Check, public wallet to .SOL reverse lookup plus Lend Health, stablecoin ticker to Stablecoin Peg,
  link or bot pitch to Bot Detector, @caller or $TICKER to the Receipts Ledger, a question to Ask Costco Cat.
- Alias: /agentshield. /tools button: Agent Shield (/shield).
- Config: config.json -> agent_shield.mode = off | admins | public (live: public).
- /shield skips link/address moderation so members can paste a wallet, contract address, link or handle to check it.

## Tests

    python3 -m unittest discover -s tests -v          # engine unit tests + live local HTTP tests
    python3 /workspace/telegram/test_agent_shield_tg.py
