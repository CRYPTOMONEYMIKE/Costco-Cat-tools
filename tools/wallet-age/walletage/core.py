"""Wallet Age & Funder Check (/walletage) engine. Read-only, public data only (Dec 29 2026, v2 after review).

Given a PUBLIC Solana wallet address it reports how old it is, the wallet that first sent it SOL, what that funder looks like
(known exchange from a public seed list, older wallet, or fresh throwaway) and whether the funder recently sent SOL to many
other wallets (possible "wallet factory"). Method: devs make a new wallet for every launch, so check who funded it
(@0xbenarrd, @GoldFarmer8, @DEFADE_).

Data rules (v2):
- Providers in order: api.mainnet-beta, Helius (trusted for full history), then Pocket (NOT trusted: it often drops old
  history). Each history walk uses ONE provider for every page; on any error or non-list reply the walk restarts from the
  first page on the next provider. A history that only Pocket served is "partial", never "complete".
- getTransaction: a null result moves on to the next provider. If the earliest transaction can't be read, no later sender
  is called the first funder.
- One overall deadline per check and a global request rate limit.
"""
import json
import os
import sys
import threading
import time

SD_DIR = os.environ.get("SAME_DEV_DIR") or "/workspace/tools/same-dev"
if SD_DIR not in sys.path:
    sys.path.insert(0, SD_DIR)
from samedev import net  # noqa: E402
from samedev import secret_guard  # noqa: E402
from samedev.addresses import canonicalize_address, is_solana_address  # noqa: E402

SPL_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"  # noqa: S105  # nosec B105 - public program id
TOKEN_2022_PROGRAM = "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"  # noqa: S105  # nosec B105 - public program id
CEX_FILE = os.environ.get("WALLET_AGE_CEX_FILE") or "/workspace/telegram/prepump_system/cex_addresses.json"
SIG_PAGE = 1000
MAX_PAGES = 4
FUNDER_PAGES = 1
OLDEST_TX_TO_READ = 4
FUNDER_RECENT_TX = 15
FACTORY_MIN_WALLETS = 5
FACTORY_MIN_LAMPORTS = 10_000_000      # 0.01 SOL: smaller sends are dust / rent, not funding
MAX_INPUT_CHARS = 4096
DEADLINE_SECONDS = 45.0
RATE_PER_SECOND = 8.0
DAY = 86400.0
_cex = {"map": None, "mtime": None, "checked": 0.0, "failed": False}
_tl = threading.local()
_rate = {"t": 0.0}
_rate_lock = threading.Lock()


class CheckError(Exception):
    pass


def cex_labels():
    """Exchange labels from the public seed list. Reloaded when the file changes; a failed read is retried after 60 s."""
    now = time.monotonic()
    try:
        mt = os.path.getmtime(CEX_FILE)
    except OSError:
        mt = None
    fresh = mt is not None and not _cex["failed"]
    if _cex["map"] is not None and mt == _cex["mtime"] and (fresh or now - _cex["checked"] < 60):
        return _cex["map"]
    _cex["checked"], _cex["mtime"] = now, mt
    try:
        with open(CEX_FILE, encoding="utf-8") as f:
            d = json.load(f).get("addresses") or {}
        _cex["map"] = {k: str((v or {}).get("label") or "exchange")[:60] for k, v in d.items() if is_solana_address(k)}
        _cex["failed"] = False
    except Exception:  # noqa: BLE001 - labels are optional; retried after 60 s
        _cex["map"], _cex["failed"] = {}, True
    return _cex["map"]


def _note(prov, err):
    """Provider failures are expected (rate limits, outages); record the type only, then try the next provider."""
    sys.stderr.write("wallet_age: %s failed: %s\n" % (prov[0], type(err).__name__))


def providers():
    eps = [("mainnet-beta", net.MAINNET_RPC, True)]
    h = net.helius_endpoint()
    if h:
        eps.append(("helius", h, True))
    eps.append(("pocket", net.POCKET_RPC, False))
    return eps


def _throttle():
    with _rate_lock:
        now = time.monotonic()
        wait = _rate["t"] + 1.0 / RATE_PER_SECOND - now
        _rate["t"] = max(now, _rate["t"] + 1.0 / RATE_PER_SECOND)
    if wait > 0:
        time.sleep(wait)


def call(prov, method, params, transport=None):
    """One request to one provider. transport(provider_name, method, params) replaces the network in tests."""
    dl = getattr(_tl, "deadline", None)
    if dl is not None and time.monotonic() > dl:
        raise CheckError("deadline")
    name, url, _trusted = prov
    if transport is not None:
        return transport(name, method, params)
    _throttle()
    left = None if dl is None else dl - time.monotonic()
    if left is not None and left <= 0:
        raise CheckError("deadline")   # rechecked after waiting in the rate limiter
    # one network attempt takes up to ~12 s: only allow a retry when two attempts still fit before the deadline
    if left is not None and left < 13:
        # review #8: the deadline is hard: a request that can't finish in time is abandoned
        return _bounded(lambda: net.rpc_request(url, method, params, retries=0), left)
    return net.rpc_request(url, method, params, retries=1 if (left is None or left > 26) else 0)


def _bounded(fn, seconds):
    box = {}

    def go():
        try:
            box["r"] = fn()
        except Exception as e:  # noqa: BLE001 - re-raised in the caller
            box["e"] = e
    th = threading.Thread(target=go, daemon=True)
    th.start()
    th.join(max(0.0, seconds))
    if th.is_alive():
        raise CheckError("deadline")
    if "e" in box:
        raise box["e"]
    return box.get("r")


def _provs(transport):
    if transport is not None:
        return getattr(transport, "providers", [("mainnet-beta", "", True), ("helius", "", True), ("pocket", "", False)])
    return providers()


def classify_input(text):
    """('secret'|'wallet'|'empty'|'invalid'|'multiple'|'too_long', wallet)."""
    text = (text or "").strip()
    if not text:
        return "empty", None
    if len(text) > MAX_INPUT_CHARS:
        return ("secret", None) if _secret(text[:20000]) else ("too_long", None)
    if _secret(text):
        return "secret", None
    found = []
    for raw in text.replace(",", " ").split():
        tok = raw.strip("<>()[]{}'\".;:")
        if "/" in tok:
            parts = [p for p in tok.split("?")[0].split("#")[0].split("/") if p]
            tok = parts[-1] if parts else ""
        try:
            canon = canonicalize_address(tok)
        except Exception:  # noqa: BLE001
            canon = None
        if canon and is_solana_address(canon):
            found.append(canon)
    found = list(dict.fromkeys(found))
    if len(found) > 1:
        return "multiple", None
    if found:
        return "wallet", found[0]
    return "invalid", None


def _secret(text):
    try:
        return bool(secret_guard.is_secret(text[:20000]))
    except Exception:  # noqa: BLE001 - fail closed
        return len(text.split()) >= 12 or len(text) >= 64


def account_kind(address, transport=None):
    """'wallet' | 'empty' | 'mint' | 'token_account' | 'program' | 'unknown' (lookup failed: do not guess)."""
    for prov in _provs(transport):
        try:
            res = call(prov, "getAccountInfo", [address, {"encoding": "jsonParsed"}], transport)
        except CheckError:
            raise
        except Exception as e:  # noqa: BLE001
            _note(prov, e)
            continue
        if not isinstance(res, dict) or "value" not in res:
            continue   # malformed reply: try the next provider
        val = res.get("value")
        if val is None:
            if prov[2]:
                return "empty"
            continue   # an empty answer from an untrusted provider proves nothing
        if not isinstance(val, dict) or not isinstance(val.get("owner"), str) or not val.get("owner"):
            continue   # review #9: an account object without an owner is malformed: try the next provider
        data = val.get("data")
        if val.get("owner") in (SPL_TOKEN_PROGRAM, TOKEN_2022_PROGRAM) and isinstance(data, dict):
            parsed = data.get("parsed")
            if isinstance(parsed, dict) and parsed.get("type") == "mint":
                return "mint"
            return "token_account"
        if val.get("executable"):
            return "program"
        return "wallet"
    return "unknown"


def history(addr, pages, transport=None):
    """Walk signatures newest -> oldest with ONE provider; restart on the next provider after any failure.
    status: complete | capped | partial (only an untrusted provider answered) | failed."""
    for prov in _provs(transport):
        out = {"count": 0, "status": "failed", "oldest": None, "oldest_sigs": [], "provider": prov[0]}
        before = None
        last_page = []
        ok = True
        for i in range(pages):
            p = {"limit": SIG_PAGE}
            if before:
                p["before"] = before
            try:
                res = call(prov, "getSignaturesForAddress", [addr, p], transport)
            except CheckError:
                raise
            except Exception:  # noqa: BLE001
                ok = False
                break
            if not isinstance(res, list) or any(not isinstance(s, dict) or not s.get("signature") for s in res):
                ok = False   # malformed page or missing pagination cursor: restart on the next provider
                break
            out["count"] += len(res)
            if res:
                last_page = res
                out["oldest"] = res[-1].get("blockTime")
                before = res[-1].get("signature")
            if len(res) < SIG_PAGE:
                out["status"] = "complete" if prov[2] else "partial"
                break
            if i == pages - 1:
                out["status"] = "capped" if prov[2] else "partial"   # untrusted provider: never "confirmed busy"
        if not ok:
            continue
        good = [s for s in reversed(last_page) if not s.get("err")]
        out["oldest_sigs"] = [s.get("signature") for s in good[:OLDEST_TX_TO_READ] if s.get("signature")]
        return out
    return {"count": 0, "status": "failed", "oldest": None, "oldest_sigs": [], "provider": None}


def _tx_ok(res):
    """review #9: a usable transaction has message.instructions and accountKeys lists and a meta with "err"."""
    if not isinstance(res, dict):
        return False
    tx, meta = res.get("transaction"), res.get("meta")
    msg = tx.get("message") if isinstance(tx, dict) else None
    return (isinstance(msg, dict) and isinstance(msg.get("instructions"), list)
            and isinstance(msg.get("accountKeys"), list) and isinstance(meta, dict) and "err" in meta)


def get_tx(sig, transport=None):
    """Transaction from the first provider that actually has it (null results move on)."""
    for prov in _provs(transport):
        try:
            res = call(prov, "getTransaction", [sig, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0}], transport)
        except CheckError:
            raise
        except Exception as e:  # noqa: BLE001
            _note(prov, e)
            continue
        if _tx_ok(res):
            return res
    return None


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _parsed_transfer(ins):
    if not isinstance(ins, dict) or ins.get("program") != "system":
        return None
    p = ins.get("parsed")
    if not isinstance(p, dict) or p.get("type") not in ("transfer", "createAccount", "transferWithSeed"):
        return None
    info = p.get("info") or {}
    src = info.get("source")
    dst = info.get("destination") or info.get("newAccount")
    if is_solana_address(str(src or "")) and is_solana_address(str(dst or "")):
        return (src, dst, _num(info.get("lamports")), p.get("type"))
    return None


def ordered_transfers(tx):
    """System transfers in execution order: each top-level instruction followed by its inner instructions."""
    if not isinstance(tx, dict):
        return []
    top = ((tx.get("transaction") or {}).get("message") or {}).get("instructions") or []
    inner = {}
    for grp in ((tx.get("meta") or {}).get("innerInstructions") or []):
        if isinstance(grp, dict):
            inner.setdefault(grp.get("index"), []).extend(grp.get("instructions") or [])
    out = []
    for i, ins in enumerate(top):
        for x in [ins] + inner.get(i, []):
            t = _parsed_transfer(x)
            if t:
                out.append(t)
    return out


def first_funder(wallet, oldest_sigs, transport=None):
    """status found (exact or fee-payer guess) | incomplete (earliest tx unreadable) | not_found."""
    for sig in oldest_sigs:
        tx = get_tx(sig, transport)
        if not isinstance(tx, dict):
            return {"status": "incomplete"}
        meta = tx.get("meta") or {}
        if meta.get("err"):
            continue
        for src, dst, lam, _typ in ordered_transfers(tx):
            if dst == wallet and src != wallet and lam > 0:
                return {"status": "found", "funder": src, "lamports": lam, "time": tx.get("blockTime"), "exact": True}
        keys = [k.get("pubkey") if isinstance(k, dict) else k
                for k in ((tx.get("transaction") or {}).get("message") or {}).get("accountKeys") or []]
        if wallet in keys and keys and keys[0] != wallet and is_solana_address(str(keys[0])):
            i = keys.index(wallet)
            pre, post = meta.get("preBalances") or [], meta.get("postBalances") or []
            if i < len(pre) and i < len(post) and post[i] > pre[i]:
                return {"status": "found", "funder": keys[0], "lamports": post[i] - pre[i], "time": tx.get("blockTime"),
                        "exact": False}
    return {"status": "not_found"}


def factory_sign(funder, skip_wallet, transport=None):
    """How many different accounts the funder sent 0.01+ SOL to in its recent transactions (reads counted honestly)."""
    sigs = None
    for prov in _provs(transport):
        try:
            res = call(prov, "getSignaturesForAddress", [funder, {"limit": FUNDER_RECENT_TX}], transport)
        except CheckError:
            raise
        except Exception as e:  # noqa: BLE001
            _note(prov, e)
            continue
        if isinstance(res, list):
            sigs = [s.get("signature") for s in res if isinstance(s, dict) and not s.get("err") and s.get("signature")]
            break
    if sigs is None:
        return None
    dests, read_ok = set(), 0
    for sig in sigs[:FUNDER_RECENT_TX]:
        tx = get_tx(sig, transport)
        if not isinstance(tx, dict):
            continue
        read_ok += 1
        if (tx.get("meta") or {}).get("err"):
            continue   # failed transaction: its transfers never happened
        for s, d, lam, typ in ordered_transfers(tx):
            if typ == "transfer" and s == funder and d not in (skip_wallet, funder) and lam >= FACTORY_MIN_LAMPORTS:
                dests.add(d)
    return {"asked": len(sigs[:FUNDER_RECENT_TX]), "read": read_ok, "wallets_funded": len(dests)}


def age_days(ts, now):
    return None if not ts else max(0.0, (now - float(ts)) / DAY)


def check(wallet, transport=None, now=None, deadline=DEADLINE_SECONDS):
    """Full read-only check. Returns a result dict for render."""
    now = time.time() if now is None else now
    _tl.deadline = time.monotonic() + deadline
    r = {"wallet": wallet, "notes": []}
    try:
        r["kind"] = account_kind(wallet, transport)
        if r["kind"] in ("mint", "token_account", "program", "unknown"):
            return r
        r["self_label"] = cex_labels().get(wallet)
        h = history(wallet, MAX_PAGES, transport)
        r["history"] = h
        r["age_days"] = age_days(h["oldest"], now) if h["status"] in ("complete", "capped") else None
        r["funder"] = None
        if h["status"] == "complete" and h["oldest_sigs"]:
            ff = first_funder(wallet, h["oldest_sigs"], transport)
            r["funder_status"] = ff["status"]
            if ff["status"] == "found":
                r.update(funder=ff["funder"], fund_sol=ff["lamports"] / 1e9, fund_time=ff["time"], funder_exact=ff["exact"])
        if r["funder"]:
            f = r["funder"]
            r["funder_label"] = cex_labels().get(f)
            fh = history(f, FUNDER_PAGES, transport)
            r["funder_history"] = fh
            r["funder_age_days"] = age_days(fh["oldest"], now) if (fh["oldest"] and fh["status"] == "complete") else None
            if fh["status"] in ("failed", "partial"):
                r["notes"].append("funder_age")
            if not r["funder_label"]:
                r["factory"] = factory_sign(f, wallet, transport)
                fac = r["factory"]
                if fac is None or fac["read"] < fac["asked"]:
                    r["notes"].append("factory")
    except CheckError:
        r["timed_out"] = True
    finally:
        _tl.deadline = None
    return r
