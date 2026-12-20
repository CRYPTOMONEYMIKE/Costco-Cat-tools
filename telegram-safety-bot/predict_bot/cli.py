#!/usr/bin/env python3
"""Local tools for the prediction game. Never touches Telegram or the bot token.

  python3 -m predict_bot.cli status            counts + mode + audit result
  python3 -m predict_bot.cli markets           open markets
  python3 -m predict_bot.cli board             leaderboard
  python3 -m predict_bot.cli audit             ledger/conservation invariants (exit 1 on problems)
  python3 -m predict_bot.cli mode off|admins|public   set the mode in predict_bot/config.json
  python3 -m predict_bot.cli simulate          full dry-run in a temp dir (nothing real touched, nothing sent)
"""
import json, os, sys, tempfile, shutil, time
from . import engine as E, hook

def simulate(out=print):
    tmp = tempfile.mkdtemp(prefix="predict_sim_")
    clock = [1796162400]                                     # Dec 1 2026, 14:00 PT-ish; fixed so output is repeatable
    eng = E.Engine(tmp, clock=lambda: clock[0], cfg={"mode": "public", "user_cooldown_seconds": 0})
    hook.ENGINE_FACTORY = lambda: eng; hook._eng["obj"] = None; hook._cool.clear(); hook.HOT_RELOAD = False
    sent = []
    class FakeB:
        @staticmethod
        def is_privileged(m): return m["from"]["id"] == 1
        @staticmethod
        def msg_thread(m): return None
        @staticmethod
        def send(text, why, reply_to=None, thread=None): sent.append(text); return {"ok": True}
        @staticmethod
        def log(*a, **k): pass
    n = [0]
    def say(uid, name, text):
        n[0] += 1
        cmd, _, rest = text[1:].partition(" ")
        out(f"\n[{name}] {text}")
        sent.clear()
        hook.on_command(FakeB, {"message_id": n[0], "from": {"id": uid, "first_name": name}}, cmd, rest.strip())
        for s in sent: out("  BOT> " + s.replace("\n", "\n       "))
    import datetime
    when = datetime.datetime.fromtimestamp(clock[0] + 3600, E.PT).strftime("%Y-%m-%d %H:%M")
    say(1, "Mike", "/predicthelp")
    say(1, "Mike", f"/newmarket {when} | Will the Dec 8 hackathon have more than 50 submissions? | Yes | No")
    say(2, "Ana", "/predict 1 1 300"); say(3, "Ben", "/predict 1 2 100"); say(4, "Cy", "/predict 1 1 100")
    say(3, "Ben", "/predict 1 1 50")
    say(2, "Ana", "/mypoints"); say(2, "Ana", "/markets")
    clock[0] += 3700
    say(2, "Ana", "/predict 1 1 10")
    say(2, "Ana", "/resolve 1 1 https://example.com/x")
    say(1, "Mike", "/resolve 1 1 https://hackathons.solana.com/hackathons/perps-and-prediction-markets")
    say(2, "Ana", "/predictors"); say(3, "Ben", "/dailypoints"); say(3, "Ben", "/mypoints")
    out("\naudit problems: " + (", ".join(eng.audit()) or "none"))
    shutil.rmtree(tmp, ignore_errors=True)
    hook._eng["obj"] = None; hook.HOT_RELOAD = True; hook.ENGINE_FACTORY = lambda: E.Engine(cfg=E.load_config())
    eng.close()

def main(argv):
    if not argv or argv[0] not in ("status", "markets", "board", "audit", "mode", "simulate"):
        print(__doc__); return 2
    if argv[0] == "simulate": simulate(); return 0
    if argv[0] == "mode":
        if len(argv) != 2 or argv[1] not in ("off", "admins", "public"): print("usage: mode off|admins|public"); return 2
        p = os.path.join(E.HERE, "config.json")
        c = json.load(open(p)) if os.path.exists(p) else {}
        c["mode"] = argv[1]; json.dump(c, open(p, "w"), indent=2); print("mode =", argv[1], "(takes effect within seconds once the hook is installed; no restart needed for mode changes)"); return 0
    eng = E.Engine(cfg=E.load_config())
    if argv[0] == "status":
        n = lambda s: eng.db.execute(s).fetchone()[0]
        print(json.dumps({"mode": eng.cfg["mode"], "users": n("select count(*) from users"), "markets": n("select count(*) from markets"),
                          "open": n("select count(*) from markets where status='open'"), "bets": n("select count(*) from bets"), "audit": eng.audit() or "ok"}, indent=1))
    elif argv[0] == "markets":
        for v in eng.open_markets(): print(hook.market_text(v), "\n")
    elif argv[0] == "board":
        for i, r in enumerate(eng.leaderboard(), 1): print(i, r["name"], r["net"], r["total"])
    elif argv[0] == "audit":
        p = eng.audit(); print("\n".join(p) or "ok"); return 1 if p else 0
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
