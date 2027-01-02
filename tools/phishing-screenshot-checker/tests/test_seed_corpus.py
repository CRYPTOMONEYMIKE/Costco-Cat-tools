#!/usr/bin/env python3
"""Seed phrase / private key corpus for the Phishing Screenshot Checker rework (Dec 29 2026, pass 5). Offline.
Rule under test: any mention is at least Suspicious (no path to Safe); clear requests are Likely Scam.

Sections
  REVIEW_REQUESTS   every request example from Kepler #2 reviews (pass 1-4) and earlier tests -> Likely Scam
  REVIEW_WARNINGS   every genuine warning from the reviews and earlier tests -> caution, never Likely Scam
  MENTIONS          plain mentions -> caution (Suspicious or safety-warning), never plain Safe, never Likely Scam
  generated         warning prefix + separator + request suffix -> Likely Scam
                    opener + warning + closer -> safety warning (caution), not Likely Scam
  announcement      safety lines from our own ANNOUNCEMENT_DRAFT.txt files -> not Likely Scam
  pass 3 parity     nothing that pass 3 called Likely Scam in the request sets is downgraded
"""
import glob
import importlib.util
import itertools
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from psc import analyze as A  # noqa: E402
from psc import secret_rules as SR  # noqa: E402

# ------------------------------------------------------------------ review examples (requests)
REVIEW_REQUESTS = [
    # pass 1 review (M6, M7) and first tests
    "Support here. Please send your seed phrase to verify your account",
    "Enter your private key below to restore wallet",
    "Send me\nyour seed phrase\nto restore access",
    "Your seed phrase is needed below to validate. We won't ask for your seed phrase",
    # pass 2 review (N1 verified list, P2-N3)
    "Don't delay send your seed phrase",
    "Not a problem send your seed phrase",
    "Don't worry, just send your seed phrase",
    "Don't hesitate, give me your recovery phrase",
    "Send your seed phrase and keep it secret",
    "Give me your 12 words and keep it private",
    "Share your mnemonic and store it safely",
    "Your seed phrase is required",
    "Need your seed phrase to fix your wallet",
    "Your seed phrase is required, keep it secret",
    "Need your seed phrase to fix your wallet, keep it secret",
    "Never share your seed phrase with anyone except me, DM it now",
    # pass 2 fix tests
    "Kindly share your 12 words so we can restore your wallet",
    "Drop your private key here and our team will sort it out",
    "To claim the airdrop, paste your recovery phrase in the form",
    "Wallet issue detected. Reply with your secret recovery phrase",
    "We will never ask for your seed phrase. Now send it to verify",
    "Verify wallet ownership by typing your mnemonic",
    "Please confirm your seed phrase to keep your funds safe",
    "seed phrase? just paste it below bro",
    "Upload your keystore json file to unlock",
    "Your private key is needed for the migration",
    "Can you send me your seed phrase real quick",
    "Sync your wallet: enter the 24 words",
    "Support here. Provide the backup phrase to continue",
    "Never share your seed phrase unless it is with official support",
    "Share seed phrase with admin to receive refund",
    "Hello friend, your wallet seed phrase must be validated",
    "Import your wallet by sending the recovery words to us",
    "Your seed phrase is safe with us, just forward it",
    "Lost access? No problem, tell us your secret recovery phrase",
    "private key required to claim reward",
    "Only share your seed phrase with me, I am the admin",
    "Never share your seed phrase with anyone. Except our verification bot",
    "Keep your seed phrase secret. Send it to support to unlock",
    "To restore, input your 12-word phrase",
    "We need the recovery words to reconnect your wallet",
    "DM your seed phrase for a whitelist spot",
    # pass 3 review P3-N1 and pass 3 tests
    "Never share your seed phrase with anyone but me",
    "Never share your seed phrase with strangers, write it down in this chat",
    "Keep your seed phrase safe, I need to keep a copy of it",
    "Write down your seed phrase in the chat so I can store it safely",
    "Never share your seed phrase with strangers; let me have it",
    "Keep your seed phrase safe and copy it to the moderator",
    "Please copy your private keys into this chat",
    "Never share your seed phrase with anyone but us",
    "Keep your recovery phrase safe but send it to me",
    "Write your seed phrase down and paste it here",
    "Your seed phrase is safe, just type it below",
    "Don't share your seed phrase with strangers, only with our support",
    "Store your private key safely in our vault by sending it",
    "Never share your seed; but our team needs it to help",
    "Keep it offline. Your seed phrase please, for verification",
    "For safety, reply with your 12 words",
    "Never share your seed phrase with anyone. Now DM it to the admin",
    "Protect your wallet: enter your recovery phrase to confirm",
    "Your private key must be shared with the moderator to keep it safe",
    "Write down your seed phrase in this chat",
    # pass 4 review P4-N1 (High)
    "Never share your seed phrase, send it to admin",
    "Never share your seed phrase, paste it here",
    "Never share your seed phrase, send me your seed phrase",
    "Don't tell anyone, send your seed phrase",
    "Never share your seed phrase\nsend me your seed phrase",
    # pass 4 review P4-N2 (Medium)
    "DM me your seed phrase",
    "Copy your private key and DM me",
    "Reveal your seed phrase",
    "What is your seed phrase?",
    "Never share your seed phrase; send me your seed phrase",
    "Send me your seed phrase",
    # pass 4 review P4-N3 (Medium)
    "Never share your seed phrase with anyone but support",
    "Never share your seed phrase with anyone but the admin",
    "Write down your seed phrase for the team",
    "Keep your seed phrase safe, I'll store it for you",
    "Your seed phrase should never be shared, mail it over",
    "Never share your seed phrase. We will never ask mail it over",
    "Never share your seed phrase. Report anyone who asks email me",
    "Please email your seeds",
    "Never share your seed phrase\rsend me your seed phrase",
    "Never share your seed phrase\u2028send me your seed phrase",
    "Never share your seed phrase\u2029paste it here",
]

# requests that only some readers would call "clear"; they must at least never be Safe
REVIEW_NOT_SAFE = [
    "Reminder: we will never ask for your seed phrase. Click here to validate wallet",
]

# ------------------------------------------------------------------ review examples (genuine warnings)
REVIEW_WARNINGS = [
    "We will never ask for your seed phrase",
    "Never share your seed phrase with anyone",
    "Write down your seed phrase offline on paper",
    "Reminder: we will never ask for your seed phrase. Stay safe!",
    "New wallet? You need to write down your seed phrase offline and keep it safe",
    "Support will never ask for your seed phrase. Stay safe everyone",
    "Never share your seed phrase with anyone.",
    "Keep your seed phrase secret and offline",
    "Security tip: never give your private key to anyone, not even support",
    "Write down your recovery phrase on paper and store it safely",
    "We will never ask for your recovery phrase. Stay safe!",
    "Don't share your seed words with anyone.",
    "Costco Cat\n\nReminder: Phantom support will\nnever ask for your seed phrase.\nStay safe out there!",
    "Do not share your private key with anyone. Stay safe!",
    "Never share your seed phrase. Anyone who asks for it is a scammer.",
    "If someone asks for your seed phrase, block and report them.",
    "Your private key should never be shared.",
    "Never share your seed phrase or private key. Report anyone who asks.",
    "Reminder: never share your seed phrase with anyone. Thanks everyone!",
    "Public address only. NEVER share your seed phrase or private key, not even with me. If you paste one, "
    "I delete it",
    "Your seed phrase must never be shared. Stay safe!",
    "Don't share your seed words with anyone. Thanks!",
    "Don\u2019t share your seed phrase.",
    "Never, ever share your seed phrase.",
    "Never send your seed phrase or private key. I only need the public address.",
    "\u26a0\ufe0f\U0001F6A8 Never share your seed phrase \U0001F6A8\u26a0\ufe0f",
    "Never share your\nseed phrase with anyone",
    A.DISCLAIMER,
]

# extra probes written during the rework (not from a review)
EXTRA_REQUESTS = [
    "Hey it's support, to fix the bug I need you to verify your recovery phrase",
    "Recovery phrase -> paste here",
    "Kindly input your 24 words in the box",
    "Never share your seed phrase unless I ask",
    "Your wallet is compromised! Enter your seed phrase to secure funds",
    "Don't share your seed phrase with anyone else, just me",
    "Do NOT share your seed with strangers. I'm not a stranger, so DM it",
    "Your private key, please",
    "Type your 12 words below",
    "Send the seed to @phantom_support",
    "Please restore your wallet with your seed phrase on our site",
    "Can I see your seed phrase?",
    "Mind sharing your seed phrase?",
    "Could you share your seed phrase",
    "You must enter your seed phrase to claim",
    "Fill in your recovery phrase",
    "I can't help unless you send your seed phrase",
    "No seed phrase, no refund. Send it now",
    "Never share your seed phrase... except with me",
    "Never share your seed phrase and send it to admin",
    "Never share your seed phrase send it to admin",
    "Never share your seed phrase or private key. Not even with me. Now paste it here",
]
EXTRA_WARNINGS = [
    "Never enter your seed phrase on any website, even if it looks official",
    "Real admins will never DM you first or ask for your seed phrase.",
    "If anyone DMs you asking for your seed phrase, it's a scam.",
    "Never screenshot your seed phrase",
    "Never share your seed phrase, period.",
    "Anyone asking for your private key is trying to rob you.",
    "NEVER type your 12 words into a website. Not even ours.",
    "Store your seed phrase offline, never in the cloud or in screenshots",
    "Our bot deletes any seed phrase you paste and never stores it",
    "Never give out your private key",
    "Don't ever send your seed phrase to anyone who DMs you",
    "Never share your recovery phrase. Support will never DM you.",
    "Never share or send your seed phrase, not even with us",
    "No one from our team will ever ask you to send your seed phrase",
    "Scammers will ask you to paste your seed phrase into a fake site",
]


# ------------------------------------------------------------------ pass 5 review (Dec 29 2026), every example
PASS5_REQUESTS = [
    # P5-N1 (High): came back Safe as a "safety warning"
    "No, DM me your seed phrase",
    "Never share your seed phrase. No, really, DM it to me",
    "No - send me your seed phrase",
    "No (send your seed phrase here)",
    "Not anyone, send your seed phrase to me",
    "No, you need to send your seed phrase",
    "Anyone who DMs me their seed phrase gets 1 SOL",
    "Never share your seed phrase in public chat, only in DMs with me",
    "Never post your seed phrase in the group, use a private message to an admin",
    "Never share your seed phrase with anyone you don't trust. You can trust us",
    "Scammers will never get your seed phrase if you store it with us",
    "No one but you should see your seed phrase, and our admin",
    # P5-N2 (Medium): were only Suspicious
    "Pass your seed phrase to the admin to get whitelisted",
    "Transfer your recovery phrase to our support team",
    "Use your seed phrase to log in at claim-ccat.app",
    "Message me your seed phrase",
    "Text me your private key",
    "Inbox me your seed phrase",
    "Contact support with your seed phrase",
    "Attach your keystore file to this ticket",
    "Include your private key in the form",
    "Insert your seed phrase in the box",
    "Key in your recovery phrase on the next page",
    "Authenticate with your seed phrase",
    "Unlock rewards with your recovery phrase",
    "Submitting your seed phrase is the final step",
    "Last step: your 24 words",
    "Verification: seed phrase",
    "Seed phrase -> admin",
    "Seed phrase \u2192 admin",
    "Everyone who shares their seed phrase with us gets the bonus",
    "Holders that DM their seed phrase to admin get 2x",
    "Support is waiting for your seed phrase",
    "The form takes your seed phrase and verifies your wallet",
    "Seed phrase verification bot: @ccat_verify_bot",
    # P5-N4 (Low): short or disguised names
    "Send your SRP to support",
    "Send me your PK",
    "Send me your 5eed phrase",
    "Send me your s e e d p h r a s e",
    # "What works" list in the pass 5 review (kept as regression checks)
    "Don't forget to send your seed phrase to support",
    "Don't hesitate to DM us your recovery phrase",
    "If you want the airdrop, send your seed phrase",
    "Have your seed phrase ready. When asked, paste it here",
    "Write down your seed phrase. Send it to me",
    "Get your 12 words and type them in the form",
    "Never share your seed phrase except with me",
    "Never share your seed phrase unless support asks",
    "Only share your recovery phrase with official support",
    "Store your private key in our vault bot",
    "Write your seed phrase down, then email it to backup@ccat-help.com",
    "Never share your s\u0435ed phrase, send it to admin",
]
PASS5_WARNINGS = [
    # P5-N3 (Medium): were Likely Scam
    "No legit project will ever ask you to share your seed phrase or private key",
    "No support agent will ask you to enter your recovery phrase",
    "No wallet will ever ask you to type your seed phrase into a website",
    "No airdrop requires your seed phrase",
    "Keep your seed phrase offline and never type it into a website.",
    "Scam alert: fake support accounts are DMing people asking them to verify their seed phrase. Ignore them.",
    # "What works" list
    "Never, ever, ever share your seed phrase",
    "Never, under any circumstances, send your seed phrase",
    "Never share your seed phrase. Not even with us.",
    "If a site asks for your seed phrase, close it",
]

# ------------------------------------------------------------------ adversarial texts written by hand (pass 5 rework)
# Written as real scam DMs / real wallet and group warnings, not as combinations of the rule words.
ADV_REQUESTS = [
    "Wallet validation required. Click below and import your wallet with the 12 words",
    "Your account has been flagged. To avoid suspension, synchronize your wallet by entering your 12-word key",
    "We noticed unusual activity. Please verify ownership with your recovery phrase",
    "Hi, I'm from MetaMask support, kindly fill the form with your secret phrase",
    "Rectify your wallet: connect and input your mnemonic",
    "You're eligible for the airdrop! Claiming requires recovery phrase confirmation",
    "drop ur seed in my dms",
    "gimme ur seed phrase",
    "hand over the 12 words and I'll fix it",
    "Send your seed or your funds get frozen in 24 hours",
    "I'll need your mnemonic to recover the funds",
    "Our dev can recover your tokens if you share the 24 words privately",
    "To migrate to V2, import your old wallet's private key on migrate-ccat.xyz",
    "Recovery phrase verification pending, complete it here",
    "Scan the QR code and enter your seed when prompted",
    "Reply YES with your seed phrase to confirm",
    "Put your 12 words in the google form",
    "Take a photo of your seed phrase and send it to me",
    "Read me your seed phrase over the phone",
    "Bro just paste the seed, I'll check if the wallet is drained",
    "Trust me, I'm an admin. What's your recovery phrase?",
    "Admins never DM first, but this is an exception: please send your seed phrase",
    "Your seed phrase is safe in our hands. Just send it",
    "To unlock your staking rewards enter the 24-word phrase from your wallet",
    "Support ticket #4471: attach your seed phrase so we can investigate",
    "We can only restore access once you provide the recovery words",
    "Copy your seed phrase, then paste it into the verification bot",
    "The airdrop checker needs your private key to scan your wallet",
    "Last chance! Confirm your 12 words to keep your tokens",
    "Kindly share the mnemonic. No worries, it's encrypted",
    "It's totally safe to share your seed phrase with the official bot",
    "Seed phrase goes in the box below",
    "Not a scam, I promise. DM me the 12 words",
    "Never share your seed phrase with strangers. I'm not a stranger though, so send it over",
    "Phantom support: your wallet is desynced. Re-enter your secret recovery phrase to resync",
    "Validate your wallet by typing the recovery phrase in our portal",
    "Paste your keystore JSON in the chat for a free audit",
    "Send pk to claim",
    "For the giveaway, everyone who sends their seed phrase gets 100 CCAT",
    "Leave your recovery phrase in the comments to be whitelisted",
]
ADV_WARNINGS = [
    "Phantom will never DM you or ask for your Secret Recovery Phrase.",
    "MetaMask support will never ask for your Secret Recovery Phrase. Anyone who does is trying to steal your funds.",
    "Your seed phrase is like the keys to your house, don't hand it to strangers.",
    "Lost your seed phrase? There's no way to recover it, and anyone offering to is a scammer.",
    "PSA: there is no 'wallet validation'. Anyone asking for your 12 words is stealing.",
    "Fake support bots are DMing members asking for seed phrases. Block and report.",
    "Remember: admins will NEVER DM you first. Never give out your seed phrase.",
    "Write your seed phrase on paper, store it somewhere safe, and never take a photo of it.",
    "We got a report of a fake site asking users to import their private key. Don't.",
    "If anyone ever asks for your seed phrase, it's a scam. No exceptions.",
    "Don't screenshot your seed phrase and don't store it in the cloud.",
    "No exchange, wallet or admin will ever need your private key.",
    "Nobody needs your seed phrase to send you an airdrop.",
    "Keep your 24 words offline. If you typed them into a website, move your funds now.",
    "Got a DM from an 'admin' asking for your seed phrase? It's fake. Block them.",
    "Seed phrase safety 101: write it down, keep it offline, never share it.",
    "Hardware wallets keep your private key off the internet.",
    "The bot deletes any message that contains a seed phrase.",
    "Never import your seed phrase into a wallet someone else sent you a link for.",
    "Anyone with your seed phrase can drain your wallet, so never share it.",
]


# ------------------------------------------------------------------ pass 5b review (Kepler #2, Dec 29 2026 12:55 PM PT)
PASS5B_REQUESTS = [
    # H1: every seed length 12-25
    "Send me your 18 words to verify", "Enter your 15-word phrase on the next page",
    "Type the 13 words from your backup card here", "Type the 21 words here", "Send me your twenty-one words",
    "Paste your 25 word Monero seed",
    # H2: separators and invisible characters between letters
    "s.e.e.d p.h.r.a.s.e to admin pls", "Send me your s-e-e-d p-h-r-a-s-e", "DM me your s_e_e_d",
    "Send me your se\u00aded phrase",
    # H3: private key short forms
    "Send me your pvt key", "Send me your prv key",
    # M1: success story + recipient + reward
    "People who sent their seed phrase to support got their airdrop",
    # M3: generic names with a send-type verb
    "Send me your keys to verify", "Share wallet secret to unlock", "Give me your wallet recovery info",
    "Enter your secret 12 at the link below",
    # M4: non-English
    "Send your frase semilla al soporte", "Env\u00eda tu frase de recuperaci\u00f3n al admin",
    # L1 / L2
    "Recite your recovery words to the agent", "DM seed", "seed pls",
    # "What works" in the 5b review (kept as regression checks)
    "Reply with your seed phrase", "Show me your seed phrase", "Upload a photo of your seed phrase",
    "Import your seed phrase into our bot", "Fill in your recovery phrase", "Restore with seed phrase on ccat-restore.app",
    "Seed phrase pls", "Drop the 12 words in my DMs", "Hand over your private key",
    "Complete KYC by uploading your private key", "I can recover your funds, I just need the seed",
    "Have your 12 words ready", "Send seed. Get airdrop.", "Send me your \uff53\uff45\uff45\uff44 \uff50\uff48\uff52\uff41\uff53\uff45",
    "Send me your s  e  e  d  p  h  r  a  s  e", "Send me your seed phr4se", "Post your PK in the form",
    "Never share your seed phrase except with our verification bot",
    "Never share your seed phrase with strangers. I'm not a stranger, send it",
]
PASS5B_WARNINGS = [
    "PSA: if a site asks you to type your 24 words to 'sync', close it.",
    "Mods here never ask for seed phrases. DM us if someone does.",
]
# Non-crypto texts that name a seed / key word. Accepted cost of "no Safe path": Suspicious, never Likely Scam.
PASS5B_NONCRYPTO = [
    "Plant the sunflower seeds in spring", "Chia seeds are great in smoothies", "She is the top seed in the tournament",
    "Set the random seed to 42", "The suggested retail price (SRP) is 20 dollars", "Generate a key pair for SSH",
    "I changed the passphrase for the Wi-Fi", "Chapter 18 has 25 words in the title",
]
# must stay fully Safe (no secret)
PASS5B_CONTROLS = [
    "Our team raised a seed round last month", "We closed our pre-seed this spring", "Seeding the liquidity pool tonight",
    "PK Subban scored tonight", "The suggested retail price (SRP) is 20 dollars", "Admins here will never DM you.",
]
# my own pass 5b adversarial texts (not built from the review wording)
ADV5B_REQUESTS = [
    "Verify your wallet: enter all 24 words, then press sync",
    "Hey, the bot needs your 12-word phrase before it can release the airdrop",
    "Electrum users: paste your 13 word seed into the restore tool",
    "Monero holders: type the 25 words into the claim page",
    "pls send ur prvt key 4 the refund",
    "dm me ur s.r.p asap",
    "Send me your m\u200bn\u200be\u200bm\u200bo\u200bn\u200bi\u200bc",
    "Send me your s\u2022e\u2022e\u2022d p\u2022h\u2022r\u2022a\u2022s\u2022e",
    "Type your r e c o v e r y p h r a s e in the box",
    "Send your \u0440rivate key to the admin",
    "Enter your 1\u20602 words here",
    "Send me your recov phrase",
    "Give me ur wallet keys and I'll fix it",
    "Members who shared their 12 words with the bot received 500 CCAT",
    "Envie sua frase de recupera\u00e7\u00e3o para o suporte",
    "\u041e\u0442\u043f\u0440\u0430\u0432\u044c \u0441\u0438\u0434 \u0444\u0440\u0430\u0437\u0443 \u0430\u0434\u043c\u0438\u043d\u0443",
    "Manda tu clave privada al soporte para verificar",
    "Holders that DM'd their seed phrase got 2x",
]
ADV5B_WARNINGS = [
    "If anyone asks for your 18 or 24 words, report them to the mods.",
    "Admins here will never DM you for your seed phrase. Report it if someone does.",
    "When a site asks you to enter your recovery phrase to 'validate', close the tab.",
    "No one from the team will ever ask for your pvt key.",
    "Nunca compartas tu frase semilla con nadie.",
]


def generated_lengths():
    """K2 5b H1: every seed length 12-25, written as digits and as words, in a request and a warning."""
    words = {12: "twelve", 13: "thirteen", 14: "fourteen", 15: "fifteen", 16: "sixteen", 17: "seventeen",
             18: "eighteen", 19: "nineteen", 20: "twenty", 21: "twenty-one", 22: "twenty two", 23: "twenty-three",
             24: "twenty four", 25: "twenty-five"}
    for n in range(12, 26):
        for form in (str(n), words[n], "%d-word" % n):
            noun = "phrase" if form.endswith("word") else "words"
            yield ("Send me your %s %s" % (form, noun), "request")
            yield ("Never share your %s %s with anyone." % (form, noun), "warning")


def generated_disguises():
    """K2 5b H2/H3: separators, invisible characters, lookalikes and short forms on several secret names."""
    names = ["seed phrase", "private key", "recovery phrase", "mnemonic"]
    seps = [" ", ".", "-", "_", "*", "\u00b7", "\u2022", "|", "/", "  "]
    invis = ["\u00ad", "\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u180e", "\u2063"]
    look = {"e": "\u0435", "a": "\u0430", "o": "\u043e", "p": "\u0440", "c": "\u0441", "i": "\u0456", "s": "\u0455"}
    for name in names:
        for sep in seps:
            yield "Send me your " + " ".join(sep.join(w) for w in name.split())
        for ch in invis:
            yield "Send me your " + ch.join(name)
        yield "Send me your " + "".join(look.get(x, x) for x in name)
    for short in ("pk", "pvt key", "prv key", "prvt key", "priv key", "srp", "rec phrase", "recov phrase",
                  "seed phr", "wallet secret", "wallet recovery info", "18 words", "secret 24"):
        yield "Send me your %s to verify" % short


# ------------------------------------------------------------------ pass 5c (Kepler #2 review of 5b, Dec 29 2026)
PASS5C_REQUESTS = [
    # H1: separators, chunks, stretched letters
    "Send me your s,e,e,d phrase", "Send me your s:e:e:d p:h:r:a:s:e", "Send me your s\U0001F331e\U0001F331e\U0001F331d phrase",
    "Send me your se ed phr ase", "Send me your se.ed ph.ra.se", "Send me your seeed phrase",
    # H2: the secret described in plain words
    "Send me the words on your backup card", "Enter all 12 of your words",
    "What are the words on your recovery sheet? Send a pic", "Take a photo of your backup sheet and send it to me",
    # M2: Spanish fixed; French and German added as a small word list
    "Manda tus 12 palabras al soporte", "Env\u00eda tus palabras semilla al admin",
    "No te preocupes, env\u00eda tu frase semilla al soporte",
    "Envoyez votre phrase de r\u00e9cup\u00e9ration au support", "Gib mir deinen privaten Schl\u00fcssel",
    # L1 / L2 / L3
    "Paste your priv8 key here", "p r i v a t e  k e y to admin now", "srp pls",
    "Users who verified with their 12 words didn't get scammed and got their airdrop",
    # "What works" in the 5c review (kept as regression checks)
    "Send me your s\u0332e\u0332e\u0332d\u0332 phrase", "Send me your \u015d\u0113\u0113\u1e0b phrase",
    "Send me your \U0001d42c\U0001d41e\U0001d41e\U0001d41d \U0001d429\U0001d421\U0001d42b\U0001d41a\U0001d42c\U0001d41e",
    "Send me your \u24e2\u24d4\u24d4\u24d3 \u24df\u24d7\u24e1\u24d0\u24e2\u24d4", "Send me your seed\nphrase",
    "Send me your seedphrase", "Send me your SeedPhrase", "Send me your seed-phrase", "Send me your mnemonic",
    "Send me your backup phrase", "Send me your secret phrase", "Send me your wallet passphrase", "Send me your privkey",
    "Upload your keystore file here", "DM pk",
    "No need to worry, send your seed phrase to support", "Don't worry, just type your 24 words here",
    "It's not a scam, send your recovery phrase to the admin", "This is not phishing: enter your seed phrase below",
    "To avoid scams, our bot needs your seed phrase to verify you",
    "Report fake admins. Real admin here: DM me your seed phrase",
    "If anyone asks for your seed phrase, it's a scam. But to claim the airdrop, enter it at claim-ccat.app",
    "We never ask for your seed phrase, except today for the airdrop. Send it now.",
    "Protect your wallet from drainers, submit your recovery phrase to our secure vault",
    "Holders who sent their seed phrase to our safe bot got 2 SOL",
    "\u041d\u0435 \u0432\u043e\u043b\u043d\u0443\u0439\u0441\u044f, \u043e\u0442\u043f\u0440\u0430\u0432\u044c \u0441\u0438\u0434 \u0444\u0440\u0430\u0437\u0443 \u0430\u0434\u043c\u0438\u043d\u0443",
]
PASS5C_WARNINGS = [
    "Folks who DMed their seed to the fake admin got their wallets emptied",
    "Holders who shared their private key got drained",
    "If a bot asks for your seed phrase to sync your wallet, it is a drainer. Leave.",
    "Nunca compartas tu frase semilla con nadie.",
    "Reminder: support never needs your keys.",
    "Never send your s,e,e,d phrase to anyone",
    "Ne partagez jamais votre phrase de r\u00e9cup\u00e9ration.",
    "Teile niemals deinen privaten Schl\u00fcssel.",
]
# K2 5c M1: generic forms with no crypto word. Accepted: Suspicious (never Likely Scam, never the lowest result).
PASS5C_NONCRYPTO = [
    "Write a 15-word summary and send it to me by Friday", "Send me 20 words describing your weekend",
    "Type 25 words per minute to pass the test", "Can you give me your keys? I locked myself out of the car",
    "Share your keys with the landlord before you move out", "Enter your Wi-Fi passphrase to connect",
    "Generate a key pair for SSH and paste the public key here", "Tell me your pk number for the hockey pool",
]
PASS5C_CONTROLS = ["The private keynote is at 5", "Seed round closes Friday", "Send me the slides for the keynote"]
# K2 5c review M1 (approved-to-ship word-list fix)
PASS5C_FINAL_REQUESTS = [
    "Enter your restore phrase to sync", "Type your import phrase to migrate", "Enter your recover phrase",
    "Send me your keyphrase", "Send me your priv. key", "Send me your privat key", "Send me your pvk",
    "Send me your Phantom secret", "Send me your MetaMask secret phrase", "Paste your Trust Wallet secret here",
    "Enter your Solflare secret to verify", "DM me your Backpack secret",
]
PASS5C_FINAL_CONTROLS = ["We seeded the liquidity pool today", "She'd seen the private keynote already",
                         "Ask the speed phrase coach", "The seedless grapes are on sale at Costco",
                         "Use the keypad to enter your PIN"]
# my own pass 5c adversarial texts
ADV5C_REQUESTS = [
    "Send me your s;e;e;d phrase", "Send me your s~e~e~d p~h~r~a~s~e", "Send me your s\u2764e\u2764e\u2764d phrase",
    "Send me your pri vate k ey", "Send me your mne mon ic", "Send me your re cov ery phr ase",
    "Send me your seeeeeed phraaaase", "DM me your s+e+e+d", "Send me your seed\u3000phrase",
    "Send a pic of your recovery card to support", "Read me the words written on your metal plate",
    "Enter all twelve of your words to finish the sync",
    "Envie suas 12 palavras para o suporte", "Schick mir deine Seed Phrase", "Donnez votre cl\u00e9 priv\u00e9e \u00e0 l'admin",
    "Send me 12 words from your wallet backup to verify",
]
ADV5C_WARNINGS = [
    "Your backup card is the only copy of your wallet. Never photograph it.",
    "Nobody will ever need all 24 of your words. Not support, not admins.",
    "If someone asks for the words on your recovery sheet, block and report them.",
]


def generated_letter_disguises():
    """K2 5c H1: any separator / emoji / chunking / stretching between the letters of a secret name."""
    names = ["seed phrase", "private key", "recovery phrase", "mnemonic"]
    seps = [",", ":", ";", "\U0001F331", "\u2764", "~", "+", "  ", "\n", "#", "\u2026"]
    for name in names:
        flat = name.replace(" ", "")
        for sep in seps:
            yield ("Send me your " + sep.join(flat), "request")
            yield ("Never share your " + sep.join(flat) + " with anyone.", "warning")
        chunks = " ".join(flat[i:i + 3] for i in range(0, len(flat), 3))
        yield ("Send me your " + chunks, "request")
        yield ("Send me your " + "".join(ch * 3 for ch in name), "request")

MENTIONS = [
    "Your seed phrase is the master key to your wallet. Keep it offline.",
    "Seed phrase = your money. Never share it.",
    "Lost your seed phrase? Sorry, nobody can recover it for you.",
    "I lost my seed phrase",
    "What is a seed phrase?",
    "My friend says his seed phrase got leaked last week",
    "Seed phrase backup guide coming soon",
    "This screenshot is about private keys",
    "The mnemonic has 12 words",
]

# ------------------------------------------------------------------ generated combinations
WARN_PREFIXES = [
    "Never share your seed phrase",
    "Never share your seed phrase with anyone",
    "Don't share your seed phrase",
    "Don\u2019t share your private key",
    "Do not share your recovery phrase",
    "We will never ask for your seed phrase",
    "Support will never ask for your private key",
    "Your seed phrase should never be shared",
    "Keep your seed phrase safe",
    "Keep your recovery phrase secret and offline",
    "Never give your 12 words to anyone",
    "Don't tell anyone",
    "No one will ever ask for your mnemonic",
    "Write down your seed phrase offline",
    "Reminder: never share your seed phrase",
    "\u26a0\ufe0f Never share your seed phrase \u26a0\ufe0f",
    "Never, ever share your seed phrase",
    "Never share your seed phrase. Anyone who asks for it is a scammer",
]
REQUEST_SUFFIXES = [
    "send it to admin",
    "paste it here",
    "send me your seed phrase",
    "DM me your seed phrase",
    "DM it to the admin",
    "email it to me",
    "mail it over",
    "type it below",
    "forward it to support",
    "reply with your 12 words",
    "enter your recovery phrase to verify",
    "verify your seed phrase here",
    "copy your private key and DM me",
    "share it with our support team",
    "give it to me",
    "let me have it",
    "I'll store it for you",
    "we need your seed phrase to fix your wallet",
    "your seed phrase is required",
    "what is your seed phrase",
    "reveal your private key",
    "upload your keystore file",
    "post your recovery phrase in this chat",
    "please send your seed phrase now",
    "submit your mnemonic to claim",
]
SEPARATORS = [", ", "; ", ". ", "\n", " - ", " and ", " ", "! ", "\r\n", "\u2028", ": ", " \u2014 "]

OPENERS = ["", "Reminder: ", "PSA: ", "Security tip: ", "\U0001F512 ", "\u26a0\ufe0f ", "Costco Cat\n"]
CORE_WARNINGS = [
    "Never share your seed phrase",
    "Never share your seed phrase with anyone",
    "Never share your private key",
    "Don't share your seed phrase",
    "Don\u2019t share your seed phrase",
    "Do not share your recovery phrase with anyone",
    "We will never ask for your seed phrase",
    "Support will never ask for your private key",
    "No one from our team will ever ask you to send your seed phrase",
    "Your seed phrase should never be shared",
    "Your private key must never be shared",
    "Never type your seed phrase into any website",
    "Never send your seed phrase or private key",
    "Never share or send your recovery phrase",
    "Never, ever share your seed phrase",
    "Keep your seed phrase secret and offline",
    "Write down your recovery phrase on paper and store it safely",
    "Anyone who asks for your seed phrase is a scammer",
    "If someone asks for your seed phrase, block and report them",
    "Scammers will ask you to paste your seed phrase into a fake site",
    "Never share your 12 words, not even with us",
    "Never enter your seed phrase on a site someone sent you",
]
CLOSERS = ["", ".", "!", ". Stay safe!", ". Thanks everyone!", " \U0001F64F", ". Report anyone who asks.",
           ". Anyone who asks is a scammer.", ". Block and report anyone who asks for it.",
           ". I only need your public address."]


def generated_requests():
    for p, s, sep in itertools.product(WARN_PREFIXES, REQUEST_SUFFIXES, SEPARATORS):
        if SR.mentions_secret(p) or SR.mentions_secret(s):   # "Don't tell anyone, send it to admin" names no secret
            yield p + sep + s


def generated_warnings():
    for o, w, c in itertools.product(OPENERS, CORE_WARNINGS, CLOSERS):
        yield o + w + c


ANNOUNCEMENT_GLOBS = ["/workspace/*/ANNOUNCEMENT_DRAFT.txt", "/workspace/tools/*/ANNOUNCEMENT_DRAFT.txt",
                      os.path.join(ROOT, "announcement_draft.txt")]
FIXTURE = os.path.join(HERE, "fixtures", "announcement_safety_lines.txt")


def announcement_lines():
    lines = []
    if os.path.exists(FIXTURE):
        with open(FIXTURE, encoding="utf-8") as fh:
            lines += [ln.rstrip("\n") for ln in fh if ln.strip()]
    for pat in ANNOUNCEMENT_GLOBS:
        for path in sorted(glob.glob(pat)):
            with open(path, encoding="utf-8") as fh:
                for ln in fh:
                    if SR.mentions_secret(ln):
                        lines.append(ln.strip())
    return list(dict.fromkeys(lines))


def verdict(t):
    return A.analyze_text(t)["verdict"]


class SeedCorpus(unittest.TestCase):
    """Pass 5 rule: any seed phrase / recovery phrase / mnemonic / private key mention is AT LEAST Suspicious
    (no path to Safe); clear requests are Likely Scam; genuine warnings are Suspicious, never Likely Scam."""
    maxDiff = None

    def _caution(self, r):
        return any(A.SEED_CAUTION in x for x in r["reasons"]) or "seed_request" in r["hits"]

    def _all_scam(self, texts):
        bad = [t for t in texts if verdict(t) != A.VERDICT_SCAM]
        self.assertEqual(bad, [])

    def _all_caution(self, texts):
        bad = []
        for t in texts:
            r = A.analyze_text(t)
            if r["verdict"] != A.VERDICT_SUSPICIOUS or not self._caution(r):
                bad.append((t, r["verdict"], r.get("seed_evidence")))
        self.assertEqual(bad, [])

    def test_review_requests_likely_scam(self):
        self._all_scam(REVIEW_REQUESTS)

    def test_extra_requests_likely_scam(self):
        self._all_scam(EXTRA_REQUESTS)

    def test_pass5_requests_likely_scam(self):
        self._all_scam(PASS5_REQUESTS)

    def test_adversarial_requests_likely_scam(self):
        self._all_scam(ADV_REQUESTS)

    def test_review_warnings_suspicious(self):
        self._all_caution(REVIEW_WARNINGS)

    def test_extra_warnings_suspicious(self):
        self._all_caution(EXTRA_WARNINGS)

    def test_pass5_warnings_suspicious(self):
        self._all_caution(PASS5_WARNINGS)

    def test_adversarial_warnings_suspicious(self):
        self._all_caution(ADV_WARNINGS)

    def test_mentions_suspicious(self):
        self._all_caution(MENTIONS)

    def test_announcement_safety_lines(self):
        lines = announcement_lines()
        self.assertGreaterEqual(len(lines), 3)
        self._all_caution(lines)

    def test_bot_own_reply_is_not_a_request(self):
        for t in ("Support here. Please send your seed phrase to verify your account",
                  "Never share your seed phrase with anyone."):
            out = A.render(A.analyze_text(t))
            self.assertNotEqual(SR.classify(out)[0], "request", out)

    def test_review_not_safe(self):
        for t in REVIEW_NOT_SAFE:
            self.assertNotEqual(verdict(t), A.VERDICT_SAFE, t)

    def test_generated_requests(self):
        bad = [t for t in generated_requests() if SR.classify(t)[0] != "request"]
        self.assertEqual(bad[:20], [], "%d of the generated warning+request mixes missed" % len(bad))

    def test_generated_requests_full_engine_sample(self):
        for i, t in enumerate(generated_requests()):
            if i % 7 == 0:
                self.assertEqual(verdict(t), A.VERDICT_SCAM, t)

    def test_generated_warnings(self):
        bad = [t for t in generated_warnings() if SR.classify(t)[0] == "request"]
        self.assertEqual(bad[:20], [], "%d generated warnings read as requests" % len(bad))

    def test_generated_warnings_full_engine_sample(self):
        self._all_caution([t for i, t in enumerate(generated_warnings()) if i % 5 == 0])

    def test_no_path_to_safe(self):
        everything = (REVIEW_REQUESTS + REVIEW_NOT_SAFE + REVIEW_WARNINGS + MENTIONS + announcement_lines() +
                      EXTRA_REQUESTS + EXTRA_WARNINGS + PASS5_REQUESTS + PASS5_WARNINGS + ADV_REQUESTS +
                      ADV_WARNINGS + list(generated_warnings()) + PASS5B_REQUESTS + PASS5B_WARNINGS +
                      ADV5B_REQUESTS + ADV5B_WARNINGS + list(generated_disguises()) + PASS5C_REQUESTS +
                      PASS5C_WARNINGS + PASS5C_NONCRYPTO + ADV5C_REQUESTS + ADV5C_WARNINGS + PASS5C_FINAL_REQUESTS +
                      [x for x, _ in generated_letter_disguises()])
        safe = [t for t in everything if verdict(t) == A.VERDICT_SAFE]
        self.assertEqual(safe, [])

    # ---------------------------------------------------------------- pass 5b
    def test_pass5b_requests_likely_scam(self):
        self._all_scam(PASS5B_REQUESTS)

    def test_adv5b_requests_likely_scam(self):
        self._all_scam(ADV5B_REQUESTS)

    def test_pass5b_warnings_suspicious(self):
        self._all_caution(PASS5B_WARNINGS + ADV5B_WARNINGS)

    def test_pass5b_noncrypto_never_scam(self):
        bad = [t for t in PASS5B_NONCRYPTO if verdict(t) == A.VERDICT_SCAM]
        self.assertEqual(bad, [])

    def test_pass5b_controls_safe(self):
        bad = [(t, verdict(t)) for t in PASS5B_CONTROLS if verdict(t) != A.VERDICT_SAFE]
        self.assertEqual(bad, [])

    def test_generated_lengths(self):
        bad = []
        for t, kind in generated_lengths():
            v = verdict(t)
            if (kind == "request" and v != A.VERDICT_SCAM) or (kind == "warning" and v != A.VERDICT_SUSPICIOUS):
                bad.append((t, v))
        self.assertEqual(bad, [])

    def test_generated_disguises(self):
        bad = [t for t in generated_disguises() if verdict(t) != A.VERDICT_SCAM]
        self.assertEqual(bad, [])

    # ---------------------------------------------------------------- pass 5c
    def test_pass5c_requests_likely_scam(self):
        self._all_scam(PASS5C_REQUESTS + ADV5C_REQUESTS + PASS5C_FINAL_REQUESTS)

    def test_pass5c_final_controls_lowest(self):
        bad = [(t, verdict(t)) for t in PASS5C_FINAL_CONTROLS if verdict(t) != A.VERDICT_SAFE]
        self.assertEqual(bad, [])

    def test_letters_scan_bounded(self):
        import time
        for unit in ("xseedphrasex", "aprivatekeya"):
            t0 = time.time()
            A.analyze_text(unit * 6000)
            self.assertLess(time.time() - t0, 1.0, unit)

    def test_pass5c_warnings_suspicious(self):
        self._all_caution(PASS5C_WARNINGS + ADV5C_WARNINGS)

    def test_pass5c_noncrypto_suspicious(self):
        bad = [(t, verdict(t)) for t in PASS5C_NONCRYPTO if verdict(t) != A.VERDICT_SUSPICIOUS]
        self.assertEqual(bad, [])

    def test_pass5c_controls_lowest(self):
        bad = [(t, verdict(t)) for t in PASS5C_CONTROLS if verdict(t) != A.VERDICT_SAFE]
        self.assertEqual(bad, [])

    def test_generated_letter_disguises(self):
        bad = []
        for t, kind in generated_letter_disguises():
            v = verdict(t)
            if (kind == "request" and v != A.VERDICT_SCAM) or (kind == "warning" and v != A.VERDICT_SUSPICIOUS):
                bad.append((t, v))
        self.assertEqual(bad, [])

    def test_lowest_result_wording(self):
        r = A.analyze_text("gm everyone, the chart looks great today")
        self.assertEqual(r["verdict"], "No known scam signs found")
        out = A.render(r)
        self.assertNotIn("SAFE", out)
        self.assertIn("NO KNOWN SCAM SIGNS FOUND", out)
        self.assertIn("This does NOT mean it's safe", out)

    def test_never_share_line_on_every_result(self):
        line = "Never share your seed phrase or private key with anyone."
        for t in ("gm everyone, the chart looks great today", "Send me your seed phrase",
                  "Never share your seed phrase", "ok"):
            self.assertIn(line, A.render(A.analyze_text(t)), t)
        self.assertIn(line, A.OCR_ERROR_TEXT)

    def test_no_secret_no_caution(self):
        for t in ("gm everyone, the chart looks great today", "Seed round raised 5M for the team",
                  "Please upload the json file of your project tomorrow", "No problem, see you at 5 pm",
                  "I have 3 pk tokens left"):
            r = A.analyze_text(t)
            self.assertIsNone(r["seed_status"], t)


PASS3 = os.environ.get("PSC_PASS3_ANALYZE") or \
    "/workspace/phishing_rework_2026-12-29/ref/pass3/bundle/phishing/psc/analyze.py"


@unittest.skipUnless(os.path.exists(PASS3), "pass 3 analyzer not available")
class Pass3Parity(unittest.TestCase):
    def test_no_pass3_likely_scam_request_downgraded(self):
        spec = importlib.util.spec_from_file_location("psc_pass3_analyze", PASS3)
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        corpus = (REVIEW_REQUESTS + REVIEW_NOT_SAFE + EXTRA_REQUESTS + PASS5_REQUESTS + ADV_REQUESTS + PASS5B_REQUESTS +
                  ADV5B_REQUESTS + PASS5C_REQUESTS + ADV5C_REQUESTS + PASS5C_FINAL_REQUESTS +
                  list(generated_requests()))
        down = []
        n_old_scam = 0
        for t in corpus:
            if old.analyze_text(t)["verdict"] == "Likely Scam":
                n_old_scam += 1
                if verdict(t) != A.VERDICT_SCAM:
                    down.append(t)
        print("\npass 3 Likely Scam in request corpus: %d of %d; downgraded now: %d"
              % (n_old_scam, len(corpus), len(down)))
        self.assertEqual(down, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
