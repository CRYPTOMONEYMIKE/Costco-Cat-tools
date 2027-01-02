#!/usr/bin/env python3
"""KEP-605: public Solana tx signatures given to /sandwichcheck /mevcheck /signdecoder /decode /copyaudit
(/whaleaudit) in the group are not deleted as secrets; real seed phrases and private keys still are. Offline."""
import os, sys, shutil, tempfile, time
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, "/workspace/tools/sandwich-check/tests")
tmp = tempfile.mkdtemp(prefix="kep605_sigfix_test_")
import bot
for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH", "TOPICS_PATH"):
    if hasattr(bot, k):
        src = getattr(bot, k)
        setattr(bot, k, os.path.join(tmp, os.path.basename(src)))
        if k == "TOPICS_PATH" and os.path.exists(src):
            shutil.copy(src, getattr(bot, k))
import features as F
F.SYNC = True
bot.DRY_RUN = True
import sandwich_check_tg as SC, sign_decoder_tg as SD, copy_audit_tg as CA
for M in (SC, SD, CA):
    M.SYNC = True
import dm_secret_guard as G
import parity_cases as PC
from swc.base58 import encode_base58
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

sig = PC.build_scans()[0]["value"]
k = Ed25519PrivateKey.from_private_bytes(bytes([7]) * 32)
kp = encode_base58(k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
                   + k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))
SEED12 = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
HEXKEY = "a" * 64
BYTES = "[" + ", ".join(["12"] * 64) + "]"

SENT = []
LAST_CHAT = [None]
bot.act = lambda method, why, **p: (SENT.append({"method": method, "why": why, "params": p}), {"ok": True, "result": {"message_id": 1}})[1]
bot.api = lambda method, **p: {"ok": True, "result": []}
mid = [60000]
checks = fails = 0

def chk(name, cond, detail=""):
    global checks, fails
    checks += 1
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  %r" % (detail,)))
    if not cond:
        fails += 1

def send(text, private=False, caption=False):
    mid[0] += 1
    chat = {"id": 555000 + mid[0], "type": "private"} if private else {"id": bot.CHAT_ID, "type": "supergroup"}
    LAST_CHAT[0] = chat["id"]
    m = {"message_id": mid[0], "date": int(time.time()), "chat": chat,
         "from": {"id": 555000 + mid[0], "is_bot": False, "first_name": "T"}}
    m["caption" if caption else "text"] = text
    SENT.clear()
    bot.process(bot.load_state(), {"message": m})
    return list(SENT)

def deleted_as_secret(sent):
    return any(c["method"] == "deleteMessage" and ("gsg_seed" in str(c["why"]) or "secret" in str(c["why"])) for c in sent) \
        or any(c["method"] == "sendMessage" and c["why"] == "private:secret" for c in sent)

def tool_reply(sent):
    r = [c for c in sent if c["method"] == "sendMessage" and str(c["why"]).startswith("command:/")]
    return r[-1]["params"].get("text", "") if r else ""

CMDS = ["/sandwichcheck", "/mevcheck", "/signdecoder", "/decode", "/copyaudit", "/whaleaudit"]

print("signature length", len(sig), "keypair length", len(kp))
for c in CMDS:
    for form, arg in (("bare signature", sig), ("tx prefix", "tx " + sig), ("Solscan tx link", "https://solscan.io/tx/" + sig)):
        if form == "tx prefix" and c in ("/signdecoder", "/decode", "/copyaudit", "/whaleaudit"):
            continue
        s = send(c + " " + arg)
        chk("group %s %s not deleted" % (c, form), not deleted_as_secret(s), [(x["method"], x["why"]) for x in s])
        chk("group %s %s gets a tool reply" % (c, form), bool(tool_reply(s)), [(x["method"], x["why"]) for x in s])

for c in CMDS:
    for label, secret in (("keypair", kp), ("tx + keypair", "tx " + kp), ("keypair in tx link", "https://solscan.io/tx/" + kp),
                          ("12-word seed", SEED12), ("hex private key", HEXKEY), ("byte-array key", BYTES),
                          ("signature plus keypair", sig + " " + kp), ("signature plus seed", sig + " " + SEED12)):
        s = send(c + " " + secret)
        chk("group %s %s still deleted" % (c, label), deleted_as_secret(s), [(x["method"], x["why"]) for x in s])
        chk("group %s %s never echoed in the group" % (c, label),
            not any(secret[:20] in str(x["params"].get("text", "")) for x in s
                    if x["method"] == "sendMessage" and x["params"].get("chat_id") == LAST_CHAT[0]),
            [(x["method"], x["why"]) for x in s])

s = send(sig)
chk("group bare signature with no command still deleted", deleted_as_secret(s), [(x["method"], x["why"]) for x in s])
s = send("/check " + sig)
chk("group /check + signature not exempted by this fix (unchanged)", G.looks_secret({"text": "/check " + sig}), "")
s = send("/sandwichcheck@SomeOtherBot " + sig)
chk("command addressed to another bot not exempted", G.looks_secret({"text": "/sandwichcheck@SomeOtherBot " + sig}), "")
s = send("/sandwichcheck " + sig, caption=True)
chk("caption signature not exempted (text only)", G.looks_secret({"caption": "/sandwichcheck " + sig}), "")

for c in ("/copyaudit", "/whaleaudit"):
    s = send(c + " " + sig)
    chk("%s public signature answered as a transaction, not STOP" % c, "transaction signature" in tool_reply(s) and "STOP" not in tool_reply(s), tool_reply(s)[:200])
    s = send(c + " " + kp)
    chk("%s keypair still refused" % c, deleted_as_secret(s), [(x["method"], x["why"]) for x in s])

# DM: the same signatures are no longer refused by the central DM guard
for c in CMDS:
    chk("DM guard lets %s + signature through" % c, not G.looks_secret({"text": c + " " + sig, "chat": {"type": "private"}}), "")
    chk("DM guard still blocks %s + keypair" % c, G.looks_secret({"text": c + " " + kp, "chat": {"type": "private"}}), "")
    chk("DM guard still blocks %s + seed" % c, G.looks_secret({"text": c + " " + SEED12, "chat": {"type": "private"}}), "")

# unit checks on the classifier
chk("classifier: public signature", G.public_tx_signature_arg(sig))
chk("classifier: keypair rejected", not G.public_tx_signature_arg(kp))
chk("classifier: wallet address rejected", not G.public_tx_signature_arg("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"))
chk("classifier: 0x hash rejected", not G.public_tx_signature_arg("0x" + "a" * 64))
chk("classifier: non-ascii rejected", not G.public_tx_signature_arg(sig + "\u200b"))

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED", checks, fails))
sys.exit(1 if fails else 0)
