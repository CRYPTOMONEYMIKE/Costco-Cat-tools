#!/usr/bin/env python3
"""Dec 31 2026: public Solana tx signatures pasted with /sandwichcheck /mevcheck /signdecoder /decode /copyaudit
(/whaleaudit) on the next line, in `backticks`, with a trailing period, or after a non-breaking space are not deleted by
Group Scam Guard; /nonceguard + one Solscan /tx/ link is not deleted either. Real keypairs, seed phrases, hex keys and
byte arrays in the same forms are still deleted. Offline."""
import os, sys, time, tempfile, shutil
os.environ["DRY_RUN"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, "/workspace/tools/sandwich-check/tests")
tmp = tempfile.mkdtemp(prefix="kep591c_sigvar_")
import bot
for k in ("LOG_PATH", "STATE_PATH", "MOD_PATH", "QUEUE_PATH", "RECENT_PATH", "LOCK_PATH", "LADDER_PATH", "TOPICS_PATH"):
    if hasattr(bot, k):
        src = getattr(bot, k); setattr(bot, k, os.path.join(tmp, os.path.basename(src)))
        if k == "TOPICS_PATH" and os.path.exists(src): shutil.copy(src, getattr(bot, k))
import features as F
F.SYNC = True
bot.DRY_RUN = True
import sandwich_check_tg as SC, sign_decoder_tg as SD, copy_audit_tg as CA
for M in (SC, SD, CA): M.SYNC = True
import dm_secret_guard as G
import parity_cases as PC
from swc.base58 import encode_base58
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
sig = PC.build_scans()[0]["value"]
k = Ed25519PrivateKey.from_private_bytes(bytes([7]) * 32)
kp = encode_base58(k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
                  + k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))
fake64 = encode_base58(bytes((i * 7 + 3) & 0xFF for i in range(64)))
SEED12 = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
HEXKEY = "a" * 64
BYTES = "[" + ", ".join(["12"] * 64) + "]"
SENT = []
bot.act = lambda method, why, **p: (SENT.append({"method": method, "why": why, "params": p}), {"ok": True, "result": {"message_id": 1}})[1]
bot.api = lambda method, **p: {"ok": True, "result": []}
mid = [80000]
checks = fails = 0

def chk(name, cond, detail=""):
    global checks, fails
    checks += 1
    if not cond: fails += 1
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "  " + str(detail)[:300]))

def send(text, private=False, caption=False):
    mid[0] += 1
    chat = {"id": 556000 + mid[0], "type": "private"} if private else {"id": bot.CHAT_ID, "type": "supergroup"}
    m = {"message_id": mid[0], "date": int(time.time()), "chat": chat,
         "from": {"id": 556000 + mid[0], "is_bot": False, "first_name": "T"}}
    m["caption" if caption else "text"] = text
    SENT.clear()
    bot.process(bot.load_state(), {"message": m})
    return list(SENT)

def deleted_as_secret(sent):
    return any(c["method"] == "deleteMessage" and ("gsg_seed" in str(c["why"]) or "secret" in str(c["why"])) for c in sent) \
        or any(c["method"] == "sendMessage" and c["why"] == "private:secret" for c in sent)

def echoed(sent, val):
    return any(val in str(c["params"].get("text", "")) for c in sent if c["method"] == "sendMessage"
               and (c["params"].get("chat_id") == bot.CHAT_ID))

CMDS = ["/sandwichcheck", "/mevcheck", "/signdecoder", "/decode", "/copyaudit", "/whaleaudit"]
FORMS = {
    "plain": "{c} {s}",
    "next line": "{c}\n{s}",
    "next line crlf": "{c}\r\n{s}",
    "backticks": "{c} `{s}`",
    "triple backticks": "{c} ```{s}```",
    "trailing period": "{c} {s}.",
    "nbsp": "{c}\u00a0{s}",
    "tx prefix next line": "{c} tx\n{s}",
    "backticks next line": "{c}\n`{s}`",
}
for c in CMDS:
    for name, f in FORMS.items():
        s = send(f.format(c=c, s=sig))
        chk("group %s %s: public signature not deleted" % (c, name), not deleted_as_secret(s),
            [(x["method"], x["why"]) for x in s])
        for label, bad in (("keypair", kp), ("12-word seed", SEED12), ("hex private key", HEXKEY), ("byte array", BYTES)):
            s = send(f.format(c=c, s=bad))
            chk("group %s %s: %s still deleted" % (c, name, label), deleted_as_secret(s),
                [(x["method"], x["why"]) for x in s])
            if label == "keypair":
                chk("group %s %s: keypair never echoed in group" % (c, name), not echoed(s, kp))

# still blocked: extra text, unbalanced backticks, bare signature, other commands, captions, other bot
for c in CMDS:
    for name, t in (("signature plus extra word", "%s\n%s hello" % (c, sig)),
                    ("unbalanced backtick", "%s `%s" % (c, sig)),
                    ("signature plus keypair next line", "%s\n%s %s" % (c, sig, kp)),
                    ("two signatures", "%s %s %s" % (c, sig, sig))):
        s = send(t)
        # fix check L2: classifier and deletion are asserted separately; anything holding a keypair must be DELETED
        chk("classifier: %s %s not exempt" % (c, name), not G.public_tx_signature_arg(t.split(None, 1)[1]))
        if "keypair" in name:
            chk("group %s %s deleted" % (c, name), deleted_as_secret(s), [(x["method"], x["why"]) for x in s])
    s = send("%s\n%s" % (c, sig), caption=True)
    chk("caption %s next-line signature not exempted (text only)" % c, G.looks_secret({"caption": "%s\n%s" % (c, sig)}))
    chk("command for another bot not exempted", G.looks_secret({"text": "%s@SomeOtherBot\n%s" % (c, sig)}))
s = send(sig)
chk("bare signature with no command still deleted", deleted_as_secret(s))
s = send("/check\n" + sig)
chk("/check + next-line signature not exempted", G.looks_secret({"text": "/check\n" + sig}))

# DM guard uses the same looks_secret
for c in CMDS:
    chk("DM %s next-line signature not refused" % c, not G.looks_secret({"text": "%s\n%s" % (c, sig)}))
    chk("DM %s next-line keypair still refused" % c, G.looks_secret({"text": "%s\n%s" % (c, kp)}))

# /nonceguard + explorer tx link
LINK = "https://solscan.io/tx/67CGCYKTsfz7RHwixLAPS8uTuEKoGpnuR8eCYih6a6bmwA42uDAdVKeXHAfbqt6XbHKHB8v9VbQtLKFPBHxZYpV"
chk("/nonceguard Solscan tx link not a secret", not G.looks_secret({"text": "/nonceguard " + LINK}))
chk("/nonceguard bare signature still a secret", G.looks_secret({"text": "/nonceguard " + sig}))
chk("/nonceguard fake 64-byte key still a secret", G.looks_secret({"text": "/nonceguard " + fake64}))
chk("/nonceguard keypair still a secret", G.looks_secret({"text": "/nonceguard " + kp}))
chk("/nonceguard tx link + extra text still a secret", G.looks_secret({"text": "/nonceguard " + LINK + " " + kp}))
chk("/nonceguard keypair inside tx link still a secret", G.looks_secret({"text": "/nonceguard https://solscan.io/tx/" + kp}))
chk("/nonceguard seed still a secret", G.looks_secret({"text": "/nonceguard " + SEED12}))

# fix check M1: link exemptions fail CLOSED (only a real 64-byte non-keypair signature is exempt)
short_kp = kp[:-1]; long_kp = kp + "2"
b32 = encode_base58(bytes(range(1, 33)) * 2)[:60] + "11111"   # decodes to a non-64-byte value
for pre in ("/nonceguard ", "/decode ", "/sandwichcheck "):
    chk("%s link with truncated keypair stays secret" % pre.strip(), not G._nonceguard_tx_link({"text": pre + "https://solscan.io/tx/" + short_kp}) and not G.public_tx_signature_arg("https://solscan.io/tx/" + short_kp))
    chk("%s link with padded keypair stays secret" % pre.strip(), not G.public_tx_signature_arg("https://solscan.io/tx/" + long_kp))
    chk("%s link with non-64-byte value not exempt" % pre.strip(), not G.public_tx_signature_arg("https://solscan.io/tx/" + b32) and not G._nonceguard_tx_link({"text": "/nonceguard https://solscan.io/tx/" + b32}))
    chk("%s link with hex key in query stays secret" % pre.strip(), G.looks_secret({"text": pre + LINK + "?k=" + HEXKEY}))
    chk("%s link with keypair in query stays secret" % pre.strip(), G.looks_secret({"text": pre + LINK + "?cluster=" + kp}))
    chk("%s link with keypair in fragment stays secret" % pre.strip(), G.looks_secret({"text": pre + LINK + "#" + kp}))
    chk("%s link with hex key in fragment stays secret" % pre.strip(), G.looks_secret({"text": pre + LINK + "#" + HEXKEY}))
chk("/nonceguard truncated-keypair link deleted in group", deleted_as_secret(send("/nonceguard https://solscan.io/tx/" + short_kp)))
chk("/nonceguard link ?cluster=devnet still allowed", not G.looks_secret({"text": "/nonceguard " + LINK + "?cluster=devnet"}))
chk("/nonceguard link #instructions still allowed", not G.looks_secret({"text": "/nonceguard " + LINK + "#instructions"}))
# fix check L1: punctuation + backtick + link combinations are let through; keypairs in the same forms are not
for form in ("/decode `%s.`", "/decode `%s`.", "/decode %s.", "/decode `https://solscan.io/tx/%s`.", "/decode https://solscan.io/tx/%s.", "/nonceguard https://solscan.io/tx/%s.", "/nonceguard `https://solscan.io/tx/%s`"):
    chk("L1 public: " + form[:40], not G.looks_secret({"text": form % sig}))
    chk("L1 keypair blocked: " + form[:40], G.looks_secret({"text": form % kp}))

# round 2 L4: captions and full-width dots get the fail-closed check too
chk("R2 caption /decode truncated-keypair link is a secret", G.looks_secret({"caption": "/decode https://solscan.io/tx/" + short_kp}))
chk("R2 full-width dot truncated-keypair link is a secret", G.looks_secret({"text": "/decode https://solscan\uff0eio/tx/" + short_kp}))
chk("R2 ideographic dot /nonceguard truncated link is a secret", G.looks_secret({"text": "/nonceguard solscan\u3002io/tx/" + short_kp}))
chk("R2 real signature link still allowed", not G.looks_secret({"text": "/decode https://solscan.io/tx/" + sig}))

# classifier unit checks
chk("classifier: next-line signature", G._sig_tool_public_tx({"text": "/decode\n" + sig}))
chk("classifier: backtick keypair rejected", not G.public_tx_signature_arg("`" + kp + "`"))
chk("classifier: keypair with period rejected", not G.public_tx_signature_arg(kp + "."))
chk("classifier: wallet address with period rejected", not G.public_tx_signature_arg("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v."))

print("RESULT: %s (%d checks, %d failed)" % ("ALL PASS" if not fails else "FAILED", checks, fails))
shutil.rmtree(tmp, ignore_errors=True)
sys.exit(1 if fails else 0)
