#!/usr/bin/env python3
"""/holderrank (alias /myrank) Holder Rank Flex Card for the Costco Cat group (Dec 29 2026). Free for everyone.

A $CCAT holder pastes their PUBLIC Solana wallet and gets their holder rank (by $CCAT balance, owners grouped) plus a
shareable PNG card. Holder list: getProgramAccounts on public Solana RPC (mainnet-beta first, then backups; Helius is not
used). Reached through guided_tools.py (/tools -> "Your Wallet & Bags" -> "Holder Rank Flex Card").
Seed phrases and private keys are refused before the cooldown, never echoed or logged, and deleted when possible.
Missing or failed data is reported as "couldn't check", never as a rank. Read-only.
Config: config.json -> "holder_rank": {"mode": "off|admins|public", "user_cooldown_seconds": 20}.
"""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.request

import dm_waiting
import guided_base as GB

HERE = os.path.dirname(os.path.abspath(__file__))
SD_DIR = os.environ.get("SAME_DEV_DIR") or os.path.join(os.path.dirname(HERE), "tools", "same-dev")   # L3
if SD_DIR not in sys.path:
    sys.path.insert(0, SD_DIR)
WA_DIR = os.environ.get("WALLET_AGE_DIR") or os.path.join(os.path.dirname(HERE), "tools", "wallet-age")
if WA_DIR not in sys.path:
    sys.path.insert(0, WA_DIR)

KEY = "holderrank"
CFG_PATH = os.path.join(HERE, "config.json")
DEFAULTS = {"mode": "off", "user_cooldown_seconds": 20, "cache_seconds": 300}
MOD_EXEMPT = True
COMMANDS = ("holderrank", "myrank")
MENU_BUTTON = {"text": "\U0001F3C6 Holder Rank Flex Card", "callback_data": "holderrank:open"}
ICON = "\U0001F3C6"
NFA = "NFA \u00B7 DYOR \U0001F431\U0001F6E1\uFE0F"
CCAT_MINT = "EYwSS8FoY6ifCjorwBrxPgEMwpZmh1xF47jofDwqEoJH"
TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
# M1 (Dec 29 review): publicnode refuses getProgramAccounts without a token (HTTP 403), so it is not a backup.
# No other free public RPC answered getProgramAccounts on Dec 29 2026 (drpc, ankr, onfinality, tatum, leorpc,
# blockpi, 1rpc all refused). Backup = the last good holder list, up to SNAPSHOT_MAX_AGE seconds old, with its age shown.
RPCS = ("https://api.mainnet-beta.solana.com",)
SNAPSHOT_MAX_AGE = 1800
SYSTEM_PROGRAM = "11111111111111111111111111111111"
# Not people: liquidity pools / lockers (RugCheck labels 2P5Ls... "Meteora DBC Pool", AMM) and burn addresses.
EXCLUDED_TOKEN_ACCOUNTS = {
    "2P5LsCZpEUGxyMWb5iNvF9fq9rusJvYbsCEtXzLpGpqo": "Meteora DBC pool",
    "F6NjJLzBLJrV16Lsi2wLUbQthJ3kJSRJhpXqgyCdzqQg": "Meteora DBC pool",
    "6PRiSiMaCFTYmtuVHqLFq9zcesurtd443SeUr5aDCEFH": "Printr Stake Pool locker",
}
EXCLUDED_OWNERS = {
    "FhVo3mqL8PW5pH5U2CN4XE33DokiyZnUwuGpH2hmHLuM": "Meteora DBC pool",
    SYSTEM_PROGRAM: "burn address",
}
BASIS = ("Holders = wallets with a $CCAT balance above zero. The liquidity pool, lockers, burn addresses and "
         "program-owned accounts are not counted.")
OWNER_INFO_FN = None   # test hook: (owners) -> {owner: program or None}
HOLDERS_FN = None     # test hook: () -> list of token-account dicts
SYNC = False
JOBS = GB.Jobs(max_running=2, max_waiting=4)
COOL = GB.Cooldown()
LOG_CMD_RE = GB.cmd_re(COMMANDS)
_cache = {"at": 0.0, "owners": None, "accounts": None, "stale_age": None}
_cache_lock = threading.Lock()
CARD_DIR = os.path.join(tempfile.gettempdir(), "ccat_holder_rank")


def cfg():
    c = dict(DEFAULTS)
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c.update(json.load(f).get("holder_rank") or {})
    except Exception as e:  # noqa: BLE001
        sys.stderr.write("holder_rank config read failed: %s\n" % type(e).__name__)
    return c


def mode():
    return str(cfg().get("mode", "off")).lower()


def is_on():
    return mode() == "public"


def handles(cmd):
    return cmd in COMMANDS and mode() in ("admins", "public")


def prompt_text():
    return (ICON + " Holder Rank Flex Card\n\nSend me your PUBLIC Solana wallet address (the one you share to receive coins). "
            "I'll tell you your $CCAT holder rank and make a card you can share.\n\n"
            "Never send your seed phrase or private key. I only need the public address.")


def is_secret(text):
    try:
        from samedev import secret_guard
        return bool(secret_guard.is_secret(str(text)[:20000]))
    except Exception as e:  # noqa: BLE001 - fail closed
        sys.stderr.write("holder_rank secret guard unavailable: %s\n" % type(e).__name__)
        s = str(text)
        return len(s.split()) >= 12 or len(s) >= 80


def _is_address(s):
    try:
        from samedev.addresses import is_solana_address
        return bool(is_solana_address(s))
    except Exception:  # noqa: BLE001
        return False


def classify(text):
    """('secret'|'empty'|'wallet'|'invalid', wallet). Secrets are checked first."""
    t = (text or "").strip()
    if not t:
        return "empty", None
    if is_secret(t):
        return "secret", None
    parts = t.split()
    if len(parts) == 1 and _is_address(parts[0]):
        return "wallet", parts[0]
    for p in parts:
        if _is_address(p.strip("/").split("/")[-1]):
            return "wallet", p.strip("/").split("/")[-1]
    return "invalid", None


def redact_for_log(text):
    s = str(text or "")
    m = LOG_CMD_RE.match(s)
    if not m:
        return None
    if is_secret(s[m.end():]):
        return s[:m.end()].strip() + " [redacted potential secret]"
    return s


# ---------------- data ----------------
def _rpc_accounts(url):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "getProgramAccounts", "params": [
        TOKEN_PROGRAM, {"encoding": "jsonParsed", "filters": [{"dataSize": 165}, {"memcmp": {"offset": 0, "bytes": CCAT_MINT}}]}]}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "User-Agent": "CostcoCat-holder-rank/1.0"})
    with urllib.request.urlopen(req, timeout=40) as r:  # noqa: S310 - fixed https RPC hosts
        d = json.loads(r.read(60_000_000))
    if not isinstance(d, dict) or not isinstance(d.get("result"), list):
        raise ValueError("bad rpc reply")
    return d["result"]


def fetch_accounts():
    if HOLDERS_FN is not None:
        return HOLDERS_FN()
    last = None
    for url in RPCS:
        try:
            return _rpc_accounts(url)
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError("all rpc failed: %s" % type(last).__name__)


def _owner_programs(owners):
    """{owner: program that owns that account, or None if the account does not exist}. Raises on failure."""
    if OWNER_INFO_FN is not None:
        return OWNER_INFO_FN(list(owners))
    out = {}
    owners = list(owners)
    for i in range(0, len(owners), 100):
        chunk = owners[i:i + 100]
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "getMultipleAccounts",
                           "params": [chunk, {"encoding": "base64", "dataSlice": {"offset": 0, "length": 0}}]}).encode()
        last = None
        for url in RPCS:
            try:
                req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json",
                                                                      "User-Agent": "CostcoCat-holder-rank/1.0"})
                with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 - fixed https RPC hosts
                    d = json.loads(r.read(5_000_000))
                vals = d["result"]["value"]
                if len(vals) != len(chunk):
                    raise ValueError("short reply")
                for o, v in zip(chunk, vals):
                    if v is None:   # P4-N5: only a null value means the account does not exist
                        out[o] = None
                        continue
                    owner = v.get("owner") if isinstance(v, dict) else None
                    if not isinstance(owner, str) or not owner:
                        raise ValueError("malformed owner record")
                    out[o] = owner
                break
            except Exception as e:  # noqa: BLE001
                last = e
        else:
            raise RuntimeError("owner lookup failed: %s" % type(last).__name__)
    return out


def rank_table(accounts, programs=None):
    """{owner: raw balance} for holder wallets with a positive $CCAT balance, pools / lockers / burn / program-owned
    accounts removed. Raises on malformed data (never guesses)."""
    owners = {}
    if not isinstance(accounts, list) or not accounts:
        raise ValueError("empty holder list")
    for a in accounts:
        info = a["account"]["data"]["parsed"]["info"]
        if info.get("mint") != CCAT_MINT:
            continue
        if a.get("pubkey") in EXCLUDED_TOKEN_ACCOUNTS or info["owner"] in EXCLUDED_OWNERS:
            continue
        amt = int(info["tokenAmount"]["amount"])
        owners[info["owner"]] = owners.get(info["owner"], 0) + amt
    owners = {o: v for o, v in owners.items() if v > 0}
    if programs:
        owners = {o: v for o, v in owners.items()
                  if o in programs and programs[o] in (None, SYSTEM_PROGRAM)}   # L1; P3-N2: unverified owners not counted
    if not owners:
        raise ValueError("no holders")
    return owners


def holders():
    """(holder table, stale_age_seconds or None). Raises if it can't be read and no recent snapshot exists."""
    ttl = float(cfg().get("cache_seconds", 300))
    with _cache_lock:   # L2: one fetch at a time
        now = time.time()
        if _cache["owners"] is not None and now - _cache["at"] < ttl and _cache["stale_age"] is None:
            return _cache["owners"], None
        try:
            accounts = fetch_accounts()
            raw = rank_table(accounts)
            programs = _owner_programs(raw.keys())   # P3-N2: a failed owner lookup is a failed refresh
            if not isinstance(programs, dict) or any(o not in programs for o in raw):
                raise ValueError("owner types incomplete")
            owners = rank_table(accounts, programs)
        except Exception as e:  # noqa: BLE001
            sys.stderr.write("holder_rank refresh failed: %s\n" % type(e).__name__)   # P4-N5
            age = time.time() - _cache["at"]   # P3-N7: age measured after the failed fetch
            if _cache["owners"] is not None and age <= SNAPSHOT_MAX_AGE:
                _cache["stale_age"] = age
                return _cache["owners"], age
            raise
        _cache.update(at=time.time(), owners=owners, accounts=accounts, stale_age=None)
        return owners, None


def owner_of_token_account(addr):
    """L4: if addr is a $CCAT token account, return its owner wallet."""
    with _cache_lock:
        accounts = _cache["accounts"] or []
    for a in accounts:
        if a.get("pubkey") == addr:
            try:
                return a["account"]["data"]["parsed"]["info"]["owner"]
            except Exception:  # noqa: BLE001
                return None
    return None


def rank_of(wallet, owners):
    """(rank, holders_count, balance_raw, top_percent) or None if the wallet holds no $CCAT."""
    bal = owners.get(wallet, 0)
    if bal <= 0:
        return None
    ordered = sorted(owners.values(), reverse=True)
    rank = 1 + sum(1 for v in ordered if v > bal)   # ties share the better rank
    n = len(ordered)
    top = max(1, round(rank / n * 100))
    return rank, n, bal, top


def fmt_amount(raw, decimals=6):
    v = raw / (10 ** decimals)
    if v >= 1_000_000_000:
        return "%.2fB" % (v / 1e9)
    if v >= 1_000_000:
        return "%.2fM" % (v / 1e6)
    if v >= 1_000:
        return "%.1fK" % (v / 1e3)
    return "%.0f" % v


def short(a):
    return a if len(a) <= 10 else "%s...%s" % (a[:4], a[-4:])


# ---------------- card ----------------
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def make_card(wallet, rank, n, bal, top, path, note=None):
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1200, 675
    img = Image.new("RGB", (W, H), (18, 16, 28))
    d = ImageDraw.Draw(img)
    for y in range(H):   # soft vertical gradient
        c = int(18 + 22 * y / H)
        d.line([(0, y), (W, y)], fill=(c, 14 + int(10 * y / H), 28 + int(30 * y / H)))
    d.rounded_rectangle([30, 30, W - 30, H - 30], radius=36, outline=(240, 190, 70), width=8)
    fb = lambda s: ImageFont.truetype(FONT_B, s)  # noqa: E731
    fr = lambda s: ImageFont.truetype(FONT_R, s)  # noqa: E731
    d.text((80, 70), "COSTCO CAT  $CCAT", font=fb(44), fill=(240, 190, 70))
    d.text((80, 130), "HOLDER RANK", font=fb(34), fill=(220, 220, 230))
    d.text((80, 180), "#%d" % rank, font=fb(190), fill=(255, 255, 255))
    d.text((80, 400), "of %s holder wallets" % "{:,}".format(n), font=fb(48), fill=(240, 190, 70))
    d.text((80, 470), "Top %d%%" % top, font=fb(44), fill=(255, 255, 255))
    d.text((640, 420), "Holds %s $CCAT" % fmt_amount(bal), font=fb(40), fill=(255, 255, 255))
    d.text((640, 480), "Wallet %s" % short(wallet), font=fr(34), fill=(200, 200, 215))
    d.text((80, 545), "Pools, lockers and burn wallets not counted" + ("   \u00B7   " + note if note else ""),
           font=fr(24), fill=(170, 170, 190))
    d.text((80, 585), time.strftime("Snapshot %b %-d, %Y", time.localtime()) + "   \u00B7   costcocat.com   \u00B7   NFA",
           font=fr(26), fill=(170, 170, 190))
    img.save(path, "PNG")
    return path


# ---------------- run ----------------
def _send_photo(B, msg, path, caption, private):
    chat_id = (msg.get("chat") or {}).get("id") if private else None
    return B.send_photos([path], "holder_rank_card", caption=caption, chat_id=chat_id,
                         reply_to=None if private else msg.get("message_id"),
                         thread=None if private else B.msg_thread(msg))


def _work(B, msg, wallet, private):
    try:
        owners, stale = holders()
        lookup = wallet
        res = rank_of(lookup, owners)
        if res is None:
            mapped = owner_of_token_account(wallet)
            if mapped and rank_of(mapped, owners) is not None:
                lookup = mapped
                res = rank_of(lookup, owners)
    except Exception as e:  # noqa: BLE001
        B.log("holder_rank_error", error=type(e).__name__)
        GB.send(B, msg, ICON + " I couldn't read the $CCAT holder list right now, so I can't give a rank. "
                "Please try again in a few minutes. " + NFA, private, "holder_rank_unavailable")
        return
    if wallet in EXCLUDED_OWNERS or owner_of_token_account(wallet) in EXCLUDED_OWNERS:
        GB.send(B, msg, ICON + " %s is the liquidity pool or a burn address, not a holder wallet, so it has no rank.\n\n%s %s"
                % (short(wallet), BASIS, NFA), private, "command:/holderrank")
        return
    if res is None:
        GB.send(B, msg, ICON + " Wallet %s doesn't hold any $CCAT right now, so it has no holder rank.\n\n"
                "Ranks only count wallets that hold $CCAT. If you pasted a token account address, send the wallet "
                "address that owns it instead. %s" % (short(wallet), NFA), private, "command:/holderrank")
        return
    rank, n, bal, top = res
    age_note = None
    if stale is not None:
        age_note = "holder list from %d min ago" % max(1, int(stale // 60))
    via = "" if lookup == wallet else "\n(That is a $CCAT token account; this is the rank of the wallet that owns it.)"
    text = (ICON + " $CCAT Holder Rank\n\nWallet %s%s\nRank #%d of %s holder wallets (top %d%%)\nHolds %s $CCAT\n\n"
            "%s%s\n\nHere is your card to share \U0001F447\n\n%s" % (
                short(lookup), via, rank, "{:,}".format(n), top, fmt_amount(bal), BASIS,
                ("\n\u23F1 Live list unavailable, using the " + age_note + ".") if age_note else "", NFA))
    GB.send(B, msg, text, private, "command:/holderrank")
    path = None
    try:
        os.makedirs(CARD_DIR, exist_ok=True)
        fd, path = tempfile.mkstemp(prefix="rank_", suffix=".png", dir=CARD_DIR)
        os.close(fd)
        make_card(lookup, rank, n, bal, top, path, age_note)
        r = _send_photo(B, msg, path, ICON + " $CCAT holder rank #%d of %s holder wallets" % (rank, "{:,}".format(n)), private)
        if not (isinstance(r, dict) and r.get("ok")):
            GB.send(B, msg, ICON + " I couldn't send the card image right now, but your rank above is correct.",
                    private, "holder_rank_card_failed")
    except Exception as e:  # noqa: BLE001
        B.log("holder_rank_card_error", error=type(e).__name__)
        GB.send(B, msg, ICON + " I couldn't make the card image right now, but your rank above is correct.",
                private, "holder_rank_card_failed")
    finally:
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass


def run(B, msg, rest, private):
    m = mode()
    if m not in ("admins", "public") or (m == "admins" and not B.is_privileged(msg)):
        return False
    kind, wallet = classify(rest)
    if kind == "secret":   # before cooldown
        GB.delete(B, msg, private, "holder_rank_secret_paste")
        B.log("holder_rank_secret_refused", private=private)
        GB.send(B, msg, "\U0001F6D1 STOP. That looks like a seed phrase or private key. I deleted it if I could. "
                "Never share it with anyone, not even a bot. Holder Rank only needs your PUBLIC wallet address.",
                private, "command:/holderrank", reply=False)
        return True
    uid = (msg.get("from") or {}).get("id")
    if kind == "empty":
        GB.send(B, msg, prompt_text(), private, "command:/holderrank")
        return True
    if kind != "wallet":
        if private:
            dm_waiting.restore(uid, KEY)   # M3: a bad paste keeps the DM prompt open
        if not COOL.hit("bad:%s" % uid, 5):
            GB.send(B, msg, ICON + " That doesn't look like a Solana wallet address. Send one PUBLIC wallet address.",
                    private, "command:/holderrank")
        return True
    if COOL.hit("u:%s" % uid, float(cfg().get("user_cooldown_seconds", 20))) and not B.is_privileged(msg):
        if private:
            dm_waiting.restore(uid, KEY, 600)
        GB.send(B, msg, "\u23F3 One check at a time, please. Try again in a few seconds.", private, "holder_rank_cooldown")
        return True
    if not JOBS.try_start(_work, (B, msg, wallet, private), sync=SYNC):
        if private:
            dm_waiting.restore(uid, KEY)
        GB.send(B, msg, ICON + " Holder Rank is busy right now. Please try again in a minute.", private, "holder_rank_busy")
        return True
    return True
