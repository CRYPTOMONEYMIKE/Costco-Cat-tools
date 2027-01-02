# Costco Cat Fake AI Trading-Bot Detector (v1, Dec 25 2026)

Checks a trading-bot pitch, website URL, GitHub repo URL, X/Telegram handle or link, or pasted claim/script for
Fake AI Trading-Bot scam signals, and gives a 0-100 Scam Risk Score (Low / Moderate / High / Critical), a one-line
plain-English verdict, the red flags grouped by severity, a "What to verify before touching it" checklist, and
technical details below. No paid APIs, no keys.

## Layout
- `fbd/rules.py`: red-flag rules in 4 groups (profit promises, wallet theft, website/repo, social tricks), with negation handling ("never ask for your seed phrase" is not flagged)
- `fbd/fetch.py`: SSRF-safe fetcher. Only http/https, ports 80/443, no user:pass in URL; resolves the host and refuses private, loopback, link-local, CGNAT, metadata, reserved addresses; connects to the checked IP; follows up to 3 redirects by hand with the same checks; 5 s connect / 6 s read timeout; 600 KB cap; failures return a note.
  Note: this build box resolves public hostnames to 198.18.0.0/15 egress-proxy addresses, so that range is accepted for DNS hostnames only (never for IP literals).
- `fbd/analyze.py`: input classification, domain checks (look-alike bot brands, punycode, scam-prone endings, shorteners, bare IP), page checks (seed-phrase forms, connect-to-claim, obfuscated JS), GitHub repo facts via the free GitHub API (missing repo, brand-new repo, fork, tiny repo), scoring, optional SQLite log
- `fbd/fmt.py`: label-safe plain-English output (no @, links defanged, the pasted text is never echoed back)
- `cli.py`: `check` (text, URL, --file, stdin, --json, --no-fetch, --no-log) and `history`
- `data/checks.db`: optional log. Stores only time, SHA-256 of the input, input kind, score, band, and flag ids. No raw text.
- `tests/`: `python3 -m unittest discover -s tests -v`

## Scoring
Points per flag, capped at 100. Any critical flag puts the score at 80+, two serious flags at 70+, one serious flag at 50+.
Bands: 0-24 Low, 25-49 Moderate, 50-74 High, 75-100 Critical.

## Telegram
- `/workspace/telegram/fake_bot_detector_tg.py`: `/botcheck <url, GitHub link, handle, or pasted pitch>`, alias `/scambot`
- `/tools` menu button: "🤖 Bot Detector (/botcheck)" (callback `botcheck:how`), shown while public
- Hooks in `bot.py` (import, command dispatch, callback, and a moderation exemption so pasted scam pitches/links inside /botcheck are answered instead of moderated, same as /link) and `free_tools_menu.py`
- Config `config.json -> fake_bot_detector.mode` = off | admins | public (live, no restart). `fetch` true/false.
- Test: `cd /workspace/telegram && python3 test_fake_bot_detector_tg.py`
- Backups of the files before the change: `/workspace/change-backups/fake-bot-detector-20261225/`
