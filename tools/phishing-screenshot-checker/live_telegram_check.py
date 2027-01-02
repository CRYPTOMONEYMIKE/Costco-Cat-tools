#!/usr/bin/env python3
"""Live read-only check: Telegram getMe with the bot token, live config mode, live bot import, and real OCR + verdicts on the sample screenshots. Nothing is posted."""
import json, os, sys
sys.path.insert(0, "/workspace/telegram")
sys.path.insert(0, "/workspace/tools/phishing-screenshot-checker")
import requests
from psc import analyze as A
tok = os.environ.get("TELEGRAM_BOT_TOKEN", "")
r = requests.post("https://api.telegram.org/bot%s/getMe" % tok, timeout=15).json()
print(("PASS" if r.get("ok") else "FAIL") + " live getMe: @" + str((r.get("result") or {}).get("username")))
cfg = json.load(open("/workspace/telegram/config.json"))["phishing_screenshot"]
print(("PASS" if cfg["mode"] == "public" else "FAIL") + " live config phishing_screenshot.mode = " + cfg["mode"])
import bot
print(("PASS" if bot.phishing_screenshot_tg is not None else "FAIL") + " live bot.py imports phishing_screenshot_tg")
print(("PASS" if not bot.DRY_RUN else "FAIL") + " live bot DRY_RUN is False")
S = "/workspace/tools/phishing-screenshot-checker/tests/samples/"
exp = {"scam_support_seed_dm.png": "Likely Scam", "scam_airdrop_claim.png": "Likely Scam", "scam_nft_approval_popup.png": "Likely Scam",
       "scam_unicode_lookalike.png": "Likely Scam", "safe_friend_chat.png": "No known scam signs found", "safe_official_link.png": "No known scam signs found", "blurry.png": "Couldn't read it"}
bad = 0
for n, e in exp.items():
    t, v = A.check_image(S + n)
    ok = v == e
    bad += not ok
    print(("PASS" if ok else "FAIL") + " real OCR + verdict %s -> %s" % (n, v))
print("RESULT:", "ALL PASS" if not bad and r.get("ok") else "FAILED")
