# Phishing Screenshot Checker (Costco Cat Telegram) - Dec 28 2026

Free for everyone. Read-only.

How people use it:
- Private chat with @CostcopussycatCCAT_bot: send any screenshot (photo or image file). It is checked automatically, no command.
- Costco Cat group: reply to a photo with /scamcheck (alias /sc), or send the photo with /scamcheck or /sc in the caption.
- /scamcheck <pasted text> stays the older pasted-message checker (unchanged).
- /tools menu: "Phishing Screenshot Check" button shows the how-to.

Reply: No known scam signs found / Suspicious / Likely Scam (or "couldn't read it"), reasons in plain English with emojis, the disclaimer
"Safety aid, not a guarantee. Never share your seed phrase.", and technical details below. Links are defanged.

How it works: local Tesseract OCR -> URL/domain extraction (handles spaced dots and defanged links) -> offline Link X-Ray
lookalike checks (brand typosquats, extra words, unicode/punycode, suspicious endings, bait words, shorteners, IP, @ trick)
+ local ~493k phishing/drainer domain feed + text patterns (seed/private key requests, setApprovalForAll / SPL delegate,
connect/verify wallet prompts, sign prompts, fake support, airdrop/prize bait, urgency, send-crypto-to-double, remote access).
Links in screenshots are never opened or fetched.

Privacy: the image is downloaded to a private temp dir (mkdtemp, 0700) and deleted right after OCR, including on errors;
leftovers older than 1 hour are swept. OCR text is never logged.
Rate limit: per-user cooldown (default 15 s) and hourly cap (default 20).

Config: /workspace/telegram/config.json -> "phishing_screenshot": {"mode": "off|admins|public", ...}. Read live, no restart.
Code: psc/ocr.py, psc/analyze.py, /workspace/telegram/phishing_screenshot_tg.py, hook points in bot.py and free_tools_menu.py (patch_bot.py).
Tests: python3 tests/test_psc_engine.py ; cd /workspace/telegram && python3 test_phishing_screenshot_tg.py
Samples: python3 tests/make_samples.py

## Dec 29 2026: Kepler #2 review fixes (all High / Medium / Low)
- H1: in the group, bot.py now runs moderation once, BEFORE the screenshot checker. A scam caption plus "/sc" is moderated like any other caption (patch_bot.py installs the same order).
- H2: explicit links (http(s)://, hxxp(s)://, www.) are taken whole, so "https://phantom.app@evil.com" is checked as one link and flagged (the @ trick). Plain e-mail addresses are still ignored.
- M1: images are size-checked from the header before decoding, max 20 MP, only JPEG/PNG/WEBP/BMP/TIFF; Pillow's global limit is no longer changed.
- M2/M5: a missing, empty or broken phishing feed is retried every 60 s and reloaded when it changes; while it is missing the verdict is never plain Safe. Feed entries match with and without "www.".
- M3: up to 40 links are checked; if more, or any link can't be parsed, the verdict is at least Suspicious and says what wasn't checked. Text is capped at 20,000 characters.
- M4: OCR timeouts / missing tesseract / crashes give a "could not check, try again" reply (never Safe) with no extra retries. An unreadable picture with a link in the caption is at least Suspicious.
- M6-M8: wrapped lines are matched too; each match is judged on its own (a warning elsewhere no longer hides a request); safe-backup advice, "never install AnyDesk", project json files, "send SOL ... coffee" and single weak words (congratulations, bonus, locked, WalletConnect) no longer trigger. IP links and the @ trick have their own plain-English reasons.
- M9: at most 2 running + 4 waiting checks; more get an immediate "busy" reply. Whole-download deadline 45 s.
- L1-L4: links split over two lines are rejoined, misread endings (phantom.c0m, phontom,xyz, binance.corn) raise a warning, IPv6 links are extracted, "yesterday. Live" and "version 1.2.3.4" are not links, ?query/#fragment kept, single-script international domains are Suspicious (mixed-script lookalikes stay Likely Scam), SPL Approve / delegate wording is caught.
- L5-L8: "/scamcheck@OtherBot" captions are ignored; rate limits use a monotonic clock, only expired users are evicted, one hourly-limit warning per hour, bare /sc how-to once a minute; the OCR temp file lives in the image's own temp folder and the picture is deleted right after OCR; replies are cut by UTF-16 length and hosts are stripped of control characters.
- L10: make_release.sh skips .ruff_cache; patch_bot.py needs an explicit directory and writes nothing unless both files patch and compile.
Tests: tests/test_psc_engine.py (33 tests), /workspace/telegram/test_phishing_screenshot_tg.py (56 checks).
