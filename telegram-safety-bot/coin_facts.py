#!/usr/bin/env python3
"""'Check my coin' bot command: /mycoin <Solana contract address>. FACTS ONLY (RugCheck, liquidity, top-holder %, caller-network and late-to-the-party facts), NFA, no verdicts.
DISABLED BY DEFAULT: config.json -> "coin_facts" -> "mode": off | admins | public. `off` = the command behaves as if it does not exist (bot.handle_command gets False).
It stays `off` until Mike approves the pinned how-to post. Switch with:  python3 coin_facts.py mode <off|admins|public>   (live-read, no bot restart needed once bot.py has the hook)
The fact sheet is built by prepump_system/coinfacts.py in a SUBPROCESS with a minimal environment (the bot's Telegram token is never passed on); read-only public data, no wallets.
State: ./coin_facts/ (usage.json)."""
import json, os, re, sys, time, datetime, threading, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(HERE, "config.json")
DIR = os.path.join(HERE, "coin_facts")
USAGE = os.path.join(DIR, "usage.json")
LOGF = os.path.join(DIR, "coin_facts.log")
CORE = os.path.join(HERE, "prepump_system", "coinfacts.py")
TZ = datetime.timezone(datetime.timedelta(hours=-7))          # the group's "PT" = UTC-7
DEFAULTS = {"mode": "off", "topic_role": "contract_scans", "per_user_daily": 3, "per_user_gap_s": 90, "global_daily_cap": 150, "cache_min": 10, "timeout_s": 60, "admins_exempt_limit": True}
SOL_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")
EVM_RE = re.compile(r"(?i)\b0x[0-9a-f]{40}\b")
_lock = threading.Lock(); _cache = {}; _cool = {}

def cfg():
    c = dict(DEFAULTS)
    try: c.update(json.load(open(CFG_PATH)).get("coin_facts") or {})
    except Exception: pass
    return c
def now(): return time.time()
def today(): return datetime.datetime.now(TZ).strftime("%Y-%m-%d")
def log(**kw):
    try:
        os.makedirs(DIR, exist_ok=True)
        with open(LOGF, "a") as f: f.write(json.dumps({"ts": datetime.datetime.now(TZ).isoformat(timespec="seconds"), **kw}) + "\n")
    except Exception: pass
def _usage():
    try: u = json.load(open(USAGE))
    except Exception: u = {}
    if u.get("day") != today(): u = {"day": today(), "users": {}, "total": 0, "last": {}}
    return u
def _save(u):
    os.makedirs(DIR, exist_ok=True); json.dump(u, open(USAGE + ".tmp", "w")); os.replace(USAGE + ".tmp", USAGE)
def _cooldown(key, gap):
    if now() - _cool.get(key, 0) < gap: return True
    _cool[key] = now(); return False

def allowed_user(B, msg):
    m = cfg()["mode"]
    if m == "public": return True
    if m == "admins": return bool(B.is_privileged(msg))
    return False

def parse_mint(rest):
    m = SOL_RE.search(rest or ""); return m.group(0) if m else None

def run_core(mint, timeout):
    """Subprocess with a minimal env: no Telegram token, no other secrets. Returns reply text or None."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"), "PYTHONIOENCODING": "utf-8"}
    try:
        p = subprocess.run([sys.executable, CORE, mint, "--json"], capture_output=True, text=True, timeout=timeout, env=env, cwd=os.path.dirname(CORE))
        d = json.loads(p.stdout); return d.get("text")
    except Exception as e:
        log(ev="core_failed", err=type(e).__name__); return None

def _work(B, mint, mid, tid, uid):
    c = cfg(); hit = _cache.get(mint)
    text = hit[1] if hit and now() - hit[0] < c["cache_min"] * 60 else None
    if text is None:
        text = run_core(mint, c["timeout_s"])
        if text: _cache[mint] = (now(), text)
    if not text:
        B.send("🔎 Couldn't fetch the data for that coin right now. This didn't use your daily lookup. Try again in a bit.", "command:/mycoin:error", reply_to=mid, thread=tid)
        with _lock:
            u = _usage(); n = u["users"].get(str(uid), 0); u["users"][str(uid)] = max(0, n - 1); u["total"] = max(0, u["total"] - 1); _save(u)
        return
    B.send(text, "command:/mycoin", reply_to=mid, thread=tid); log(ev="reply", uid=uid, mint=mint)

def on_command(B, msg, rest):
    """Called from bot.handle_command for /mycoin. True = handled (swallow). False = behave as if the command doesn't exist."""
    with _lock:
        if not allowed_user(B, msg): return False
        c = cfg(); frm = msg.get("from") or {}; uid = frm.get("id") or 0; mid = msg["message_id"]
        tid = B.msg_thread(msg); want = B.topic_id(c["topic_role"]); priv = B.is_privileged(msg)
        if want and tid != want:
            if not _cooldown(f"redir:{uid}", 120):
                link = B.topic_link(c["topic_role"])
                B.send("🔎 Coin facts live in the Contract Scans topic" + (f": {link}" if link else ".") + "\nPaste /mycoin <contract address> there.", "command:/mycoin:redirect", reply_to=mid, thread=tid)
            return True
        if EVM_RE.search(rest or ""):
            B.send("🔎 Solana coins only for now: paste a Solana contract address.", "command:/mycoin:evm", reply_to=mid, thread=tid); return True
        mint = parse_mint(rest)
        if not mint:
            if not _cooldown(f"usage:{uid}", 60):
                B.send("🔎 Usage: /mycoin <Solana contract address>\nYou get facts only (RugCheck, liquidity, top holders, caller network, late-to-the-party). Not advice and not a verdict. 3 lookups per person per day.", "command:/mycoin:usage", reply_to=mid, thread=tid)
            return True
        exempt = priv and c["admins_exempt_limit"]; u = _usage(); used = u["users"].get(str(uid), 0)
        if not exempt:
            if now() - u["last"].get(str(uid), 0) < c["per_user_gap_s"]:
                if not _cooldown(f"gap:{uid}", 60): B.send(f"🔎 One lookup every {c['per_user_gap_s']} seconds per person. Try again shortly.", "command:/mycoin:gap", reply_to=mid, thread=tid)
                return True
            if used >= c["per_user_daily"]:
                if not _cooldown(f"limit:{uid}", 300): B.send(f"🔎 You've used your {c['per_user_daily']} lookups for today. It resets at midnight UTC-7.", "command:/mycoin:limit", reply_to=mid, thread=tid)
                return True
        if u["total"] >= c["global_daily_cap"]:
            if not _cooldown("globalcap", 600): B.send("🔎 Coin facts is resting for today (daily limit reached). Back tomorrow!", "command:/mycoin:cap", reply_to=mid, thread=tid)
            return True
        u["users"][str(uid)] = used + 1; u["total"] += 1; u["last"][str(uid)] = now(); _save(u)
        threading.Thread(target=_work, args=(B, mint, mid, tid, uid), daemon=True).start()
        return True

def set_mode(m):
    if m not in ("off", "admins", "public"): sys.exit("mode must be off|admins|public")
    txt = open(CFG_PATH).read(); d = json.loads(txt)
    d.setdefault("coin_facts", {})["mode"] = m
    tmp = CFG_PATH + ".tmp"; json.dump(d, open(tmp, "w"), indent=1, ensure_ascii=False); os.replace(tmp, CFG_PATH); print("coin_facts mode ->", m)

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["mode"] and len(a) == 2: set_mode(a[1])
    else: print(json.dumps({"config": cfg(), "usage_today": _usage()}, indent=1))
