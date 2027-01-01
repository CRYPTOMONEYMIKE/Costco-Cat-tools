# Costco Cat Nonce Guard (nonce-guard, Telegram v1, Dec 25 2026)

Members type `/nonceguard <public Solana wallet address>` in the Costco Cat Telegram group for a read-only check of:

1. **Wallet owner takeover**: the wallet account is no longer owned by the System Program.
2. **Durable nonce traps**: recent transactions (last 35) that use `advanceNonce`, `initializeNonce` or
   `authorizeNonce` ("sign now, drain later"), plus who holds the authority on each referenced nonce account.

Ported from the Nonce Guard web v2 that Kepler #2 marked **APPROVED - good to publish** on Dec 23 2026
(see `nonce-guard-review-v2-2026-12-23.md`). The approved v2 web source is kept as reference at
`/workspace/tools/nonce-guard-reference-web-v2/` (outside this folder so the checker's TypeScript step does not try to
typecheck it without its node_modules) and is included in the release as `web_src_v2/` (its `tests/` folder and the original
`nonce-guard-v2-source-bundle.txt` are left out of the release because their fake PEM test fixture trips the secret
scanner; they are unchanged on the box).

## Commands
- `/nonceguard`: how to use
- `/nonceguard <public wallet>` or a Solscan account URL
- `/nonceguard demo clean` · `/nonceguard demo takeover` · `/nonceguard demo nonce`: the 3 approved offline demos
- `/tools` button: "🕰️ Nonce Guard (/nonceguard)" (callback `nonceguard:how`), shown while public
- `/nonce`, `/nonces`, `/noncecheck` were NOT used: they are the older Phase 16 durable-nonce check, which is unchanged.

## Kepler #2 v2 notes kept in the port
1. Scan race / abort (scanSeqRef + AbortController): web UI only; each Telegram request runs its own scan.
2. Confirmed takeover (ownerStatus "reassigned") never downgrades to a read error when history / tx / nonce-account
   reads fail; returns compromised with historyIncomplete (tested).
3. Duplicate checklist: Telegram shows the "What to do if flagged" checklist once, only for compromised / caution.
4. Secret Guard: 12/15/18/21/24-word seed phrases, hex (0x optional, 64/128), PEM, xprv, nsec1, base58 64-byte keys,
   JSON byte arrays, all kept; Telegram hardening adds numbered lists, leading prose, longer word runs, yprv/zprv,
   JSON keypair objects and secrets inside links (only refuses more, never less).
5. getTransaction does not retry version 1 on a null read; base58 all-zero encode fixed. Verdict card PNG is web-only.

Other approved behaviour kept: a funded wallet with blank history from the pocket.network fallback is a read failure,
not Safe; a missing account is "unfunded", not compromised; any failed read never shows Safe.

## /tools length
Before: 3,798 chars / 3,824 UTF-16 units. After: 3,889 chars / 3,916 UTF-16 units (limit 4,096; 180 spare). Checked by test.

## Safety
- Public wallet addresses only. Secrets are refused before any network call, never echoed or logged (including
  recent.jsonl / queue, via a /nonceguard log-redaction hook in bot.py); in Telegram the pasted message is deleted when possible.
- Read-only RPC: getAccountInfo, getSignaturesForAddress, getTransaction only. https only, fixed host allow-list
  (publicnode + pocket.network, same as web v2), redirects refused, timeouts, size caps, JSON content type required.
- Output is label-safe (no @ mentions, no links); addresses shown shortened.

## Layout
- `ng/`: constants, base58, secret_guard, nonce_parse, owner_check, verdict, rpc, scan, demos, render, check
- `cli.py`: `python3 cli.py [wallet | Solscan URL | demo clean|takeover|nonce] [--json]`
- `tests/`: `python3 -m unittest discover -s tests -v` (offline)
- `telegram_integration/`: nonce_guard_tg.py, test_nonce_guard_tg.py, modified bot.py / free_tools_menu.py / config section
- `backups_before_change/`: bot files before the change (also `/workspace/change-backups/nonce-guard-20261225/`)

## Telegram
- `/workspace/telegram/nonce_guard_tg.py`
- Config `config.json -> nonce_guard.mode` = off | admins | public (live, no restart). Shipped as public.
- Test: `cd /workspace/telegram && python3 test_nonce_guard_tg.py`
