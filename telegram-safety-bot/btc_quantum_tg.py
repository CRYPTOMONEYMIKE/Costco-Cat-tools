#!/usr/bin/env python3
"""/btcquantum Bitcoin Public Key Exposure for the Costco Cat group (Dec 29 2026).

Checks a public Bitcoin address for signs that its public key is already visible on-chain, which matters for
future quantum risk. A long-term consideration, not an immediate emergency.
/btcquantum <bitcoin address>
The /tools button asks for the address in a private chat.
Free public mempool.space API only, no Helius, read-only, stores no member data.
Downloads are bounded (size cap, overall deadline, redirects refused before following).
Missing or failed data is shown as "unknown", never as "not exposed".
Moderation: this tool never exempts anything from moderation (mod_input_ok is always False).
Config: config.json -> "btc_quantum": {"mode": "off|admins|public", "user_cooldown_seconds": 10, "cache_seconds": 600}.
"""
import json
import math
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "btcquantum"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 10, "cache_seconds": 600}
MOD_EXEMPT = False
RUN_ON_OPEN = False
COMMANDS = ("btcquantum",)
MENU_BUTTON = {"text": "\u269B\uFE0F Bitcoin Public Key Exposure", "callback_data": "btcquantum:open"}
ICON = "\u269B\uFE0F"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
HOST = "mempool.space"
MAX_BYTES = 2_000_000
FETCH_DEADLINE = 20.0
CHUNK = 64 * 1024
MAX_TX_PAGES = 3          # 50 recent + up to 2 x 25 older confirmed pages
JOBS = GB.Jobs(max_running=2, max_waiting=6)
COOL = GB.Cooldown()
SYNC = False
FETCH_FN = None      # test hook: FETCH_FN(url) -> parsed JSON

USAGE = (ICON + " Bitcoin Public Key Exposure\n\nSend a public Bitcoin address, like:\n"
         "/btcquantum bc1q...\n\nNever send a seed phrase or private key.\n\n" + NFA)
UNKNOWN = ICON + " I couldn't check that address right now, so this is unknown. Please try again in a few minutes.\n\n" + NFA

LIMITS = {"user_cooldown_seconds": (0.0, 3600.0), "cache_seconds": (30.0, 86400.0)}

_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_RE = re.compile(r"^[13][%s]{25,34}$" % _B58)
_BECH32_RE = re.compile(r"^bc1[02-9ac-hj-np-z]{6,87}$")
_BECH32_UPPER_RE = re.compile(r"^BC1[02-9AC-HJ-NP-Z]{6,87}$")


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            top = json.load(f)
        section = top.get("btc_quantum") if isinstance(top, dict) else None
        if isinstance(section, dict):
            c.update(section)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("btc_quantum config read failed: %s\n" % type(e).__name__)
    for key, (lo, hi) in LIMITS.items():
        v = c.get(key)
        ok = isinstance(v, (int, float)) and not isinstance(v, bool)
        if ok:
            try:
                ok = math.isfinite(v) and lo <= v <= hi
            except OverflowError:
                ok = False
        c[key] = float(v) if ok else float(DEFAULTS[key])
    if not isinstance(c.get("mode"), str) or c["mode"].lower() not in ("off", "admins", "public"):
        c["mode"] = "off"
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return USAGE.rsplit("\n\n" + NFA, 1)[0]


def redact_for_log(text):
    return None


def mod_input_ok(rest):
    """Never exempt."""
    return False


# ---------- address checks ----------
_B32 = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def _polymod(values):
    gen = (0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3)
    chk = 1
    for v in values:
        b = chk >> 25
        chk = ((chk & 0x1FFFFFF) << 5) ^ v
        for i in range(5):
            chk ^= gen[i] if ((b >> i) & 1) else 0
    return chk


def _hrp_expand(hrp):
    return [ord(x) >> 5 for x in hrp] + [0] + [ord(x) & 31 for x in hrp]


def _convertbits(data, frm, to):
    acc = bits = 0
    out = []
    maxv = (1 << to) - 1
    for value in data:
        acc = (acc << frm) | value
        bits += frm
        while bits >= to:
            bits -= to
            out.append((acc >> bits) & maxv)
    if bits >= frm or ((acc << (to - bits)) & maxv):
        return None
    return out


def bech32_info(addr):
    """(witness version, program length) for a valid mainnet bech32/bech32m address, else None."""
    if addr != addr.lower() and addr != addr.upper():
        return None
    a = addr.lower()
    pos = a.rfind("1")
    if pos != 2 or a[:2] != "bc":
        return None
    data = []
    for ch in a[pos + 1:]:
        if ch not in _B32:
            return None
        data.append(_B32.index(ch))
    if len(data) < 7:
        return None
    chk = _polymod(_hrp_expand("bc") + data)
    vals = data[:-6]
    if not vals:
        return None
    witver = vals[0]
    prog = _convertbits(vals[1:], 5, 8)
    if prog is None or not (2 <= len(prog) <= 40):
        return None
    if witver == 0:
        if chk != 1 or len(prog) not in (20, 32):
            return None
    elif chk != 0x2BC830A3 or witver > 16:
        return None
    return witver, len(prog)


def base58check_version(addr):
    n = 0
    for ch in addr:
        if ch not in _B58:
            return None
        n = n * 58 + _B58.index(ch)
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    raw = b"\x00" * (len(addr) - len(addr.lstrip("1"))) + raw
    if len(raw) != 25:
        return None
    import hashlib
    if hashlib.sha256(hashlib.sha256(raw[:-4]).digest()).digest()[:4] != raw[-4:]:
        return None
    return raw[0]


def address_type(addr):
    """'p2pkh', 'p2sh', 'p2wpkh', 'p2wsh', 'p2tr', 'witness_other' or None if not a valid mainnet address."""
    if _B58_RE.match(addr):
        v = base58check_version(addr)
        return {0: "p2pkh", 5: "p2sh"}.get(v)
    if _BECH32_RE.match(addr) or _BECH32_UPPER_RE.match(addr):
        info = bech32_info(addr)
        if info is None:
            return None
        ver, ln = info
        if ver == 0:
            return "p2wpkh" if ln == 20 else "p2wsh"
        if ver == 1 and ln == 32:
            return "p2tr"
        return "witness_other"
    return None


TYPE_LABEL = {"p2pkh": "Legacy (P2PKH, starts with 1)", "p2sh": "Script (P2SH, starts with 3)",
              "p2wpkh": "Native SegWit (P2WPKH, bc1q)", "p2wsh": "SegWit script (P2WSH, bc1q)",
              "p2tr": "Taproot (P2TR, bc1p)", "witness_other": "Newer witness version"}


# ---------- fetching ----------
_cache = {}
_lock = threading.Lock()
_key_locks = {}
_fail = {}
FAIL_TTL = 60.0


class FetchFailed(Exception):
    pass


def _ok_url(url):
    try:
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" or (parts.hostname or "").lower() != HOST:
            return False
        if parts.username is not None or parts.password is not None or "@" in parts.netloc:
            return False
        return parts.port in (None, 443)
    except ValueError:
        return False


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _ok_url(newurl):
            raise urllib.error.HTTPError(newurl, code, "redirect outside mempool.space refused", headers, fp)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        # Round 2 L5: a redirected request only gets the time left in the whole check.
        left = _remaining()
        if left <= 0:
            raise TimeoutError("mempool check deadline")
        # Stablecoin review L2: urllib opens the redirected request with the ORIGINAL request's timeout,
        # so set that one (and the new request) to the time left.
        t = min(10.0, left)
        req.timeout = t
        if new is not None:
            new.timeout = t
        return new


_OPENER = urllib.request.build_opener(_SameHostRedirect)


CHECK_DEADLINE = 20.0
_deadline = threading.local()
NEGATIVE_TTL = 120.0     # L6: "no spend found" results are cached for a shorter time


class InvalidData(ValueError):
    """Missing, malformed or inconsistent API data."""


def _remaining():
    d = getattr(_deadline, "at", None)
    if d is None:
        return CHECK_DEADLINE
    return d - time.monotonic()


def _fetch(url):
    if FETCH_FN is not None:
        return FETCH_FN(url)
    if not _ok_url(url):
        raise ValueError("unexpected url")
    req = urllib.request.Request(url, headers={"User-Agent": "CostcoCat-btc-quantum/1.0", "Accept": "application/json"})
    # L8: one deadline for the whole check; each request only gets the time that is left.
    deadline = time.monotonic() + max(0.0, min(FETCH_DEADLINE, _remaining()))
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("mempool check deadline")
    buf = bytearray()
    with _OPENER.open(req, timeout=min(10.0, left)) as r:  # noqa: S310 - fixed https host, redirects checked first
        if not _ok_url(r.geturl()):
            raise ValueError("redirected")
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError("mempool download deadline")
            chunk = r.read1(CHUNK) if hasattr(r, "read1") else r.read(CHUNK)
            if not chunk:
                break
            buf += chunk
            if len(buf) > MAX_BYTES:
                raise ValueError("too big")
        # Round 2 L5: check the deadline again when the download ends.
        if time.monotonic() > deadline:
            raise TimeoutError("mempool download deadline")
    return json.loads(bytes(buf))


class _NoRelease:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _prune_locked():
    now = time.time()
    for k in [k for k, t in _fail.items() if now - t >= FAIL_TTL]:
        _fail.pop(k, None)
    if len(_key_locks) > 500 or len(_fail) > 500:
        for k, lk in list(_key_locks.items()):
            if not lk.locked() and k not in _cache:
                _key_locks.pop(k, None)


def _cached(key, url, validate=None, ttl=None):
    if ttl is None:
        ttl = float(cfg().get("cache_seconds", 600))
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < min(ttl, hit[2]):
            return hit[1]
        kl = _key_locks.setdefault(key, threading.Lock())
    # Round 2 L5: waiting for another check of the same address is limited by the time left.
    wait = _remaining()
    if wait <= 0 or not kl.acquire(timeout=wait):
        raise TimeoutError("mempool check deadline")
    try:
      with _NoRelease():
          with _lock:
              hit = _cache.get(key)
              if hit and time.time() - hit[0] < min(ttl, hit[2]):
                  return hit[1]
              failed_at = _fail.get(key)
              if failed_at and time.time() - failed_at < FAIL_TTL:
                  raise FetchFailed(key)
          try:
              data = _fetch(url)
              # L7: validate before caching; invalid responses use the 60 s failure cache.
              if validate is not None:
                  validate(data)
          except Exception:
              with _lock:
                  _fail[key] = time.time()
                  _prune_locked()   # L7: prune on failures too
              raise
          with _lock:
              _fail.pop(key, None)
              _cache[key] = (time.time(), data, ttl)
              if len(_cache) > 200:
                  for k in sorted(_cache, key=lambda k: _cache[k][0])[:100]:
                      _cache.pop(k, None)
              _prune_locked()
          return data



    finally:
        kl.release()


def clear_cache():
    with _lock:
        _cache.clear()
        _fail.clear()
        for k, lk in list(_key_locks.items()):
            if not lk.locked():
                _key_locks.pop(k, None)


# ---------- analysis ----------
_TXID_RE = re.compile(r"[0-9a-f]{64}")
_ADDR_PREVOUT_TYPES = {"p2pkh", "p2sh", "v0_p2wpkh", "v0_p2wsh", "v1_p2tr"}


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None


def _stats_ok(st, need_sums):
    """Counts must be present non-negative ints. Chain stats also need sums (used for the balance)."""
    if not isinstance(st, dict):
        return False
    keys = ["funded_txo_count", "spent_txo_count", "tx_count"] + (["funded_txo_sum", "spent_txo_sum"] if need_sums else [])
    vals = {k: _int(st.get(k)) for k in keys}
    if any(v is None for v in vals.values()):
        return False
    if vals["spent_txo_count"] > vals["funded_txo_count"]:
        return False
    if need_sums and vals["spent_txo_sum"] > vals["funded_txo_sum"]:
        return False
    if vals["tx_count"] == 0 and (vals["funded_txo_count"] or vals["spent_txo_count"]):
        return False
    # Round 2 L4: no outputs means the matching sum must be zero.
    if need_sums:
        if vals["funded_txo_count"] == 0 and vals["funded_txo_sum"] != 0:
            return False
        if vals["spent_txo_count"] == 0 and vals["spent_txo_sum"] != 0:
            return False
    return True


def _same_address(got, addr):
    """Round 2 L4: Base58 addresses match exactly (case matters). Bech32 matches only in uniform case."""
    if addr.lower().startswith("bc1"):
        if got != got.lower() and got != got.upper():
            return False
        return got.lower() == addr.lower()
    return got == addr


def _validate_addr_response(info, addr):
    """M2: require the matching address and complete, consistent chain and mempool stats."""
    if not isinstance(info, dict):
        raise InvalidData("not an object")
    got = info.get("address")
    if not isinstance(got, str) or not _same_address(got, addr):
        raise InvalidData("address mismatch")
    if not _stats_ok(info.get("chain_stats"), True) or not _stats_ok(info.get("mempool_stats"), False):
        raise InvalidData("bad stats")
    return info


def _validate_tx_rows(rows):
    """M2: every row needs a txid, a status, and vin entries whose prevout is present (null only for coinbase)."""
    if not isinstance(rows, list):
        raise InvalidData("txs not a list")
    for t in rows:
        if not isinstance(t, dict):
            raise InvalidData("bad tx row")
        txid = t.get("txid")
        if not isinstance(txid, str) or not _TXID_RE.fullmatch(txid):
            raise InvalidData("bad txid")
        st = t.get("status")
        if not isinstance(st, dict) or not isinstance(st.get("confirmed"), bool):
            raise InvalidData("bad status")
        vin = t.get("vin")
        if not isinstance(vin, list) or not vin:
            raise InvalidData("bad vin")
        for v in vin:
            if not isinstance(v, dict) or "prevout" not in v:
                raise InvalidData("bad vin entry")
            prev = v.get("prevout")
            if prev is None:
                if v.get("is_coinbase") is not True:
                    raise InvalidData("missing prevout")
            elif not isinstance(prev, dict) or not isinstance(prev.get("scriptpubkey_type"), str):
                raise InvalidData("bad prevout")
            else:
                # Round 2 L4: standard address types must carry a string address.
                if prev["scriptpubkey_type"] in _ADDR_PREVOUT_TYPES and not isinstance(prev.get("scriptpubkey_address"), str):
                    raise InvalidData("prevout address missing")
    return rows


def _spends_address(tx, addr):
    for vin in tx.get("vin") or []:
        prev = vin.get("prevout") if isinstance(vin, dict) else None
        if isinstance(prev, dict) and str(prev.get("scriptpubkey_address") or "").lower() == addr.lower():
            return True
    return False


def find_spend(addr, stats_tx_count):
    """(spent_seen, complete). Walk recent transactions, bounded by MAX_TX_PAGES. Raises on invalid data."""
    base = "https://%s/api/address/%s/txs" % (HOST, addr)
    rows = _cached("txs:" + addr, base, validate=_validate_tx_rows)
    seen = {t["txid"] for t in rows}
    if any(_spends_address(t, addr) for t in rows):
        return True, True, False
    pages = 1
    confirmed = [t for t in rows if t["status"].get("confirmed")]
    last = confirmed[-1]["txid"] if confirmed else None
    exhausted = len(rows) < 50
    cut_short = False
    while pages < MAX_TX_PAGES and last and not exhausted and len(seen) < stats_tx_count:
        more = _cached("txs:%s:%s" % (addr, last), base + "/chain/" + last, validate=_validate_tx_rows)
        pages += 1
        if any(_spends_address(t, addr) for t in more):
            return True, True, False
        new = [t for t in more if t["txid"] not in seen]
        if not new:
            cut_short = True   # repeated or empty page: history is incomplete, not long
            break
        seen.update(t["txid"] for t in new)
        last = new[-1]["txid"]
        if len(more) < 25:
            exhausted = True
    complete = len(seen) >= stats_tx_count
    # Round 2 L6: "too much history" only when the page limit was reached with full pages.
    limited = (not complete) and pages >= MAX_TX_PAGES and not exhausted and not cut_short
    return False, complete, limited


def check(addr):
    info = _cached("addr:" + addr, "https://%s/api/address/%s" % (HOST, addr),
                   validate=lambda d: _validate_addr_response(d, addr))
    cs, ms = info["chain_stats"], info["mempool_stats"]
    return {"funded": cs["funded_txo_count"], "spent": cs["spent_txo_count"], "tx_count": cs["tx_count"],
            "balance": cs["funded_txo_sum"] - cs["spent_txo_sum"],
            "mempool_spent": ms["spent_txo_count"], "mempool_activity": ms["funded_txo_count"] + ms["spent_txo_count"]}


def _cache_note():
    mins = float(cfg().get("cache_seconds", 600)) / 60.0
    if mins >= 1:
        txt = "%d minute%s" % (int(mins), "" if int(mins) == 1 else "s") if mins == int(mins) else "%.1f minutes" % mins
    else:
        txt = "%d seconds" % int(mins * 60)
    return "This result can be up to %s old." % txt


NO_SPEND = ("We found no spend from this address. This checks only this address. The same key could still be "
            "visible if it was used in another way.")


def answer(rest):
    addr = str(rest or "").strip()
    if not addr:
        return USAGE
    if len(addr) > 100 or " " in addr:
        return ICON + " Send one public Bitcoin address only.\n\n" + NFA
    kind = address_type(addr)
    if kind is None:
        return ICON + " That doesn't look like a valid mainnet Bitcoin address. Check it and try again.\n\n" + NFA
    if addr.startswith("BC1"):
        addr = addr.lower()
    _deadline.at = time.monotonic() + CHECK_DEADLINE
    try:
        return _answer_checked(addr, kind)
    finally:
        _deadline.at = None


def _answer_checked(addr, kind):
    try:
        st = check(addr)
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("btc_quantum address failed: %s\n" % type(e).__name__)
        return UNKNOWN
    lines = ["%s Bitcoin Public Key Exposure" % ICON, "Address type: %s" % TYPE_LABEL.get(kind, "unknown")]
    lines.append("Confirmed balance: %.8f BTC" % (st["balance"] / 1e8))
    spent = st["spent"]
    script_type = kind in ("p2sh", "p2wsh")
    negative = False
    if kind == "p2tr":
        verdict = ("exposed", "Exposed: anyone who has this Taproot address can read its output key (a public key) "
                              "from the address itself.")
    elif st["mempool_spent"] > 0:
        verdict = ("exposed", "Exposed: an unconfirmed transaction spends from this address.")
    elif spent > 0:
        if script_type:
            verdict = ("exposed", "Exposed: this address has spent before (%d spent output%s), so the script behind "
                                  "it is now public. Scripts usually show public keys, so treat this address as "
                                  "exposed." % (spent, "" if spent == 1 else "s"))
        else:
            verdict = ("exposed", "Exposed: this address has spent before (%d spent output%s), and spending reveals "
                                  "its public key on-chain." % (spent, "" if spent == 1 else "s"))
    elif st["funded"] == 0 and st["tx_count"] == 0:
        verdict = ("unused", "No transactions found for this address. " + NO_SPEND)
        negative = True
    else:
        try:
            seen, complete, limited = find_spend(addr, st["tx_count"])
        except Exception as e:  # noqa: BLE001
            # L5: a failed or invalid transaction download is a failed check, not "too much history".
            sys.stderr.write("btc_quantum txs failed: %s\n" % type(e).__name__)
            return UNKNOWN
        if seen:
            if script_type:
                verdict = ("exposed", "Exposed: a recent transaction spends from this address, so the script behind "
                                      "it is now public. Scripts usually show public keys, so treat this address as "
                                      "exposed.")
            else:
                verdict = ("exposed", "Exposed: a recent transaction spends from this address, which reveals its "
                                      "public key.")
        elif complete:
            verdict = ("not_exposed", NO_SPEND)
            negative = True
        elif not limited:
            return UNKNOWN
        else:
            verdict = ("partial", "Partial result: no spend was found in the recent history checked, but this address "
                                  "has too much history to inspect fully, so exposure is unknown.")
    if st["mempool_activity"] and verdict[0] in ("not_exposed", "unused"):
        verdict = ("unknown", "Unknown: this address has unconfirmed activity in the mempool, so check again after it "
                              "confirms.")
        negative = False
    lines.append("")
    lines.append(verdict[1])
    if kind in ("p2sh", "p2wsh") and verdict[0] not in ("exposed",):
        lines.append("Note: for this address type, spending reveals the script behind it, which usually shows public keys.")
    lines.append("")
    lines.append("Public key = the public half of the key pair that controls the coins. If it is visible, a future "
                 "quantum computer could someday use it to work out the private key.")
    lines.append("This is about long-term quantum risk, not an emergency. Reusing an address after spending keeps "
                 "the key exposed.")
    lines.append(_cache_note())
    lines.append("Source: mempool.space")
    lines.append("")
    lines.append(NFA)
    if negative:
        # L6: shorten the cache for negative results by re-stamping with a shorter ttl.
        with _lock:
            for k in ("addr:" + addr, "txs:" + addr):
                hit = _cache.get(k)
                if hit:
                    _cache[k] = (hit[0], hit[1], min(hit[2], NEGATIVE_TTL))
    return "\n".join(lines)


def _work(B, msg, rest, private):
    try:
        text = answer(rest)
    except Exception as e:  # noqa: BLE001
        B.log("btc_quantum_error", error=type(e).__name__)
        text = UNKNOWN
    GB.send(B, msg, text, private, "command:/btcquantum")


def _pasted_secret(rest):
    s = str(rest or "").strip()
    # WIF private keys (5/K/L...) and extended private keys are secrets even though they look like addresses.
    if re.fullmatch(r"[5KL][%s]{50,51}" % _B58, s) or re.match(r"^(xprv|yprv|zprv|tprv)", s, re.I):
        return True
    try:
        import dm_secret_guard
        if dm_secret_guard._strict_secret(s):
            return True
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("btc_quantum strict secret check failed: %s\n" % type(e).__name__)
    try:
        return bool(GB.is_secret(s))
    except Exception:  # noqa: BLE001
        return len(s.split()) >= 12


def run_secret_refusal(B, msg, private):
    GB.delete(B, msg, private, "btc_quantum_secret_paste")
    B.log("btc_quantum_secret_refused", private=private)
    GB.send(B, msg, "STOP. That looks like a seed phrase or private key. I deleted it if I could. "
            "Never share it with anyone, not even a bot. If you pasted it anywhere online, move your funds to a new wallet.",
            private, "btc_quantum_secret_warning")
    return True


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    if rest and _pasted_secret(rest):
        return run_secret_refusal(B, msg, private)
    uid = (msg.get("from") or {}).get("id")
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))) and not B.is_privileged(msg):
        if not COOL.hit("c:%s" % uid, float(cfg().get("user_cooldown_seconds", 10))):
            GB.send(B, msg, "One moment, please. Try again in a few seconds.", private, "btc_quantum_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, rest, private), sync=SYNC):
        GB.send(B, msg, ICON + " Bitcoin Public Key Exposure is busy right now. Please try again in a minute.", private,
                "btc_quantum_busy")
    return True
