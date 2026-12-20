"""Shared safety utilities for Phase 14A (/hlwallet, /copytrap, /polycheck).

Pure Python stdlib. Zero external dependencies.
Covers:
  * Secret-paste Stop! detection (ALWAYS checked BEFORE any truncation, zero echo)
  * Over-length input warning (never silently truncate to produce a false-clean verdict)
  * Telegram 3,900-char safe cap & clean formatting helpers
  * Standing-rule banned-word & AI-giveaway checks
  * Pure-stdlib Base58 & Solana/EVM address validators
  * Pacific Time (America/Dawson_Creek / America/Los_Angeles) timestamp formatting
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

PT_TZ = ZoneInfo("America/Dawson_Creek")

MAX_INPUT_CHARS = 2000
MAX_TELEGRAM_CHARS = 3900

NFA_LINE = (
    "Read-only safety & research check. Not financial advice (NFA) — "
    "always verify on-chain before acting. Not affiliated with Costco Wholesale. 🛡️🐈"
)

SECRET_WARNING = (
    "🛑 Stop! That looks like a seed phrase or private key. "
    "NEVER paste a seed phrase or private key anywhere — not here, not in any chat, and not on any website. "
    "If you already pasted it in a public chat, move your funds to a brand-new wallet right away. 🚨"
)

OVERLENGTH_WARNING = (
    "⚠️ Input too long to check safely (over {limit:,} characters). "
    "I will not cut off your message and guess — please paste just one wallet address, token address, or Polymarket link/slug. ✂️🛡️"
)

# Standing-rule banned words & AI giveaways (must never appear in member-facing output)
BANNED_WORDS = [
    "scam",
    "rug",
    "avoid",
    "doxxed",
    "fraud",
    "zero minimum holding threshold",
]

AI_GIVEAWAYS = [
    "delve",
    "tapestry",
    "game-changer",
    "game changer",
    "in conclusion",
    "it's important to note",
    "navigate the",
    "landscape of",
]

_BANNED_WORD_RE = re.compile(
    r"(?i)(?:scam\w*|rug(?:s|ged|pull\w*)?|avoid\w*|doxxed|fraud\w*|zero minimum holding threshold)"
)

_EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF\U00002B00-\U00002BFF\U00002300-\U000023FF]"
)

_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_MAP = {c: i for i, c in enumerate(_B58_ALPHABET)}
_B58_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]+$")
_EVM_ADDR_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")

# Secret detection regexes
_HEX_64_128_RE = re.compile(r"(?<![0-9A-Za-z])(?:0x)?([0-9a-fA-F]{64}|[0-9a-fA-F]{128})(?![0-9A-Za-z])")
_JSON_KEYPAIR_RE = re.compile(r"\[(?:\s*\d{1,3}\s*,){31,63}\s*\d{1,3}\s*\]")
_SEED_KEYWORD_RE = re.compile(
    r"(?i)\b(seed\s*phrase|private\s*key|secret\s*key|recovery\s*phrase|mnemonic|keypair|privkey)\b"
)
_B58_TOKEN_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{80,96}(?![1-9A-HJ-NP-Za-km-z])")
_LOWER_WORD_RE = re.compile(r"[a-z]{3,8}")

# High-signal subset of BIP-39 English words to catch 12/15/18/21/24-word seed phrases
# even when padded inside long text without triggering on normal English prose.
_BIP39_COMMON = frozenset({
    "abandon", "ability", "able", "about", "above", "absent", "absorb", "abstract",
    "absurd", "abuse", "access", "accident", "account", "accuse", "achieve", "acid",
    "acoustic", "acquire", "across", "action", "actor", "actual", "adapt", "address",
    "adjust", "admit", "adult", "advance", "advice", "aerobic", "affair", "afford",
    "afraid", "again", "agent", "agree", "ahead", "airport", "aisle", "alarm",
    "album", "alcohol", "alert", "alien", "alley", "allow", "almost", "alone",
    "alpha", "already", "also", "alter", "always", "amateur", "amazing", "among",
    "amount", "amused", "analyst", "anchor", "ancient", "anger", "angle", "angry",
    "animal", "ankle", "announce", "annual", "another", "answer", "antenna", "antique",
    "anxiety", "apart", "apology", "appear", "apple", "approve", "april", "arch",
    "arctic", "area", "arena", "argue", "armed", "armor", "army", "around",
    "arrange", "arrest", "arrive", "arrow", "artist", "artwork", "aspect", "assault",
    "asset", "assist", "assume", "asthma", "athlete", "atom", "attack", "attend",
    "attitude", "attract", "auction", "audit", "august", "aunt", "author", "auto",
    "autumn", "average", "avocado", "awake", "aware", "awesome", "awful", "awkward",
    "axis", "baby", "bachelor", "bacon", "badge", "balance", "balcony", "ball",
    "bamboo", "banana", "banner", "barely", "bargain", "barrel", "base", "basic",
    "basket", "battle", "beach", "bean", "beauty", "because", "become", "beef",
    "before", "begin", "behave", "behind", "believe", "below", "belt", "bench",
    "benefit", "best", "betray", "better", "between", "beyond", "bicycle", "bike",
    "bind", "biology", "bird", "birth", "bitter", "black", "blade", "blame",
    "blanket", "blast", "bleak", "bless", "blind", "blood", "blossom", "blouse",
    "blue", "blur", "blush", "board", "boat", "body", "boil", "bomb",
    "bone", "bonus", "book", "boost", "border", "boring", "borrow", "boss",
    "bottom", "bounce", "bracket", "brain", "brand", "brass", "brave", "bread",
    "breeze", "brick", "bridge", "brief", "bright", "bring", "brisk", "broccoli",
    "broken", "bronze", "broom", "brother", "brown", "brush", "bubble", "buddy",
    "budget", "buffalo", "build", "bulb", "bulk", "bullet", "bundle", "bunker",
    "burden", "burger", "burst", "business", "busy", "butter", "buyer", "buzz",
    "cabbage", "cabin", "cable", "cactus", "cage", "cake", "call", "calm",
    "camera", "camp", "canal", "cancel", "candy", "cannon", "canoe", "canvas",
    "canyon", "capable", "capital", "captain", "car", "carbon", "card", "cargo",
    "carpet", "carry", "cart", "case", "cash", "casino", "castle", "casual",
    "catalog", "catch", "category", "cattle", "caught", "cause", "caution", "cave",
    "ceiling", "celery", "cement", "census", "century", "cereal", "certain", "chair",
    "chalk", "champion", "change", "chaos", "chapter", "charge", "chase", "chat",
    "cheap", "check", "cheese", "chef", "cherry", "chest", "chicken", "chief",
    "child", "chimney", "choice", "choose", "chronic", "chuckle", "chunk", "churn",
    "cigar", "cinnamon", "circle", "citizen", "city", "civil", "claim", "clap",
    "clarify", "claw", "clay", "clean", "clerk", "clever", "click", "client",
    "cliff", "climb", "clinic", "clip", "clock", "clog", "close", "cloth",
    "cloud", "clown", "club", "clump", "cluster", "clutch", "coach", "coast",
    "coconut", "code", "coffee", "coil", "coin", "collect", "color", "column",
    "combine", "come", "comfort", "comic", "common", "company", "concert", "conduct",
    "confirm", "congress", "connect", "consider", "control", "convince", "cook", "cool",
    "copper", "copy", "coral", "core", "corn", "correct", "cost", "cotton",
    "couch", "country", "couple", "course", "cousin", "cover", "coyote", "crack",
    "cradle", "craft", "cram", "crane", "crash", "crater", "crawl", "crazy",
    "cream", "credit", "creek", "crew", "cricket", "crime", "crisp", "critic",
    "crop", "cross", "crouch", "crowd", "crucial", "cruel", "cruise", "crumble",
    "crunch", "crush", "crystal", "cube", "culture", "cupboard", "curious", "current",
    "curtain", "curve", "cushion", "custom", "cute", "cycle", "damage", "damp",
    "dance", "danger", "daring", "dash", "daughter", "dawn", "deal", "debate",
    "debris", "decade", "december", "decide", "decline", "decorate", "decrease", "deer",
    "defense", "define", "defy", "degree", "delay", "deliver", "demand", "demise",
    "denial", "dentist", "deny", "depart", "depend", "deposit", "depth", "deputy",
    "derive", "describe", "desert", "design", "desk", "despair", "destroy", "detail",
    "detect", "develop", "device", "devote", "diagram", "dial", "diamond", "diary",
    "dice", "diesel", "diet", "differ", "digital", "dignity", "dilemma", "dinner",
    "dinosaur", "direct", "dirt", "disagree", "discover", "disease", "dish", "dismiss",
    "disorder", "display", "distance", "divert", "divide", "divorce", "dizzy", "doctor",
    "document", "doll", "dolphin", "domain", "donate", "donkey", "donor", "door",
    "dose", "double", "dove", "draft", "dragon", "drama", "drastic", "draw",
    "dream", "dress", "drift", "drill", "drink", "drip", "drive", "drop",
    "drum", "duck", "dumb", "dune", "during", "dust", "dutch", "duty",
    "dwarf", "dynamic", "eager", "eagle", "early", "earn", "earth", "easily",
    "east", "easy", "echo", "ecology", "economy", "edge", "edit", "educate",
    "effort", "eight", "either", "elbow", "elder", "electric", "elegant", "element",
    "elephant", "elevator", "elite", "else", "embark", "embody", "embrace", "emerge",
    "emotion", "employ", "empower", "empty", "enable", "enact", "endless", "endorse",
    "enemy", "energy", "enforce", "engage", "engine", "enhance", "enjoy", "enlist",
    "enough", "enrich", "enroll", "ensure", "enter", "entire", "entry", "envelope",
    "episode", "equal", "equip", "erode", "erosion", "error", "erupt", "escape",
    "essay", "essence", "estate", "eternal", "ethics", "evidence", "evil", "evoke",
    "evolve", "exact", "example", "excess", "exchange", "excite", "exclude", "excuse",
    "execute", "exercise", "exhaust", "exhibit", "exile", "exist", "exit", "exotic",
    "expand", "expect", "expire", "explain", "expose", "express", "extend", "extra",
    "eyebrow", "fabric", "face", "faculty", "fade", "faint", "faith", "fall",
    "false", "fame", "family", "famous", "fancy", "fantasy", "farm", "fashion",
    "fatal", "father", "fatigue", "fault", "favorite", "feature", "february", "federal",
    "feed", "feel", "female", "fence", "festival", "fetch", "fever", "fiber",
    "fiction", "field", "figure", "file", "film", "filter", "final", "find",
    "fine", "finger", "finish", "fire", "firm", "first", "fiscal", "fish",
    "fitness", "flag", "flame", "flash", "flat", "flavor", "flee", "flight",
    "flip", "float", "flock", "floor", "flower", "fluid", "flush", "foam",
    "focus", "foil", "fold", "follow", "food", "foot", "force", "forest",
    "forget", "fork", "fortune", "forum", "forward", "fossil", "foster", "found",
    "fragile", "frame", "frequent", "fresh", "friend", "fringe", "frog", "front",
    "frost", "frown", "frozen", "fruit", "fuel", "funny", "furnace", "fury",
    "future", "gadget", "gain", "galaxy", "gallery", "game", "garage", "garbage",
    "garden", "garlic", "garment", "gasp", "gate", "gather", "gauge", "gaze",
    "general", "genius", "genre", "gentle", "genuine", "gesture", "ghost", "giant",
    "gift", "giggle", "ginger", "giraffe", "girl", "give", "glad", "glance",
    "glare", "glass", "glide", "glimpse", "globe", "gloom", "glory", "glove",
    "glow", "glue", "goat", "goddess", "gold", "good", "goose", "gorilla",
    "gospel", "gossip", "govern", "gown", "grab", "grace", "grain", "grant",
    "grape", "grass", "gravity", "great", "green", "grid", "grief", "grit",
    "grocery", "group", "grow", "grunt", "guard", "guess", "guide", "guilt",
    "guitar", "habit", "hair", "half", "hammer", "hamster", "hand", "happy",
    "harbor", "hard", "harsh", "harvest", "have", "hawk", "hazard", "head",
    "health", "heart", "heavy", "hedgehog", "height", "hello", "helmet", "help",
    "hero", "hidden", "high", "hill", "hint", "hire", "history", "hobby",
    "hockey", "hold", "hole", "holiday", "hollow", "home", "honey", "hood",
    "hope", "horn", "horror", "horse", "hospital", "host", "hotel", "hour",
    "hover", "huge", "human", "humble", "humor", "hundred", "hungry", "hunt",
    "hurdle", "hurry", "hurt", "husband", "hybrid", "icon", "idea", "identify",
    "idle", "ignore", "illegal", "illness", "image", "imitate", "immense", "immune",
    "impact", "impose", "improve", "impulse", "inch", "include", "income", "increase",
    "index", "indicate", "indoor", "industry", "infant", "inflict", "inform", "inhale",
    "inherit", "initial", "inject", "injury", "inmate", "inner", "innocent", "input",
    "inquiry", "insane", "insect", "inside", "inspire", "install", "intact", "interest",
    "into", "invest", "invite", "involve", "iron", "island", "isolate", "issue",
    "item", "ivory", "jacket", "jaguar", "jazz", "jealous", "jeans", "jelly",
    "jewel", "join", "joke", "journey", "judge", "juice", "jump", "jungle",
    "junior", "junk", "just", "kangaroo", "keen", "keep", "ketchup", "keyboard",
    "kick", "kidney", "kind", "kingdom", "kiss", "kitchen", "kite", "kitten",
    "kiwi", "knee", "knife", "knock", "know", "label", "labor", "ladder",
    "lady", "lake", "lamp", "language", "laptop", "large", "later", "latin",
    "laugh", "laundry", "lava", "lawn", "lawsuit", "layer", "lazy", "leader",
    "leaf", "learn", "leave", "lecture", "left", "legal", "legend", "leisure",
    "lemon", "lend", "length", "lens", "leopard", "lesson", "letter", "level",
    "liar", "liberty", "library", "license", "life", "lift", "light", "like",
    "limb", "limit", "link", "lion", "liquid", "list", "little", "live",
    "lizard", "load", "loan", "lobster", "local", "lock", "logic", "lonely",
    "long", "loop", "lottery", "loud", "lounge", "love", "loyal", "lucky",
    "luggage", "lumber", "lunar", "lunch", "luxury", "lyrics", "machine", "magic",
    "magnet", "maid", "mail", "main", "major", "make", "mammal", "manage",
    "mandate", "mango", "mansion", "manual", "maple", "marble", "march", "margin",
    "marine", "market", "marriage", "mask", "mass", "master", "match", "material",
    "math", "matrix", "matter", "maximum", "maze", "meadow", "mean", "measure",
    "meat", "mechanic", "medal", "media", "melody", "melt", "member", "memory",
    "mention", "menu", "mercy", "merge", "merit", "merry", "mesh", "message",
    "metal", "method", "middle", "midnight", "milk", "million", "mimic", "mind",
    "minimum", "minor", "minute", "miracle", "mirror", "misery", "miss", "mistake",
    "mixed", "mixture", "mobile", "model", "modify", "moment", "monitor", "monkey",
    "monster", "month", "moon", "moral", "more", "morning", "mosquito", "mother",
    "motion", "motor", "mountain", "mouse", "move", "movie", "much", "muffin",
    "mule", "multiply", "muscle", "museum", "mushroom", "music", "must", "mutual",
    "myself", "mystery", "myth", "naive", "name", "napkin", "narrow", "nasty",
    "nation", "nature", "near", "neck", "need", "negative", "neglect", "neither",
    "nephew", "nerve", "nest", "network", "neutral", "never", "news", "next",
    "nice", "night", "noble", "noise", "nominee", "noodle", "normal", "north",
    "nose", "notable", "note", "nothing", "notice", "novel", "nuclear", "number",
    "nurse", "oak", "obey", "object", "oblige", "obscure", "observe", "obtain",
    "obvious", "occur", "ocean", "october", "odor", "offer", "office", "often",
    "okay", "olive", "olympic", "omit", "once", "onion", "online", "only",
    "open", "opera", "opinion", "oppose", "option", "orange", "orbit", "orchard",
    "order", "ordinary", "organ", "orient", "original", "orphan", "ostrich", "other",
    "outdoor", "outer", "output", "outside", "oval", "oven", "over", "owner",
    "oxygen", "oyster", "ozone", "pact", "paddle", "page", "pair", "palace",
    "palm", "panda", "panel", "panic", "panther", "paper", "parade", "parent",
    "park", "parrot", "party", "pass", "patch", "path", "patient", "patrol",
    "pattern", "pause", "pave", "payment", "peace", "peanut", "pear", "peasant",
    "pelican", "penalty", "pencil", "people", "pepper", "perfect", "permit", "person",
    "pet", "phone", "photo", "phrase", "physical", "piano", "picnic", "picture",
    "piece", "pigeon", "pill", "pilot", "pink", "pioneer", "pipe", "pistol",
    "pitch", "pizza", "place", "planet", "plastic", "plate", "play", "please",
    "pledge", "pluck", "plug", "plunge", "poem", "poet", "point", "polar",
    "pole", "police", "pond", "pony", "pool", "popular", "portion", "position",
    "possible", "post", "potato", "pottery", "poverty", "powder", "power", "practice",
    "praise", "predict", "prefer", "prepare", "present", "pretty", "prevent", "price",
    "pride", "primary", "print", "priority", "prison", "private", "prize", "problem",
    "process", "produce", "profit", "program", "project", "promote", "proof", "property",
    "prosper", "protect", "proud", "provide", "public", "pudding", "pull", "pulp",
    "pulse", "pumpkin", "punch", "pupil", "puppy", "purchase", "purity", "purpose",
    "purse", "push", "puzzle", "pyramid", "quality", "quantum", "quarter", "question",
    "quick", "quit", "quiz", "quote", "rabbit", "raccoon", "race", "rack",
    "radar", "radio", "rail", "rain", "raise", "rally", "ramp", "ranch",
    "random", "range", "rapid", "rare", "rate", "rather", "raven", "razor",
    "ready", "real", "reason", "rebel", "rebuild", "recall", "receive", "recipe",
    "record", "recycle", "reduce", "reflect", "reform", "refuse", "region", "regret",
    "regular", "reject", "relax", "release", "relief", "rely", "remain", "remember",
    "remind", "remove", "render", "renew", "rent", "reopen", "repair", "repeat",
    "replace", "report", "require", "rescue", "resemble", "resist", "resource", "response",
    "result", "retire", "retreat", "return", "reunion", "reveal", "review", "reward",
    "rhythm", "ribbon", "rice", "rich", "ride", "ridge", "rifle", "right",
    "rigid", "ring", "riot", "ripple", "risk", "ritual", "rival", "river",
    "road", "roast", "robot", "robust", "rocket", "romance", "roof", "rookie",
    "room", "rose", "rotate", "rough", "round", "route", "royal", "rubber",
    "rude", "rule", "runway", "rural", "saddle", "sadness", "safe", "sail",
    "salad", "salmon", "salon", "salt", "salute", "same", "sample", "sand",
    "satisfy", "satoshi", "sauce", "sausage", "save", "scale", "scan", "scare",
    "scatter", "scene", "scheme", "school", "science", "scissors", "scorpion", "scout",
    "scrap", "screen", "script", "scrub", "search", "season", "seat", "second",
    "secret", "section", "security", "seed", "seek", "segment", "select", "sell",
    "seminar", "senior", "sense", "sentence", "series", "service", "session", "settle",
    "setup", "seven", "shadow", "shaft", "shallow", "share", "shed", "shell",
    "sheriff", "shield", "shift", "shine", "ship", "shiver", "shock", "shoe",
    "shoot", "shop", "short", "shoulder", "shove", "shrimp", "shrug", "shuffle",
    "sibling", "sick", "side", "siege", "sight", "sign", "silent", "silk",
    "silly", "silver", "similar", "simple", "since", "sing", "siren", "sister",
    "situate", "size", "skate", "sketch", "skill", "skin", "skirt", "skull",
    "slab", "slam", "sleep", "slender", "slice", "slide", "slight", "slim",
    "slogan", "slot", "slow", "slush", "small", "smart", "smile", "smoke",
    "smooth", "snack", "snake", "snap", "sniff", "snow", "soap", "soccer",
    "social", "sock", "soda", "soft", "solar", "soldier", "solid", "solution",
    "solve", "someone", "song", "soon", "sorry", "sort", "soul", "sound",
    "soup", "source", "south", "space", "spare", "spatial", "spawn", "speak",
    "special", "speed", "spell", "spend", "sphere", "spice", "spider", "spike",
    "spin", "spirit", "split", "spoil", "sponsor", "spoon", "sport", "spot",
    "spray", "spread", "spring", "square", "squeeze", "squirrel", "stable", "stadium",
    "staff", "stage", "stairs", "stamp", "stand", "start", "state", "stay",
    "steak", "steel", "stem", "step", "stereo", "stick", "still", "sting",
    "stock", "stomach", "stone", "stool", "story", "stove", "strategy", "street",
    "strike", "strong", "struggle", "student", "stuff", "stumble", "style", "subject",
    "submit", "subway", "success", "such", "sudden", "suffer", "sugar", "suggest",
    "suit", "summer", "sunny", "sunset", "super", "supply", "supreme", "sure",
    "surface", "surge", "surprise", "surround", "survey", "suspect", "sustain", "swallow",
    "swamp", "swap", "swarm", "swear", "sweet", "swift", "swim", "swing",
    "switch", "sword", "symbol", "symptom", "syrup", "system", "table", "tackle",
    "tag", "tail", "talent", "talk", "tank", "tape", "target", "task",
    "taste", "tattoo", "taxi", "teach", "team", "tell", "tenant", "tennis",
    "tent", "term", "test", "text", "thank", "that", "theme", "then",
    "theory", "there", "they", "thing", "this", "thought", "three", "thrive",
    "throw", "thumb", "thunder", "ticket", "tide", "tiger", "tilt", "timber",
    "time", "tiny", "tired", "tissue", "title", "toast", "tobacco", "today",
    "toddler", "together", "toilet", "token", "tomato", "tomorrow", "tone", "tongue",
    "tonight", "tool", "tooth", "topic", "topple", "torch", "tornado", "tortoise",
    "toss", "total", "tourist", "toward", "tower", "town", "toy", "track",
    "trade", "traffic", "tragic", "train", "transfer", "trap", "trash", "travel",
    "tray", "treat", "tree", "trend", "trial", "tribe", "trick", "trigger",
    "trim", "trip", "trophy", "trouble", "truck", "true", "truly", "trumpet",
    "trust", "truth", "tumble", "tuna", "tunnel", "turkey", "turn", "turtle",
    "twelve", "twenty", "twice", "twin", "twist", "type", "typical", "ugly",
    "umbrella", "unable", "unaware", "uncle", "uncover", "under", "undo", "unfair",
    "unfold", "unhappy", "uniform", "unique", "unit", "universe", "unknown", "unlock",
    "until", "unusual", "unveil", "update", "upgrade", "uphold", "upon", "upper",
    "upset", "urban", "urge", "usage", "useful", "useless", "usual", "utility",
    "vacant", "vacuum", "vague", "valid", "valley", "valve", "vanish", "vapor",
    "various", "vast", "vault", "vehicle", "velvet", "vendor", "venture", "venue",
    "verb", "verify", "version", "very", "vessel", "veteran", "viable", "vibrant",
    "vicious", "victory", "video", "view", "village", "vintage", "violin", "virtual",
    "virus", "visa", "visit", "visual", "vital", "vivid", "vocal", "voice",
    "void", "volcano", "volume", "vote", "voyage", "wage", "wagon", "wait",
    "walk", "wall", "walnut", "want", "warfare", "warm", "warrior", "wash",
    "wasp", "waste", "water", "wave", "wealth", "weapon", "wear", "weasel",
    "weather", "wedding", "weekend", "weird", "welcome", "west", "whale", "what",
    "wheat", "wheel", "when", "where", "whip", "whisper", "wide", "width",
    "wife", "wild", "will", "window", "wine", "wing", "wink", "winner",
    "winter", "wire", "wisdom", "wise", "wish", "witness", "wolf", "woman",
    "wonder", "wood", "wool", "word", "work", "world", "worry", "worth",
    "wrap", "wreck", "wrestle", "wrist", "write", "wrong", "yard", "year",
    "yellow", "young", "youth", "zebra", "zero", "zone", "zoo",
})


def now_pt_str() -> str:
    """Current timestamp formatted in user local time (UTC-7, America/Dawson_Creek)."""
    return datetime.now(PT_TZ).strftime("%b %d, %Y %I:%M %p MST (UTC-7)")


def format_ts_pt(unix_ts) -> str:
    """Format a Unix timestamp (seconds or milliseconds) in user local time."""
    if unix_ts is None:
        return "unknown time"
    try:
        val = float(unix_ts)
        if val > 1e12:
            val /= 1000.0
        return datetime.fromtimestamp(val, tz=PT_TZ).strftime("%b %d, %Y %I:%M %p MST")
    except Exception:
        return "unknown time"


def format_iso_pt(iso_str: str | None) -> str:
    """Format an ISO-8601 UTC timestamp string in user local time."""
    if not iso_str:
        return "unknown"
    try:
        s = str(iso_str).strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(PT_TZ).strftime("%b %d, %Y %I:%M %p MST")
    except Exception:
        return str(iso_str)[:24]


def short_addr(addr: str | None, n: int = 4) -> str:
    """Compact display of a wallet address or hash."""
    s = str(addr or "")
    if len(s) <= n * 2 + 3:
        return s
    return f"{s[:n]}…{s[-n:]}"


def b58decode(text: str) -> bytes:
    """Pure-stdlib Base58 decoder. Raises ValueError on invalid input."""
    s = str(text or "").strip()
    if not s or not _B58_RE.match(s):
        raise ValueError("Invalid base58 characters")
    num = 0
    for ch in s:
        num = num * 58 + _B58_MAP[ch]
    byte_len = (num.bit_length() + 7) // 8
    raw = num.to_bytes(byte_len, "big") if byte_len else b""
    leading_zeros = 0
    for ch in s:
        if ch == "1":
            leading_zeros += 1
        else:
            break
    return (b"\x00" * leading_zeros) + raw


def is_valid_solana_address(addr: str | None) -> bool:
    """Return True if addr is a valid 32-byte Base58 Solana address."""
    if not addr or not isinstance(addr, str):
        return False
    s = addr.strip()
    if not (32 <= len(s) <= 44):
        return False
    try:
        return len(b58decode(s)) == 32
    except ValueError:
        return False


def is_valid_evm_address(addr: str | None) -> bool:
    """Return True if addr is a valid 0x + 40-hex EVM address."""
    if not addr or not isinstance(addr, str):
        return False
    return bool(_EVM_ADDR_RE.match(addr.strip()))


def _has_bip39_seed_run(text: str) -> bool:
    """Check full un-truncated text for a contiguous run of >=12 BIP-39 words."""
    # Split on whitespace/commas/newlines/numbered prefixes
    tokens = re.findall(r"[A-Za-z]+", text)
    if len(tokens) < 12:
        return False
    run = 0
    for tok in tokens:
        if tok.islower() and tok in _BIP39_COMMON:
            run += 1
            if run >= 12:
                return True
        else:
            run = 0
    return False


def detect_secret_paste(text: str | None, *, allow_hex64_in_url: bool = False) -> bool:
    """Return True if text looks like a pasted seed phrase or private key.

    IMPORTANT: Always run this on the FULL un-truncated user input before any
    length check or truncation so padded secrets are still caught with zero echo.
    """
    if not text or not isinstance(text, str):
        return False
    raw = text.strip()
    if not raw:
        return False

    # 1. JSON byte-array Solana keypair [12, 45, ...]
    if _JSON_KEYPAIR_RE.search(raw):
        return True

    # 2. Base58 64-byte Solana private key (80-96 chars decoding to 64 bytes)
    for m in _B58_TOKEN_RE.finditer(raw):
        try:
            decoded = b58decode(m.group(0))
            if len(decoded) == 64:
                return True
        except ValueError:
            pass

    # 3. 64-char or 128-char hex private key (unless explicitly inside an allowed URL)
    for m in _HEX_64_128_RE.finditer(raw):
        if allow_hex64_in_url:
            # Check if this match is inside a polymarket.com URL
            start = m.start()
            prefix = raw[max(0, start - 60):start].lower()
            if "polymarket.com/" in prefix:
                continue
        return True

    # 4. BIP-39 seed phrase run (>=12 lowercase BIP-39 words in sequence)
    if _has_bip39_seed_run(raw):
        return True

    # 5. Explicit seed/private-key label followed by 12+ words
    if _SEED_KEYWORD_RE.search(raw):
        words = _LOWER_WORD_RE.findall(raw.lower())
        bip_hits = sum(1 for w in words if w in _BIP39_COMMON)
        if bip_hits >= 8:
            return True

    return False


def guard_input(raw_text: str | None, *, allow_hex64_in_url: bool = False, max_chars: int = MAX_INPUT_CHARS) -> str | None:
    """Run mandatory pre-checks on raw user input.

    Order is strictly:
      1. Secret-paste check on the FULL un-truncated text (zero echo).
      2. Over-length check (never silently truncate to give a false-clean verdict).

    Returns a ready-to-send warning string if blocked, or None if safe to proceed.
    """
    if not raw_text:
        return None
    if detect_secret_paste(raw_text, allow_hex64_in_url=allow_hex64_in_url):
        return SECRET_WARNING
    if len(raw_text) > max_chars:
        return OVERLENGTH_WARNING.format(limit=max_chars)
    return None


def sanitize_display_text(text: str | None, max_len: int = 120) -> str:
    """Sanitize untrusted remote text (market questions, token symbols, names) for Telegram output."""
    if not text:
        return ""
    s = re.sub(r"[\r\n\t]+", " ", str(text))
    s = re.sub(r"\s{2,}", " ", s).strip()
    # Neutralize standing-rule banned words if they appear in external token/market names
    s = _BANNED_WORD_RE.sub("[redacted]", s)
    if len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return s


def check_output_compliance(text: str) -> list[str]:
    """Check member-facing output against Costco Cat standing rules. Returns list of violations."""
    issues = []
    if len(text) > MAX_TELEGRAM_CHARS:
        issues.append(f"Output exceeds {MAX_TELEGRAM_CHARS} chars ({len(text)})")
    if _BANNED_WORD_RE.search(text):
        issues.append("Contains a standing-rule banned word")
    low = text.lower()
    for phrase in AI_GIVEAWAYS:
        if phrase in low:
            issues.append(f"Contains AI giveaway phrase: {phrase}")
    if len(_EMOJI_RE.findall(text)) <= 2:
        issues.append("Needs more than 2 emojis")
    if "Not financial advice (NFA)" not in text:
        issues.append("Missing NFA footer")
    return issues


def enforce_telegram_cap(text: str, limit: int = MAX_TELEGRAM_CHARS) -> str:
    """Ensure final Telegram message is strictly <= limit chars while preserving the NFA footer."""
    if len(text) <= limit:
        return text
    footer = "\n\n…(trimmed to fit Telegram)\n" + NFA_LINE
    cut = limit - len(footer)
    if cut < 100:
        return text[:limit]
    body = text[:cut].rstrip()
    # Avoid cutting mid-line if possible
    last_nl = body.rfind("\n")
    if last_nl > cut - 200:
        body = body[:last_nl].rstrip()
    return body + footer


def fmt_usd(val: float | int | None) -> str:
    """Human-friendly USD formatter."""
    if val is None:
        return "n/a"
    try:
        v = float(val)
    except (TypeError, ValueError):
        return "n/a"
    sign = "-" if v < 0 else ""
    av = abs(v)
    if av >= 1_000_000_000:
        return f"{sign}${av / 1_000_000_000:,.2f}B"
    if av >= 1_000_000:
        return f"{sign}${av / 1_000_000:,.2f}M"
    if av >= 10_000:
        return f"{sign}${av:,.0f}"
    if av >= 1:
        return f"{sign}${av:,.2f}"
    if av == 0:
        return "$0.00"
    return f"{sign}${av:,.4f}"
