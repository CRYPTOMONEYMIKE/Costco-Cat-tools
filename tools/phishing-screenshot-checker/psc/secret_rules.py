#!/usr/bin/env python3
"""Seed phrase / private key rules for the Phishing Screenshot Checker (rework, Dec 29 2026).

One simple rule set instead of stacked one-off patterns:

1. MENTION. If the text mentions a seed phrase, recovery phrase, mnemonic, private key (or similar),
   the result is never a plain Safe. The minimum is a caution line.
2. REQUEST. The text is split into sentences (. ! ? ; and every kind of line break) and clauses
   (commas, colons, dashes, brackets). Each clause is read word by word with a small negation
   state machine. A request is found when an action verb (send, paste, enter, dm, share, verify ...)
   is used as a live instruction, is NOT negated inside its own clause, and points at the secret
   (the secret is named in the clause, or "it/them" refers to it, or it goes to me/us/here/below).
   A few verb-less forms also count (required/needed, "what is your seed phrase", "except me",
   "I'll store it for you"). Any request anywhere -> Likely Scam, even if a warning comes first.
3. WARNING. No request anywhere, and every clause that names the secret is clearly protective
   (negated, or keep safe / offline / scammer / report ...) -> "warning" (caution line, verdict not raised).
   Anything else that mentions the secret -> "mention" (caution line, at least Suspicious).

Negation only covers the verb it is attached to (plus verbs joined by "or"/"nor", and the "to" verb
after a negated "ask"). It never crosses a comma-separated clause, "and", "then", "but", "so", "just",
"now", or an unrelated word ("Don't delay send ..."). So "Never share your seed phrase, send it to admin"
is a request, and "We will never ask you to send it" is not.
"""
import re
import unicodedata

# ------------------------------------------------------------------ the secret
_NUM = (r"(?:1[2-9]|2[0-5]|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty"
        r"(?:[\s-]*(?:one|two|three|four|five))?)")
_NUM_FOREIGN = r"(?:1[2-9]|2[0-5]|doce|doze|veinticuatro|vinte[\s-]*e[\s-]*quatro|zw\w*lf|douze|vingt[\s-]*quatre)"
# K2 5b M1: generic forms. They are secrets (so never Safe), but alone they only reach Likely Scam when the text has a
# crypto word ("Send me 20 words describing your weekend", "give me your keys, I locked myself out" stay Suspicious).
_GENERIC_ALTS = (r"(?<![a-z])(?:" + _NUM + r"[\s-]*words?"
                 r"|pass[\s-]?phrases?"
                 r"|key[\s-]*pairs?"
                 r"|(?:(?<=your\s)|(?<=ur\s)|(?<=the\s)|(?<=my\s)|(?<=his\s)|(?<=her\s)|(?<=their\s))keys"
                 r"|pks?(?=[\s#]+(?:number|num|no|id)\b))(?![a-z])")
_GENERIC_PART = r"|" + _GENERIC_ALTS[len("(?<![a-z])(?:"):-len(")(?![a-z])")]
GENERIC_RE = re.compile(_GENERIC_ALTS)
SECRET_RE = re.compile(
    r"(?<![a-z])(?:"
    r"(?<!pre-)(?<!pre )seeds?(?:[\s-]*(?:phrases?|words?))?(?![\s-]*(?:round|funding|investors?|sale|stage|raise[sd]?|"
    r"investment|money|capital|vault)\b)"
    r"|recovery[\s-]*(?:phrases?|words?|keys?|seeds?|codes?)"
    r"|secret[\s-]*(?:recovery[\s-]*)?(?:phrases?|words?|keys?)"
    r"|mnemonics?(?:[\s-]*(?:phrases?|words?))?"
    r"|(?:priv(?:ate|at)?\.?|pvt|prvt?|pri)[\s-]*keys?|pvks?"
    # K2 5c M1: more names for the same secret
    r"|(?:restore|import|recover|key)[\s-]*phrases?"
    r"|(?:phantom|meta[\s-]*mask|trust(?:[\s-]*wallet)?|solflare|backpack|exodus|coinbase[\s-]*wallet|rabby|keplr)"
    r"[\s-]*(?:wallet[\s-]*)?secrets?(?:[\s-]*(?:phrases?|keys?|words?|codes?))?"
    r"|(?:recov(?:ery)?|rcvry|rec)[\s-]*(?:phrases?|phr|words?|keys?|seeds?|codes?|info|details)"
    r"|seed[\s-]*phr"
    r"|wallet[\s-]*(?:secrets?|recovery(?:[\s-]*(?:info|details|data|words?|phrases?|codes?))?)"
    r"|secret[\s-]*(?:1[2-9]|2[0-5])\b"
    r"|frases?[\s-]*(?:semillas?|semente|secretas?|de[\s-]*(?:recuperaci[oó]n|recupera[cç][aã]o|seguridad|"
    r"seguran[cç]a|respaldo))"
    r"|(?:clave|chave|llave)s?[\s-]*privadas?"
    r"|сид[\s-]*фраз\w*|мнемонич\w*[\s-]*фраз\w*"
    r"|секретн\w*[\s-]*фраз\w*|приватн\w*[\s-]*ключ\w*"
    r"|backup[\s-]*(?:phrases?|words?|keys?)"
    r"|(?:(?<=the\s)|(?<=your\s)|(?<=ur\s)|(?<=all\s)|(?<=my\s)|(?<=their\s)|(?<=those\s)|(?<=these\s)|"
    r"(?<=his\s)|(?<=her\s)|(?<=our\s))" + _NUM + r"[\s-]*words?"
    r"|" + _NUM + r"[\s-]*words?[\s-]*(?:phrases?|seeds?|backup|recovery)"
    # K2 5b H2: the secret described in plain words
    r"|(?:recovery|backup|seed|wallet|mnemonic)[\s-]*(?:cards?|sheets?|papers?|pages?|notes?|plates?|words?)"
    r"|(?:all\s+)?" + _NUM + r"\s+of\s+(?:your|ur|the|my|their)\s+(?:\w+\s+)?words"
    r"|words\s+(?:on|from|in|of|written\s+on)\s+(?:your|ur|the|my|their)\s+(?:\w+\s+){0,2}?"
    r"(?:cards?|sheets?|papers?|notes?|wallet|backup|plates?|metal)"
    # K2 5b M2: Spanish / Portuguese / French / German names
    r"|(?:(?:tus|sus|las|tu|mis|suas|as|seus|os)\s+)" + _NUM_FOREIGN + r"\s+pala[bv]ras|pala[bv]ras?[\s-]*(?:semillas?|semente|"
    r"de[\s-]*(?:recuperaci[o\u00f3]n|recupera[c\u00e7][a\u00e3]o)|secretas?)"
    r"|phrases?[\s-]*(?:de[\s-]*(?:r[e\u00e9]cup[e\u00e9]ration|recuperation)|secr[e\u00e8]tes?|mn[e\u00e9]moniques?)"
    r"|cl[e\u00e9]s?[\s-]*priv[e\u00e9]es?"
    r"|privat(?:e[nr]?)?[\s-]*schl(?:u|\u00fc|ue)ssel\w*|wiederherstellungs\w*|seed[\s-]*phrase"
    r"|wallet[\s-]*(?:phrases?|words?|keys?)"
    r"|keystores?(?:[\s-]*(?:json|files?))*"
    + _GENERIC_PART +
    r"|(?:wallet|keypair|id)[\s.]*json(?:[\s-]*files?)?"
    r"|json[\s-]*(?:key[\s-]*)?files?[\s-]*(?:of|from|for)[\s-]*(?:your[\s-]*)?(?:wallet|account)"
    r")(?![a-z])")

# ------------------------------------------------------------------ word lists
STRONG = {"send", "share", "give", "tell", "provide", "submit", "enter", "type", "paste", "input", "forward",
          "reply", "dm", "pm", "email", "mail", "reveal", "show", "upload", "import", "verify", "confirm",
          "validate", "sync", "disclose", "hand", "post", "drop", "read", "restore", "spell", "whisper", "leak", "fill",
          "pass", "transfer", "message", "text", "inbox", "attach", "include", "insert", "load", "add", "dump",
          "gimme", "recite", "dictate"}
# pass 5 review P5-N2: these verbs only count with "your/the <secret>", it/them, or me/us right after them
NEEDS_OBJECT = {"pass", "transfer", "message", "text", "inbox", "attach", "include", "insert", "load", "add", "dump"}
WEAK = {"copy", "write", "store", "save", "keep", "put", "hold", "bring", "leave", "back", "screenshot", "note"}
META = {"ask", "want", "request", "expect", "make", "need", "require", "tell", "force", "pressure", "beg", "say"}
NEED = {"need", "needs", "needed", "require", "requires", "required", "necessary", "mandatory", "requested"}
_IRREG = {"sent": "send", "shared": "share", "given": "give", "gave": "give", "told": "tell", "shown": "show",
          "showed": "show", "written": "write", "wrote": "write", "kept": "keep", "held": "hold",
          "said": "say", "made": "make", "brought": "bring", "left": "leave", "dms": "dm",
          "dmed": "dm", "dm'd": "dm", "pm'd": "pm", "dm'ed": "dm", "dming": "dm", "dmd": "dm", "pmed": "pm", "pming": "pm", "pms": "pm", "copied": "copy",
          "copies": "copy", "verified": "verify", "verifies": "verify", "replied": "reply", "replies": "reply"}
NEGATORS = {"never", "not", "no", "nobody", "noone", "neither", "nor", "don't", "dont", "doesn't", "doesnt",
            "didn't", "didnt", "won't", "wont", "can't", "cant", "cannot", "shouldn't", "shouldnt", "mustn't",
            "mustnt", "wouldn't", "wouldnt", "isn't", "isnt", "aren't", "arent", "avoid", "refuse", "nothing"}
# words that may sit between a negator and its verb ("No one from our team will ever ask you to send")
FILLERS = {"ever", "even", "be", "been", "being", "you", "u", "ya", "anyone", "anybody", "someone", "somebody",
           "to", "will", "would", "should", "shall", "must", "can", "could", "may", "might", "please", "really",
           "actually", "accidentally", "under", "any", "circumstances", "at", "all", "i", "we", "they", "he",
           "she", "it", "one", "from", "our", "the", "a", "an", "team", "support", "admin", "admins", "mod",
           "mods", "staff", "official", "real", "legit", "legitimate", "genuine", "us", "ll", "d", "ve", "re",
           "do", "does", "did", "have", "has", "go", "is", "are", "was", "were", "ok", "okay", "your",
           "publicly", "costco", "cat", "phantom", "metamask", "anywhere", "else"}
BREAKERS = {"and", "then", "but", "so", "now", "instead", "just", "rather", "if", "because", "since", "while",
            "only", "except", "unless", "besides", "also", "plus"}
# after a negated verb and its object, these start something new ("never share it, ... what is your seed phrase")
SCOPE_END = {"is", "are", "was", "were", "what", "whats", "what's", "i", "we", "i'll", "we'll", "i'm", "we're", "let",
             "please", "pls", "plz", "kindly", "can", "could", "need", "needs", "required", "needed"}
PLEASE_ONLY = {"please", "pls", "plz", "kindly", "asap", "now", "thanks", "thx", "quick", "quickly", "fast", "sir",
               "bro", "fren", "friend", "ty"}
PRONOUNS = {"it", "them", "those", "these", "yours", "one", "ur"}
ME_US = {"me", "us"}
AFTER_ME = {"it", "them", "now", "asap", "please", "pls", "plz", "here", "privately", "directly", "over", "quick",
            "quickly", "right", "fast", "today", "already", "first", "back", "immediately", "urgently"}
DEST = {"here", "below", "chat", "dm", "dms", "inbox", "me", "us", "admin", "admins", "mod", "mods", "moderator",
        "moderators", "support", "team", "staff", "dev", "devs", "vault", "form", "bot", "site", "website", "link",
        "doc", "docs", "google", "telegram", "discord", "whatsapp", "group", "channel", "email", "you", "helpdesk",
        "agent", "over", "server", "portal", "dapp", "comments", "comment", "replies", "thread", "ticket", "box",
        "field", "dashboard"}
RECIPIENTS = {"me", "us", "our", "my", "i", "we", "i'm", "we're", "support", "admin", "admins", "mod", "mods",
              "moderator", "moderators", "team", "staff", "dev", "devs", "official", "agent", "bot", "verified",
              "helpdesk", "ceo", "founder", "owner", "verification", "trusted"}
EXCEPTION = {"except", "unless", "besides", "excluding", "but"}
EXCEPTION2 = {("other", "than"), ("apart", "from"), ("aside", "from"), ("save", "for"), ("only", "with"),
              ("only", "to")}
FIRST_PERSON = {"i", "we", "i'll", "we'll", "i'm", "we're", "i'd", "we'd", "lemme", "im"}
FP_VERBS = STRONG | WEAK | {"have", "get", "take", "check", "see", "fix", "handle", "receive", "secure", "look",
                            "need", "want", "require", "grab", "recover", "use"}
DETERMINERS = {"this", "that", "the", "a", "an", "your", "my", "our", "his", "her", "their", "its", "any", "each",
               "every", "of", "which", "no", "whose", "what", "new", "first", "last", "next", "same"}
BAD_ACTORS = {"scammer", "scammers", "scam", "scams", "hacker", "hackers", "thief", "thieves", "fake", "fakes",
              "impostor", "impostors", "imposter", "imposters", "drainer", "drainers", "phisher", "phishers",
              "criminals", "fraudsters", "fraudster", "attackers", "attacker", "crooks"}
DESCRIBERS = {"who", "that", "if", "when", "whenever", "someone", "anyone", "anybody", "somebody", "people",
              "strangers", "stranger", "nobody", "whoever", "they", "person"} | BAD_ACTORS
# pass 5 review P5-N1: "who / if / when / anyone" only describe scammers when the sentence has a WARNING outcome
WARN_OUTCOME = {"scam", "scams", "scammer", "scammers", "scammed", "fake", "fakes", "block", "blocked", "report",
                "reported", "ignore", "close", "delete", "deleted", "deletes", "remove", "removed", "lose", "losing",
                "lost", "stolen", "steal", "steals", "stealing", "drain", "drained", "drains", "hack", "hacked", "gone",
                "ban", "banned", "phishing", "phish", "rob", "robbed", "robbing", "theft", "thief", "thieves", "empty",
                "emptied", "compromised", "risk", "danger", "dangerous", "trap", "kick", "kicked", "wipe", "wiped",
                "fraud", "liar", "lying", "impostor", "imposter", "access", "control"}
REWARD = {"get", "gets", "getting", "receive", "receives", "win", "wins", "won", "whitelisted", "whitelist", "bonus",
          "airdrop", "reward", "rewards", "prize", "2x", "x2", "double", "doubled", "eligible", "qualify", "qualifies",
          "earn", "earns", "free", "giveaway", "refund"}
CONSEQUENCE = {"delete", "deleted", "deletes", "remove", "removed", "removes", "block", "blocked", "ban", "banned",
               "lose", "lost", "gone", "stolen", "steal", "steals", "drain", "drained", "drains", "empty",
               "emptied", "hacked", "scam", "scammed", "scammer", "scammers", "compromised", "risk", "danger",
               "dangerous", "anyone", "anybody", "someone", "access", "control", "wipe", "wiped"}
PROTECT = {"safe", "safely", "secret", "secure", "securely", "private", "offline", "paper", "yourself", "scam",
           "scammer", "scammers", "scams", "fake", "block", "report", "ignore", "steal", "stolen", "drain", "drained",
           "empty", "protect", "guard", "careful", "warning", "metal", "hardware", "delete", "lose", "never",
           "hacker", "hackers", "thief", "thieves", "trust", "own", "nobody", "phishing", "danger", "dangerous"}
PURPOSE_RE = re.compile(r"\b(?:for\s+(?:the\s+)?verification|to\s+(?:verify|validate|claim|unlock|sync|whitelist|"
                        r"migrate|receive|fix|activate|reactivate|authenticate|qualify|connect)|for\s+(?:a|the|your)?\s*"
                        r"(?:refund|airdrop|reward|whitelist|verification|migration))\b")
QUESTION_SECRET_RE = re.compile(r"\bwhat(?:'s|s|\s+is|\s+are|\s+was|\s+were)\s+(?:your|ur|the)\s+(?:\w+\s+){0,2}?"
                                + SECRET_RE.pattern)
QUESTION_HAVE_RE = re.compile(r"\b(?:can|could|may|might)\s+(?:i|we)\s+(?:please\s+)?"
                              r"(?:have|get|see|take|check|grab|borrow|use)\s+(?:it|them|your|ur|the)\b")

AUX = {"do", "does", "did", "should", "must", "will", "would", "can", "could", "may", "might", "shall", "is", "are",
       "was", "were", "be", "have", "has"}
NO_SUBJ_VERB = AUX | {"ever", "requires", "require", "needs", "need", "asks", "ask", "wants", "want", "one", "body",
                      "needed", "required", "means", "way"}
CHANNEL_RE = re.compile(r"\b(?:(?:private|direct)\s+messages?|dms?|pms?|inbox|telegram|whatsapp|ticket)\b")
CHANNEL_TO = {"me", "us", "admin", "admins", "mod", "mods", "moderator", "moderators", "support", "team", "our",
              "staff", "dev", "devs", "agent", "helpdesk", "i"}
OBJ_PREFIX = r"(?:your|ur|the|their|my|his|her)\s+(?:\w+\s+){0,2}?(?:"
_SP = SECRET_RE.pattern
WITH_SECRET_RE = re.compile(r"\b(?:with|using|via|through)\s+" + OBJ_PREFIX + _SP + r")")
USE_RE = re.compile(r"\buse\s+" + OBJ_PREFIX + _SP + r")")
STEP_RE = re.compile(r"\b(?:steps?|verification|verify|validation|validate|required|requirement|login|log\s+in|"
                     r"sign\s+in|authentication|confirmation|activation|unlock|claim)\b[^.!?\n]{0,15}?"
                     r"(?:[:=>\u2192\u27a1]|-+>)\s*(?:your\s+|ur\s+|the\s+|my\s+)?" + _SP)
ARROW_RE = re.compile(_SP + r"\s*(?:-+>|=+>|[\u2192\u27a1]|:\s*(?:_{2,}|\.{3}|\u2026|\[|\(|@|https?|hxxps?|$))"
                      r"|" + _SP + r"\s+(?:verification|validation|check|checker|sync|login|portal|form|bot|link|"
                      r"submission|upload)\b")
RECEIVE_RE = re.compile(r"\b(?:waiting\s+for|ready\s+(?:to\s+receive|for)|accepts?|accepting|takes|collects?|"
                        r"collecting|receives?|receiving)\s+" + OBJ_PREFIX + _SP + r")")
SECRET_TO_RE = re.compile(_SP + r"\s+(?:to|2|for)\s+(?:the\s+|our\s+|an?\s+|ur\s+|your\s+)?(?:admins?|mods?|"
                          r"moderators?|support|team|staff|devs?|agent|helpdesk|me|us|bot|dm|dms)\b")
# "Have your 12 words ready": getting the secret out to hand it over
READY_RE = re.compile(r"\b(?:have|get|grab|take)\s+" + OBJ_PREFIX + _SP + r")\s+(?:ready|handy|out|at\s+hand|nearby)\b")
ING_STEP_RE = re.compile(r"\b(?:steps?|final|last|required|requirement|needed|necessary|mandatory|complete[sd]?|"
                         r"verif\w*|confirm\w*|activat\w*|claim\w*|unlock\w*|process|continue|access)\b")
_SENT_SPLIT = re.compile("[.!?;\n\r\u2028\u2029\u0085\u000b\u000c\u2026]+")
_CLAUSE_SPLIT = re.compile("[,:()\\[\\]{}\"\u201c\u201d\u2013\u2014|/]+|\\s-+\\s")
_TOKEN = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")


# pass 5b (K2 H2): lookalike letters that NFKC leaves alone (Cyrillic / Greek / Armenian / small caps / accents).
_CONFUSABLE = {
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c", "\u0445": "x", "\u0443": "y",
    "\u0456": "i", "\u0458": "j", "\u0455": "s", "\u0501": "d", "\u04bb": "h", "\u043a": "k", "\u0475": "v",
    "\u0461": "w", "\u0451": "e", "\u0457": "i", "\u04cf": "l", "\u0442": "t", "\u043c": "m", "\u043d": "h",
    "\u0432": "b", "\u0433": "r", "\u0438": "u", "\u043f": "n", "\u0437": "3", "\u0431": "6",
    "\u03b1": "a", "\u03b5": "e", "\u03bf": "o", "\u03c1": "p", "\u03b9": "i", "\u03ba": "k", "\u03bd": "v",
    "\u03c4": "t", "\u03c5": "u", "\u03c7": "x", "\u03b7": "n", "\u03c9": "w", "\u03b2": "b", "\u03b3": "y",
    "\u0261": "g", "\u0251": "a", "\u025b": "e", "\u0269": "i", "\u0578": "n", "\u057d": "u", "\u0585": "o",
    "\u0131": "i", "\u0237": "j", "\u1d00": "a", "\u0299": "b", "\u1d04": "c", "\u1d05": "d", "\u1d07": "e",
    "\u0262": "g", "\u029c": "h", "\u026a": "i", "\u1d0b": "k", "\u029f": "l", "\u1d0d": "m", "\u0274": "n",
    "\u1d0f": "o", "\u1d18": "p", "\u0280": "r", "\ua731": "s", "\u1d1b": "t", "\u1d1c": "u", "\u1d20": "v",
    "\u1d21": "w", "\u028f": "y", "\u1d22": "z", "\u00e0": "a", "\u00e1": "a", "\u00e8": "e", "\u00e9": "e",
    "\u00ec": "i", "\u00ed": "i", "\u00f2": "o", "\u00f3": "o", "\u00f9": "u", "\u00fa": "u", "\u00eb": "e",
    "\u00ef": "i", "\u00f6": "o", "\u00fc": "u", "\u00e4": "a",
}
_CONF_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
# separators allowed between single letters: any run of spaces or punctuation that is not a sentence end
_SEP = r"(?:[\s._\-*\u00b7\u2022\u2219|/\\+~'^=]+)"
_SPACED = re.compile(r"(?<![a-z0-9$@])(?:[a-z0-9$@]" + _SEP + r"){2,}[a-z0-9$@](?![a-z0-9$@])")


def _fold_token(m):
    w = m.group(0)
    if w.isascii():
        return w
    if all(ch.isascii() or ch in _CONFUSABLE for ch in w):     # mixed-script / all-lookalike word: fold it
        return "".join(_CONFUSABLE.get(ch, ch) for ch in w)
    return w                                                    # real Russian / Spanish words stay as they are


# crypto words with no verbs: the generic forms (bare "N words", "your keys", passphrase, key pair) need one of these
CRYPTO_WORDS = re.compile(r"\b(?:wallets?|crypto|metamask|phantom|ledger|trezor|seeds?|tokens?|coins?|airdrops?|admins?|"
                          r"mods?|support|verify|verification|validate|validation|claim|whitelist\w*|sync|resync|restore|"
                          r"import|recover|recovery|web3|defi|nfts?|sol|eth|btc|usdt|exchange|blockchain|bitcoin|solana|"
                          r"ethereum|ccat|dex|swap|stake|staking|drain\w*|bot|dms?|refund|funds|ccat|private\s+keys?|"
                          r"mnemonic|keystore|unlock|rewards?|giveaway|kyc|connect\s+wallet)\b")
_CRYPTO_CONTEXT = re.compile(r"\b(?:wallet|crypto|metamask|phantom|trust\s*wallet|ledger|trezor|seed|token|coin|"
                             r"airdrop|admin|mods?|support|dm|verify|claim|send|share|paste|enter|type|give|import|"
                             r"restore|sync|whitelist|web3|defi|nft|sol|eth|btc|usdt|exchange)\b")


def normalize(text):
    t = unicodedata.normalize("NFKC", str(text or ""))
    for q in ("\u2019", "\u2018", "\u02bc", "\u2032", "\u0060", "\u00b4"):
        t = t.replace(q, "'")
    # K2 pass 5b H2: drop EVERY invisible / format character (soft hyphen, joiners, bidi marks, tags ...)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf" and ch not in "\u034f\u115f\u1160\u3164\uffa0")
    t = t.lower()
    t = _CONF_TOKEN.sub(_fold_token, t)
    # single letters split by spaces or punctuation: "s e e d", "s.e.e.d", "s-e-e-d", "s_e_e_d", "s  e  e  d"
    t = _SPACED.sub(_unspace, t)
    t = re.sub(r"\bpriv(?:at)?\.\s*keys?\b", "private key", t)   # K2 5c M1: "priv. key" (the dot would split it)
    t = re.sub(r"([a-z])\1{2,}", r"\1\1", t)     # K2 5b H1: stretched letters "seeed" -> "seed"
    # K2 5c L1: match whole tokens first (the old "[a-z0-9$@]*[0-9$@][a-z0-9$@]*" was quadratic on long tokens)
    t = re.sub(r"[a-z0-9$@]+", lambda m: _unleet(m) if re.search(r"[0-9$@]", m.group(0)) else m.group(0), t)
    if _CRYPTO_CONTEXT.search(t) or len(t.split()) <= 4:   # K2 L3: "suggested retail price (SRP)" stays as it is
        t = re.sub(r"\bsrps?\b", "secret recovery phrase", t)
    t = re.sub(r"\b(your|ur|my|the|his|her|their|send|share|give|dm|me|paste|enter|type|input|drop|post)\s+pks?\b"
               r"(?![\s#]+(?:number|num|no|id)\b)", r"\1 private key", t)   # "your pk number" (hockey pool) stays
    # K2 M3: "send me your keys", "share wallet keys" -> private keys (only with a send-type verb in front)
    if CRYPTO_WORDS.search(t):   # K2 5b M1: "give me your keys, I locked myself out of the car" is not crypto
        t = re.sub(r"\b((?:send|share|give|dm|paste|enter|type|input|drop|post|hand|provide|submit|reveal|show)"
                   r"(?:\s+(?:me|us))?\s+(?:your|ur|the|all|wallet)(?:\s+wallet)?)\s+keys\b", r"\1 private keys", t)
    return t


_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "8": "b"})
_LEET_WORDS = re.compile(r"^(?:seeds?|seedphrases?|seedwords?|phrases?|private|privatekeys?|mnemonics?|recovery|"
                         r"secret|keystores?|passphrases?|words?|keys?)$")


def _unleet(m):
    w = m.group(0)
    if not re.search("[a-z]", w):
        return w                      # plain numbers ("12 words") stay
    fixed = w.translate(_LEET)
    if _LEET_WORDS.match(fixed):
        return fixed
    alt = w.replace("8", "ate").translate(_LEET)     # K2 5b L1: "priv8 key"
    return alt if _LEET_WORDS.match(alt) else w


_SECRET_PARTS = re.compile(r"(keystore|seed|phrase|private|mnemonic|recovery|secret|words?|key|pk|srp)")


def _unspace(m):
    joined = re.sub(_SEP, "", m.group(0))
    fixed = joined.translate(_LEET)
    if not re.search(r"seed|private|mnemonic|recovery|phrase|keystore|srp|pk", fixed):
        return m.group(0)
    # "a s e e d p h r a s e" joins to "aseedphrase": split the known words back out
    return " " + re.sub(r"\s+", " ", _SECRET_PARTS.sub(r" \1 ", fixed)).strip() + " "


def _lemma(tok):
    if tok in _IRREG:
        return _IRREG[tok]
    for suf, rep in (("ing", ""), ("ing", "e"), ("ed", ""), ("ed", "e"), ("ied", "y"), ("es", ""), ("s", ""),
                     ("ted", ""), ("ped", ""), ("ting", ""), ("ping", ""), ("d", "")):
        if tok.endswith(suf) and len(tok) > len(suf) + 1:
            base = tok[: -len(suf)] + rep
            if base in STRONG or base in WEAK or base in META:
                return base
    return tok


def _form(tok, lem):
    if tok == lem:
        return "base"
    if tok.endswith("ing"):
        return "ing"
    if tok in ("sent", "shared", "given", "told", "shown", "written", "kept", "held", "made", "brought", "left",
               "said") or tok.endswith("ed") or tok.endswith("en"):
        return "pp"
    return "s"


def _sentences(text):
    return [s for s in _SENT_SPLIT.split(text) if s.strip()]


class _Clause:
    __slots__ = ("text", "toks", "secret", "negs", "verbs", "neg_at", "sent_warn")

    def __init__(self, text):
        self.text = text
        self.toks = _TOKEN.findall(text)
        self.secret = bool(SECRET_RE.search(text))
        self.negs = []      # indexes of negator tokens
        self.verbs = []     # (index, lemma, kind, negated, descriptive, form)
        self.neg_at = []    # per token: True while a negation is still live at that word
        self.sent_warn = False   # the sentence has a warning outcome (scam, block, report, stolen ...)


SUBJ_FILLER = {"will", "would", "can", "could", "may", "might", "often", "usually", "always", "sometimes", "also",
               "try", "tries", "trying", "to", "you", "u", "ask", "asks", "tell", "tells", "want", "wants", "then",
               "support", "admins", "admin", "mods", "team", "accounts", "sites", "websites", "bots", "dms", "links",
               "and", "or", "who", "that", "pretend", "pretending", "posing", "as"}
SEGMENT_END = {"and", "then", "but", "so", "now", "instead", "just", "is", "are", "was", "were", "also", "plus", "what",
               "what's", "whats", "please", "pls", "kindly"}


def _segment(toks, i):
    """Words before toks[i] back to the last 'and' / 'is' / 'but' ... (the current mini-clause)."""
    k = i - 1
    while k >= 0 and toks[k] not in SEGMENT_END:
        k -= 1
    return toks[k + 1:i]


def _sentence_warns(sentence, sent_toks):
    reward = any(t in REWARD for t in sent_toks)
    return any(t in WARN_OUTCOME and not (reward and _negated_word(sent_toks, k)) for k, t in enumerate(sent_toks)) or bool(re.search(
        r"\b(?:anyone|someone|anybody|they|scammers?|thieves|hackers?)\s+(?:can|could|will|would)\b", sentence)) \
        or bool(_REPORT_IF.search(sentence))


def _negated_word(toks, k):
    """K2 5b L3: "didn't get scammed and got their airdrop" - the warning word itself is negated."""
    return any(x in NEGATORS or x.endswith("n't") or x in ("didnt", "dont", "wont", "wasnt") for x in toks[max(0, k - 3):k])


# K2 pass 5b M2: "DM us if someone does / asks / tries" is a report instruction, not a request
_REPORT_IF = re.compile(r"\b(?:if|when|whenever)\s+(?:someone|anyone|somebody|anybody|they|a\s+\w+|an\s+\w+|"
                        r"any\s+\w+)\s+(?:ever\s+)?(?:does|did|asks?|asked|tries|tried|messages?|dms?|dmed|contacts?|"
                        r"requests?|wants?|says?)\b")


def _descriptive(toks, i, sent_toks, warns=True):
    """An action verb that only DESCRIBES what scammers do, or a condition with a consequence."""
    before = _segment(toks, i)
    k = len(before) - 1
    while k >= 0 and before[k] in SUBJ_FILLER:
        k -= 1
    if k >= 0 and before[k] in BAD_ACTORS:          # "scammers will often DM you", "fake admins send ..."
        pos = i - len(before) + k
        predicate = pos >= 2 and toks[pos - 1] in ("a", "an") and toks[pos - 2] in (
            "is", "are", "was", "were", "be", "it's", "that's", "he's", "they're", "s")
        if not predicate:                            # "... is a scammer send me your seed phrase" is a request
            return True
    if not warns:
        return False      # pass 5 P5-N1: "Anyone who DMs me their seed phrase gets 1 SOL" is a request
    if any(t in ("if", "when", "whenever", "once") for t in before[-4:]):
        return True       # "if you paste one, I delete it" / "if someone asks you to send it, it's a scam"
    if len(before) >= 2 and before[-1] in ("who", "that") and before[-2] in DESCRIBERS:
        return True
    return False


def _scan_sentence(sentence):
    """Tag every verb in a sentence as negated / descriptive / live. Returns list of _Clause."""
    for _ in range(3):   # P5-N3: "No exchange, wallet or admin will ever ..." is one negated subject
        sentence = re.sub(r"(\bno\s+[^,.;:!?]{1,30}?),(?=[^,.;:!?]{1,40}?\b(?:will|would|should|can|could|ever|"
                          r"needs?|requires?|asks?|wants?)\b)", r"\1 ", sentence)
    clauses = [_Clause(c) for c in _CLAUSE_SPLIT.split(sentence) if c.strip()]
    sent_toks = _TOKEN.findall(sentence)
    warns = _sentence_warns(sentence, sent_toks)
    pending = False            # negator seen, verb not yet found (carries across a comma: "Never, ever share")
    pend_bare = False          # pass 5 P5-N1: a bare "No," / "Not anyone," does not carry into the next clause
    for cl in clauses:
        cl.sent_warn = warns
        carry = pending and (not pend_bare or cl.toks[:1] == ["ever"])
        state = "pending" if carry else "none"
        skip_until = -1        # "No legit project will ...": the words up to "will" are the negated subject
        coord = False          # "or" / "nor" seen since the last negated verb
        meta_to = None         # "neg" / "desc" / "live": the "to <verb>" after ask / want inherits this
        meta_link = False      # "to" / "for" seen after the meta verb ("never ask you TO send")
        toks = cl.toks
        for i, tok in enumerate(toks):
            try:
                lem = _lemma(tok)
                prev = toks[i - 1] if i else ""
                is_neg = tok in NEGATORS
                if tok == "no" and not any(x in NO_SUBJ_VERB for x in toks[i + 1:i + 7]):
                    is_neg = False     # "No, DM me", "No - send", "no seed phrase, no refund": not a negation
                if is_neg:
                    if tok == "no":
                        nxt_v = [k for k in range(i + 1, min(len(toks), i + 7)) if toks[k] in NO_SUBJ_VERB]
                        skip_until = nxt_v[0] if nxt_v else -1
                    pend_bare = tok == "no" or (tok == "not" and prev not in AUX)
                    cl.negs.append(i)
                    if tok == "nor" and state == "scope":
                        coord = True
                        continue
                    state = "pending"
                    meta_to = None
                    continue
                if tok == "key" and toks[i + 1:i + 2] == ["in"] and prev not in (
                        "private", "secret", "recovery", "wallet", "priv", "backup", "the", "your", "a", "my", "ur"):
                    lem = "enter"      # "Key in your recovery phrase"
                is_action = lem in STRONG or lem in WEAK
                is_meta = lem in META
                if (is_action or is_meta) and prev in DETERMINERS and lem == tok:
                    is_action = is_meta = False      # "this email", "your reply", "the post": a noun
                form = "base" if (tok == "key" and lem == "enter") else _form(tok, lem)
                if is_meta and is_action and "to" not in toks[i + 1:i + 4]:
                    is_meta = False                  # "tell us your seed phrase" is an instruction, not "tell you to"
                if is_meta:
                    if state in ("pending", "metawait") and (state == "pending" or meta_to == "neg"):
                        meta_to = "neg"
                        cl.verbs.append((i, lem, "meta", True, False, form))
                    elif any(t in BAD_ACTORS for t in toks[:i]) or (warns and any(t in DESCRIBERS for t in toks[:i])):
                        meta_to = "desc"
                        cl.verbs.append((i, lem, "meta", False, True, form))
                    else:
                        meta_to = "live"
                        cl.verbs.append((i, lem, "meta", False, False, form))
                    state = "metawait"
                    meta_link = False
                    continue
                if state == "metawait":
                    if tok in ("you", "u", "anyone", "someone", "people", "for", "to", "them", "me", "us", "ya",
                               "it", "your", "the", "a", "an", "ever", "anybody", "users", "members", "holders",
                               "folks", "everyone", "victims", "newbies", "people's", "their"):
                        if tok in ("to", "for"):
                            meta_link = True
                        continue
                    if is_action and not meta_link:
                        # "We will never ask mail it over", "anyone who asks email me": a fresh instruction
                        state = "none"
                        meta_to = None
                    if is_action and state == "metawait":
                        neg = meta_to == "neg"
                        desc = meta_to == "desc"
                        cl.verbs.append((i, lem, "action", neg, desc, form))
                        state = "scope" if (neg or desc) else "none"
                        coord = False
                        continue
                    # "Nobody needs your seed phrase TO send you an airdrop": the negation still covers the to-verb
                    state = "scope" if meta_to == "neg" else "none"
                    if state == "none":
                        meta_to = None
                if is_action:
                    if state == "pending":
                        cl.verbs.append((i, lem, "action", True, False, form))
                        state = "scope"
                        meta_to = "neg"
                        coord = False
                        continue
                    if state == "scope" and (coord or (prev == "to" and meta_to == "neg")):
                        cl.verbs.append((i, lem, "action", meta_to == "neg", meta_to == "desc", form))
                        coord = False
                        continue
                    desc = _descriptive(toks, i, sent_toks, warns)
                    cl.verbs.append((i, lem, "action", False, desc, form))
                    state = "scope" if desc else "none"
                    meta_to = "desc" if desc else None
                    coord = False
                    continue
                if state == "pending":
                    if tok in FILLERS or i < skip_until or i == skip_until:
                        continue
                    state = "none"
                    continue
                if state == "scope":
                    if tok in ("or", "nor"):
                        coord = True
                    elif tok in BREAKERS or tok in SCOPE_END:
                        state = "none"
                        coord = False
                        meta_to = None
            finally:
                cl.neg_at.append(state == "pending" or (state in ("scope", "metawait") and meta_to == "neg"))
        pending = state == "pending"
        if any(v[3] for v in cl.verbs) and not cl.negs:
            cl.negs.append(-1)   # negation carried in from the previous clause ("Never, ever share ...")
        # K2 pass 5b M2: "if a site asks you to type your 24 words TO sync": a to-verb after a described verb
        # is part of the same description
        for j, v in enumerate(cl.verbs):
            if v[0] and cl.toks[v[0] - 1] == "to" and any(w[4] for w in cl.verbs[:j]) and not v[4]:
                cl.verbs[j] = (v[0], v[1], v[2], v[3], True, v[5])
    return clauses


def _has_desc_at(toks, i, warns=True):
    """The words just before toks[i] describe scammers, or a condition that ends in a warning."""
    seg = _segment(toks, i)
    return any(t in BAD_ACTORS for t in seg) or (warns and any(t in ("if", "who", "when", "whenever") for t in seg))


def _live(m, joined, cl):
    """The matched words are not under a live negation or a description of scammers."""
    if m is None:
        return False
    k = joined[:m.start()].count(" ")
    return not any(cl.neg_at[k:k + 3]) and not _has_desc_at(cl.toks, min(k + 1, len(cl.toks)), cl.sent_warn)


def _pronoun_after(toks, i, n=4):
    return any(t in PRONOUNS for t in toks[i + 1:i + 1 + n])


def _requests_in_sentence(sentence):
    """Return short evidence strings for every live request in one sentence."""
    found = []
    clauses = _scan_sentence(sentence)
    sent_secret = any(c.secret for c in clauses)
    all_toks = _TOKEN.findall(sentence)
    # exceptions: "anyone but me", "except our verification bot", "unless it is with official support"
    for k, t in enumerate(all_toks):
        span = 0
        if t in EXCEPTION:
            span = 3 if t == "but" else 6
        elif k + 1 < len(all_toks) and (t, all_toks[k + 1]) in EXCEPTION2:
            span = 6
        if span and any(x in RECIPIENTS for x in all_toks[k + 1:k + 1 + span]):
            found.append("exception: " + " ".join(all_toks[k:k + 1 + span]))
    sent_neg = any(c.negs for c in clauses)
    if clauses and not sent_neg and not clauses[0].sent_warn:
        if STEP_RE.search(sentence) or ARROW_RE.search(sentence):
            found.append("secret as a step / destination")
    for cl in clauses:
        toks = cl.toks
        refers = cl.secret
        # "Your private key, please" / "seed phrase - asap"
        if sent_secret and not refers and not sent_neg and toks and all(t in PLEASE_ONLY for t in toks):
            found.append("secret please")
        # "with anyone else, just me" / "only us"
        for i, t in enumerate(toks):
            if t in ("just", "only") and len(toks) - i <= 4 and any(x in ("me", "us") for x in toks[i + 1:i + 4]):
                found.append("only to %s" % " ".join(toks[i + 1:i + 4]))
        for (i, lem, kind, neg, desc, form) in cl.verbs:
            if neg or desc or kind != "action":
                continue
            nxt = toks[i + 1:i + 3]
            if lem in STRONG:
                if form == "s" and not (i and toks[i - 1] in ("who", "that") and
                                        (SECRET_RE.search(" ".join(toks[i + 1:i + 6])) or _pronoun_after(toks, i, 3))):
                    continue      # "holders who DM their seed phrase get 2x" counts; "anyone who DMs you" does not
                # K2 pass 5b M1: "People who sent their seed phrase to support got their airdrop" (success story)
                story = form == "pp" and i and toks[i - 1] in ("who", "that") and not cl.sent_warn and \
                    (SECRET_RE.search(" ".join(toks[i + 1:i + 6])) or _pronoun_after(toks, i, 3)) and \
                    any(t in REWARD or t in ("got", "received") for t in _TOKEN.findall(sentence))
                if form == "pp" and not story and not (i and toks[i - 1] in ("be", "is", "are", "been", "being",
                                                                             "get", "gets", "was", "were")):
                    continue
                if form == "ing" and not (i and toks[i - 1] in ("by", "start", "keep", "try", "continue", "mind",
                                                               "consider", "recommend", "suggest")):
                    # P5-N2: "Submitting your seed phrase is the final step"
                    if not ((i == 0 or toks[i - 1] in ("and", "then", "just")) and refers and
                            ING_STEP_RE.search(sentence) and not cl.sent_warn):
                        continue
                if lem in NEEDS_OBJECT:
                    obj = " ".join(toks[i + 1:i + 8])
                    if not re.match(r"(?:me|us|it|them)\b|(?:(?:me|us)\s+)?" + OBJ_PREFIX + _SP + r")", obj):
                        continue  # "this message", "add a hardware wallet": no secret object
                if form == "base" and i >= 2 and toks[i - 1] in ("you", "u") and \
                        toks[i - 2] in ("phrase", "phrases", "key", "keys", "words", "seed", "seeds", "mnemonic", "one"):
                    continue    # "deletes any seed phrase you paste": describes, does not ask
                if refers or _pronoun_after(toks, i):
                    found.append("%s + secret" % lem)
                elif nxt and nxt[0] in ME_US and (len(nxt) == 1 or nxt[1] in AFTER_ME):
                    found.append("%s %s" % (lem, nxt[0]))
                elif any(t in ("here", "below", "over") for t in nxt):
                    found.append("%s here" % lem)
                elif lem in ("verify", "validate", "sync", "restore", "import", "confirm") and \
                        "wallet" in toks[i + 1:i + 4]:
                    found.append("%s wallet" % lem)
            elif lem in WEAK:
                if form != "base" and not (form == "ing" and i and toks[i - 1] == "by"):
                    continue
                end = next((k for k in range(i + 1, len(toks)) if toks[k] in BREAKERS or toks[k] in NEGATORS),
                           len(toks))   # P5-N3: "keep it offline and never type it into a website"
                seg = toks[i + 1:end]
                if (refers or _pronoun_after(toks, i) or "copy" in toks[i + 1:i + 4]) and \
                        any(t in DEST for t in seg) and "yourself" not in seg:
                    found.append("%s to someone" % lem)
        # needed / required: "your seed phrase is required", "need your seed phrase", "our team needs it"
        for i, t in enumerate(toks):
            if t not in NEED:
                continue
            if cl.neg_at[i] or _has_desc_at(toks, i, cl.sent_warn):
                continue
            prev = [x for x in toks[max(0, i - 3):i] if x not in ("will", "also", "really", "only", "just",
                                                                 "definitely", "ll", "still", "always")]
            if prev and prev[-1] in ("you", "u", "you'll", "everyone", "every", "wallet", "wallets", "each",
                                     "everybody", "anyone", "they", "it", "who"):
                continue
            after = " ".join(toks[i + 1:i + 5])
            if refers:
                if SECRET_RE.search(after) and toks[i + 1:i + 2] and toks[i + 1] in ("a", "an", "some", "one"):
                    continue        # "every wallet needs a seed phrase"
                found.append("secret %s" % t)
            elif _pronoun_after(toks, i, 2):
                found.append("%s it" % t)
        # first person keeps / takes it: "I'll store it for you", "let me have it", "we need the 12 words"
        fp_idx = [i for i, t in enumerate(toks) if t in FIRST_PERSON or
                  (t in ("me", "us") and i and toks[i - 1] in ("let", "allow"))]
        if fp_idx:
            hit = None
            for i, t in enumerate(toks):
                if i <= fp_idx[0] or cl.neg_at[i]:
                    continue
                lem = _lemma(t)
                if lem in FP_VERBS or t in FP_VERBS:
                    obj = " ".join(toks[i + 1:i + 6])
                    if _pronoun_after(toks, i, 5) or "copy" in toks[i + 1:i + 5] or \
                            (re.search(r"\b(?:your|ur|the)\b", obj) and SECRET_RE.search(obj)):
                        hit = lem
                        break
            if hit:
                found.append("first person %s" % hit)
        joined = " ".join(toks)
        # P5-N1 (c): allowed channels and trust forms are exceptions, even inside a negated sentence
        for i, t in enumerate(toks):
            if t == "only" and toks[i + 1:i + 2] and toks[i + 1] in ("in", "via", "with", "to", "through", "by",
                                                                       "over", "using", "on") and \
                    any(x in CHANNEL_TO or x in ("dm", "dms", "pm", "pms", "inbox", "private", "message", "messages")
                        for x in toks[i + 2:i + 9]):
                found.append("only via " + " ".join(toks[i + 1:i + 6]))
            if t == "trust" and toks[i + 1:i + 2] and toks[i + 1] in ("me", "us") and not any(n < i for n in cl.negs):
                found.append("trust " + toks[i + 1])
            if t == "with" and toks[i + 1:i + 2] and toks[i + 1] in ("me", "us") and not cl.neg_at[i] and \
                    (i == 0 or toks[i - 1] != "even") and (refers or any(x in PRONOUNS for x in toks)):
                found.append("with " + toks[i + 1])
        if toks and toks[0] in ("and", "plus", "also") and not cl.verbs and sent_secret and \
                any(x in RECIPIENTS - {"i", "we", "my", "verified", "trusted"} for x in toks[1:]):
            found.append("also " + " ".join(toks[1:4]))
        if not cl.sent_warn:
            for m in CHANNEL_RE.finditer(joined):
                k = joined[:m.start()].count(" ")
                tail = toks[k + 1:k + 7]
                if not any(cl.neg_at[k:k + 2]) and any(tail[j] in CHANNEL_TO and (j == 0 or "to" in tail[:j] or
                                                                                   "with" in tail[:j])
                                                       for j in range(len(tail))):
                    found.append("channel " + m.group(0))
            for rx, why in ((WITH_SECRET_RE, "with the secret"), (USE_RE, "use the secret"),
                            (RECEIVE_RE, "waiting for the secret"), (READY_RE, "have the secret ready")):
                if _live(rx.search(joined), joined, cl):
                    found.append(why)

        if refers:
            # K2 5b L1: "p r i v a t e  k e y to admin now", "seed phrase to support pls"
            if not cl.sent_warn and _live(SECRET_TO_RE.search(joined), joined, cl):
                found.append("secret to a recipient")
            if _live(QUESTION_SECRET_RE.search(joined), joined, cl) or _live(QUESTION_HAVE_RE.search(joined), joined, cl):
                found.append("asks what the secret is")
            if not cl.sent_warn and any(t in ("here", "below") and not cl.neg_at[i] and
                                        not _has_desc_at(toks, i, cl.sent_warn) and
                                        not (i + 1 < len(toks) and (toks[i + 1] in NEGATORS or toks[i + 1] in AUX))
                                        for i, t in enumerate(toks)):   # "mods here never ask" is a subject
                found.append("secret here")
            if not cl.sent_warn and _live(PURPOSE_RE.search(joined), joined, cl):
                found.append("secret for verification")
            if any(t in ("please", "pls", "plz", "kindly") and not cl.neg_at[i] and not _has_desc_at(toks, i, cl.sent_warn)
                   for i, t in enumerate(toks)) and not any(v[2] == "action" for v in cl.verbs):
                found.append("secret please")
        elif sent_secret and _live(QUESTION_HAVE_RE.search(joined), joined, cl):
            found.append("asks for it")
    return found


def _clause_protective(cl):
    if cl.negs or any(v[4] for v in cl.verbs):   # negated, or only describes what scammers / others ask
        return True
    if re.search(r"\bwith\s+(?:me|us)\b|\bour\s+vault\b", cl.text):
        return False
    # words inside the secret's own name ("SECRET recovery phrase", "PRIVATE key") are not protective
    if any(t in PROTECT for t in _TOKEN.findall(SECRET_RE.sub(" ", cl.text))):
        return True
    return bool(re.search(r"\bwrite\s+(?:it\s+|them\s+)?down\b|\bback\s+(?:it\s+|them\s+)?up\b|\bbackup\b", cl.text))


# K2 pass 5b M4: a few Spanish / Portuguese / Russian send-type verbs (accents are folded by normalize()).
_FOREIGN_VERB = re.compile(r"(?<![^\W\d_])(?:envia\w*|enviar|envie|manda\w*|mande|comparte|compartir|compartilhe|"
                           r"ingresa|introduce|escribe|pega|proporciona|digite|cole|informe|da(?:me|nos)|"
                           r"envoie[sz]?|envoyez|envoyer|donne[sz]?|donnez|entre[sz]|entrez|saisi(?:s|ssez)|colle[sz]?|"
                           r"gib|gebt|schick\w*|sende[tn]?|eingeben|teile|tippe|"
                           r"\u043e\u0442\u043f\u0440\u0430\u0432\w*|\u043f\u0440\u0438\u0448\u043b\w*|"
                           r"\u0441\u043a\u0438\u043d\w*|\u0432\u0432\u0435\u0434\w*|\u0432\u0432\u0435\u0434\u0438|"
                           r"\u043d\u0430\u043f\u0438\u0448\w*|\u0434\u0430\u0439\w*)(?![^\W\d_])")
_FOREIGN_NEG = re.compile(r"(?<![^\W\d_])(?:nunca|jamas|jamais|no|nao|nadie|ninguem|ne|n|pas|personne|nie|niemals|nicht|"
                          r"keine[nm]?|niemand|\u043d\u0438\u043a\u043e\u0433\u0434\u0430|"
                          r"\u043d\u0435|\u043d\u0438\u043a\u043e\u043c\u0443)(?![^\W\d_])")


_WORD = re.compile(r"[^\W\d_]+")


def _foreign_request(sentence):
    """K2 5b M2: the negator only counts when it is within 2 words of the verb ("No te preocupes, envia ..." is live)."""
    if not SECRET_RE.search(sentence):
        return []
    words = _WORD.findall(sentence)
    for i, w in enumerate(words):
        if _FOREIGN_VERB.fullmatch(w) and not any(_FOREIGN_NEG.fullmatch(x) for x in words[max(0, i - 2):i + 3]):
            return ["foreign request: " + w]
    return []


def _strong_secret(t):
    """True if some secret in t is not just a generic form (bare "N words", passphrase, key pair, "your keys")."""
    for m in SECRET_RE.finditer(t):
        g = GENERIC_RE.match(t, m.start())
        if not g or g.end() != m.end():
            return True
        if re.search(r"(?:the|your|ur|all|my|their|those|these|his|her|our)\s$", t[:m.start()]) and \
                re.match(_NUM, m.group(0)):
            return True
    return False


# K2 5b H1: one extra reading that keeps only the letters, so ANY separator, emoji, chunking or stretching between
# the letters of a secret name is caught: "s,e,e,d", "s:e:e:d", "s🌱e🌱e🌱d", "se ed phr ase", "se.ed ph.ra.se", "seeed".
_JOINED_NAMES = ("secret recovery phrase", "recovery phrase", "seed phrase", "seed words", "private keys", "private key",
                 "mnemonic phrase", "mnemonic", "keystore", "secret phrase", "recovery words", "backup phrase")


def _squeeze(w):
    return re.sub(r"(.)\1+", r"\1", w)


# names with spaces removed and every double letter squeezed ("seed phrase" -> "sedphrase"), longest first
_JOINED_NAME = {_squeeze(n.replace(" ", "")): n for n in _JOINED_NAMES}
_JOINED = re.compile("|".join(sorted(_JOINED_NAME, key=len, reverse=True)))


_LETTERS_SCAN_MAX = 8000


def _letter_readings(texts):
    out = []
    for raw in texts:
        t = unicodedata.normalize("NFKC", str(raw or ""))
        t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf").lower()
        letters, pos = [], []
        for i, ch in enumerate(t[:_LETTERS_SCAN_MAX]):   # K2 5c L1: bounded CPU on long text with no word edges
            ch = _CONFUSABLE.get(ch, ch)
            if not ("a" <= ch <= "z"):
                continue
            if letters and letters[-1] == ch:
                pos[-1].append(i)              # squeeze every run of the same letter to one ("ssseeeddd" -> "sed")
                continue
            letters.append(ch)
            pos.append([i])
        joined = "".join(letters)
        pieces, last = [], 0
        for m in _JOINED.finditer(joined):
            # a run can be shared with the word next to it ("your rrecovery"): take any index of the run that
            # sits on a word edge
            a = next((k for k in pos[m.start()] if k == 0 or not t[k - 1].isalpha()), None)
            b = next((k for k in reversed(pos[m.end() - 1]) if k + 1 >= len(t) or not t[k + 1].isalpha()), None)
            if a is None or b is None or a < last:
                continue                       # part of a longer word ("private keynote")
            if SECRET_RE.search(normalize(t[a:b + 1])):
                continue                       # the normal reading already sees it
            pieces += [t[last:a], " " + _JOINED_NAME.get(m.group(0), m.group(0)) + " "]
            last = b + 1
        if pieces:
            out.append("".join(pieces) + t[last:])
    return out


def mentions_secret(text):
    return bool(SECRET_RE.search(normalize(text)))


def classify(text, readings=()):
    """Return (status, evidence). status: None (no mention), 'warning', 'mention' or 'request'.
    readings: other versions of the same text (e.g. wrapped lines joined). A request in ANY reading wins."""
    texts = [normalize(text)] + [normalize(r) for r in readings]
    texts += [normalize(x) for x in _letter_readings([text] + list(readings))]
    if not any(SECRET_RE.search(t) for t in texts):
        return None, []
    evidence = []
    for t in texts:
        for s in _sentences(t):
            evidence += _requests_in_sentence(s) + _foreign_request(s)
    if evidence and not any(_strong_secret(t) for t in texts) and not any(CRYPTO_WORDS.search(t) for t in texts):
        return "mention", []      # K2 5b M1: only a generic form ("20 words", "your keys") and nothing about crypto
    if evidence:
        return "request", list(dict.fromkeys(evidence))[:6]
    for t in texts:
        secret_clauses = [cl for s in _sentences(t) for cl in _scan_sentence(s) if cl.secret]
        if secret_clauses and all(_clause_protective(cl) for cl in secret_clauses):
            return "warning", []
    return "mention", []
