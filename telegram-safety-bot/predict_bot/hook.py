"""Telegram glue for the points-only prediction game. bot.py calls handles() / on_command() (see INSTALL in README).

Nothing here talks to the network: replies go through the injected bot module B (B.send), which already
honours dry-run. The bot token is never touched here. Default mode is "off" (every command is ignored).
"""
import re, time, threading
from . import engine as E
from .engine import PredictError, fmt_pt, parse_pt

COMMANDS = {"predicthelp", "markets", "market", "predict", "mypoints", "dailypoints", "predictors",
            "predictweek", "predictall",
            "newmarket", "closemarket", "resolve", "voidmarket"}
ADMIN_COMMANDS = {"newmarket", "closemarket", "resolve", "voidmarket"}
FOOT = "Play points only: no cash value. Prize rules are in the pinned how-to."
_lock = threading.Lock()
_cool = {}
_eng = {"obj": None, "key": None}
ENGINE_FACTORY = lambda: E.Engine(cfg=E.load_config())     # tests replace this

def engine():
    if _eng["obj"] is None:
        _eng["obj"] = ENGINE_FACTORY()
    return _eng["obj"]

def handles(cmd): return cmd in COMMANDS

CFG_PATH = E.os.path.join(E.HERE, "config.json")
_cfg_mtime = {"m": None}
HOT_RELOAD = True                                          # tests / simulate switch this off so a real config.json never leaks in
def _mode():
    """Re-reads config.json when it changes, so `cli mode ...` takes effect without restarting the bot."""
    eng = engine()
    try: m = E.os.stat(CFG_PATH).st_mtime_ns
    except OSError: m = None
    if m != _cfg_mtime["m"]:
        _cfg_mtime["m"] = m
        if m is not None and HOT_RELOAD:
            eng.reload_cfg(E.load_config())
    return eng.cfg.get("mode", "off")

def _day(ts):
    return E.datetime.datetime.fromtimestamp(ts, E.PT).strftime("%b %-d")

def _num(s):
    s = (s or "").replace(",", "").strip()
    if not re.fullmatch(r"\d{1,9}", s): raise PredictError("That should be a whole number.")
    return int(s)

def _mid(s):
    return _num((s or "").lstrip("#"))

def market_text(v, detail=True):
    status = {"open": "closed, waiting for result" if v["closed"] else "open", "resolved": "resolved", "void": "voided"}[v["status"]]
    lines = [f"📊 Market #{v['id']}: {v['question']}", f"Status: {status} | closes {fmt_pt(v['close_at'])} | pool {v['pool']:,} pts"]
    for o in v["options"]:
        mult = f" (x{o['multiple']:.2f})" if o["multiple"] else ""
        mark = " ✅" if v["winner"] == o["n"] else ""
        lines.append(f"{o['n']}. {o['name']}: {o['staked']:,} pts, {o['bettors']} predictor{'s' if o['bettors'] != 1 else ''}{mult}{mark}")
    if v["status"] == "resolved": lines.append(f"Source: {v['source']}")
    if v["status"] == "void": lines.append(f"Voided: {v['void_reason']}. Everyone got their points back.")
    if detail and v["status"] == "open" and not v["closed"]:
        lines.append(f"Predict: /predict {v['id']} <option #> <points>")
    return "\n".join(lines)

HELP = ("🐱 Prediction game (play points only)\n"
        "/markets  open markets\n/market 3  one market\n/predict 3 1 100  put 100 points on option 1 of market 3\n"
        "/mypoints  your points and rank\n/dailypoints  free top-up once a day (Pacific)\n/predictweek  this week's board (resets every Monday)\n"
        "/predictall  all-time board (never resets, milestone badges)\n/predictors  both boards\n\n"
        "You start with {start:,} points. Winners split the whole pool in proportion to what they put in.\nWeekly top 3 win CCAT NFTs and perks if they hold at least 1,000,000 CCAT.\n" + FOOT)
ADMIN_HELP = ("\n\nAdmins:\n/newmarket 2026-12-05 18:00 | Question? | Option A | Option B   (close time is Pacific)\n"
              "/closemarket 3  stop predictions early\n/resolve 3 1 https://source.link  pick the winning option, link required\n"
              "/voidmarket 3 reason  refund everyone")

def run(msg, cmd, rest, admin, thread=None):
    """Pure-ish command execution. Returns the reply text, or None to stay silent."""
    eng = engine(); c = eng.cfg
    frm = msg.get("from") or {}; uid = frm.get("id"); name = frm.get("first_name") or frm.get("username") or "Member"
    if uid is None: return None
    if cmd in ADMIN_COMMANDS and not admin: return None            # members never see admin commands
    parts = rest.split()
    try:
        if cmd == "predicthelp":
            return HELP.format(start=c["start_points"]) + (ADMIN_HELP if admin else "")
        if cmd == "markets":
            ms = eng.open_markets()
            if not ms: return "No open markets right now. 🐱\n" + FOOT
            out = ["📊 Open markets"]
            for v in ms:
                tag = "closed, waiting for result" if v["closed"] else f"closes {fmt_pt(v['close_at'])}"
                out.append(f"#{v['id']} {v['question']}\n   {tag} | pool {v['pool']:,} pts | /market {v['id']}")
            return "\n".join(out) + "\n" + FOOT
        if cmd == "market":
            if not parts: raise PredictError("Usage: /market 3")
            return market_text(eng.market(_mid(parts[0]))) + "\n" + FOOT
        if cmd == "predict":
            if len(parts) != 3: raise PredictError("Usage: /predict <market #> <option #> <points>   e.g. /predict 3 1 100")
            mid, opt, amt = _mid(parts[0]), _num(parts[1]), _num(parts[2])
            r = eng.predict(uid, name, mid, opt, amt)
            v = eng.market(mid)
            return (f"✅ {E.clean_name(name)}: {amt:,} pts on \"{v['options'][opt - 1]['name']}\" (market #{mid}). "
                    f"You have {r['my_total_on_option']:,} on it, {r['balance']:,} free points left.\n"
                    f"Pool {r['pool']:,}. If it ended now and you were right you'd get about {r['if_win_now']:,} back. Odds move as others predict.\n" + FOOT)
        if cmd == "mypoints":
            m = eng.mypoints(uid, name)
            rank = f"#{m['rank']} of {m['ranked_total']}" if m["rank"] else "not ranked yet (needs one settled prediction)"
            lines = [f"🐱 {E.clean_name(name)}: {m['balance']:,} free points, {m['staked']:,} in open markets ({m['total']:,} total). Rank: {rank}."]
            a = eng.alltime_board(); w = eng.weekly_board()
            me_a = next(((i + 1, r) for i, r in enumerate(a) if r["uid"] == uid), None)
            me_w = next(((i + 1, r) for i, r in enumerate(w["rows"]) if r["uid"] == uid), None)
            if me_w: lines.append(f"This week: {me_w[1]['pts']:+,} (#{me_w[0]})")
            if me_a:
                r = me_a[1]; nb = r["next_badge"]
                badge = f" {r['badge']}" if r["badge"] else ""
                nxt = f", next badge {nb[1]} at {nb[0]:,}" if nb else ""
                lines.append(f"All-time: {r['pts']:+,}{badge} (#{me_a[0]}{nxt})")
            if m["open_bets"]: lines.append("Open: " + ", ".join(f"#{b['market_id']} opt {b['option']} ({b['amt']:,})" for b in m["open_bets"]))
            if m["daily_available"]: lines.append("Your daily top-up is ready: /dailypoints")
            return "\n".join(lines) + "\n" + FOOT
        if cmd == "dailypoints":
            r = eng.claim_daily(uid, name)
            return f"🎁 +{r['added']} points. You now have {r['balance']:,} free points. Next top-up after midnight Pacific.\n" + FOOT
        if cmd in ("predictors", "predictweek", "predictall"):
            n = eng.cfg["leaderboard_size"]
            out = []
            if cmd in ("predictors", "predictweek"):
                w = eng.weekly_board()
                out.append(f"📅 This week ({_day(w['start'])} to {_day(w['end'] - 1)}, resets Monday 12:00 AM PT)")
                if not w["rows"]: out.append("No settled predictions yet this week. /markets")
                for i, r in enumerate(w["rows"][:n], 1):
                    out.append(f"{i}. {r['name']}: {r['pts']:+,} ({r['wins']}/{r['settled']} right)")
            if cmd in ("predictors", "predictall"):
                if out: out.append("")
                a = eng.alltime_board()
                out.append("🏆 All-time (never resets) · badges: 🥉 100 · 🥈 500 · 🥇 1,000")
                if not a: out.append("No settled predictions yet, so no leaderboard. Be the first! /markets")
                for i, r in enumerate(a[:n], 1):
                    b = f" {r['badge']}" if r["badge"] else ""
                    out.append(f"{i}. {r['name']}: {r['pts']:+,}{b} ({r['wins']}/{r['settled']} right)")
            return "\n".join(out) + "\n" + FOOT
        # ---- admin ----
        if cmd == "newmarket":
            fields = [f.strip() for f in rest.split("|")]
            if len(fields) < 4: raise PredictError("Usage: /newmarket 2026-12-05 18:00 | Question? | Option A | Option B   (close time is Pacific)")
            mid = eng.create_market(uid, fields[1], fields[2:], parse_pt(fields[0]), thread_id=thread)
            return "🆕 " + market_text(eng.market(mid)) + "\n" + FOOT
        if cmd == "closemarket":
            if len(parts) != 1: raise PredictError("Usage: /closemarket 3")
            eng.close_market(_mid(parts[0]), uid)
            return f"🔒 Market #{_mid(parts[0])} is closed for predictions. Resolve with /resolve {_mid(parts[0])} <option #> <source link>."
        if cmd == "resolve":
            if len(parts) != 3: raise PredictError("Usage: /resolve 3 1 https://source.link   (market, winning option, source)")
            mid = _mid(parts[0]); r = eng.resolve(mid, _num(parts[1]), parts[2], uid)
            if r["refunded"]:
                body = f"Nobody picked it, so all {r['pool']:,} points went back to {r['bettors']} predictor{'s' if r['bettors'] != 1 else ''}."
            else:
                body = f"{r['winners']} of {r['bettors']} predictors were right and split the {r['pool']:,}-point pool."
                if r["top"]: body += " Biggest gains: " + ", ".join(f"{n} +{g:,}" for n, g in r["top"]) + "."
            return f"🏁 Market #{mid} resolved: {r['question']}\nResult: {r['option']}. {r['winner']}\n{body}\nSource: {r['source']}\n" + FOOT
        if cmd == "voidmarket":
            if len(parts) < 2: raise PredictError("Usage: /voidmarket 3 reason")
            mid = _mid(parts[0]); r = eng.void(mid, " ".join(parts[1:]), uid)
            return f"↩️ Market #{mid} voided. {r['refunded_users']} predictor{'s' if r['refunded_users'] != 1 else ''} got {r['refunded']:,} points back."
    except PredictError as e:
        return f"⚠️ {e}"
    return None

def on_command(B, msg, cmd, rest):
    """Called from bot.handle_command. True = handled (swallow). False = behave as if the command doesn't exist."""
    with _lock:
        eng = engine(); mode = _mode()
        if mode == "off": return False
        admin = bool(B.is_privileged(msg))
        if mode == "admins" and not admin: return False
        mid = msg["message_id"]; frm = msg.get("from") or {}; uid = frm.get("id") or 0
        tid = B.msg_thread(msg); want = eng.cfg.get("thread_id")
        why = f"command:/{cmd}"
        if want and tid != want:
            if time.time() - _cool.get(("redir", uid), 0) > 120:
                _cool[("redir", uid)] = time.time()
                B.send("🐱 The prediction game lives in its own topic. Please use the commands there.", why + ":redirect", reply_to=mid, thread=tid)
            return True
        gap = eng.cfg["user_cooldown_seconds"]
        if not admin and time.time() - _cool.get(uid, 0) < gap:
            B.log("command_cooldown", cmd=cmd, user=uid); return True
        _cool[uid] = time.time()
        text = run(msg, cmd, rest, admin, thread=tid)
        if text: B.send(text, why, reply_to=mid, thread=tid)
        return True
