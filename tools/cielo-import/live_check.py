#!/usr/bin/env python3
"""Live check for Cielo List Mover (real Watch Bot snapshot over Solana RPC; Telegram and the Watch Bot DB are mocked)."""
import os
import subprocess  # nosec B404 - runs kill -0 on our own bot pid only
import sys

sys.path.insert(0, "/workspace/telegram")
os.chdir("/workspace/telegram")
import free_tools_menu  # noqa: E402
import guided_tools as G  # noqa: E402
import import_list_tg as I  # noqa: E402
import test_import_list_tg as T  # noqa: E402
import watch_bot  # noqa: E402

state = {"ok": True}


def rep(name, cond, extra=""):
    state["ok"] = state["ok"] and bool(cond)
    print(("PASS " if cond else "FAIL ") + name + ("  " + extra if extra else ""))


pid = open("bot.pid", encoding="utf-8").read().strip()
rep("bot watchdog running", subprocess.run(["/bin/kill", "-0", pid], check=False).returncode == 0, "pid " + pid)  # noqa: S603  # nosec B603
btns = [b["text"] for row in free_tools_menu.menu_buttons()["inline_keyboard"] for b in row]
rep("/tools menu has the %s button" % I.MENU_BUTTON["text"], I.MENU_BUTTON["text"] in btns, "%d buttons" % len(btns))
rep("/tools text unchanged by the new tool", "importlist" not in free_tools_menu.menu_text())
rep("config mode public", I.is_on())
rep("guided router loads the tool", any(t.KEY == "importlist" for t in G.tools()))
snap = watch_bot.fetch_wallet_snapshot(T.W1)
rep("real Watch Bot snapshot of a public wallet", snap.get("ok"), "sol=%s" % snap.get("sol"))


class LiveWB(T.FakeWB):
    def fetch_wallet_snapshot(self, addr):
        return watch_bot.fetch_wallet_snapshot(addr)


I.SYNC = True
I.WB = LiveWB()
I.DOWNLOADER = lambda doc: T.CSV
I.COOL.clear()
B = T.FakeB()
rep("DM /start importlist prompts", G.handle_private(B, T.dm("/start importlist", uid=777101)) and "Cielo" in B.sent[-1]["text"])
G.handle_private(B, T.dm(doc={"file_id": "f", "file_name": "cielo-export.csv", "file_size": 300}, uid=777101))
out = B.sent[-1]["text"]
rep("CSV export imported (mock DB)", "2 wallets added" in out, out.splitlines()[0])
B2 = T.FakeB()
G.handle_private(B2, T.dm("/start importlist", uid=777102))
G.handle_private(B2, T.dm(T.SEED, uid=777102))
rep("seed phrase refused + deleted", "STOP" in B2.sent[-1]["text"] and any(a[0] == "deleteMessage" for a in B2.acts))
print("RESULT: " + ("ALL PASS" if state["ok"] else "FAIL"))
sys.exit(0 if state["ok"] else 1)
