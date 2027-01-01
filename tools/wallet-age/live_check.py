#!/usr/bin/env python3
"""Live check for Wallet Age & Funder Check (real Solana RPC, Telegram mocked)."""
import os
import subprocess
import sys

sys.path.insert(0, "/workspace/telegram")
os.chdir("/workspace/telegram")
import free_tools_menu  # noqa: E402
import guided_tools as G  # noqa: E402
import test_wallet_age_tg as T  # noqa: E402
import wallet_age_tg as W  # noqa: E402

ok = True


def rep(name, cond, extra=""):
    global ok
    ok = ok and bool(cond)
    print(("PASS " if cond else "FAIL ") + name + ("  " + extra if extra else ""))


src = open("bot.py", encoding="utf-8").read()
rep("live bot.py imports guided_tools", "import guided_tools" in src and src.count("guided_tools.") >= 5)
pid = open("bot.pid").read().strip()
rep("bot watchdog running", subprocess.run(["kill", "-0", pid], check=False).returncode == 0, "pid " + pid)  # noqa: S603,S607
btns = [b["text"] for row in free_tools_menu.menu_buttons()["inline_keyboard"] for b in row]
rep("/tools menu has the %s button" % W.MENU_BUTTON["text"], W.MENU_BUTTON["text"] in btns, "%d buttons" % len(btns))
rep("/tools text unchanged by the new tool", "walletage" not in free_tools_menu.menu_text())
rep("config mode public", W.is_on())
W.SYNC = True
W.TRANSPORT = None
B = T.FakeB()
rep("DM /start walletage prompts", G.handle_private(B, T.dm("/start walletage", uid=777001)) and "PUBLIC" in B.sent[-1]["text"])
wallet = sys.argv[1] if len(sys.argv) > 1 else "HyK6iUXzRqyFmDn9pX2FAiAgHmEDndSjrnVd3jDD98ad"
G.handle_private(B, T.dm(wallet, uid=777001))
out = B.sent[-1]["text"]
rep("live check answers the prompt", "Wallet " + wallet[:4] in out, out.splitlines()[0])
rep("live funder found", "First funded by" in out)
B2 = T.FakeB()
G.handle_private(B2, T.dm("/start walletage", uid=777002))
G.handle_private(B2, T.dm(T.SEED, uid=777002))
rep("seed phrase refused + deleted", "STOP" in B2.sent[-1]["text"] and any(a[0] == "deleteMessage" for a in B2.acts))
B3 = T.FakeB()
W.COOL.clear()
G.on_command(B3, {}, {"message_id": 1, "from": {"id": 5}, "chat": {"id": -1}, "message_thread_id": 9}, "whofunded", T.MINT)
rep("group /whofunded on a coin points to /coinage", "/coinage" in B3.sent[-1]["text"])
print("RESULT: " + ("ALL PASS" if ok else "FAIL"))
sys.exit(0 if ok else 1)
