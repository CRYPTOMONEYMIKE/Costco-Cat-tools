# Phase 9A Patched Bundle: Final Adversarial Code-Review Sign-off

**Date:** Saturday, Dec 19, 2026 (PT, UTC-7)
**Reviewer:** Kepler #2 (executor)
**Target:** `phase9a_complete_patched/` (extracted to `/workspace/phase9a-recheck-2026-12-19/extracted/`)
**Baseline:** `/workspace/phase9a-review-2026-12-19/REVIEW_REPORT.md` (13 findings: H1-H4, M1-M5, L1-L4)

## Verdict: PASS

All 13 original findings are fixed in the source. I re-ran each original repro and added adversarial edge cases, and the full suite passes 942/942. No regressions turned up. There are some remaining hardening gaps, listed in section 5. None of them reopens an original finding, and none blocks sign-off.

## 1. Archive verification

| Check | Expected | Actual | Result |
|---|---|---|---|
| Size | 4,904,421 bytes | 4,904,421 bytes | ✅ exact match |
| SHA-256 | a5fa99479f92e78e2da9731d6acf736538d1b3b33d28ae00e1087c7895f0c128 | a5fa99479f92e78e2da9731d6acf736538d1b3b33d28ae00e1087c7895f0c128 | ✅ exact match |

The zip holds 101 files and has no path traversal entries (`..`) or absolute paths. Diffed against the original Phase 9A bundle, only these files changed: `bot.py`, `features.py`, `watch_bot.py`, `phase9a_tools.py`, `phase9a_cards.py`, `test_phase9a_tools.py`, `BUILD_TRACKER.md`, `README_REVIEW.md`, `sample_wrapped_2026.png`, and the three `telegram_mini_app/` files. The sample PNG is a valid 1200x675 RGB image. Phase 9A files contain no "publicly named" or "zero minimum holding threshold".

## 2. Test suite results

Command: `python3 -m unittest discover -s . -p 'test_phase7_suites_unittest.py' -v` (run in a copy, `testrun/bot_source/`)

**Result: Ran 14 tests, OK. 942/942 assertions passed, FAILS: 0.** This matches Kepler #1's claim.

| Suite | Passed |
|---|---|
| test_phase1_tools.py | 29/29 |
| test_phase2_tools.py | 35/35 |
| test_phase3_watch_bot.py | 72/72 |
| test_phase5_upgrades.py | 55/55 |
| test_phase6_upgrades.py | 41/41 |
| test_phase7_review_fixes.py | 51/51 |
| test_phase7ab_tools.py | 62/62 |
| test_phase7c_tools.py | 80/80 |
| test_phase8_k2patch.py | 54/54 |
| test_phase8a_tools.py | 54/54 |
| test_phase8b_tools.py | 44/44 |
| test_phase8c_tools.py | 142/142 |
| test_phase8d_tools.py | 67/67 |
| test_phase9a_tools.py | 156/156 (includes the new K2 regression block) |
| **Total** | **942/942** |

Each suite was also run on its own, with the same results. `predict_bot` (unchanged by the patch) passes 41/41 when run as `python3 -m predict_bot.test_predict_bot`.

## 3. Item-by-item verification

| ID | Status | Location (patched) | Verification notes |
|---|---|---|---|
| **H1** | ✅ Fixed (see notes) | `phase9a_tools.py:145-259` (`looks_like_secret`, `redact_secrets_for_log`); `phase9a_tools.py:701-702` (/tx warning); `phase9a_tools.py:1151` (/wrapped warning); `bot.py:33-36, 969-980, 987` | /wrapped now gives the 🛑 Stop! warning for space, comma, comma-no-space, semicolon, newline, tab and nbsp seeds, quoted seeds, and capitalized or upper-case seeds. It also catches 64-byte base58 keys (86-88 chars in a 20k random sample, all covered), 0x and plain 64/128-char hex, and JSON arrays of 32 or 64 bytes, including multi-line arrays. `bot.record_recent` redacts text and captions before writing `recent.jsonl`. All of these cases, plus `/wrapped@Bot` and bare pasted seeds, are redacted. `/tx <valid sig>` and normal chat are kept. A reply_to seed is not stored. If the import fails, the fallback still redacts seeds of 12+ words and JSON arrays. |
| **H2** | ✅ Fixed | `phase9a_tools.py:478-501` (scan loop), `559-565` (yellow branch), `744-775` (`_decode_unparsed_ix`) | Parsed and unparsed assign, assignWithSeed and InitializePermanentDelegate all come out 🔴. Unparsed SystemProgram uses a 4-byte little-endian discriminator: 1 means assign and 10 means assignWithSeed, both 🔴. The big-endian sanity case decodes as #16777216 and comes out 🟡, so endianness is correct. Unparsed SPL and Token-2022 use a 1-byte discriminator: 4 = Approve, 6 = SetAuthority, 13 = ApproveChecked, and 35 = InitializePermanentDelegate (Token-2022 only), all 🔴. Other unparsed token or system instructions, including short, missing or invalid data and a `parsed` value that is a string, come out 🟡 UNPARSED INSTRUCTION and never 🟢. This holds for inner instructions and for `programIdIndex` lookups too (loaded addresses are included in `_account_keys_list`, lines 261-274). |
| **H3** | ✅ Fixed | `phase9a_tools.py:792`, `857-858`, `862`, `885`, `1055-1063`; card `phase9a_cards.py:181-186` | `acc_ok = isinstance(acc_res, dict) and "value" in acc_res`. I tried getAccountInfo returning a 429, a timeout, `{}`, `[]` and `None`. Every one gave partial=True, grade "Partial" 🟡, never A, and nothing cached. A mint CA whose getAccountInfo returns 429 is also Partial and not cached. SPL or T22 `value` that is missing, None or a dict gives Partial and is not cached. `{"value": null}` (a wallet that doesn't exist yet) correctly stays a valid wallet. The cache only stores results where `ok and not partial_rpc`. The card's data coverage now counts 5 checks. |
| **H4** | ✅ Fixed | `phase9a_tools.py:719-741` (`_parse_ui_amount`), `424` (/tx `_tb_map`), `907` (/wrapped) | The helper prefers uiAmountString, then uiAmount, then amount / 10**decimals. `uiAmountString "0"` correctly returns 0 and does not fall through. An empty string falls through to the next source. Bad strings fall through safely. /tx with `uiAmount: None` gives a -4000 token move (TOKEN TRANSFER). /wrapped with `uiAmount: None` gives active=1, empty=0, including when only `amount`/`decimals` are present. |
| **M1** | ✅ Fixed | `features.py:915`, `features.py:922`; `watch_bot.py:998`, `watch_bot.py:1062` | "wrapped" is in both the `_outside_scans` redirect tuple and the `arg[:400]` tuple. weeklyreport is back to 5s. The /wrapped, /tx DM handler uses `20 if cmd in ("wrapped", "tx") else 5`. |
| **M2** | ✅ Fixed | `phase9a_tools.py:1155` (`ST.valid_pubkey`), `824-831` (program-owned reject) | `"z"*44` (33 bytes) is rejected. A Raydium-owned pool account is rejected with `reject_kind: "program_owned"`. Mints, token accounts and executable programs are still rejected. |
| **M3** | ✅ Fixed | `phase9a_tools.py:367-388` | I tried `{}`, meta/transaction null, meta only, transaction only, meta as a list and meta as a string. All return ok=False, status "malformed", and none are cached. |
| **M4** | ✅ Fixed | `phase9a_tools.py:527-532` | A swap of 1000 USDC → 5.002 SOL with a WSOL close reports rent 0.002039 SOL, not ~5 SOL. A plain close reports 0.002034 and three closes report 0.006113, both from the actual signer gain. |
| **M5** | ✅ Fixed (text); card note | `phase9a_tools.py:937, 948-949, 1096-1097` | The 2026 count uses the PT-year of blockTime. A wallet with only 2024 activity gives tx_2026_count=0, and the text shows "2026 txs (in last 50 checked): 0". A mixed set of 6 gives 2. The year boundaries (Dec 31 2025 23:59 PT and Jan 1 2026 00:00 PT) are handled correctly. See note 5 about the PNG card. |
| **L1** | ✅ Fixed | `phase9a_cards.py:44-67` | The original repro now gives line 2 = "were rate-limited during this snapshot so please review carefully." I tested max_lines 1, 2 and 3, very long text and one very long word. Line counts stay within the limit and widths stay ≤760px, with an ellipsis only when needed. |
| **L2** | ✅ Fixed | `phase9a_tools.py:651-660` | A failed tx with approve or setAuthority, parsed or unparsed, prints "attempted (failed on-chain — not granted)". A successful tx still says "granted!". |
| **L3** | ✅ Fixed | `phase9a_tools.py:35-39`, `167-169`, `297-309` | Both regexes use {64,88}, and the URL regex is anchored with `(?=$|[/?#\s])`. Decoded length must be 64. A 120-char URL, a 100-char raw string, trailing junk after a URL signature, `"z"*88` (65 bytes) and a wallet address are all rejected. 86-char and 85-char signatures with leading zero bytes are accepted correctly. Query strings and trailing slashes work. |
| **L4** | ✅ Fixed | `telegram_mini_app/index.html:5, 171, 182`; `README.md:22-23`; `bot_wiring_guide.md:49` | The "Open in Browser" link is in `.topbar` and is the only `#open-external`. `loadMode()` still updates its href, and it opens through `tg.openLink`. A CSP meta tag is present (default-src 'none', script only from telegram.org plus inline, frame-src https:, connect-src 'none'). The iframe adds `referrerpolicy="no-referrer"`. The docs cover hosting on a separate origin or dropping allow-same-origin. `allow-same-origin` stays in the sandbox and relies on the separate-origin hosting guidance, which is acceptable for a deployment note. |

## 4. Regression check

The diff against the original bundle is limited to the files listed in section 1. All 13 earlier suites still pass, and the predict_bot suite is unchanged and passes. No regressions found.

## 5. Remaining minor notes (non-blocking)

1. **H1, unusual seed formatting still reaches `recent.jsonl`:** numbered lists (`1. abandon 2. ability …`), bullet lists, dash-separated words (`abandon-ability-…`), and words separated by zero-width spaces (U+200B). Quoted seeds pasted on their own (without a command) also get through, because the quotes stick to the first and last words and the standalone check needs 12 clean words. For numbered and bullet seeds, /wrapped still shows 🛑 because of the `len(s.split()) >= 6` rule. Dash-separated and ZWSP seeds get no warning. Suggested hardening: strip leading digits and punctuation from tokens, split on `-` and `_`, and remove zero-width characters before tokenizing.
2. **H1, bare base58 64-byte key:** a 64-byte base58 private key pasted on its own, or after /wallet or /tx, is stored unredacted. It can't be told apart from a tx signature, and the code deliberately keeps /tx signature logs. This is a design trade-off, not a regression.
3. **H1, other log path:** `bot.enqueue` (`bot.py:990-998`) still writes full message text to `queue.jsonl`. A bare seed phrase that reads as a question (contains "?", "admin", and so on) could be queued unredacted. Commands such as /wrapped are not queued. This path was outside the original H1 finding, but the same redaction could be applied there.
4. **H2, custom programs:** an unparsed instruction to an unknown custom program (not System, SPL or Token-2022) still gets 🟢. The requested fix covered token and system instructions only. Inner CPIs into token or system programs are caught. Optionally, any unparsed non-DEX, non-memo program could also downgrade to 🟡.
5. **M5, PNG card:** the shareable card's ACTIVITY CHECKED tile still shows the window total (for example "50 Txs" / "May 31, 2024 (50 tx(s))") and does not show `tx_2026_count` (`phase9a_cards.py:176-179`). The text report does show the 2026 count, and the text is the photo caption, so this is cosmetic.
6. **H4, odd inputs:** `uiAmountString: "NaN"` or `"Infinity"` parses to nan or inf, and negative decimals are not rejected. RPC never returns these, so the risk is negligible.
7. **M3 edge:** a dict with `meta: {}` and `transaction: {}` passes the dict check and would be read as a successful tx with no instructions. Real RPC never returns this.
