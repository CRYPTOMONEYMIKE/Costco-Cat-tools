# Job 1: Fresh-Eyes Code & Security Audit — Costco Cat ($CCAT) Telegram Bot (Phase 5)

**Audit Date:** Saturday, Dec 19, 2026  
**Scope:** `telegram/safety_tools.py` (1,559 lines), `telegram/watch_bot.py` (1,227 lines), `telegram/bot.py` (1,103 lines), `telegram/features.py` (713 lines), `telegram/config.json` (566 lines), plus baseline test suites (`test_phase3_watch_bot.py`, `test_phase5_upgrades.py`).  
**API Policy Verified:** 100% free public APIs only (DexScreener, GeckoTerminal, RugCheck, Jupiter lite-api, GoPlus, public Solana RPC, EmberCurve market endpoint). Confirmed **zero dead Helius or Birdeye API code paths** remain in the audited codebase.

---

## Baseline Test Execution Results

Environment: Python 3.13.5 (`pytest` is not installed; both suites are runnable directly with `python3`).

| Test File | Command | Result | Root Cause |
|---|---|---|---|
| `telegram/test_phase3_watch_bot.py` | `python3 test_phase3_watch_bot.py` | **FAIL (ImportError)** | `features.py:15` executes an unconditional `import redflags as RF`, but `redflags.py` is not included in the Phase 5 bundle (`MANIFEST.json` ships 7 files). |
| `telegram/test_phase5_upgrades.py` | `python3 test_phase5_upgrades.py` | **FAIL (ImportError)** | Same root cause: `bot.py:17` -> `features.py:15` -> `ModuleNotFoundError: No module named 'redflags'`. |

---

## Executive Summary of Findings

| Priority | Count | Highlights |
|---|---|---|
| **P0 Critical** | 5 | Corrupted `TOKEN_2022_PROGRAM` ID + missing Token-2022 RPC query in Watch Bot v2; official `$CCAT` can be auto-queued into Red Flags; official `$CCAT` can score High/Extreme Risk in `/scan`; missing 4096-char Telegram length guard in `bot.send()`; hard `import redflags` crashes standalone runs/tests. |
| **P1 High** | 4 | Synchronous blocking network I/O on main polling thread (`/scan` DM & inline callback buttons); banned-word echo in `/link` suppresses DANGER phishing alerts; user-facing banned-word leaks in `config.json`; missing HTTP 429/5xx retry/backoff & session reuse in `watch_bot.py` and `safety_tools.py:rpc`. |
| **P2 Medium** | 4 | `ThreadPoolExecutor` context manager blocks past 25s timeout in `scan_info()`; `pt_time()`/`pt_date()` uses server `localtime()` instead of Pacific Time; unclosed file handles & unbounded cache growth; HTML parse-error fallback missing in `bot.py`. |
| **P3 Low** | 2 | Local phishing blocklist feed (`job2a_phishing_drainer_domains.json`) integration + `costcopussycat.com` allowlist in `/link`; `watch_bot.stats()` undercounts wallet-only users & mobile line-wrapping polish. |

---

## P0 — Critical Findings

### [P0-1] Corrupted `TOKEN_2022_PROGRAM` ID & Missing Token-2022 Query Blind Wallet Watch to All Token-2022 Holdings
- **File:** `telegram/watch_bot.py`
- **Function / Scope:** module constant `TOKEN_2022_PROGRAM`, `fetch_wallet_snapshot()`
- **Exact Line(s):** `L42`, `L333-L357` (specifically `L337`)
- **Bug & Impact:**
  1. Line 42 defines `TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PTnBsxgo8gyk8"` (42 characters — corrupted/invalid Solana pubkey). The real Solana Token-2022 program ID (correctly used in `safety_tools.py:34`) is `TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb` (44 characters).
  2. `fetch_wallet_snapshot()` at line 337 only calls `getTokenAccountsByOwner` for `TOKEN_PROGRAM` (classic SPL) and never queries `TOKEN_2022_PROGRAM`. As a result, Watch Bot v2 wallet monitoring (`/watchwallet`) is **100% blind** to any Token-2022 token transfers, sells, or balance changes.
- **Concrete Patch:**
```diff
--- a/telegram/watch_bot.py
+++ b/telegram/watch_bot.py
@@ -39,7 +39,7 @@
 RED_FLAGS_QUEUE_PATH = os.path.join(HERE, "red_flags_watch_queue.jsonl")
 SOLANA_RPC = "https://api.mainnet-beta.solana.com"
 TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
-TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PTnBsxgo8gyk8"
+TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
@@ -334,10 +334,13 @@
     """Free public Solana RPC snapshot of a watched wallet: SOL balance, latest sig, non-zero SPL token balances."""
     bal, err1 = _rpc("getBalance", [wallet])
     sigs, err2 = _rpc("getSignaturesForAddress", [wallet, {"limit": 5}])
-    toks_res, err3 = _rpc("getTokenAccountsByOwner", [wallet, {"programId": TOKEN_PROGRAM}, {"encoding": "jsonParsed"}])
-    if bal is None and sigs is None and toks_res is None:
+    toks_spl, err3 = _rpc("getTokenAccountsByOwner", [wallet, {"programId": TOKEN_PROGRAM}, {"encoding": "jsonParsed"}])
+    toks_22, err4 = _rpc("getTokenAccountsByOwner", [wallet, {"programId": TOKEN_2022_PROGRAM}, {"encoding": "jsonParsed"}])
+    if bal is None and sigs is None and toks_spl is None and toks_22 is None:
         return {"ok": False, "error": err1 or err2 or err3 or "rpc_busy"}
+    combined_vals = ((toks_spl or {}).get("value") or []) + ((toks_22 or {}).get("value") or [])
+    toks_res = {"value": combined_vals}
```

---

### [P0-2] Official `$CCAT` Can Be Auto-Queued into `red_flags_watch_queue.jsonl`
- **File:** `telegram/watch_bot.py`
- **Function:** `maybe_queue_red_flag()`
- **Exact Line(s):** `L497-L540`
- **Bug & Impact:** `maybe_queue_red_flag()` never checks whether `w["mint"]` is the official Costco Cat contract (`EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH`). If any user watches `$CCAT` and DexScreener/GeckoTerminal returns a transient liquidity drop >=50% (or during a bonding-curve-to-DEX liquidity migration), official `$CCAT` is written to `red_flags_watch_queue.jsonl` as a pending Red Flag, violating the standing rule never to surface official `$CCAT` as a negative example.
- **Concrete Patch:**
```diff
--- a/telegram/watch_bot.py
+++ b/telegram/watch_bot.py
@@ -495,9 +495,13 @@
+OFFICIAL_CCAT_CA = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
+
 def maybe_queue_red_flag(w, mk, rc, events, dry=False):
+    mint = w.get("mint") or ""
+    if mint == OFFICIAL_CCAT_CA:
+        return None
     triggers, drop_pct = check_red_flag_triggers(w, mk, rc, events)
     if not triggers:
         return None
-    mint = w["mint"]
```

---

### [P0-3] Official `$CCAT` Can Score "High Risk" or "Extreme Risk" in `/scan`
- **File:** `telegram/safety_tools.py`
- **Function:** `scan_score()`
- **Exact Line(s):** `L1321-L1485` (specifically `L1333-L1360`, `L1365-L1368`, `L1398-L1458`)
- **Bug & Impact:** `scan_score()` only checks `if mint == CA:` in Pillar 2 (Copycat Check, `L1365`). In Pillar 1 (Dev), Pillar 3 (Traps), and Pillar 4 (Bundle), official `$CCAT` (`EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH`) is scored with generic heuristics:
  - If free public APIs time out or return 429, `$CCAT` gets `12 + 25 + 12 + 12 = 61` ("🟡 Caution — Mixed Signals").
  - If a bonding-curve pool (e.g., EmberCurve / Meteora DBC) or LP/treasury wallet is returned in RugCheck's holder list as `>=20%` single wallet or `>=50%` top-10, Pillar 4 deducts `-18` points and emits `"⚠️ One single wallet holds X% of supply"` / `"⚠️ Top 10 wallets hold X% of supply"`, pushing official `$CCAT` into `🟠 High Risk Signals` or `🔴 Extreme Risk Signals`.
- **Concrete Patch:**
```diff
--- a/telegram/safety_tools.py
+++ b/telegram/safety_tools.py
@@ -1459,6 +1459,12 @@
     total_score = p_dev + p_twins + p_traps + p_bundle
+    if mint == CA:
+        # Never classify the verified official $CCAT contract as High/Extreme risk due to API outage or bonding-curve LP concentration
+        total_score = max(total_score, 85)
+        flags = [f for f in flags if f[0] == 1]
+        if not any("Official Costco Cat" in txt for _, txt in flags):
+            flags.insert(0, (1, "✅ Official Costco Cat ($CCAT) contract address"))
     if total_score >= 80:
```

---

### [P0-4] Missing Telegram 4,096-Character Limit Guard in `bot.send()` Causes Silent Send Failures
- **File:** `telegram/bot.py` and `telegram/features.py`
- **Function:** `send()` (`bot.py:809-817`), `check_text()` (`features.py:235-236`)
- **Exact Line(s):** `bot.py:809-817`, `features.py:235-236`
- **Bug & Impact:** Telegram's `sendMessage` API rejects any `text` longer than **4,096 UTF-8 characters** with `400 Bad Request: message is too long`. `bot.send()` sends `text` verbatim with zero length check or splitting. Multi-item outputs — especially `/watchlist` (up to 8 tokens + 4 wallets), `/watchdigest`, `/twins`, `/wallet`, `/bundle`, and `/scan` — can exceed 4,096 characters and fail silently (user receives no reply). Even `features.py:235-236` only drops `extra` when `len(msg) > 4000` and still fails if `extra` is empty or the base text exceeds 4,096 chars.
- **Concrete Patch:**
```diff
--- a/telegram/bot.py
+++ b/telegram/bot.py
@@ -807,9 +807,18 @@
     return scan_redirect(msg, f"offtopic_ca:{kind}:{addr[:12]}")
 
+MAX_TG_TEXT = 4096
+
 def send(text, why, reply_to=None, thread=None, chat_id=None, reply_markup=None):
+    text = str(text or "")
+    if len(text) > MAX_TG_TEXT:
+        suffix = "
… (trimmed for Telegram length limit)"
+        cut = text[:MAX_TG_TEXT - len(suffix)]
+        if "
" in cut:
+            cut = cut.rsplit("
", 1)[0]
+        text = cut + suffix
     p = {"chat_id": int(chat_id) if chat_id is not None else CHAT_ID, "text": text, "link_preview_options": {"is_disabled": True}}
```

---

### [P0-5] Unconditional `import redflags as RF` in `features.py` Breaks Standalone Runs and Both Test Suites
- **File:** `telegram/features.py`
- **Function / Scope:** module-level import
- **Exact Line(s):** `L15`
- **Bug & Impact:** `safety_tools.py:41-45` and `watch_bot.py:64-68` gracefully fall back to a local `BANNED` regex when `redflags.py` is absent. `features.py:15` performs a bare `import redflags as RF`, crashing both `test_phase3_watch_bot.py` and `test_phase5_upgrades.py` with `ModuleNotFoundError: No module named 'redflags'` whenever `features.py` is run from the Phase 5 bundle without external `redflags.py`.
- **Concrete Patch:**
```diff
--- a/telegram/features.py
+++ b/telegram/features.py
@@ -12,7 +12,17 @@
 import json, os, re, sys, time, threading, html
 import requests
-import redflags as RF
+try:
+    import redflags as RF
+except ModuleNotFoundError:
+    class _FallbackRF:
+        BANNED_WORDS = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")
+        @staticmethod
+        def get(url, tries=2, timeout=12):
+            for _ in range(tries):
+                try:
+                    r = requests.get(url, timeout=timeout)
+                    if r.status_code == 200: return r.json()
+                except Exception: pass
+            return None
+        @staticmethod
+        def rugcheck(mint):
+            return _FallbackRF.get(f"https://api.rugcheck.xyz/v1/tokens/{mint}/report", timeout=15)
+    RF = _FallbackRF()
```

---

## P1 — High Priority Findings

### [P1-1] Synchronous Blocking Network I/O on Main Polling Thread Freezes Entire Bot
- **File:** `telegram/bot.py` and `telegram/watch_bot.py`
- **Function:** `_process()`, `handle_private()`, `handle_callback()`
- **Exact Line(s):** `bot.py:971-977`, `bot.py:1004`, `watch_bot.py:864-876`, `watch_bot.py:891-1002`
- **Bug & Impact:** `features.handle()` (`bot.py:908`) explicitly spawns a worker thread so slow network calls never block `getUpdates`. However, `watch_bot.handle_private()` (`/scan` in DM, `L864-L876`) and `watch_bot.handle_callback()` (inline buttons `Run /check`, `Run /bundle`, `Run /wallet`, `L942-L999`) execute synchronously inside `bot._process()`. A single user running `/scan` in DM or tapping `Run /bundle` blocks the entire group's anti-drainer moderation, welcome messages, and commands for 10-30+ seconds.
- **Concrete Patch:** Dispatch slow DM `/scan` and callback actions (`check`, `bundle`, `wallet`) onto a bounded daemon `ThreadPoolExecutor(max_workers=4)` inside `watch_bot.py` after immediately calling `_ack("Running…")`:
```python
# watch_bot.py (module level)
from concurrent.futures import ThreadPoolExecutor
_cb_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="wb_cb")

# Inside handle_private (cmd == "scan") and handle_callback (action in ("check", "bundle", "wallet")):
def _run_and_send(fn, why, chat_id, b):
    try:
        txt = fn()
    except Exception as e:
        b.log("watch_async_error", why=why, error=b.redact(f"{type(e).__name__}: {e}"))
        txt = "🛡️ Couldn't finish that check right now. Please try again in a minute."
    b.send(safe_text(txt), why, chat_id=chat_id)

# Example in handle_callback for action == "check":
_ack("Running /check…")
_cb_pool.submit(_run_and_send, lambda: __import__("features").check_reply(arg)[0], "callback:check", chat_id, b)
return True
```

---

### [P1-2] Banned-Word Echo in `/link` Suppresses `🚩 DANGER` Phishing Warnings
- **File:** `telegram/safety_tools.py`
- **Function:** `link_reply()`
- **Exact Line(s):** `L719-L753` (specifically `L731-L732`, `L753`)
- **Bug & Impact:** `link_reply()` echoes the user-supplied URL `show(c['input'][:120])` and `show(c['host'])` directly into `lines`, then passes `"
".join(lines)` through `safe_reply()` (`L753`). If a malicious URL contains any banned word (e.g., `/link free-scam-airdrop.xyz` or `/link rugpull-claim.top`), `BANNED.search(chk)` triggers inside `safe_reply()` and **wipes out the entire `🚩 DANGER` warning**, replacing it with the generic fallback `"Couldn't format that link check safely. When unsure, don't connect your wallet."`.
- **Concrete Patch:**
```diff
--- a/telegram/safety_tools.py
+++ b/telegram/safety_tools.py
@@ -728,7 +728,10 @@
     gp_bad = [x for x in ((gp or {}).get("website_contract_security") or []) if x]
     danger = gp_hit or (bool(c["flags"]) and not c["official"]) or (c["official"] and c["userinfo"])
     show = defang if (danger or c["warn"] or gp_bad) else (lambda x: x)
-    lines = [f"🔗 Link Check: {show(c['input'][:120])}", f"Website: {show(c['host'])}", ""]
+    def _safe_url_label(s):
+        s = show(s)
+        return "(link hidden — flagged text)" if BANNED.search(s) else s
+    lines = [f"🔗 Link Check: {_safe_url_label(c['input'][:120])}", f"Website: {_safe_url_label(c['host'])}", ""]
```

---

### [P1-3] Banned-Word Regex Leaks in User-Facing `config.json` Replies & Lessons
- **File:** `telegram/config.json`
- **Exact Line(s):** `L81`, `L89`, `L90`, `L92`, `L93`, `L238`, `L239`, `L241`, `L245` (plus aliases `L252`, `L253`, `L262`)
- **Audit Breakdown (Distinguishing Real User-Visible Leaks vs. Internal Filter Code):**

| Location | Line(s) | Matched Term(s) | Classification |
|---|---|---|---|
| `safety_tools.py:45`, `watch_bot.py:68` | 45, 68 | `BANNED = re.compile(...)` | **Internal filter regex (OK)** |
| `bot.py:6, 64, 88-92, 570-584` | 6, 64, 88-92, 570-584 | comments, internal reason codes (`scam:phrase`), topic route keys | **Internal moderation/routing (OK)** |
| `features.py:21` | 21 | comment `avoids double import` | **Code comment (OK)** |
| `config.json:49, 227, 233, 516` | 49, 227, 233, 516 | moderation regexes / topic ID key | **Internal moderation config (OK)** |
| `config.json:81` (`text.rules`) | 81 | `scammer` | **USER-VISIBLE LEAK** |
| `config.json:89, 92` (`text.help`, `help_previous`) | 89, 92 | `rug` (`try /learn rug`) | **USER-VISIBLE LEAK** |
| `config.json:90` (`text.learn_menu`) | 90 | `rug` (`rug - how to spot a rug pull`) | **USER-VISIBLE LEAK** |
| `config.json:93` (`text.notice_wallet`) | 93 | `scammers` | **USER-VISIBLE LEAK** |
| `config.json:238` (`lessons.rug`) | 238 | `rug`, `Rug` | **USER-VISIBLE LEAK** |
| `config.json:239` (`lessons.liquidity`) | 239 | `rug` | **USER-VISIBLE LEAK** |
| `config.json:241` (`lessons.wallet`) | 241 | `scam` | **USER-VISIBLE LEAK** |
| `config.json:245` (`lessons.gas`) | 245 | `scam` | **USER-VISIBLE LEAK** |

- **Bug & Impact:** While `safety_tools.py`, `watch_bot.py`, and `features.check_text()` enforce the banned-word regex on dynamic outputs, `bot.handle_command()` (`bot.py:913-925`) sends static strings from `config.json` (`/rules`, `/help`, `/learn`, `/learn liquidity`, `/learn wallet`, `/learn gas`, and wallet-removal notices) without filtering, leaking banned terms directly to Telegram users.
- **Concrete Patch:** Replace banned terms in `config.json` user-facing strings with neutral safety phrasing (e.g., `"scammers"` -> `"bad actors"`, `"scam"` -> `"wallet drainer"` / `"impersonator"`, `"rug pull"` -> `"liquidity drain"`, and rename `/learn rug` -> `/learn liqdrain` while keeping `"rug"` only as an internal alias if desired).

---

### [P1-4] Missing HTTP 429/5xx Retry/Backoff and Session Reuse on Free Public APIs
- **File:** `telegram/watch_bot.py` and `telegram/safety_tools.py`
- **Function:** `fetch_market()` (`watch_bot.py:251-298`), `fetch_rugcheck()` (`watch_bot.py:300-312`), `_rpc()` (`watch_bot.py:319-331`), `rpc()` (`safety_tools.py:66-74`)
- **Exact Line(s):** `watch_bot.py:251-331`, `safety_tools.py:66-74`
- **Bug & Impact:**
  1. `watch_bot.py` calls raw `requests.get`/`requests.post` with **zero retry/backoff on HTTP 429 or 5xx** and creates a new TCP/TLS connection per call instead of using a shared `requests.Session()`. On the free public Solana RPC (`api.mainnet-beta.solana.com`), bursts of 3+ RPC calls per watched wallet routinely return HTTP 429, causing silent missed wallet alerts.
  2. `safety_tools.py:66-74` (`rpc()`) has **zero retry/backoff** and swallows all exceptions via `except Exception: pass`, returning `None` silently — even though `rpc2()` (`L780-L808`) in the same file already implements proper 429/5xx backoff!
- **Concrete Patch:**
```diff
--- a/telegram/safety_tools.py
+++ b/telegram/safety_tools.py
@@ -64,12 +64,8 @@
     return None
 
 def rpc(method, params, timeout=10):
-    try:
-        r = S.post(RPC, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout=timeout)
-        if r.status_code == 200:
-            d = r.json()
-            return d.get("result") if "result" in d else None
-    except Exception:
-        pass
-    return None
+    res, _ = rpc2(method, params, timeout=timeout, tries=3)
+    return res
```
And in `watch_bot.py`, add a module-level `_S = requests.Session()` and a 2-3 attempt backoff loop (respecting `Retry-After` header on 429, sleeping `0.8 * attempt` seconds on 429/5xx) in `_rpc()`, `fetch_market()`, and `fetch_rugcheck()`.

---

## P2 — Medium Priority Findings

### [P2-1] `ThreadPoolExecutor` Context Exit Blocks Past 25s Timeout in `scan_info()`
- **File:** `telegram/safety_tools.py`
- **Function:** `scan_info()`
- **Exact Line(s):** `L1305-L1317`
- **Bug & Impact:** `with ThreadPoolExecutor(max_workers=4) as ex:` calls `ex.shutdown(wait=True)` when leaving the `with` block. Even though `fut.result(timeout=25)` catches `TimeoutError`, the function still hangs until any stuck worker thread finishes all retries (up to 60s+).
- **Concrete Patch:**
```diff
--- a/telegram/safety_tools.py
+++ b/telegram/safety_tools.py
@@ -1302,16 +1302,17 @@
-    with ThreadPoolExecutor(max_workers=4) as ex:
-        futs = {
-            "dev": ex.submit(_run_dev),
-            "twins": ex.submit(_run_twins),
-            "traps": ex.submit(_run_traps),
-            "bundle": ex.submit(_run_bundle),
-        }
-        for k, fut in futs.items():
-            try:
-                out[k] = fut.result(timeout=25)
-            except Exception as e:
-                out["errors"].append(f"{k}:{type(e).__name__}")
-                out[k] = None
+    ex = ThreadPoolExecutor(max_workers=4)
+    futs = {
+        "dev": ex.submit(_run_dev),
+        "twins": ex.submit(_run_twins),
+        "traps": ex.submit(_run_traps),
+        "bundle": ex.submit(_run_bundle),
+    }
+    for k, fut in futs.items():
+        try:
+            out[k] = fut.result(timeout=25)
+        except Exception as e:
+            out["errors"].append(f"{k}:{type(e).__name__}")
+            out[k] = None
+    ex.shutdown(wait=False, cancel_futures=True)
```

---

### [P2-2] `pt_time()` / `pt_date()` Uses Server `localtime()` Instead of Actual Pacific Time
- **File:** `telegram/safety_tools.py` and `telegram/watch_bot.py`
- **Function:** `pt_time()`, `pt_date()`
- **Exact Line(s):** `safety_tools.py:48`, `watch_bot.py:74-75`
- **Bug & Impact:** Both functions call `time.localtime()` and unconditionally append `" PT"`. On any server running in UTC, MST/UTC-7 (no DST, e.g. America/Dawson_Creek), or another zone, every user-facing timestamp is inaccurate and `run_daily_digests()` (`DIGEST_HOUR_PT = 9`) fires at the wrong hour.
- **Concrete Patch:**
```python
from datetime import datetime
from zoneinfo import ZoneInfo

PT_TZ = ZoneInfo("America/Los_Angeles")

def pt_time(t=None):
    dt = datetime.fromtimestamp(t or now(), tz=PT_TZ)
    return dt.strftime("%b %-d, %-I:%M %p PT")

def pt_date(t=None):
    return datetime.fromtimestamp(t or now(), tz=PT_TZ).strftime("%Y-%m-%d")
```

---

### [P2-3] Unclosed File Handles and Unbounded `safety_tools_cache.json` Disk Growth
- **File:** `telegram/safety_tools.py` and `telegram/bot.py`
- **Function:** `_cache_load()`, `cached()`, `load_state()`, `save_state()`, `redflag_mints()`
- **Exact Line(s):** `safety_tools.py:29, 76-94`, `bot.py:332, 345, 501`
- **Bug & Impact:** `open(...)` is called without a `with` context manager (risking truncated writes before `os.replace(tmp, ...)` if buffer isn't flushed), and `cached()` has no max-key cap — a burst of unique token scans within 15 minutes can bloat `safety_tools_cache.json` and slow every read/write under `_lock`.
- **Concrete Patch:** Wrap all `open()` calls in `with open(..., encoding="utf-8") as fh:` and cap `safety_tools_cache.json` to the most recent 500 entries:
```python
if len(c) > 500:
    c = dict(sorted(c.items(), key=lambda kv: kv[1].get("at", 0), reverse=True)[:500])
with open(tmp, "w", encoding="utf-8") as fh:
    json.dump(c, fh)
os.replace(tmp, CACHE_PATH)
```

---

### [P2-4] No Plain-Text Fallback for `parse_mode="HTML"` Send Failures
- **File:** `telegram/bot.py`
- **Function:** `warn_user()`, `wallet_notice()`, `beg_warn()`, `scan_redirect()`, `act()`
- **Exact Line(s):** `bot.py:259-267`, `bot.py:685-687`, `bot.py:735`, `bot.py:751`, `bot.py:795`
- **Bug & Impact:** `mention_html()` (`L651-L655`) properly escapes `username` and `first_name`, and `config.json` escapes `&lt;CA&gt;` in `notice_wallet`. However, if any edited template in `config.json` introduces an unescaped `<`, `>`, or `&`, Telegram returns `400 Bad Request: can't parse entities` and moderation notices silently fail.
- **Concrete Patch:** In `bot.act()` (`L265`), if `method == "sendMessage"` fails with `"can't parse entities"` while `parse_mode` is set, retry once without `parse_mode`:
```python
res = api(method, **params)
if not res.get("ok") and params.get("parse_mode") and "can't parse entities" in str(res.get("description") or "").lower():
    p2 = {k: v for k, v in params.items() if k != "parse_mode"}
    res = api(method, **p2)
```

---

## P3 — Low Priority Findings & Mobile Readability

### [P3-1] Integrate Local Phishing/Drainer Domain Feed (`job2a_phishing_drainer_domains.json`) & Add `costcopussycat.com`
- **File:** `telegram/safety_tools.py`
- **Function / Scope:** `OFFICIAL`, `link_checks()`, `link_reply()`
- **Exact Line(s):** `L594-L601`, `L643-L753`
- **Bug & Impact:** `/link` currently relies solely on a live, uncached `goplus_phishing()` API call (`L727`). If GoPlus is slow or unreachable, known wallet-drainer domains receive a yellow `"No lookalike tricks found"` reply instead of `🚩 DANGER`. Loading `job2a_phishing_drainer_domains.json` once into an in-memory `set` gives instant O(1) coverage of 493,658 verified phishing/drainer domains with zero API latency. Also add `"costcopussycat.com": "Costco Cat"` to `OFFICIAL` if used alongside `costcocat.com`.
- **Concrete Patch:**
```python
# Load once at startup (optional file, graceful fallback if absent):
_PHISH_SET = set()
_phish_path = os.path.join(HERE, "job2a_phishing_drainer_domains.json")
if os.path.exists(_phish_path):
    try:
        with open(_phish_path, encoding="utf-8") as fh:
            _PHISH_SET = set(json.load(fh).get("domains") or [])
    except Exception:
        _PHISH_SET = set()

# Inside link_reply() after c = link_checks(...):
local_hit = (c["host"].removeprefix("www.") in _PHISH_SET) or (c["base"] in _PHISH_SET)
danger = local_hit or gp_hit or (bool(c["flags"]) and not c["official"]) or (c["official"] and c["userinfo"])
```

---

### [P3-2] `watch_bot.stats()` Undercounts Wallet-Only Users & Mobile Line-Wrapping Polish
- **File:** `telegram/watch_bot.py` and `telegram/safety_tools.py`
- **Function:** `stats()` (`watch_bot.py:1201-1209`), `format_scan_report()` (`safety_tools.py:1487-1524`)
- **Exact Line(s):** `watch_bot.py:1204`, `safety_tools.py:1520-1521`
- **Bug & Impact:**
  1. `watch_bot.py:1204` computes `SELECT COUNT(DISTINCT user_id) FROM watches`, omitting users who only watch wallets (`wallet_watches`).
  2. On narrow mobile Telegram screens (~36-40 chars wide), `safety_tools.py:1521` joins two full 44-char CA URLs on one line (`solscan.io/token/{mint} · rugcheck.xyz/tokens/{mint}`, 135+ chars), causing awkward mid-CA line wraps. Put each verify link on its own line.
- **Concrete Patch:**
```sql
-- watch_bot.py:1204
SELECT COUNT(DISTINCT user_id) FROM (SELECT user_id FROM watches UNION SELECT user_id FROM wallet_watches)
```
```python
# safety_tools.py:1521
f"🔎 Verify:
• solscan.io/token/{mint}
• rugcheck.xyz/tokens/{mint}",
```
