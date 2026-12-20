#!/usr/bin/env python3
"""Assistant helper for the Costco Cat Telegram group. Token from env TELEGRAM_BOT_TOKEN only.

  tg.py pending                              unhandled queue items (JSON)
  tg.py reply <message_id> "<text>"          reply to a message (no link preview); marks it handled
  tg.py ban <user_id> <message_id> "<reason>"   delete message + ban user (use message_id 0 for none)
  tg.py warn <user_id> <message_id> "<reason>" [link]  delete + strike + 60 s public warning; 2nd strike = ban
  tg.py done <message_id> [...]              mark queue item(s) handled
  tg.py recent [n]                           last n group messages the bot saw (default 30)
  tg.py quiet                                minutes since last member message, last bot news post, posts today, active members (24h)
  tg.py post "<text>"                        post a news/engagement message (max 3/day, 90 min apart); logged
  tg.py pin-rules                            post + pin the rules once (no-op if already pinned)
  tg.py poll "<question>" "<opt1>" "<opt2>" [...]   regular non-anonymous poll (max 1/day); logged to content_log.jsonl
  tg.py content <kind> "<text>" [--pin] [--topic "<t>"] [--milestone N]
                                             scheduled post; kind = tip|scamwatch|meme|raid|milestone|video|askdev
                                             daily caps tip1 scamwatch1 meme1 raid0 milestone1 video3 askdev2;
                                             link preview only for video/raid; --pin (askdev) pins silently and unpins
                                             the previous askdev pin; --topic = lesson topic / scam subject for repeat checks;
                                             --milestone N marks milestone N (and lower) as celebrated
  tg.py members                              print member count (getChatMemberCount)
  tg.py milestone-check                      JSON: count, milestone just crossed and not yet celebrated (or null), next one
  tg.py milestone-mark <N>                   mark milestone N (and lower) as celebrated without posting
  tg.py content recap|whale|launchwatch @<draft.txt>   drafts from feeds.py; caps recap2 (6h apart) whale3 (3h apart)
                                             launchwatch1; refuses {NEWS}/{XCOORD} placeholders, NO_POST drafts,
                                             banned wording, buy/DEX links and any negative $CCAT line
  tg.py content leaderboard --auto           post final weekly paper-trading standings (1 per 6 days)
  tg.py content topmembers --auto [--last]   post weekly top-members shout-out (1 per 6 days); no payouts promised
  tg.py paper-reset                          archive standings to paper_history.jsonl and reset all to $1,000
  tg.py draft leaderboard|topmembers|watchlog [--last]   print a draft (never posts)
  tg.py topics                               forum topics: known thread ids, roles (contract_scans, crypto_class, ...), links
  tg.py topics set <role> <thread_id|none>   set or clear a topic role by hand (local file, no network)
  tg.py class steps --lesson N|<draft.json> [--dry]   post a lesson's steps with photos (sendPhoto/sendMediaGroup)
  tg.py class start [--lesson N] [--force]   Crypto Class: post the next lesson, open the 60-min Q&A window (1/day)
  tg.py class quiz                           post the 3 quiz polls for the open class (non-anonymous, points for right answers)
  tg.py class end                            close the window + post the wrap-up
  tg.py class draft [start|quiz|end|lessons] [--lesson N]   print the text only, never posts
  tg.py class status                         JSON: next lesson, open window, taught list
  tg.py safetyquiz [--force]                 weekday Cat Safety Quiz (graphic + native quiz poll, General, 1/day, Mon-Fri) [growth plan Dec 9]
  tg.py clip --auto                          today's APPROVED native cat clip/art (cat_clips/schedule.json), Content topic, 1/day
  tg.py content-today                        JSON: today's content by kind + last 30 days of tip topics / scamwatch subjects
All actions are logged to actions.log.
"""
import json, os, re, sys, time
import bot
import features
import class_mode as CM
import growth
features.B = bot
CM.B = bot
growth.B = bot; growth.T = sys.modules[__name__]

CONTENT_LOG = os.path.join(bot.HERE, "content_log.jsonl")
MILESTONES_PATH = os.path.join(bot.HERE, "milestones.json")
ASKDEV_PIN_PATH = os.path.join(bot.HERE, "askdev_pin.json")
RULES_PIN_PATH = os.path.join(bot.HERE, "pinned.json")
KINDS = ("tip", "scamwatch", "meme", "raid", "milestone", "video", "askdev", "redflag", "callerreceipt", "possible_mooner", "second_look",
         "recap", "whale", "launchwatch", "leaderboard", "topmembers")
DEFAULT_CAPS = {"tip": 1, "scamwatch": 1, "meme": 1, "raid": 0, "milestone": 1, "video": 3, "askdev": 2, "redflag": 1, "callerreceipt": 3, "possible_mooner": 1, "second_look": 1,
                "recap": 2, "whale": 3, "launchwatch": 1, "leaderboard": 1, "topmembers": 1}
FEED_KINDS = ("recap", "whale", "launchwatch", "leaderboard", "topmembers")
WEEKLY_KINDS = ("leaderboard", "topmembers")
DEX_LINK = re.compile(r"(?i)(pump\.fun|dexscreener\.com|jup\.ag|raydium\.io|birdeye\.so|photon|gmgn\.ai|bullx|moonshot|letsbonk|bonk\.fun|believe\.app|axiom\.trade)")
PLACEHOLDER = re.compile(r"\{[A-Z_]{3,}\}")

def feed_guard(kind, text):
    """Extra checks for automated feed posts. Returns an error string or None."""
    if text.strip() == "NO_POST": return "nothing qualified (NO_POST draft); skip this run"
    if DEX_LINK.search(text): return "buy/DEX links are not allowed in this post"
    # recap headlines are third-party news titles (may say "scam" etc.), so only our own lines are word-checked
    chk = "\n".join(l for l in text.splitlines() if kind != "recap" or not ("http" in l or l.lstrip().startswith("• ")))
    chk = re.sub(r"(?i)rugcheck\.xyz/tokens/\w+", "", chk)
    bw = REDFLAG_BANNED.search(chk)
    if bw: return f"banned wording {bw.group(0)!r}"
    for line in text.splitlines():
        if re.search(r"(?i)\$?CCAT\b|" + re.escape(bot.CA), line) and re.search(r"(?i)\bsell|\bsold|\bdump|🔴|(?<![\w.])-\d", line) \
                and "Not affiliated" not in line:
            return "refusing: a line frames $CCAT negatively: " + line[:80]
    if kind == "launchwatch":
        for need in ("passed our checks today", "Not a recommendation", "NFA, DYOR"):
            if need not in text: return f"launchwatch wording must include {need!r}"
    if kind == "topmembers":
        if "Rewards are coming soon, set by Mike" not in text: return "topmembers must say 'Rewards are coming soon, set by Mike'"
        if re.search(r"(?i)\$\d|\d+\s*(usd|sol|ccat)\b|\bpayout|\bwill (win|get|receive)\b", text): return "topmembers must not promise amounts or payouts"
    if kind == "leaderboard" and "play money" not in text.lower(): return "leaderboard must say it is play money"
    return None

def meta_path(kind, src):
    if src and src.endswith(".txt") and os.path.exists(src[:-4] + ".json"): return src[:-4] + ".json"
    d = {"launchwatch": "launchwatch", "redflag": "redflags"}.get(kind)
    return os.path.join(bot.HERE, d, day_str() + ".json") if d else None

def after_post(kind, src):
    """Watchlog + exempt-mint bookkeeping after a successful post (live mode only)."""
    mp = meta_path(kind, src)
    if not mp or not os.path.exists(mp): return
    with open(mp) as handle:
        meta = json.load(handle)
    if kind == "launchwatch":
        ents = meta.get("posted") or []
        features.add_exempt([e["mint"] for e in ents], "launchwatch")
        return features.watch_add(ents, "launch watch")
    if kind == "redflag":
        ents = meta.get("passed_mints") or []
        # Research qualification never grants moderation trust.
        return features.watch_add(ents, "red flag passed")
CR_BANNED = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid|shill\w*|insider\w*|liar\w*|lying|pump and dump|pump-and-dump|avoid\w*|ccat|costco)\b")
REDFLAG_BANNED = re.compile(r"(?i)\b(scam\w*|rug|rugs|rugged|rugpull\w*|fraud\w*|paid shill\w*|avoid\w*)\b")
TG_MAX = 4096

def split_message(text, limit=TG_MAX):
    """Split into at most 2 parts on a blank line (falls back to a newline) so each part fits Telegram's limit."""
    if len(text) <= limit: return [text]
    for sep in ("\n\n", "\n"):
        cut = text.rfind(sep, 0, limit)
        if cut > 0:
            a, b = text[:cut].rstrip(), text[cut:].strip()
            if len(b) <= limit: return [a, b]
    raise ValueError("text too long for 2 messages")
DEFAULT_MILESTONES = [125, 150, 200, 250, 300, 400, 500, 750, 1000, 1500, 2000, 2500, 3000, 4000, 5000, 7500, 10000]

def die(msg, code=2):
    print(msg, file=sys.stderr); sys.exit(code)

def read_jsonl(path):
    if not os.path.exists(path):
        return []
    out = []
    for line in open(path):
        line = line.strip()
        if line:
            try: out.append(json.loads(line))
            except Exception: pass
    return out

def handled_set():
    # Read-only: take the shared lock with a bounded wait so `pending` can't hang.
    with bot.locked(timeout=bot.LOCK_WAIT_SECONDS):
        try:
            ms = json.load(open(bot.MOD_PATH))
        except Exception:
            ms = {}
    return set(int(x) for x in (ms.get("handled") or []))

def mark_done(*mids):
    with bot.mod_state() as ms:
        ms["handled"] += [int(m) for m in mids if int(m) not in ms["handled"]]

def lookup(mid):
    for src in (bot.QUEUE_PATH, bot.RECENT_PATH):
        for r in reversed(read_jsonl(src)):
            if int(r.get("message_id") or 0) == int(mid):
                return r
    return {}

def need_token():
    if not bot.TOKEN:
        die("TELEGRAM_BOT_TOKEN is not set")

def is_admin(uid):
    return int(uid) in bot.admin_ids() or int(uid) == bot.CHAT_ID

def day_str():
    return time.strftime("%Y-%m-%d")

def content_entries():
    """Entries for the current mode only (dry-run entries never count against live caps and vice versa)."""
    return [r for r in read_jsonl(CONTENT_LOG) if bool(r.get("dry_run")) == bool(bot.DRY_RUN)]

def log_content(rec):
    rec = dict(rec); rec.setdefault("ts", time.time()); rec.setdefault("day", day_str())
    if bot.DRY_RUN: rec["dry_run"] = True
    bot.append_jsonl(CONTENT_LOG, rec)

def effective_caps():
    """DEFAULT_CAPS + config content_caps; on Sat/Sun also config content_caps_weekend (growth plan Dec 9 2026)."""
    caps = dict(DEFAULT_CAPS); caps.update(bot.CFG.get("content_caps") or {})
    if time.localtime().tm_wday >= 5: caps.update(bot.CFG.get("content_caps_weekend") or {})
    return caps

def pop_flag(a, name, has_value=True):
    if name not in a: return None
    i = a.index(name)
    if has_value:
        if i + 1 >= len(a): die(f"{name} needs a value")
        v = a[i + 1]; del a[i:i + 2]; return v
    del a[i]; return True

def rules_pin_id():
    try: return int(json.load(open(RULES_PIN_PATH)).get("message_id") or 0)
    except Exception: return 0

def load_milestones():
    try: ms = json.load(open(MILESTONES_PATH))
    except Exception: ms = {}
    ms.setdefault("milestones", bot.CFG.get("milestones") or DEFAULT_MILESTONES)
    ms.setdefault("celebrated", [])
    return ms

def save_milestones(ms):
    tmp = MILESTONES_PATH + ".tmp"; json.dump(ms, open(tmp, "w")); os.replace(tmp, MILESTONES_PATH)

def mark_milestone(n):
    n = int(n); ms = load_milestones()
    ms["celebrated"] = sorted(set(ms["celebrated"]) | {m for m in ms["milestones"] if m <= n} | {n})
    ms["last_marked_at"] = time.strftime("%Y-%m-%d %H:%M:%S %Z")
    save_milestones(ms); return ms

def member_count():
    res = bot.api("getChatMemberCount", chat_id=bot.CHAT_ID)
    if not res.get("ok"): die("getChatMemberCount failed: " + bot.redact(res.get("description")), 1)
    return int(res["result"])

def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help") or any(x in ("-h", "--help") for x in argv[1:]):
        print(__doc__); return
    cmd, a = argv[0], argv[1:]
    if cmd == "pending":
        try:
            h = handled_set()
        except Exception as e:
            if "lock busy" not in str(e):
                raise
            die(json.dumps({"error": "data lock busy", "detail": str(e), "retry": "run again in a minute"}), 3)
        items = [r for r in read_jsonl(bot.QUEUE_PATH) if int(r["message_id"]) not in h]
        seen, out = set(), []
        for r in items:
            if r["message_id"] in seen: continue
            seen.add(r["message_id"]); out.append(r)
        print(json.dumps(out, ensure_ascii=False, indent=1))
    elif cmd == "health":
        health_cmd()
    elif cmd == "recent":
        n = int(a[0]) if a else 30
        print(json.dumps(read_jsonl(bot.RECENT_PATH)[-n:], ensure_ascii=False, indent=1))
    elif cmd == "done":
        if not a: die("usage: tg.py done <message_id> [...]")
        mark_done(*a); bot.log("done", source="tg.py", message_ids=[int(x) for x in a]); print("ok")
    elif cmd == "reply":
        if len(a) < 2: die('usage: tg.py reply <message_id> "<text>"')
        need_token()
        res = bot.send(a[1], f"assistant_reply_to:{a[0]}", reply_to=int(a[0]), thread=lookup(a[0]).get("thread_id"))
        if res.get("ok"):
            mark_done(a[0]); print("sent", (res.get("result") or {}).get("message_id"))
        else:
            die("failed: " + bot.redact(res.get("description")), 1)
    elif cmd in ("ban", "warn"):
        if len(a) < 3: die(f'usage: tg.py {cmd} <user_id> <message_id> "<reason>"')
        need_token()
        uid, mid, reason = int(a[0]), int(a[1]), a[2]
        if is_admin(uid): die("refusing: that user is an admin", 1)
        r = lookup(mid) if mid else {}
        username, first = r.get("username"), r.get("first_name")
        if cmd == "warn" and not (username or first):
            m = bot.api("getChatMember", chat_id=bot.CHAT_ID, user_id=uid).get("result") or {}
            username, first = (m.get("user") or {}).get("username"), (m.get("user") or {}).get("first_name")
        is_chat = uid < 0
        if cmd == "ban":
            res = bot.ban_user(uid, mid or None, "assistant:" + reason, is_chat=is_chat, who=username or first,
                               snippet=(r.get("text") or "")[:160], source="tg.py")
            print("banned" if res.get("ok") else "ban failed: " + bot.redact(res.get("description")))
        else:
            kind = "link" if len(a) > 3 and a[3] == "link" else "respect"
            out = bot.warn_user(uid, mid or None, "assistant:" + reason, username, first, kind=kind, is_chat=is_chat,
                                snippet=(r.get("text") or "")[:160], source="tg.py")
            print(out)
        if mid: mark_done(mid)
    elif cmd == "quiet":
        rec = read_jsonl(bot.RECENT_PATH)
        now = time.time()
        last = max([r.get("date") or 0 for r in rec] or [0])
        st = read_jsonl(os.path.join(bot.HERE, "news_posts.jsonl"))
        today = time.strftime("%Y-%m-%d")
        active = {}
        for r in rec:
            if (r.get("date") or 0) > now - 86400 and r.get("username") and not r.get("admin"):
                active[r["username"]] = r.get("date")
        print(json.dumps({"minutes_since_last_member_msg": round((now - last) / 60) if last else None,
                          "minutes_since_last_news_post": round((now - max([x["ts"] for x in st] or [0])) / 60) if st else None,
                          "news_posts_today": sum(1 for x in st if x.get("day") == today),
                          "active_usernames_24h": sorted(active, key=active.get, reverse=True)[:5]}))
    elif cmd == "post":
        if len(a) < 1: die('usage: tg.py post "<text>"')
        need_token()
        path = os.path.join(bot.HERE, "news_posts.jsonl")
        st = read_jsonl(path); today = time.strftime("%Y-%m-%d")
        ncap = int(bot.CFG.get("news_daily_cap", 3))
        if sum(1 for x in st if x.get("day") == today) >= ncap: die(f"limit: {ncap} news posts today already", 1)
        if st and time.time() - st[-1]["ts"] < 90 * 60: die("limit: last news post under 90 min ago", 1)
        res = bot.send(a[0], "news_post")
        if not res.get("ok"): die("failed: " + bot.redact(res.get("description")), 1)
        mid = (res.get("result") or {}).get("message_id")
        if not bot.DRY_RUN:
            with open(path, "a") as f: f.write(json.dumps({"ts": time.time(), "day": today, "message_id": mid, "text": a[0][:300]}) + "\n")
        print("posted", mid)
    elif cmd == "pin-rules":
        need_token()
        pin_path = os.path.join(bot.HERE, "pinned.json")
        if os.path.exists(pin_path):
            print("already pinned:", open(pin_path).read().strip()); return
        res = bot.send(bot.TXT["rules"], "pin_rules_post")
        mid = (res.get("result") or {}).get("message_id")
        if not res.get("ok") or not mid:
            die("post failed: " + bot.redact(res.get("description")), 1)
        p = bot.act("pinChatMessage", "pin_rules", chat_id=bot.CHAT_ID, message_id=mid, disable_notification=True)
        rec = {"message_id": mid, "posted_at": time.strftime("%Y-%m-%d %H:%M:%S %Z"), "pinned_ok": p.get("ok"),
               "pin_error": None if p.get("ok") else p.get("description")}
        if not bot.DRY_RUN:
            json.dump(rec, open(pin_path, "w"))
        print(json.dumps(rec))
    elif cmd == "poll":
        if len(a) < 3: die('usage: tg.py poll "<question>" "<opt1>" "<opt2>" [...]')
        q, opts = a[0], a[1:]
        if len(opts) > 10: die("max 10 options")
        if len(q) > 300 or any(len(o) > 100 or not o.strip() for o in opts): die("question max 300 chars, options 1-100 chars")
        need_token()
        cap = int(bot.CFG.get("poll_daily_cap", 1))
        if time.localtime().tm_wday >= 5: cap = int(bot.CFG.get("poll_daily_cap_weekend", cap))
        if sum(1 for r in content_entries() if r.get("kind") == "poll" and r.get("day") == day_str()) >= cap:
            die(f"limit: {cap} poll(s) today already", 1)
        res = bot.act("sendPoll", "content:poll", chat_id=bot.CHAT_ID, question=q, options=[{"text": o} for o in opts],
                      is_anonymous=False, allows_multiple_answers=False)
        if not res.get("ok"): die("failed: " + bot.redact(res.get("description")), 1)
        mid = (res.get("result") or {}).get("message_id")
        log_content({"kind": "poll", "message_id": mid, "text": q[:300], "options": opts})
        print("posted poll", mid)
    elif cmd == "content":
        topic = pop_flag(a, "--topic"); milestone = pop_flag(a, "--milestone"); pin = bool(pop_flag(a, "--pin", False))
        auto = bool(pop_flag(a, "--auto", False)); last = bool(pop_flag(a, "--last", False))
        if auto and a and a[0] in WEEKLY_KINDS:
            gen = features.leaderboard_text(final=True) if a[0] == "leaderboard" else features.topmembers_text(last)
            if not gen: die(f"{a[0]}: nothing to post this week", 1)
            a = [a[0], gen]
        if len(a) < 2 or a[0] not in KINDS: die('usage: tg.py content <' + "|".join(KINDS) + '> "<text>" [--pin] [--topic t] [--milestone N]')
        kind, text = a[0], a[1]
        # CPC COOL-DOWN (Mike OK Dec 8 2026, "Ok do suggestions"): no Telegram "RAID TIME" engagement asks
        # (like / repost / reply) that point at an @CostcoPussyCat X post through Tue Dec 15 2026 PT.
        # Raids that only link an @early4lph4 post are not affected. Dated check; ends on its own after Dec 15.
        if kind == "raid" and time.strftime("%Y-%m-%d") <= "2026-12-15":
            _rt = text
            if _rt.startswith("@"):
                try: _rt = open(_rt[1:]).read()
                except Exception: _rt = text
            # Dec 10 2026 (Mike "Yes to all", after the CPC suspension): NO raid asks at all that point at @early4lph4
            # or @CostcoPussyCat on X (any x.com / twitter.com link, any status), through Dec 15 2026. Raid cap is also 0.
            if re.search(r"(?i)(x|twitter)\.com/(early4lph4|costcopussycat)\b", _rt) or re.search(r"(?i)@(early4lph4|costcopussycat)\b", _rt):
                die("raid: BLOCKED (Mike OK Dec 10 2026): no Telegram raids/engagement asks that point at @early4lph4 or @CostcoPussyCat on X through Dec 15 2026 PT (suspension risk). Skip this raid.", 1)
            if re.search(r"(?i)(x|twitter)\.com/costcopussycat/", _rt):
                die("raid: CPC cool-down (Mike OK Dec 8 2026): no RAID engagement asks for @CostcoPussyCat posts through Dec 15 2026 PT. Skip this raid, or point it at an @early4lph4 post only.", 1)
        # Growth plan Dec 9 2026 (Mike YES): no @CostcoPussyCat X links in ANY Telegram content post while config block_cpc_x_links is true
        # (CPC is suspended / under appeal). Turn it off in config.json only after Mike says CPC is back.
        if bot.CFG.get("block_cpc_x_links"):
            _ct = text
            if _ct.startswith("@"):
                try: _ct = open(_ct[1:]).read()
                except Exception: _ct = text
            if re.search(r"(?i)(x|twitter)\.com/costcopussycat", _ct):
                die("blocked: text links @CostcoPussyCat on X (suspended/under appeal; config block_cpc_x_links). Upload media natively with `tg.py clip` or remove the link.", 1)
        src = None
        if text.startswith("@") and (kind in ("redflag", "callerreceipt") or kind in FEED_KINDS):
            src = text[1:]
            try: text = open(src).read()
            except Exception as e: die(f"cannot read {src}: {e}")
            text = text.strip()
        if kind in ("possible_mooner", "second_look"):
            die(kind + ": draft-only until reviewed evidence publication gate and approved group explainer are in place (90 unique forward picks that beat matched random after costs, plus Mike's approval; nothing auto-publishes)")
        if kind == "redflag":
            if "{XCOORD}" in text: die("redflag: replace or remove the {XCOORD} placeholder first")
            chk = re.sub(r"(?i)rugcheck\.xyz/tokens/\w+", "", text).replace("Not scam calls", "")
            bw = REDFLAG_BANNED.search(chk)
            if bw: die(f"redflag: banned wording {bw.group(0)!r}; use red flag / warning / worth checking")
        if kind == "callerreceipt":
            if DEX_LINK.search(text): die("callerreceipt: buy/DEX links are not allowed")
            bw = CR_BANNED.search(text)
            if bw: die(f"callerreceipt: banned wording {bw.group(0)!r}")
            if re.search(r"@\w", text): die("callerreceipt: no @-mentions (write handles as plain text)")
        if not text.strip(): die("empty text")
        if kind in FEED_KINDS:
            ph = PLACEHOLDER.search(text)
            if ph: die(f"{kind}: fill or remove the {ph.group(0)} placeholder first")
            err = feed_guard(kind, text)
            if err: die(f"{kind}: {err}", 1 if err.startswith("nothing") else 2)
        if kind in ("redflag", "callerreceipt"):
            try: parts = split_message(text)
            except ValueError as e: die(str(e))
        else:
            if len(text) > 4096: die("text over 4096 chars")
            parts = [text]
        if milestone is not None and not str(milestone).isdigit(): die("--milestone needs a number")
        need_token()
        caps = effective_caps()
        n = sum(1 for r in content_entries() if r.get("kind") == kind and r.get("day") == day_str())
        if n >= caps[kind]: die(f"limit: {caps[kind]} {kind} post(s) today already", 1)
        fcfg = bot.CFG.get("features") or {}
        gaps = {"recap": fcfg.get("recap_min_gap_minutes", 360), "whale": fcfg.get("whale_min_gap_minutes", 180)}
        prev = [r for r in content_entries() if r.get("kind") == kind]
        if kind in gaps and prev and time.time() - (prev[-1].get("ts") or 0) < gaps[kind] * 60:
            die(f"limit: last {kind} post under {gaps[kind]} min ago", 1)
        if kind in WEEKLY_KINDS and prev and time.time() - (prev[-1].get("ts") or 0) < 6 * 86400:
            die(f"limit: {kind} is weekly; last one under 6 days ago", 1)
        preview = kind in ("video", "raid")
        mids = []
        for i, part in enumerate(parts):
            res = bot.act("sendMessage", "content:" + kind + (f":part{i + 1}" if len(parts) > 1 else ""), chat_id=bot.CHAT_ID,
                          text=part, link_preview_options={"is_disabled": not preview})
            if not res.get("ok"):
                if mids: log_content({"kind": kind, "message_id": mids[0], "message_ids": mids, "text": text[:1000], "partial": True})
                die("failed: " + bot.redact(res.get("description")), 1)
            mids.append((res.get("result") or {}).get("message_id"))
        mid = mids[0]
        rec = {"kind": kind, "message_id": mid, "text": text[:1000]}
        if len(mids) > 1: rec["message_ids"] = mids
        if topic: rec["topic"] = topic
        if pin:
            prev = {}
            try: prev = json.load(open(ASKDEV_PIN_PATH))
            except Exception: pass
            p = bot.act("pinChatMessage", "content_pin:" + kind, chat_id=bot.CHAT_ID, message_id=mid, disable_notification=True)
            rec["pinned"] = bool(p.get("ok"))
            if p.get("ok"):
                pmid = int(prev.get("message_id") or 0)
                if kind == "askdev" and pmid and pmid != rules_pin_id() and pmid != mid:
                    u = bot.act("unpinChatMessage", "unpin_previous_askdev", chat_id=bot.CHAT_ID, message_id=pmid)
                    rec["unpinned_previous"] = pmid if u.get("ok") else None
                if kind == "askdev" and not bot.DRY_RUN:
                    json.dump({"message_id": mid, "pinned_at": time.strftime("%Y-%m-%d %H:%M:%S %Z")}, open(ASKDEV_PIN_PATH, "w"))
            else:
                rec["pin_error"] = bot.redact(p.get("description"))
        if milestone is not None:
            rec["milestone"] = int(milestone)
            if not bot.DRY_RUN: mark_milestone(milestone)
        if kind in ("launchwatch", "redflag") and not bot.DRY_RUN:
            try: rec["watchlog_added"] = after_post(kind, src)
            except Exception as e: rec["watchlog_error"] = bot.redact(f"{type(e).__name__}: {e}")
        log_content(rec)
        print("posted", kind, mid, "pinned" if rec.get("pinned") else "")
    elif cmd == "paper-reset":
        n = features.paper_reset(); bot.log("paper_reset", source="tg.py", traders=n); print("reset", n, "traders")
    elif cmd == "draft":
        if not a or a[0] not in ("leaderboard", "topmembers", "watchlog"): die("usage: tg.py draft leaderboard|topmembers|watchlog [--last]")
        last = "--last" in a
        out = {"leaderboard": lambda: features.leaderboard_text(final=last), "topmembers": lambda: features.topmembers_text(last),
               "watchlog": features.watchlog_text}[a[0]]()
        print(out or "NO_POST")
    elif cmd == "members":
        need_token(); print(member_count())
    elif cmd == "milestone-check":
        need_token()
        count = member_count(); ms = load_milestones()
        crossed = [m for m in ms["milestones"] if m <= count]
        top = max(crossed) if crossed else None
        just = top if top is not None and top not in ms["celebrated"] else None
        nxt = min([m for m in ms["milestones"] if m > count] or [None], key=lambda x: x or 0)
        ms["last_count"] = count; ms["last_checked"] = time.strftime("%Y-%m-%d %H:%M:%S %Z")
        save_milestones(ms)
        print(json.dumps({"count": count, "just_crossed": just, "next_milestone": nxt,
                          "note": "post with: tg.py content milestone \"<text>\" --milestone N" if just else "none"}))
    elif cmd == "milestone-mark":
        if not a or not a[0].isdigit(): die("usage: tg.py milestone-mark <N>")
        print(json.dumps(mark_milestone(a[0])))
    elif cmd == "extras":
        import extras
        sys.exit(extras.main(a) or 0)
    elif cmd == "safetyquiz":
        growth.safetyquiz(a)
    elif cmd == "clip":
        growth.clip(a)
    elif cmd == "class":
        class_cmd(a)
    elif cmd == "topics":
        topics_cmd(a)
    elif cmd == "content-today":
        ent = content_entries(); d = day_str(); cutoff = time.time() - 30 * 86400
        by_kind = {}
        for r in ent:
            if r.get("day") == d:
                by_kind.setdefault(r.get("kind"), []).append({k: r.get(k) for k in ("ts", "message_id", "text", "topic", "pinned")})
        caps = effective_caps(); caps["poll"] = int(bot.CFG.get("poll_daily_cap_weekend", bot.CFG.get("poll_daily_cap", 1))) if time.localtime().tm_wday >= 5 else int(bot.CFG.get("poll_daily_cap", 1))
        def recent(kind):
            return [{"day": r.get("day"), "subject": r.get("topic") or (r.get("text") or "").split("\n")[0][:120]}
                    for r in ent if r.get("kind") == kind and (r.get("ts") or 0) >= cutoff]
        print(json.dumps({"day": d, "today": by_kind,
                          "remaining_today": {k: max(0, c - len(by_kind.get(k, []))) for k, c in caps.items()},
                          "tip_topics_30d": recent("tip"), "scamwatch_subjects_30d": recent("scamwatch"),
                          "poll_questions_30d": recent("poll")}, ensure_ascii=False, indent=1))
    else:
        die("unknown command; see tg.py --help")

def topics_cmd(a):
    """List known forum topics, or set a role by hand: tg.py topics set <role> <thread_id|none>. Local only, no network."""
    if a and a[0] == "create":
        # Explicit operator command: one documented Bot API createForumTopic call, duplicate-checked, then registered.
        if len(a) != 3 or a[1] not in bot.TOPIC_ROLES: die("usage: tg.py topics create <role> <name>")
        need_token()
        d = bot.topics_load(); norm = lambda x: re.sub(r"\W+", " ", str(x or "")).strip().casefold()
        if bot.topic_id(a[1]) or any(norm(t.get("name")) == norm(a[2]) for t in d["topics"].values()):
            die("duplicate: role already has a topic or name already known; not creating")
        res = bot.api("createForumTopic", chat_id=bot.CHAT_ID, name=a[2])
        bot.log("forum_topic_create", source="tg.py", role=a[1], name=a[2], ok=res.get("ok"), error=None if res.get("ok") else res.get("description"))
        if not res.get("ok"): die("createForumTopic failed: " + str(res.get("description")))
        tid = int(res["result"]["message_thread_id"])
        with bot.locked():
            try: d = json.load(open(bot.TOPICS_PATH))
            except Exception: d = {}
            d.setdefault("topics", {}); d.setdefault("roles", {})
            d["topics"][str(tid)] = {"name": a[2], "role": a[1], "first_seen": int(time.time())}; d["roles"][a[1]] = tid
            tmp = bot.TOPICS_PATH + ".tmp"; json.dump(d, open(tmp, "w"), ensure_ascii=False, indent=1); os.replace(tmp, bot.TOPICS_PATH)
        print(json.dumps({"created": True, "role": a[1], "thread_id": tid, "link": bot.topic_link(a[1])})); return
    if a and a[0] == "set":
        if len(a) != 3 or a[1] not in bot.TOPIC_ROLES: die("usage: tg.py topics set <" + "|".join(bot.TOPIC_ROLES) + "> <thread_id|none>")
        with bot.locked():
            try: d = json.load(open(bot.TOPICS_PATH))
            except Exception: d = {}
            d.setdefault("topics", {}); d.setdefault("roles", {})
            if a[2].lower() in ("none", "0", "-"): d["roles"].pop(a[1], None)
            elif a[2].isdigit(): d["roles"][a[1]] = int(a[2]); d["topics"].setdefault(a[2], {})["role"] = a[1]
            else: die("thread_id must be a number or none")
            tmp = bot.TOPICS_PATH + ".tmp"; json.dump(d, open(tmp, "w"), ensure_ascii=False, indent=1); os.replace(tmp, bot.TOPICS_PATH)
        bot.log("topic_role_set", source="tg.py", role=a[1], thread_id=a[2])
    d = bot.topics_load()
    cfg = bot.CFG.get("topics") or {}
    print(json.dumps({"forum_mode": bot.forum_on(),
                      "roles": {r: {"thread_id": bot.topic_id(r), "from": "config" if cfg.get(r) else ("learned" if d["roles"].get(r) else None),
                                    "link": bot.topic_link(r)} for r in bot.TOPIC_ROLES},
                      "known_topics": d["topics"],
                      "note": "Empty roles post to General. Forum rules (scans only in Contract Scans) switch on once contract_scans is known."},
                     ensure_ascii=False, indent=1))

def health_cmd():
    """Local-only health line for the helper routine: bot process, last poll error, pending count.
    Never calls Telegram, so it cannot hang or collide with the bot's getUpdates."""
    import subprocess
    pid_ok = False
    try:
        pid = int(open(os.path.join(bot.HERE, "bot.pid")).read().strip())
        os.kill(pid, 0); pid_ok = True
    except Exception:
        pid_ok = bool(subprocess.run(["pgrep", "-f", "python3 bot.py"], capture_output=True).stdout.strip())
    last_err = None; last_start = None
    for line in reversed(read_jsonl(bot.LOG_PATH)[-3000:]):
        if last_err is None and line.get("action") == "getUpdates_error":
            last_err = {"ts": line.get("ts"), "error": str(line.get("error"))[:160]}
        if last_start is None and line.get("action") == "startup":
            last_start = line.get("ts")
        if last_err and last_start:
            break
    try:
        h = handled_set()
        pending = len({r["message_id"] for r in read_jsonl(bot.QUEUE_PATH) if int(r["message_id"]) not in h})
    except Exception as e:
        pending = f"unknown ({type(e).__name__}: {e})"
    print(json.dumps({"bot_running": pid_ok, "bot_last_startup": last_start,
                      "last_getUpdates_error": last_err, "pending_queue_items": pending}, ensure_ascii=False))

def _class_slim():
    """Growth plan Dec 9 2026: config class_slim = {quiz_with_lesson, quiz_polls, skip_quiz_intro, skip_end_post}. Empty = old behaviour."""
    return bot.CFG.get("class_slim") or {}

def _class_quiz(l):
    """Post the lesson's quiz polls (old: intro + 3 polls; slim: no intro, first N polls). Returns (posted_count, wanted_count)."""
    slim = _class_slim(); now = time.time()
    qs = l["quiz"][:int(slim.get("quiz_polls") or len(l["quiz"]))]
    intro_mid = None
    if not slim.get("skip_quiz_intro"):
        res = bot.act("sendMessage", f"class:quiz_intro:{l['n']}", chat_id=bot.CHAT_ID, text=CM.quiz_intro(l), link_preview_options={"is_disabled": True})
        if not res.get("ok"): die("failed: " + bot.redact(res.get("description")), 1)
        intro_mid = (res.get("result") or {}).get("message_id")
    posted = []
    for i, q in enumerate(qs, 1):
        label = f"Q{i}/{len(qs)}: " if len(qs) > 1 else "Quick quiz: "
        r = bot.act("sendPoll", f"class:quiz:{l['n']}:{i}", chat_id=bot.CHAT_ID, question=(label + q["q"])[:300],
                    options=[{"text": o} for o in q["options"]], type="quiz", is_anonymous=False,
                    correct_option_id=int(q["answer"]), explanation=q["explain"])
        if not r.get("ok"): print("poll", i, "failed:", bot.redact(r.get("description")), file=sys.stderr); continue
        poll = (r.get("result") or {}).get("poll") or {}
        pid = poll.get("id") or f"dry-{l['n']}-{i}-{int(now)}"
        posted.append({"poll_id": pid, "message_id": (r.get("result") or {}).get("message_id"), "correct": int(q["answer"])})
    with bot.locked():
        st = CM.state_load()
        for p in posted:
            st["polls"][str(p["poll_id"])] = {"lesson": l["n"], "correct": p["correct"], "at": now, "message_id": p["message_id"]}
        if st.get("active"): st["active"]["quiz"] = [p["poll_id"] for p in posted]
        CM.state_save(st)
    log_content({"kind": "class_quiz", "message_id": intro_mid or (posted[0]["message_id"] if posted else None), "text": l["title"], "polls": len(posted)})
    print("posted quiz", len(posted), "polls")
    return len(posted), len(qs)

def class_cmd(a):
    sub = a[0] if a else "status"
    n_flag = pop_flag(a, "--lesson"); force = bool(pop_flag(a, "--force", False))
    if n_flag is not None and not str(n_flag).isdigit(): die("--lesson needs a number")
    st = CM.state_load(); now = time.time()
    if sub == "status":
        act = CM.active(st)
        print(json.dumps({"next": st["next"], "taught": st["taught"], "class_time": CM.class_time(),
                          "open": bool(act), "active": st.get("active"), "minutes_left": round((act["until"] - now) / 60) if act else None},
                         ensure_ascii=False, indent=1)); return
    if sub == "draft":
        what = a[1] if len(a) > 1 else "start"
        n = int(n_flag) if n_flag else ((st.get("active") or {}).get("lesson") if what in ("quiz", "end") and st.get("active") else st["next"])
        l = CM.lesson(n) or die(f"no lesson {n}")
        if what == "start": print(CM.lesson_text(l))
        elif what == "quiz": print(CM.quiz_intro(l) + "\n\n" + CM.quiz_preview(l))
        elif what == "end": print(CM.end_text(l))
        elif what == "lessons": print(CM.lessons_list_text(st["taught"] or [n]))
        else: die("usage: tg.py class draft [start|quiz|end|lessons] [--lesson N]")
        return
    if sub == "steps":                     # step-by-step lesson with photos (lessons that have "steps"); not used by the daily routine
        dry = bool(pop_flag(a, "--dry", False))
        n = int(n_flag) if n_flag else None
        l = (CM.lesson(n) if n else None) or (CM.draft_lesson(a[1]) if len(a) > 1 else None) or die("usage: tg.py class steps --lesson N | <draft.json> [--dry]")
        posts = CM.step_posts(l)
        if not posts: die("that lesson has no steps")
        bad = [i for p in posts for i in p["images"] if not os.path.exists(i)]
        if dry or bad:
            for p in posts: print(json.dumps({"how": p["how"], "images": p["images"], "chars": len(p["text"])}, ensure_ascii=False)); print(p["text"] + "\n")
            if bad: die(f"missing images: {bad}", 1)
            return
        need_token()
        for i, p in enumerate(posts, 1):
            why = f"class:step:{l.get('n') or 'draft'}:{i}"
            if p["how"] == "photo_caption":
                res = bot.send_photos(p["images"], why, caption=p["text"])
            else:
                res = bot.act("sendMessage", why, chat_id=bot.CHAT_ID, text=p["text"], link_preview_options={"is_disabled": True})
                if res.get("ok") and p["images"]: res = bot.send_photos(p["images"], why + ":img")
            if not res.get("ok"): die(f"step {i} failed: " + bot.redact(res.get("description")), 1)
            time.sleep(1.5)
        print("posted", len(posts), "steps")
        return
    if sub not in ("start", "quiz", "end"): die("usage: tg.py class start|quiz|end|steps|draft|status")
    need_token()
    if sub == "start":
        act = CM.active(st)
        if act and not force: die(f"class #{act['lesson']} is already open", 1)
        if st.get("active") and st["active"].get("day") == day_str() and not force: die("limit: a class already ran today (use --force)", 1)
        n = int(n_flag) if n_flag else int(st["next"])
        l = CM.lesson(n) or die(f"no lesson {n}")
        res = bot.act("sendMessage", f"class:start:{n}", chat_id=bot.CHAT_ID, text=CM.lesson_text(l), link_preview_options={"is_disabled": True})
        if not res.get("ok"): die("failed: " + bot.redact(res.get("description")), 1)
        mid = (res.get("result") or {}).get("message_id")
        with bot.locked():
            st = CM.state_load()
            if st.get("active") and not st["active"].get("ended"):
                st["active"]["ended"] = True; st["active"]["ended_at"] = now; st["history"].append(st["active"])
            st["active"] = {"lesson": n, "day": day_str(), "opened": now, "until": now + CM.window_seconds(), "message_id": mid,
                            "answers": 0, "quiz": [], "ended": False, "dry_run": bool(bot.DRY_RUN)}
            if n not in st["taught"]: st["taught"].append(n)
            if not n_flag or n == int(st["next"]):
                order = [int(x) for x in (CM.meta().get("order") or [])]
                if order and n in order and all(CM.lesson(x) for x in order):
                    st["next"] = order[(order.index(n) + 1) % len(order)]
                else:
                    st["next"] = n % len(CM.lessons()) + 1
            CM.state_save(st)
        log_content({"kind": "class", "message_id": mid, "text": l["title"], "topic": f"lesson {n}"})
        print("posted class lesson", n, mid, "window until", time.strftime("%H:%M %Z", time.localtime(now + CM.window_seconds())))
        if _class_slim().get("quiz_with_lesson"):
            time.sleep(0 if bot.DRY_RUN else 2)
            _class_quiz(l)
    elif sub == "quiz":
        act = CM.active(st)
        if not act: die("no class is open", 1)
        if act.get("quiz") and not force: die("quiz already posted for this class", 1)
        l = CM.lesson(act["lesson"])
        n_posted, want = _class_quiz(l)
        if n_posted < want: sys.exit(1)
    elif sub == "end":
        a_ = st.get("active")
        if not a_ or a_.get("ended"): die("no class to end", 1)
        if now - a_.get("opened", 0) > 6 * 3600 and not force: die("last class opened over 6h ago; not posting a stale wrap-up (use --force)", 1)
        l = CM.lesson(a_["lesson"])
        if _class_slim().get("skip_end_post"):
            res = {"ok": True, "result": {"message_id": None}}; bot.log("class_end_silent", lesson=l["n"])
        else:
            res = bot.act("sendMessage", f"class:end:{l['n']}", chat_id=bot.CHAT_ID, text=CM.end_text(l), link_preview_options={"is_disabled": True})
        if not res.get("ok"): die("failed: " + bot.redact(res.get("description")), 1)
        with bot.locked():
            st = CM.state_load()
            st["active"]["ended"] = True; st["active"]["ended_at"] = now; st["history"].append(dict(st["active"]))
            CM.state_save(st)
        log_content({"kind": "class_end", "message_id": (res.get("result") or {}).get("message_id"), "text": l["title"]})
        print("class ended", l["n"], json.dumps({k: a_.get(k, 0) for k in ("answers", "answered", "open_questions")}))

if __name__ == "__main__":
    main(sys.argv[1:])
