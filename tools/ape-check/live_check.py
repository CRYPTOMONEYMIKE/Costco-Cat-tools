#!/usr/bin/env python3
"""Live check for Ape Checklist (real RugCheck + DexScreener, Telegram mocked)."""
import os
import subprocess
import sys

sys.path.insert(0, "/workspace/telegram")
os.chdir("/workspace/telegram")
import ape_check_tg as A  # noqa: E402
import free_tools_menu  # noqa: E402
import guided_tools as G  # noqa: E402
import test_wallet_age_tg as T  # noqa: E402

ok = True


def rep(name, cond, extra=""):
    global ok
    ok = ok and bool(cond)
    print(("PASS " if cond else "FAIL ") + name + ("  " + extra if extra else ""))


pid = open("bot.pid").read().strip()
rep("bot watchdog running", subprocess.run(["kill", "-0", pid], check=False).returncode == 0, "pid " + pid)  # noqa: S603,S607
rep("guided_tools lists ape_check_tg", "ape_check_tg" in G.TOOL_MODULES)
btns = [b["text"] for row in free_tools_menu.menu_buttons()["inline_keyboard"] for b in row]
rep("/tools menu has the Ape Checklist button", A.MENU_BUTTON["text"] in btns, "%d buttons" % len(btns))
rep("/tools text unchanged", "apecheck" not in free_tools_menu.menu_text())
A.SYNC = True
A.TRANSPORT = None
B = T.FakeB()
rep("DM /start apecheck prompts", G.handle_private(B, T.dm("/start apecheck", uid=778001)) and "contract address" in B.sent[-1]["text"])
mint = sys.argv[1] if len(sys.argv) > 1 else "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
G.handle_private(B, T.dm(mint, uid=778001))
out = B.sent[-1]["text"]
rep("live checklist answers the prompt", "passes" in out and "Mint authority off" in out, out.splitlines()[0])
rep("smart money shown as not checked", "Smart money 2+: not checked" in out)
B2 = T.FakeB()
A.COOL.clear()
G.on_command(B2, {}, {"message_id": 1, "from": {"id": 5}, "chat": {"id": -1}, "message_thread_id": 9}, "apecheck", "https://dexscreener.com/solana/" + mint)
rep("group /apecheck with a DexScreener link", "passes" in B2.sent[-1]["text"] and B2.sent[-1]["thread"] == 9)
B3 = T.FakeB()
G.handle_private(B3, T.dm("/apecheck " + T.SEED, uid=778003))
rep("seed phrase refused + deleted", "STOP" in B3.sent[-1]["text"] and any(a[0] == "deleteMessage" for a in B3.acts))
print("RESULT: " + ("ALL PASS" if ok else "FAIL"))
sys.exit(0 if ok else 1)
